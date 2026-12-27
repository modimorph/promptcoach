import AppKit
import CoachCore
import Carbon.HIToolbox

final class CaptureService {
    let capture: CaptureConfig
    let config: CoachConfig
    let tracker: InputTracker
    let keys = KeyMonitor()
    let writer: FieldWriter

    var onSnapshot: ((FieldSnapshot?) -> Void)?

    var onFieldTextChanged: ((FieldSnapshot) -> Void)?

    var onDictationPaste: ((String?) -> Void)?

    var onAnyKey: (() -> Void)?

    var onKeyInput: ((KeyInput) -> Void)?

    var isExcluded: ((String) -> Bool)?

    var onSelection: ((SelectionRequest) -> Void)?

    var selectionPending: Bool {
        selHold.pending || (termDrag.map { $0.seq == inputSeq && Date().timeIntervalSince($0.at) < Double(config.selection.holdMs) / 1000 + 0.5 } ?? false)
    }

    var currentRawText: (fieldID: Int, text: String)? {
        guard let c = current else { return nil }
        if c.snapshot.keystroke { return (c.snapshot.fieldID, c.snapshot.text) }
        return lastField.map { (c.snapshot.fieldID, $0.value) }
    }

    private var timer: Timer?
    private var lastChangeCount = NSPasteboard.general.changeCount
    private var lastElement: AXUIElement?
    private var fieldID = 0
    private var watch = FieldWatch()
    private var watchedElement: AXUIElement?

    var boxOpen: (() -> Bool)?
    var watchedFieldID: Int? { watch.watched?.fieldID }
    private(set) var current: (snapshot: FieldSnapshot, element: AXUIElement)?

    private var lastField: FieldInfo?

    private var gestures = SelectionGestures()
    private lazy var selHold = SelectionHold(holdMs: config.selection.holdMs)

    private var inputSeq = 0
    private var mouseDown: (info: KeyMonitor.MouseInfo, pid: pid_t?, pbCount: Int)?

    private var termDrag: (pid: pid_t, down: CGPoint, up: CGPoint, seq: Int, pbCount: Int, at: Date)?

    private var xtermFocus: [pid_t: (element: AXUIElement, caret: CGRect?)] = [:]

    private var lineElement: [pid_t: AXUIElement] = [:]

    init(config: CoachConfig, capture: CaptureConfig = CaptureConfig.load()) {
        self.config = config
        self.capture = capture
        tracker = InputTracker(config: capture)
        writer = FieldWriter(config: config, capture: capture)
    }

    @discardableResult
    func start() -> Bool {
        keys.onKey = { [weak self] k in
            if !(k.control && k.option && k.keyCode == 15) { self?.inputSeq += 1; self?.gestures.key(k) }

            if k.isPaste { self?.notePasteboard(at: Date()) }
            self?.tracker.key(k)
            if k.isPaste, self?.tracker.lastPasteWasDictation == true { self?.onDictationPaste?(NSPasteboard.general.string(forType: .string)) }
            self?.feedLine(k); self?.onAnyKey?(); self?.onKeyInput?(k)
        }
        keys.onDictation = { [weak self] e in self?.tracker.dictation(e); self?.debugNote("dictation \(e)") }
        keys.onVoice = { [weak self] e in self?.tracker.voice(e); self?.lineVoice(e) }
        keys.onMouseDown = { [weak self] m in
            guard let self else { return }

            if NSApp.windows.contains(where: { $0.isVisible && $0.frame.contains(NSEvent.mouseLocation) }) { self.mouseDown = nil; return }
            self.inputSeq += 1
            let pid = self.keystrokePID()
            self.mouseDown = (m, pid, NSPasteboard.general.changeCount)

            if pid == nil || !m.left { self.restartAllLines(reason: "click") }
        }
        keys.onMouseUp = { [weak self] m in self?.mouseUp(m) }
        let ok = keys.start()
        DistributedNotificationCenter.default().addObserver(forName: .init("com.promptcoach.stt"), object: nil, queue: .main) { [weak self] n in
            if let t = n.userInfo?["text"] as? String { self?.tracker.noteSTT(t); self?.lineSTTText(t) }
        }
        timer = Timer.scheduledTimer(withTimeInterval: 0.15, repeats: true) { [weak self] _ in self?.poll() }
        return ok
    }

    func stop() { timer?.invalidate(); timer = nil }

    private func mouseUp(_ m: KeyMonitor.MouseInfo) {
        guard let d = mouseDown else { return }
        mouseDown = nil
        let select = SelectionGestures.mouseIsSelect(distance: Double(hypot(m.point.x - d.info.point.x, m.point.y - d.info.point.y)),
                                                     clickState: m.clickState, shift: d.info.shift || m.shift, terminal: d.pid != nil)
        if select { gestures.mouseSelect() } else { gestures.mouseClick() }
        guard let pid = d.pid else { return }

        guard select, !d.info.option, pid == keystrokePID() else { restartAllLines(reason: "click"); termDrag = nil; return }
        termDrag = (pid, d.info.point, m.point, inputSeq, d.pbCount, Date())
        debugNote("term drag pid=\(pid) dist=\(Int(hypot(m.point.x - d.info.point.x, m.point.y - d.info.point.y))) clicks=\(m.clickState)")
        let seq = inputSeq
        DispatchQueue.main.asyncAfter(deadline: .now() + Double(config.selection.holdMs) / 1000) { [weak self] in self?.terminalHold(seq) }
    }

    private func terminalHold(_ seq: Int) {
        guard let t = termDrag, t.seq == seq, inputSeq == seq, config.selection.mode == .auto,
              keystrokePID() == t.pid, NSEvent.pressedMouseButtons == 0 else { return }
        guard let text = copiedSelection(since: t.pbCount) else { debugNote("term select: no copy-on-select"); return }
        termDrag = nil
        guard config.selection.eligible(text) else { debugNote("term select: too short len=\(text.count)"); return }
        let gv = TerminalInputGuard.check(text: text, observed: nil)
        guard gv.ok else { debugNote("guard reject term select: \(gv.reason) len=\(text.count)"); return }
        let req = terminalRequest(t.pid, text, drag: (t.down, t.up), trigger: "selection")
        debugNote("term select len=\(text.count) copyOnly=\(req.copyOnly) why=\(req.copyReason ?? "-")")
        if !req.copyOnly { onSelection?(req); return }

        guard config.editorBridge else { return }
        let pid = t.pid
        Task { @MainActor [weak self] in
            guard let self else { return }
            let w = await self.wholeSelectionRequest(pid, text, trigger: "selection")
            guard self.inputSeq == seq, self.keystrokePID() == pid else { self.debugNote("term select whole: input moved"); return }
            if let w { self.onSelection?(w) }
        }
    }

    private func currentWhole(_ pid: pid_t) -> Provenance? {
        if let b = lines[pid], b.atLineStart, !b.text.isEmpty { return b.prov }
        if let w = wholeRead[pid], w.seq == (lineSeq[pid] ?? 0), !w.prov.text.isEmpty { return w.prov }
        return nil
    }

    @MainActor private func wholeSelectionRequest(_ pid: pid_t, _ selected: String, trigger: String) async -> SelectionRequest? {
        var whole = currentWhole(pid)
        if whole == nil {
            guard await editorRead(pid) else { debugNote("term select whole: no read"); return nil }
            whole = currentWhole(pid)
        } else {
            let v = await paneVerdict(pid)
            notePane(pid, v.ok)
            guard v.ok else { debugNote("term select whole: not a claude pane (\(v.why))"); return nil }
        }
        guard let w = whole else { debugNote("term select whole: no whole input"); return nil }
        if lineIDs[pid] == nil { fieldID += 1; lineIDs[pid] = fieldID }
        let bundle = NSRunningApplication(processIdentifier: pid)?.bundleIdentifier ?? "pid:\(pid)"
        let field = FieldSnapshot(fieldID: lineIDs[pid]!, bundleID: bundle, role: "terminal", text: w.text,
                                  range: NSRange(location: 0, length: (w.text as NSString).length), source: w.hasSTT ? "stt" : "typed",
                                  capturable: true, spans: w, keystroke: true)
        guard let req = SelectionRequest.terminalWhole(field: field, whole: w, selected: selected, trigger: trigger) else {
            debugNote("term select whole: not found once in the input len=\(w.count)"); return nil
        }
        debugNote("term select whole len=\(req.snapshot.text.count) of \(w.count)")
        return req
    }

    private func copiedSelection(since count: Int) -> String? {
        let pb = NSPasteboard.general
        guard pb.changeCount != count, !PasteboardChange(types: (pb.types ?? []).map(\.rawValue), text: nil).isTransient,
              let s = pb.string(forType: .string), !s.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return nil }
        return s
    }

    private func terminalRequest(_ pid: pid_t, _ text: String, drag: (CGPoint, CGPoint)?, trigger: String) -> SelectionRequest {
        let b = lines[pid] ?? KeyLineBuffer()
        if lineIDs[pid] == nil { fieldID += 1; lineIDs[pid] = fieldID }
        let bundle = NSRunningApplication(processIdentifier: pid)?.bundleIdentifier ?? "pid:\(pid)"
        let field = FieldSnapshot(fieldID: lineIDs[pid]!, bundleID: bundle, role: "terminal", text: b.text,
                                  range: NSRange(location: 0, length: (b.text as NSString).length), source: b.prov.hasSTT ? "stt" : "typed",
                                  capturable: true, spans: b.prov, keystroke: true)
        let range = TerminalSelectionMatch.locate(text, in: b.text)
        var why: String?
        if range == nil { why = b.text.isEmpty ? "typed before the last Enter, click or paste" : "not found in what you typed" }
        else if TerminalSelectionPlan(buffer: b, range: range!, rewrite: "x") == nil {
            why = ClaudeCodeTokens.ranges(in: b.text).isEmpty ? "a dictated block is in the way" : "an [Image #N] or [Pasted text #N] token is in the way"
        }
        else if let le = lineElement[pid], let fe = xtermFocus[pid]?.element, !CFEqual(le, fe) { why = "another pane has focus" }
        else if let (down, up) = drag, let caret = xtermFocus[pid]?.caret,
                !TerminalSelectionGeometry.nearCaret(down: down, up: up, caret: caret, segment: b.text, cursor: b.cursor) {
            why = "not in the input line"
        }
        return SelectionRequest.terminal(field: field, buffer: b, selected: text, range: range, copyReason: why, trigger: trigger)
    }

    private func axSelection(_ f: FieldInfo, _ snap: FieldSnapshot, at now: Date) {
        var key: SelectionKey?
        if config.selection.mode != .off, let s = f.selection, s.length > 0, gestures.lastWasSelect, f.selectionEditable,
           NSEvent.pressedMouseButtons == 0 {
            let ns = f.value as NSString
            if s.location >= 0, s.location + s.length <= ns.length {
                key = SelectionKey(fieldID: snap.fieldID, location: s.location, length: s.length,
                                   text: ns.substring(with: NSRange(location: s.location, length: s.length)))
            }
        }
        guard selHold.observe(key, at: now), config.selection.mode == .auto, let k = key else { return }
        guard config.selection.eligible(k.text) else { debugNote("ax select: too short len=\(k.text.count)"); return }
        guard let req = SelectionRequest.ax(field: snap, value: f.value, range: NSRange(location: k.location, length: k.length),
                                            prov: tracker.prov, trigger: "selection") else { return }
        debugNote("ax select \(snap.bundleID) len=\(k.length) spans=\(req.snapshot.spans.spans.map { "\($0.kind.rawValue):\($0.text.count)" }.joined(separator: ","))")
        onSelection?(req)
    }

    func selectionNow() async -> SelectionRequest? {
        guard config.selection.mode != .off else { return nil }
        await refresh()
        if let pid = keystrokePID() {
            guard let t = termDrag, t.pid == pid, t.seq == inputSeq else { return nil }
            var text = copiedSelection(since: t.pbCount)
            if text == nil { text = await copyBySyntheticCmdC() }
            guard let s = text else { return nil }
            termDrag = nil
            let req = terminalRequest(pid, s, drag: (t.down, t.up), trigger: "selection_hotkey")
            if req.copyOnly, config.editorBridge, let w = await wholeSelectionRequest(pid, s, trigger: "selection_hotkey") { return w }
            return req
        }
        guard let f = lastField, let c = current, !c.snapshot.keystroke, let s = f.selection, s.length > 0,
              gestures.lastWasSelect, f.selectionEditable, !f.isSecure else { return nil }
        let r = NSRange(location: s.location, length: s.length)
        guard let req = SelectionRequest.ax(field: c.snapshot, value: f.value, range: r, prov: tracker.prov, trigger: "selection_hotkey"),
              !req.snapshot.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return nil }
        return req
    }

    private func copyBySyntheticCmdC() async -> String? {
        let pb = NSPasteboard.general
        let saved = (pb.pasteboardItems ?? []).map { item in item.types.compactMap { t in item.data(forType: t).map { (t, $0) } } }
        let before = pb.changeCount
        SystemWriteEnv.post(key: 0x08, flags: .maskCommand)
        for _ in 0..<10 where pb.changeCount == before { try? await Task.sleep(nanoseconds: 30_000_000) }
        guard pb.changeCount != before else { return nil }
        let text = pb.string(forType: .string)
        let ours = pb.changeCount
        if pb.changeCount == ours {
            pb.clearContents()
            let items: [NSPasteboardItem] = saved.map { e in let it = NSPasteboardItem(); for (t, d) in e { it.setData(d, forType: t) }; return it }
            if !items.isEmpty { pb.writeObjects(items) }
        }
        lastChangeCount = pb.changeCount
        return text
    }

    func approveSelection(_ req: SelectionRequest, _ rewrite: String) async -> WriteOutcome {
        if req.copyOnly {
            let pb = NSPasteboard.general
            pb.clearContents(); pb.setString(rewrite, forType: .string)
            lastChangeCount = pb.changeCount
            return .written(.none)
        }
        await bringTargetFront(fieldID: req.field.fieldID)
        await refresh()
        guard let c = current, c.snapshot.fieldID == req.field.fieldID else { return .failed(.focusMoved) }
        if req.wholeInput { return await approveSelectionWhole(req, rewrite) }
        if req.snapshot.keystroke { return await approveSelectionLine(req, rewrite) }
        guard req.stillValid(fieldText: lastField?.value) else { return .failed(.textChanged) }
        let out = await writer.replace(req.snapshot, with: rewrite, element: c.element)
        if out.ok { tracker.markProgrammaticWrite(value: AXTextField(element: c.element, bundleID: req.snapshot.bundleID).readValue() ?? rewrite) }
        return out
    }

    @MainActor private func approveSelectionWhole(_ req: SelectionRequest, _ rewrite: String) async -> WriteOutcome {
        guard let pid = lineIDs.first(where: { $0.value == req.field.fieldID })?.key,
              NSWorkspace.shared.frontmostApplication?.processIdentifier == pid else { return .failed(.focusMoved) }
        guard let cur = currentRawText, cur.fieldID == req.field.fieldID, req.stillValid(fieldText: cur.text) else { return .failed(.textChanged) }
        guard let new = req.replacingSelection(with: rewrite) else { return .failed(.textChanged) }
        let g = TerminalInputGuard.checkWrite(target: req.field.spans, rewrite: new)
        guard g.ok else { debugNote("guard reject selection whole approve: \(g.reason)"); return .failed(.notCapturable) }
        switch await editorWrite(pid, expect: req.fieldValue, new: new) {
        case .written:
            var nb = KeyLineBuffer(); nb.setWhole(Provenance(locked: new))
            lines[pid] = nb; wholeRead[pid] = nil; linePastes[pid] = []; lineSTT[pid] = []
            return .written(.editor)
        case .changed(let now):
            if let now { _ = storeWhole(pid, Provenance.fromWholeInput(now, pasted: linePastes[pid] ?? [], stt: lineSTT[pid] ?? []), seq: lineSeq[pid] ?? 0) }
            return .failed(.textChanged)
        case .unsafe(let why):
            debugNote("guard reject editor write: \(why)"); unsafeLine[pid] = lineSeq[pid] ?? 0
            return .failed(.notCapturable)
        case .read, nil:
            return .failed(.noMethod)
        }
    }

    @MainActor func bringTargetFront(fieldID: Int) async {
        let pid: pid_t? = lineIDs.first(where: { $0.value == fieldID })?.key ?? {
            guard watch.watched?.fieldID == fieldID, let el = watchedElement else { return nil }
            var p: pid_t = 0
            return AXUIElementGetPid(el, &p) == .success && p > 0 ? p : nil
        }()
        guard let pid, pid != getpid(), NSWorkspace.shared.frontmostApplication?.processIdentifier != pid,
              let app = NSRunningApplication(processIdentifier: pid), !app.isTerminated else { return }
        let ax = AXUIElementSetAttributeValue(AXUIElementCreateApplication(pid), kAXFrontmostAttribute as CFString, kCFBooleanTrue)
        if ax != .success { app.activate(options: []) }
        var front = false
        for _ in 0..<27 {
            try? await Task.sleep(nanoseconds: 30_000_000)
            if NSWorkspace.shared.frontmostApplication?.processIdentifier == pid { front = true; break }
        }
        if front { try? await Task.sleep(nanoseconds: 200_000_000) }
        debugNote("approve refocus pid=\(pid) ax=\(ax.rawValue) front=\(front)")
    }

    private func approveSelectionLine(_ req: SelectionRequest, _ rewrite: String) async -> WriteOutcome {
        guard let pid = lineIDs.first(where: { $0.value == req.field.fieldID })?.key,
              NSWorkspace.shared.frontmostApplication?.processIdentifier == pid else { return .failed(.focusMoved) }
        if let le = lineElement[pid], let fe = xtermFocus[pid]?.element, !CFEqual(le, fe) { return .failed(.focusMoved) }
        guard let b = lines[pid], b.generation == req.generation, req.stillValid(fieldText: b.text),
              req.snapshot.range.location != NSNotFound else { return .failed(.textChanged) }
        let g = TerminalInputGuard.checkWrite(target: b.prov, rewrite: rewrite)
        guard g.ok, TerminalInputGuard.check(text: req.snapshot.text, observed: nil).ok else {
            debugNote("guard reject selection approve: \(g.reason)"); return .failed(.notCapturable)
        }
        let r = req.snapshot.range.location..<(req.snapshot.range.location + req.snapshot.range.length)
        guard let plan = TerminalSelectionPlan(buffer: b, range: r, rewrite: rewrite) else { return .failed(.noMethod) }
        let gen = b.generation
        func still() -> Bool { NSWorkspace.shared.frontmostApplication?.processIdentifier == pid && lines[pid]?.generation == gen }
        for _ in 0..<plan.lefts { SystemWriteEnv.post(key: 0x7B, flags: [], hold: 2_000) }
        for _ in 0..<plan.rights { SystemWriteEnv.post(key: 0x7C, flags: [], hold: 2_000) }
        try? await Task.sleep(nanoseconds: 15_000_000)
        var left = plan.backspaces
        while left > 0 {
            guard still() else { return .failed(left == plan.backspaces ? .focusMoved : .verifyFailed) }
            let n = min(40, left)
            for _ in 0..<n { SystemWriteEnv.post(key: 0x33, flags: [], hold: 2_000) }
            left -= n
            try? await Task.sleep(nanoseconds: 15_000_000)
        }
        guard still() else { return .failed(.verifyFailed) }
        let env = SystemWriteEnv()
        env.setClipboard(plan.text)
        await env.pause(ms: 40)
        guard still() else { env.restoreClipboard(); return .failed(.verifyFailed) }
        env.sendPaste()
        await env.pause(ms: 300)
        env.restoreClipboard()
        lines[pid]?.restart()
        return .written(.keysClipboard)
    }

    func beginWatching(_ snapshot: FieldSnapshot) {
        watch.begin(snapshot)
        watchedElement = current?.snapshot.fieldID == snapshot.fieldID ? current?.element : nil
    }

    func endWatching() { watch.end(); watchedElement = nil }

    func reload() async -> FieldSnapshot? {
        await refresh()
        if current?.snapshot.keystroke == true { await refreshLine() }
        guard let w = watch.watched else { return current?.snapshot }
        if let c = current, c.snapshot.fieldID == w.fieldID { return watch.approveTarget }
        return nil
    }

    func approve(_ rewrite: String, original: String? = nil) async -> WriteOutcome {
        if let w = watch.watched { await bringTargetFront(fieldID: w.fieldID) }
        await refresh()
        guard let target = watch.approveTarget, let el = watchedElement else { return .failed(.focusMoved) }
        if let o = original, target.text != o { endWatching(); return .failed(.textChanged) }
        if target.keystroke { let out = await approveLine(target, rewrite); endWatching(); return out }
        let out = await writer.replace(target, with: rewrite, element: el)
        if out.ok { tracker.markProgrammaticWrite(value: AXTextField(element: el, bundleID: target.bundleID).readValue() ?? rewrite) }
        endWatching()
        return out
    }

    private let axQueue = DispatchQueue(label: "PromptCoach.ax", qos: .userInitiated)
    private var gate = PollGate()

    @MainActor private func refresh() async {
        let f = await withCheckedContinuation { (c: CheckedContinuation<FieldInfo?, Never>) in
            axQueue.async { c.resume(returning: AX.focusedField()) }
        }
        notePasteboard(at: Date())
        apply(f, at: Date())
    }

    private func poll() {
        let now = Date()
        notePasteboard(at: now)
        guard gate.begin(at: now) else { return }
        axQueue.async { [weak self] in
            let f = AX.focusedField()
            DispatchQueue.main.async {
                guard let self else { return }
                self.gate.end(at: Date())
                self.apply(f, at: now)
            }
        }
    }

    private func notePasteboard(at now: Date) {
        let pb = NSPasteboard.general
        if pb.changeCount != lastChangeCount {
            lastChangeCount = pb.changeCount
            let types = (pb.types ?? []).map(\.rawValue)
            let change = PasteboardChange(types: types, text: nil)

            tracker.noteClipboard(change.isTransient ? change : PasteboardChange(types: types, text: pb.string(forType: .string)), at: now)
        }
    }

    private lazy var debugPath: String? = {
        let raw = ProcessInfo.processInfo.environment["PROMPTCOACH_DEBUG_FILE"] ?? config.debugLog
        guard !raw.isEmpty else { return nil }
        let p = NSString(string: raw).expandingTildeInPath
        try? FileManager.default.createDirectory(atPath: (p as NSString).deletingLastPathComponent, withIntermediateDirectories: true)

        if let n = (try? FileManager.default.attributesOfItem(atPath: p))?[.size] as? Int, n > 5_000_000 {
            try? FileManager.default.removeItem(atPath: p + ".1"); try? FileManager.default.moveItem(atPath: p, toPath: p + ".1")
        }
        return p
    }()
    private var lastDebug = ""
    private var lastDebugExtra = ""
    private func debugSnap(_ s: FieldSnapshot?, _ note: String = "") {
        guard let p = debugPath else { return }
        let body: String = s.map { "\($0.bundleID) \($0.role) key=\($0.keystroke) cap=\($0.capturable) len=\($0.text.count) spans=\($0.spans.spans.map { "\($0.kind.rawValue):\($0.text.count)" }.joined(separator: ","))" } ?? "nil \(note)"
        let line = lastDebugExtra + " " + body
        guard line != lastDebug else { return }
        lastDebug = line
        let ts = ISO8601DateFormatter().string(from: Date())
        if let h = FileHandle(forWritingAtPath: p) { h.seekToEndOfFile(); h.write(Data("\(ts) \(line)\n".utf8)); try? h.close() }
        else { FileManager.default.createFile(atPath: p, contents: Data("\(ts) \(line)\n".utf8), attributes: [.posixPermissions: 0o600]) }
    }

    func debugNote(_ line: String) {
        guard let p = debugPath else { return }
        let l = "\(ISO8601DateFormatter().string(from: Date())) NOTE \(line)\n"
        if let h = FileHandle(forWritingAtPath: p) { h.seekToEndOfFile(); h.write(Data(l.utf8)); try? h.close() }
        else { FileManager.default.createFile(atPath: p, contents: Data(l.utf8), attributes: [.posixPermissions: 0o600]) }
    }
    private static func originTag(_ o: KeyOrigin) -> String {
        if case .synthetic(let id) = o { return id }
        return "hardware"
    }

    private func apply(_ field: FieldInfo?, at now: Date) {
        if let f = field { if f.isXterm { xtermPIDs.insert(f.pid); xtermFocus[f.pid] = (f.element, f.caretFrame) } else { xtermPIDs.remove(f.pid) } }
        lastField = field
        if let pid = keystrokePID() { _ = selHold.observe(nil, at: now); applyLine(pid); return }
        let deny = Set(config.denyBundleIDs)
        guard let f = field, !f.isSecure, !deny.contains(f.bundleID), !(isExcluded?(f.bundleID) ?? false) else {
            _ = selHold.observe(nil, at: now)
            tracker.focusChanged(to: "x")
            lastElement = nil; current = nil
            _ = watch.observe(nil)
            debugSnap(nil, field.map { "\($0.bundleID) \($0.role) denied-or-secure" } ?? "no-field")
            onSnapshot?(nil)
            return
        }
        if lastElement == nil || !CFEqual(lastElement!, f.element) {
            lastElement = f.element
            fieldID += 1
            tracker.focusChanged(to: f.typedValue, at: now)
        } else {
            tracker.valueChanged(f.typedValue, at: now)
        }
        let cap = tracker.capture
        let snap = FieldSnapshot(fieldID: fieldID, bundleID: f.bundleID, role: f.role, text: f.typedValue,
                                 range: NSRange(location: 0, length: (f.typedValue as NSString).length),
                                 source: cap?.source ?? (tracker.usedSTT ? "stt" : "typed"), capturable: cap != nil,
                                 spans: tracker.prov)
        current = (snap, f.element)
        if debugPath != nil { lastDebugExtra = "last=\(tracker.lastInsert.rawValue) raw=\((f.value as NSString).length) sel=\(f.selection.map { "\($0.location),\($0.length)" } ?? "-")"; debugSnap(snap, "") }
        if let changed = watch.observe(snap) { onFieldTextChanged?(changed) }
        axSelection(f, snap, at: now)
        onSnapshot?(snap)
    }

    private var lines: [pid_t: KeyLineBuffer] = [:]
    private var lineIDs: [pid_t: Int] = [:]
    private var xtermPIDs = Set<pid_t>()

    private var lineVoiceOpen = Set<pid_t>()
    private var sttRead: (pid: pid_t, changeCount: Int)?
    private var lineSTTQueue: [(String, Date)] = []

    private func keystrokePID() -> pid_t? {
        guard let front = NSWorkspace.shared.frontmostApplication else { return nil }
        let id = front.bundleIdentifier ?? ""
        if config.denyBundleIDs.contains(id) || (isExcluded?(id) ?? false) || IsSecureEventInputEnabled() { return nil }
        if capture.terminalBundleIDs.contains(id) || xtermPIDs.contains(front.processIdentifier) { return front.processIdentifier }
        return nil
    }

    private func feedLine(_ k: KeyInput) {
        guard let pid = keystrokePID() else { return }

        if k.control && k.option && k.keyCode == 15 { return }
        if watch.watched != nil, (k.command && [36, 76, 15, 14].contains(Int(k.keyCode))) || k.keyCode == 53 { return }

        if boxOpen?() == true, BoxPolicy.isOwnBoxKey(keyCode: Int(k.keyCode), command: k.command, option: k.option, control: k.control) { return }
        var b = lines[pid] ?? KeyLineBuffer()
        if let e = xtermFocus[pid]?.element { lineElement[pid] = e }
        if k.isPaste || KeyLineBuffer.classify(k, pasteText: nil) != .harmless { noteLineInput(pid) }
        if sttRead?.pid == pid { sttRead = nil; b.restart(reason: "stt-race") }
        var pasteText: String?
        if k.isPaste {
            let pb = NSPasteboard.general
            let transient = PasteboardChange(types: (pb.types ?? []).map(\.rawValue), text: nil).isTransient
            var fromSTT = false
            if case .synthetic(let bid) = k.origin, capture.sttBundleIDs.contains(bid) { fromSTT = true }
            debugNote("paste origin=\(Self.originTag(k.origin)) stt=\(tracker.lastPasteWasSTT) transient=\(transient) dictOpen=\(tracker.dictationOpen(at: Date())) len=\(pb.string(forType: .string)?.count ?? -1)")
            if tracker.lastPasteWasSTT && !transient {

                b.apply(KeyLineBuffer.classify(k, pasteText: pb.string(forType: .string), pasteKind: .stt))
                if let t = pb.string(forType: .string) { lineSTT[pid, default: []].append(t); observeLine(pid, t.count) }
                lineVoiceOpen.remove(pid)
                lines[pid] = b
                return
            }
            if fromSTT || transient {

                sttRead = (pid, pb.changeCount)
                lines[pid] = b
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) { [weak self] in self?.finishSTTRead(pid) }
                return
            }
            pasteText = pb.string(forType: .string)
            if let t = pasteText { linePastes[pid, default: []].append(t) }
        }
        let key = KeyLineBuffer.classify(k, pasteText: pasteText)
        b.apply(key)
        switch key {
        case .insert(let t, _): observeLine(pid, t.count)
        case .newline: observeLine(pid, 1)
        case .unknown: lineObserved[pid] = nil
        default: break
        }
        if key == .enter || key == .interrupt {
            lineVoiceOpen.remove(pid)
            if b.atLineStart && b.text.isEmpty {
                linePastes[pid] = []; lineSTT[pid] = []; wholeRead[pid] = nil; lineObserved[pid] = 0; unsafeLine[pid] = nil
            }
        }
        lines[pid] = b
    }

    private func finishSTTRead(_ pid: pid_t) {
        guard let r = sttRead, r.pid == pid else { return }
        sttRead = nil
        var b = lines[pid] ?? KeyLineBuffer()
        let pb = NSPasteboard.general
        noteLineInput(pid)
        if pb.changeCount == r.changeCount, let t = pb.string(forType: .string), !t.isEmpty {
            b.apply(.insert(t, .stt)); lineVoiceOpen.remove(pid); lineSTT[pid, default: []].append(t); observeLine(pid, t.count)
        } else { b.restart(reason: "stt-unread"); lineObserved[pid] = nil }
        lines[pid] = b
    }

    private func lineSTTText(_ t: String) {
        guard let pid = keystrokePID() else { return }
        var b = lines[pid] ?? KeyLineBuffer()
        noteLineInput(pid)
        b.apply(.insert(t, .stt)); lineVoiceOpen.remove(pid); lineSTT[pid, default: []].append(t); observeLine(pid, t.count)
        lines[pid] = b
    }

    private func lineVoice(_ e: VoiceEvent) {
        guard let pid = keystrokePID() else { return }
        switch e { case .holdStart, .sessionStart: lineVoiceOpen.insert(pid); default: break }
    }

    private func restartAllLines(reason: String) {
        for pid in lines.keys {
            if let b = lines[pid], b.atLineStart, !b.text.isEmpty, wholeRead[pid]?.seq != (lineSeq[pid] ?? 0) {
                wholeRead[pid] = (b.prov, lineSeq[pid] ?? 0, lastLineInput[pid] ?? Date())
            }
            lines[pid]?.restart(reason: reason)
        }
    }

    private func applyLine(_ pid: pid_t) {
        lastElement = nil
        tracker.focusChanged(to: "x")
        let b = lines[pid] ?? KeyLineBuffer()
        if lineIDs[pid] == nil { fieldID += 1; lineIDs[pid] = fieldID }
        let bundle = NSRunningApplication(processIdentifier: pid)?.bundleIdentifier ?? "pid:\(pid)"
        let seq = lineSeq[pid] ?? 0
        var snap: FieldSnapshot
        if !b.atLineStart, let w = wholeRead[pid], w.seq == seq {

            let cap = !w.prov.editableText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            snap = FieldSnapshot(fieldID: lineIDs[pid]!, bundleID: bundle, role: "terminal", text: w.prov.text,
                                 range: NSRange(location: 0, length: (w.prov.text as NSString).length),
                                 source: w.prov.hasSTT ? "stt" : "typed", capturable: cap, spans: w.prov, keystroke: true)
            snap.whole = true; snap.quietSince = w.lastKey
        } else {
            let cap = b.prov.editableText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? false : !lineVoiceOpen.contains(pid)
            snap = FieldSnapshot(fieldID: lineIDs[pid]!, bundleID: bundle, role: "terminal", text: b.text,
                                 range: NSRange(location: 0, length: (b.text as NSString).length),
                                 source: b.prov.hasSTT ? "stt" : "typed", capturable: cap, spans: b.prov, keystroke: true)
            snap.whole = b.atLineStart
            if b.lastRestart == "editor-resync" { snap.quietSince = lastLineInput[pid] }
            if !snap.whole, snap.capturable { snap.wholeReadPending = wholeReadPending(pid, seq: seq) }
        }

        let verdict = unsafeLine[pid] == seq ? TerminalInputGuard.Verdict(ok: false, reason: "editor read rejected")
                                             : TerminalInputGuard.check(snap.spans, observed: lineObserved[pid])
        if !verdict.ok {
            if guardNoted[pid] != seq { guardNoted[pid] = seq; debugNote("guard reject snapshot: \(verdict.reason) len=\(snap.text.count)") }

            snap.capturable = false; snap.unsafeRead = true
            snap.text = ""; snap.spans = Provenance([]); snap.range = NSRange(location: 0, length: 0)
        }
        current = (snap, AXUIElementCreateApplication(pid))
        if debugPath != nil { lastDebugExtra = "seq=\(seq) whole=\(snap.whole)\(snap.wholeReadPending ? " wait=read" : "") restart=\(b.lastRestart) lost=\(b.lostSinceEnter) voice=\(lineVoiceOpen.contains(pid))" }
        debugSnap(snap)
        maybeEditorRead(pid, b, seq)
        if let changed = watch.observe(snap) { onFieldTextChanged?(changed) }
        onSnapshot?(snap)
    }

    private func approveLine(_ target: FieldSnapshot, _ rewrite: String) async -> WriteOutcome {
        guard let pid = lineIDs.first(where: { $0.value == target.fieldID })?.key,
              NSWorkspace.shared.frontmostApplication?.processIdentifier == pid else { return .failed(.focusMoved) }
        let g = TerminalInputGuard.checkWrite(target: target.spans, rewrite: rewrite)
        guard g.ok, !target.unsafeRead, unsafeLine[pid] == nil || unsafeLine[pid] != lineSeq[pid] else {
            debugNote("guard reject approve: \(g.ok ? "unsafe read" : g.reason)"); return .failed(.notCapturable)
        }
        let wholeNow = target.whole || (lines[pid].map { $0.atLineStart && $0.text == target.text } ?? false)
        if config.editorBridge, wholeNow, target.capturable {
            if !target.whole { debugNote("editor write: input became whole after the read") }
            let new = ClaudeCodeLines.text(rewrite: rewrite, original: target.text, keepLines: config.claudeCodeKeepsLines)
            switch await editorWrite(pid, expect: target.text, new: new) {
            case .written:
                var nb = KeyLineBuffer(); nb.setWhole(Provenance(locked: new))
                lines[pid] = nb; wholeRead[pid] = nil; linePastes[pid] = []; lineSTT[pid] = []
                return .written(.editor)
            case .changed(let now):
                if let now { _ = storeWhole(pid, Provenance.fromWholeInput(now, pasted: linePastes[pid] ?? [], stt: lineSTT[pid] ?? []), seq: lineSeq[pid] ?? 0) }
                return .failed(.textChanged)
            case .unsafe(let why):
                debugNote("guard reject editor write: \(why)"); unsafeLine[pid] = lineSeq[pid] ?? 0
                return .failed(.notCapturable)
            case .read, nil:
                break
            }
        }
        guard let b = lines[pid], b.text == target.text, target.capturable else { return .failed(.textChanged) }
        var plan = TerminalReplacePlan(buffer: b, rewrite: rewrite)
        var ctrlJLines: [String] = []
        if config.claudeCodeFallbackLines, config.claudeCodeKeepsLines, rewrite.contains("\n"),
           ClaudeCodeLines.ctrlJSafe(rewrite, atLineStart: b.atLineStart), (await paneVerdict(pid)).ok {
            ctrlJLines = rewrite.components(separatedBy: "\n"); plan.text = ""
        }
        guard plan.safe else { return .failed(.noMethod) }
        let gen = b.generation
        func still() -> Bool { NSWorkspace.shared.frontmostApplication?.processIdentifier == pid && lines[pid]?.generation == gen }
        for _ in 0..<plan.rightPresses { SystemWriteEnv.post(key: 0x7C, flags: [], hold: 2_000) }
        var left = plan.backspaces
        while left > 0 {
            guard still() else { return .failed(left == plan.backspaces ? .focusMoved : .verifyFailed) }
            let n = min(40, left)
            for _ in 0..<n { SystemWriteEnv.post(key: 0x33, flags: [], hold: 2_000) }
            left -= n
            try? await Task.sleep(nanoseconds: 15_000_000)
        }
        guard still() else { return .failed(.verifyFailed) }
        let env = SystemWriteEnv()
        if !ctrlJLines.isEmpty {
            for (k, line) in ctrlJLines.enumerated() {
                guard still() else {
                    env.setClipboard(target.text)
                    debugNote("ctrl-j write stopped at line \(k): the old text is on the clipboard")
                    return .failed(.verifyFailed)
                }
                if !line.isEmpty {
                    env.setClipboard(line)
                    await env.pause(ms: 40)
                    env.sendPaste()
                    await env.pause(ms: 120)
                }
                if k < ctrlJLines.count - 1 { SystemWriteEnv.post(key: 0x26, flags: .maskControl, hold: 2_000); await env.pause(ms: 30) }
            }
            env.restoreClipboard()
            lines[pid]?.restart(reason: "own-write")
            debugNote("ctrl-j write: \(ctrlJLines.count) lines")
            return .written(.keysClipboard)
        }
        env.setClipboard(plan.text)
        await env.pause(ms: 40)
        guard still() else { env.restoreClipboard(); return .failed(.verifyFailed) }
        env.sendPaste()
        await env.pause(ms: 300)
        env.restoreClipboard()
        lines[pid]?.restart(reason: "own-write")
        return .written(.keysClipboard)
    }

    private let bridge = EditorBridgeFiles()

    private var lineSeq: [pid_t: Int] = [:]
    private var lastLineInput: [pid_t: Date] = [:]

    private var wholeRead: [pid_t: (prov: Provenance, seq: Int, lastKey: Date)] = [:]

    private var readRetry: [pid_t: EditorReadRetry] = [:]

    private var linePastes: [pid_t: [String]] = [:]
    private var lineSTT: [pid_t: [String]] = [:]
    private var editorBusy = false

    private var claudePane: [pid_t: Date] = [:]
    private var readingPID: pid_t?
    private func notePane(_ pid: pid_t, _ ok: Bool) { if ok { claudePane[pid] = Date() } else { claudePane[pid] = nil } }

    private func wholeReadPending(_ pid: pid_t, seq: Int) -> Bool {
        guard config.editorBridge, let seen = claudePane[pid], Date().timeIntervalSince(seen) < 1800 else { return false }
        if readingPID == pid { return true }
        if unsafeLine[pid] == seq { return false }
        return readRetry[pid]?.firstReadPending(seq: seq) ?? true
    }

    private var lineObserved: [pid_t: Int] = [:]

    private var unsafeLine: [pid_t: Int] = [:]
    private var guardNoted: [pid_t: Int] = [:]

    private func noteLineInput(_ pid: pid_t) { lineSeq[pid, default: 0] += 1; lastLineInput[pid] = Date() }
    private func observeLine(_ pid: pid_t, _ n: Int) { if let o = lineObserved[pid] { lineObserved[pid] = o + n } }

    @discardableResult
    private func storeWhole(_ pid: pid_t, _ prov: Provenance, seq: Int) -> Bool {
        let v = TerminalInputGuard.check(prov, observed: lineObserved[pid])
        guard v.ok else {
            debugNote("guard reject editor read: \(v.reason) len=\(prov.count)")
            unsafeLine[pid] = seq; wholeRead[pid] = nil
            return false
        }
        unsafeLine[pid] = nil
        var b = lines[pid] ?? KeyLineBuffer()
        if b.resync(whole: prov) { lines[pid] = b; wholeRead[pid] = nil; debugNote("editor resync len=\(prov.count)") }
        else { wholeRead[pid] = (prov, seq, lastLineInput[pid] ?? Date()); debugNote("editor whole len=\(prov.count) caret unknown") }
        lineVoiceOpen.remove(pid)
        return true
    }

    private func maybeEditorRead(_ pid: pid_t, _ b: KeyLineBuffer, _ seq: Int) {
        guard config.editorBridge, !editorBusy, let last = lastLineInput[pid] else { return }
        guard !b.atLineStart || lineVoiceOpen.contains(pid) else { return }
        if let w = wholeRead[pid], w.seq == seq { return }
        let box = boxOpen?() == true
        let now = Date()
        var r = readRetry[pid] ?? EditorReadRetry()
        guard r.due(seq: seq, boxOpen: box, idleMs: config.editorReadIdleMs, lastInput: last, now: now) else { return }
        guard box || watch.watched != nil || !b.prov.editableText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return }
        guard !selectionPending, NSEvent.pressedMouseButtons == 0 else { return }
        r.tried(seq: seq, now: now); readRetry[pid] = r
        if r.triesForCurrent > 1 { debugNote("editor read retry \(r.triesForCurrent) box=\(box)") }
        Task { @MainActor [weak self] in
            guard let self else { return }
            if await self.editorRead(pid) {
                self.readRetry[pid]?.succeeded(seq: seq)
                self.applyLine(pid)
            } else if self.unsafeLine[pid] == seq {
                self.readRetry[pid]?.succeeded(seq: seq)
            }
        }
    }

    @MainActor @discardableResult
    private func editorRead(_ pid: pid_t) async -> Bool {
        guard !editorBusy else { return false }
        editorBusy = true; readingPID = pid; defer { editorBusy = false; readingPID = nil }
        let v = await paneVerdict(pid)
        debugNote("editor pane \(v.ok ? "claude" : "no") why=\(v.why) tty=\(v.tty ?? "-")")
        notePane(pid, v.ok)
        guard v.ok else { return false }
        let seq0 = lineSeq[pid] ?? 0
        let r = await editorCall(pid, .read, expect: nil, new: nil)
        if case .unsafe(let why)? = r {
            debugNote("guard reject editor read: \(why)"); unsafeLine[pid] = seq0; wholeRead[pid] = nil
            applyLine(pid); return false
        }
        guard case .read(let text)? = r else { return false }
        guard (lineSeq[pid] ?? 0) == seq0 else { debugNote("editor read dropped: keys during the read"); return false }
        guard storeWhole(pid, Provenance.fromWholeInput(text, pasted: linePastes[pid] ?? [], stt: lineSTT[pid] ?? []), seq: seq0) else {
            applyLine(pid); return false
        }
        return true
    }

    @MainActor
    private func editorWrite(_ pid: pid_t, expect: String, new: String) async -> EditorBridgeFiles.Result? {
        guard !editorBusy else { return nil }
        editorBusy = true; defer { editorBusy = false }
        let v = await paneVerdict(pid)
        debugNote("editor write pane \(v.ok ? "claude" : "no") why=\(v.why)")
        notePane(pid, v.ok)
        guard v.ok else { return nil }
        let r = await editorCall(pid, .write, expect: expect, new: new)
        debugNote("editor write result \(r.map { "\($0)".prefix(12) } ?? "none") expect=\(expect.count) new=\(new.count)")
        return r
    }

    @MainActor
    private func editorCall(_ pid: pid_t, _ mode: EditorBridgeFiles.Mode, expect: String?, new: String?) async -> EditorBridgeFiles.Result? {
        let nonce = EditorBridgeFiles.nonce()
        do { try bridge.prepare(mode, nonce: nonce, expect: expect, new: new) } catch { debugNote("editor prepare failed"); return nil }
        guard NSWorkspace.shared.frontmostApplication?.processIdentifier == pid else { _ = bridge.withdraw(); bridge.cleanup(nonce); return nil }
        SystemWriteEnv.post(key: 0x05, flags: .maskControl, hold: 2_000)
        var result: EditorBridgeFiles.Result?
        for i in 0..<100 {
            try? await Task.sleep(nanoseconds: 30_000_000)
            result = bridge.result(mode, nonce: nonce)
            if result != nil { break }
            if i == 50, bridge.withdraw() { debugNote("editor helper never ran (no Claude Code input took Ctrl+G)"); break }
        }
        if result == nil { _ = bridge.withdraw() }
        bridge.cleanup(nonce)
        return result
    }

    private func paneVerdict(_ pid: pid_t) async -> ClaudePaneDetector.Verdict {
        let name = NSRunningApplication(processIdentifier: pid)?.localizedName ?? ""
        let lastKey = lastLineInput[pid] ?? .distantPast
        let installed = bridge.installedAt()
        return await withCheckedContinuation { c in
            DispatchQueue.global(qos: .userInitiated).async {
                let p = Process(); p.executableURL = URL(fileURLWithPath: "/bin/ps")
                p.arguments = ["-axo", "pid=,ppid=,tpgid=,lstart=,tty=,comm="]
                let pipe = Pipe(); p.standardOutput = pipe; p.standardError = FileHandle.nullDevice
                var out = ""
                if (try? p.run()) != nil { out = String(decoding: pipe.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self); p.waitUntilExit() }
                let procs = ClaudePaneDetector.parse(ps: out)
                var atime: [String: Date] = [:]
                for t in Set(procs.map(\.tty)) where t != "??" {
                    var st = stat()
                    if stat("/dev/" + t, &st) == 0 {
                        atime[t] = Date(timeIntervalSince1970: Double(st.st_atimespec.tv_sec) + Double(st.st_atimespec.tv_nsec) / 1e9)
                    }
                }
                c.resume(returning: ClaudePaneDetector.decide(procs: procs, atime: atime, frontPID: pid, frontName: name,
                                                              lastKey: lastKey, installedAt: installed))
            }
        }
    }

    @MainActor func refreshLine() async {
        guard config.editorBridge, let pid = keystrokePID(), let b = lines[pid] else { return }
        if b.atLineStart && !lineVoiceOpen.contains(pid) { return }
        if let w = wholeRead[pid], w.seq == (lineSeq[pid] ?? 0) { return }
        if await editorRead(pid) { applyLine(pid) }
    }
}
