import AppKit
import CoachCore
import Carbon.HIToolbox

final class ElementBox: @unchecked Sendable { let element: AXUIElement; init(_ e: AXUIElement) { element = e } }

final class AppController: NSObject, NSMenuDelegate {
    var config: CoachConfig
    let trigger: TriggerEngine
    let rewriter: Rewriter
    let failover: FailoverRewriter
    private var dupRetries = 0
    private lazy var contextWindow = ContextWindowController()
    private var diffItem: NSMenuItem?
    private var extraItems: [NSMenuItem] = []
    private var placeItem: NSMenuItem?
    private var sizeItems: [NSMenuItem] = []
    private var contextItem: NSMenuItem?
    private var termSource: DispatchSourceSignal?

    let capture: CaptureService
    let log: EventLog
    let popup = PopupController()

    private lazy var history = HistoryWindowController(eventsPath: config.resolvedEventsPath)

    let options = RewriteOptionsStore()

    private var recovery = StaleRecovery()
    var statusItem: NSStatusItem!
    var enabled: Bool
    var pause = PauseState()
    var status = ServerStatus()
    var excludes = ExcludeStore()

    var session = RewriteSession()

    var versions = VersionStore()

    var submitDetector = SubmitDetector()

    private var lastFire: TriggerFire?

    private var listen = ListenMachine()

    private var selMode: SelectionRequest?
    private var lastBox: (r: RewriteResult, original: String, source: String, app: String, role: String, reason: String)?

    private var lastSnapshot: FieldSnapshot?
    private var lastAnchor: FieldAnchor? { didSet { if popup.isVisible { popup.setAnchor(lastAnchor) } } }
    private let anchorQueue = DispatchQueue(label: "PromptCoach.anchor", qos: .userInitiated)
    private var inflight: Task<Void, Never>?

    let spec: SpeculativeEngine

    private var boxAppearedAt: Date?
    private var typingStartedAt: Date?
    private var statsItems: [NSMenuItem] = []
    private var statsStamp = ""
    let autoShow = AutoShowStore()
    private var boxAuto = false

    private func autoAllowed(_ snap: FieldSnapshot) -> Bool {
        let terminal = snap.keystroke
        return autoShow.policy.allows(bundleID: snap.bundleID, terminal: terminal,
                                      text: Capture(text: snap.text, source: snap.source, spans: snap.spans).editableText)
    }

    private func logBoxEnd(_ endedBy: String, decision: String) {
        let text = versions.original.isEmpty ? pendingOriginal : versions.original
        metric(["event": "box_end", "ended_by": endedBy, "decision": decision, "box_state": popup.stateName,
                "prompt_version": versions.current?.promptVersion ?? config.promptVersion(forIndex: 1),
                "app": lastSnapshot?.bundleID ?? "", "visible_s": (popup.visibleSeconds * 10).rounded() / 10,
                "lang": AutoShowPolicy.language(text), "auto": boxAuto, "versions": versions.count,
                "text_type": TextType.classify(text, app: lastSnapshot?.bundleID ?? "", recipe: config.loadedRecipe),
                "thin": popup.thinBox, "expands": popup.thinBox ? formExpands : 0])
    }
    private let audio: AudioStore
    private var toggleItem: NSMenuItem!
    private var pauseItem: NSMenuItem!
    private var excludeItem: NSMenuItem!
    private var autoAppItem: NSMenuItem!
    private var autoAllItem: NSMenuItem!
    private var excludedMenu: NSMenuItem!
    private var latencyItem: NSMenuItem!
    private var reachItem: NSMenuItem!
    private var permItem: NSMenuItem!
    private var healthTimer: Timer?

    private var watch: (watcher: PostEditWatcher, fieldID: Int, event: CoachEvent)?

    init(config: CoachConfig) {
        self.config = config
        trigger = TriggerEngine(config: config.trigger)
        let opts = options
        let rw = FailoverRewriter(config: config, options: opts)
        rewriter = rw
        failover = rw
        spec = SpeculativeEngine(policy: SpecPolicy(config.trigger)) { spans, onPartial in
            try await SpanRewriter(base: rw).rewrite(spans, onPartial: onPartial)
        }
        spec.salt = { opts.current.cacheKey }
        capture = CaptureService(config: config)
        log = EventLog(path: config.resolvedEventsPath)
        audio = AudioStore(root: AudioStore.defaultRoot(), sourceWav: AudioStore.defaultSourceWav())
        enabled = config.enabled
        super.init()
    }

    func start() {
        LogHousekeeping.run()
        failover.localServer?.killStale()
        NotificationCenter.default.addObserver(forName: NSApplication.willTerminateNotification, object: nil, queue: .main) { [weak self] _ in
            self?.failover.localServer?.stop()
        }
        if failover.localServer != nil {
            signal(SIGTERM, SIG_IGN)
            let src = DispatchSource.makeSignalSource(signal: SIGTERM, queue: .main)
            src.setEventHandler { [weak self] in self?.failover.localServer?.stop(); signal(SIGTERM, SIG_DFL); raise(SIGTERM) }
            src.resume()
            termSource = src
        }
        buildMenu()
        capture.onDictationPaste = { [weak self] raw in self?.audio.stage(raw: raw) }
        popup.onReload = { [weak self] in self?.reload() }
        popup.onRewrite = { [weak self] in self?.rewriteAgain() }
        popup.onVersionStep = { [weak self] d in self?.flipVersion(d) }
        popup.onHistory = { [weak self] in self?.openHistory() }
        popup.onForm = { [weak self] thin, why in
            guard let self else { return }
            self.formChangedAt = Date()
            if !thin { self.formExpands += 1 }
            self.metric(["event": "box_form", "to": thin ? "thin" : "full", "why": why, "visible_s": (self.popup.visibleSeconds * 10).rounded() / 10])
        }
        popup.onHistoryUse = { [weak self] t in self?.useFromHistory(t) }
        contextWindow.onSave = { [weak self] text in
            self?.options.setContext(text)
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.45) { self?.optionsChanged() }
        }
        popup.startCollapsed = config.startCollapsed
        PopupController.thinFitsContent = config.thinFitsContent
        popup.contextText = options.current.chatContext
        capture.isExcluded = { [weak self] id in
            guard let self else { return true }
            return self.excludes.isExcluded(id, base: self.config.denyBundleIDs)
        }
        capture.onSnapshot = { [weak self] s in self?.snapshotArrived(s) }
        capture.onFieldTextChanged = { [weak self] s in self?.fieldTextChanged(s) }
        capture.onAnyKey = { [weak self] in self?.watch?.watcher.key() }
        capture.onKeyInput = { [weak self] k in self?.keyArrived(k) }
        capture.onSelection = { [weak self] r in self?.selectionArrived(r) }
        capture.boxOpen = { [weak self] in self?.popup.isVisible ?? false }
        if !capture.start() {
            NSLog("PromptCoach: key tap failed. Grant Input Monitoring in System Settings > Privacy & Security.")
        }

        HotKeys.shared.register(keyCode: kVK_ANSI_R, modifiers: controlKey | optionKey) { [weak self] in self?.hotkeyFired() }
        HotKeys.shared.register(keyCode: kVK_ANSI_B, modifiers: controlKey | optionKey) { [weak self] in self?.recallLast() }
        probeServer()
        healthTimer = Timer.scheduledTimer(withTimeInterval: 15, repeats: true) { [weak self] _ in self?.probeServer() }

        DispatchQueue.global(qos: .utility).async { [weak self] in self?.audio.recoverStaging() }
        Timer.scheduledTimer(withTimeInterval: 300, repeats: true) { [weak self] _ in DispatchQueue.global(qos: .utility).async { self?.audio.expire() } }
        NotificationCenter.default.addObserver(forName: NSApplication.willTerminateNotification, object: nil, queue: nil) { [weak self] _ in
            self?.audio.flushOrphans()
        }
        hadBoth = PermissionProbe.ax() && PermissionProbe.input()
        watchPermissions()
        let resume = Onboarding.consumeResume()
        if resume != nil || Onboarding.needed(axGranted: PermissionProbe.ax(), inputGranted: PermissionProbe.input()) {
            DispatchQueue.main.async { [weak self] in
                self?.showOnboarding()
                if let k = resume.flatMap(PermissionKind.init(rawValue:)) { self?.onboarding?.resumeGuide(k) }
            }
        }
    }

    private var onboarding: OnboardingWindowController?
    private let inputAtLaunch = PermissionProbe.input()
    private let grants = GrantStore()
    private var permTimer: Timer?
    private var hadBoth = false
    private var autoReopened = false

    @objc func showOnboarding() {
        if onboarding == nil {
            let c = OnboardingWindowController(config: config, inputGrantedAtLaunch: inputAtLaunch, probeServer: { [weak self] in self?.probeServer() })
            c.onFinish = { [weak self] in self?.refreshMenu() }
            onboarding = c
        }
        onboarding?.show()
    }

    private func watchPermissions() {
        permTimer = Timer.scheduledTimer(withTimeInterval: 2, repeats: true) { [weak self] _ in
            guard let self else { return }
            let ax = PermissionProbe.ax(), im = PermissionProbe.input()
            self.grants.remember(cdhash: PermissionProbe.cdhash, ax: ax, input: im)
            let both = ax && im
            if self.hadBoth && !both && !self.autoReopened { self.autoReopened = true; self.showOnboarding() }
            if both { self.autoReopened = false }
            self.hadBoth = both
            self.applyPauseFile()
            self.beat()
            self.refreshMenu()
        }
    }

    private func beat() {
        let p = NSString("~/.config/prompt-coach/heartbeat").expandingTildeInPath
        try? "\(Date().timeIntervalSince1970)\n".write(toFile: p, atomically: false, encoding: .utf8)
    }
    private var pausedByFile = false
    private func applyPauseFile() {
        let path = NSString("~/.config/prompt-coach/pause-until").expandingTildeInPath
        let t = (try? String(contentsOfFile: path, encoding: .utf8)).flatMap { Double($0.trimmingCharacters(in: .whitespacesAndNewlines)) }
        if let t, t > Date().timeIntervalSince1970 {
            let until = Date(timeIntervalSince1970: t)
            if pause.until.map({ abs($0.timeIntervalSince(until)) > 1 }) ?? true {
                pause.pause(for: until.timeIntervalSinceNow); pausedByFile = true; interruptBox(.paused); endWatch(final: nil)
                NSLog("PromptCoach: paused by coach until %@", until as NSDate)
            }
        } else if pausedByFile {
            pausedByFile = false; pause.resume()
            NSLog("PromptCoach: resumed by coach")
        }
    }

    private var probeFailures = 0
    private let probeSession = URLSession(configuration: .ephemeral, delegate: LocalRedirectGuard.shared, delegateQueue: nil)

    private func probeServer() {
        let eps = config.resolvedEndpoints
        let pick = eps.first(where: { !failover.health.isDown($0.name) && $0.name != failover.localServer?.endpointName }) ?? eps.first(where: { $0.name != failover.localServer?.endpointName }) ?? eps[0]
        guard LocalNetwork.allowed(pick.url), let u = URL(string: pick.url.trimmingCharacters(in: CharacterSet(charactersIn: "/")) + "/models") else { return }

        var r = URLRequest(url: u); r.timeoutInterval = 8
        probeSession.dataTask(with: r) { [weak self] _, resp, _ in
            let ok = resp is HTTPURLResponse
            DispatchQueue.main.async {
                guard let self else { return }
                self.probeFailures = ok ? 0 : self.probeFailures + 1
                if ok || self.probeFailures >= 2 { self.status.reachable = ok }
                self.onboarding?.setServer(ok)
            }
        }.resume()
    }

    private func snapshotArrived(_ snap: FieldSnapshot?) {
        guard enabled else { return }
        let now = Date()
        if pause.isPaused(at: now) { return }
        if pause.until != nil { pause.resume(); refreshMenu() }
        lastSnapshot = snap
        tickWatch(snap, at: now)
        if approving { return }
        if let sel = selMode {
            if !popup.isVisible && inflight == nil { selMode = nil }
            else { selectionBoxTick(sel, snap); return }
        }
        guard let snap, snap.capturable else {

            _ = recovery.poll(issue: boxIssue, capturable: false, text: "", eligible: false, inflight: inflight != nil, now: now, pauseMs: 0)

            trigger.observe(nil, at: now)

            if popup.isVisible { showIssue(BoxPolicy.notCapturableIssue(snap), disableApprove: snap != nil) }
            else if inflight != nil { dropPending() }
            return
        }
        if popup.isVisible, boxIssue == .targetNotFocused, snap.fieldID == boxFieldID { clearIssue() }

        if !popup.isVisible, inflight == nil, listen.phase != .idle {
            listen.closed(quietTexts: [pendingOriginal, versions.current?.text ?? "", snap.text])
            spec.reset(); boxAppearedAt = nil
            endSessionMetrics(now: now)
        }

        if inflight != nil, !popup.isVisible, snap.text != pendingOriginal { textChangedWhileActive(snap) }
        if capture.selectionPending { return }

        if BoxPolicy.waitsForWholeRead(keystroke: snap.keystroke, whole: snap.whole, capturable: snap.capturable,
                                       wholeReadPending: snap.wholeReadPending) { return }
        if restoreApproveIfSame(snap) { return }

        let cap = snap.capture
        if popup.isVisible, config.trigger.mode != .hotkey,
           recovery.poll(issue: boxIssue, capturable: true, text: snap.text, eligible: trigger.eligible(cap), inflight: inflight != nil,
                         now: now, pauseMs: config.trigger.pauseMs) {
            if let fire = trigger.reload(cap, at: now) { start(fire, snapshot: snap) } else { parkBox(.tooShort) }
            return
        }
        trigger.observe(snap.capture, at: now)
        let auto = autoAllowed(snap)
        let shown = auto ? openListening(snap, now: now) : false
        if shown { boxAuto = true }
        if auto { speculate(snap, cap: cap, now: now) }

        if shown, inflight == nil, let fire = trigger.reload(cap, at: now) { start(fire, snapshot: snap); return }

        if popup.isVisible, inflight == nil {
            trigger.config.pauseMs = min(config.trigger.pauseMs, config.trigger.rerunPauseMs)
            if let fire = trigger.poll(snap.capture, at: now) { start(fire, snapshot: snap) }
        }
    }

    private func speculate(_ snap: FieldSnapshot, cap: Capture, now: Date) {
        guard config.trigger.speculate, config.trigger.mode != .hotkey, !status.isOffline, selMode == nil, watch == nil, !approving,
              listen.phase != .idle || listen.typingSince != nil else { return }
        if typingStartedAt == nil { typingStartedAt = listen.typingSince ?? now; spec.resetStats() }
        options.setApp(snap.bundleID)
        let editable = cap.editableText.trimmingCharacters(in: .whitespacesAndNewlines)
        let p = spec.policyForGate
        let eligible = editable.count >= p.minChars && ListenMachine.words(editable) >= p.minWords && snap.text.count <= config.maxChars
        spec.tick(Provenance(cap.spans.spans), eligible: eligible, now: now)
    }

    @discardableResult
    private func openListening(_ snap: FieldSnapshot, now: Date) -> Bool {
        guard !popup.isVisible, inflight == nil, !approving, watch == nil, config.trigger.mode != .hotkey else { return false }
        let words = ListenMachine.words(Capture(text: snap.text, source: snap.source, spans: snap.spans).editableText)

        var early: TimeInterval?
        if config.trigger.boxEarlyIdleMs > 0, config.trigger.speculate, listen.typingSince != nil,
           trigger.eligible(snap.capture), spec.peek(snap.spans) != nil {
            early = Double(config.trigger.boxEarlyIdleMs) / 1000
        }
        guard case .show(let w) = listen.snapshot(fieldID: snap.fieldID, text: snap.text, editableWords: words, now: now,
                                                  boxDelay: config.trigger.boxDelayS, earlyAfter: early) else { return false }
        boxAppearedAt = now
        metric(["event": "box_shown", "typing_to_box_s": (typingStartedAt.map { now.timeIntervalSince($0) } ?? 0), "box_delay_s": config.trigger.boxDelayS,
                "early": early != nil && (typingStartedAt.map { now.timeIntervalSince($0) < config.trigger.boxDelayS } ?? false)])
        pendingOriginal = snap.text; boxFieldID = snap.fieldID; boxIssue = nil
        capture.beginWatching(snap)
        lastAnchor = nil
        if let el = capture.current?.element {
            let box = ElementBox(el)
            anchorQueue.async { [weak self] in
                let r = AX.fieldAnchor(box.element)
                DispatchQueue.main.async { self?.lastAnchor = r }
            }
        }
        if config.trigger.thinWhileTyping { popup.formOverride = true; lastTypedAt = now; formChangedAt = now; formExpands = 0; startFormTimer() }
        popup.show(original: snap.text, near: lastAnchor, listeningWords: w, onDecision: closeOnlyHandler())
        session.boxShown()
        _ = session.textChanged(snap.text)
        return true
    }

    private func enterListening(_ snap: FieldSnapshot) {
        let words = ListenMachine.words(Capture(text: snap.text, source: snap.source, spans: snap.spans).editableText)
        _ = listen.textChanged(editableWords: words)
        popup.setHandler(closeOnlyHandler())
        boxIssue = nil
        popup.setListening(text: snap.text, words: words)
    }

    private var lastTypedAt = Date.distantPast
    private var formChangedAt = Date.distantPast
    private var formExpands = 0
    private var formTimer: Timer?

    private func startFormTimer() {
        formTimer?.invalidate()
        formTimer = Timer.scheduledTimer(withTimeInterval: 0.2, repeats: true) { [weak self] _ in self?.formTick() }
    }

    private func formTick() {
        guard popup.isVisible, popup.thinBox else { formTimer?.invalidate(); formTimer = nil; return }
        let now = Date(), idle = now.timeIntervalSince(lastTypedAt)
        if let thin = ThinForm.next(thin: popup.collapsed, idle: idle, sinceChange: now.timeIntervalSince(formChangedAt),
                                    ready: popup.stateName.hasPrefix("ready"), expandIdle: Double(config.trigger.expandIdleMs) / 1000) {
            popup.autoForm(thin: thin, why: thin ? "typing" : "idle")
        }
    }

    private func fieldTextChanged(_ snap: FieldSnapshot) {
        lastTypedAt = Date()
        if popup.thinBox, !popup.collapsed, Date().timeIntervalSince(formChangedAt) >= ThinForm.dwell { popup.autoForm(thin: true, why: "typing") }
        guard !approving, selMode == nil else { return }
        if restoreApproveIfSame(snap) { return }
        guard snap.capturable else {
            inflight?.cancel(); inflight = nil
            _ = session.textChanged(snap.text)
            showIssue(BoxPolicy.notCapturableIssue(snap), disableApprove: true)
            return
        }
        textChangedWhileActive(snap)
    }

    private func hotkeyFired() {
        guard enabled, !pause.isPaused(), !approving else { return }
        if !popup.isVisible { boxAuto = false; popup.forceFull = true } else { popup.expandByHotkey() }
        explicitAt = Date()
        Task { [weak self] in
            guard let self else { return }
            let req = await self.capture.selectionNow()
            await MainActor.run { if let req { self.startSelection(req, explicit: true) } else { self.reload() } }
        }
    }

    private func selectionArrived(_ req: SelectionRequest) {
        guard enabled, !pause.isPaused() else { return }
        let same = selMode.map { $0.snapshot.text == req.snapshot.text && $0.snapshot.range == req.snapshot.range } ?? false

        guard BoxPolicy.autoSelectionStarts(approving: approving, boxVisible: popup.isVisible, sameSelectionShown: same) else { return }
        guard autoAllowed(req.snapshot) else { return }
        if !popup.isVisible { boxAuto = true }
        capture.debugNote("selection box: \(req.wholeInput ? "whole-input" : req.snapshot.keystroke ? "key-segment" : "ax") takeover=\(popup.isVisible && selMode == nil)")
        startSelection(req, explicit: false)
    }

    private func startSelection(_ req: SelectionRequest, explicit: Bool) {
        guard enabled, !pause.isPaused(), !approving else { return }
        inflight?.cancel(); inflight = nil
        capture.endWatching()
        selMode = req
        boxFieldID = req.field.fieldID; boxIssue = nil
        pendingOriginal = req.snapshot.text
        popup.copyMode = req.copyOnly
        popup.lockedTexts = RewritePlan(req.snapshot.spans.lockingBrackets(), editable: { $0.editable || $0 == .other }).lockedTexts
        let words = ListenMachine.words(req.snapshot.text)
        if popup.isVisible { popup.setHandler(closeOnlyHandler()); popup.setListening(text: req.snapshot.text, words: words) }
        else {
            lastAnchor = nil
            if let el = capture.current?.element, !req.snapshot.keystroke {
                let box = ElementBox(el)
                anchorQueue.async { [weak self] in let r = AX.fieldAnchor(box.element); DispatchQueue.main.async { self?.lastAnchor = r } }
            }
            popup.show(original: req.snapshot.text, near: lastAnchor, listeningWords: words, onDecision: closeOnlyHandler())
        }
        session.boxShown()
        if req.copyOnly { popup.setStatus("copy only: \(req.copyReason ?? "cannot replace here")") }
        if explicit || config.selection.autoRewrite { runSelection(req) }
    }

    private func runSelection(_ req: SelectionRequest, variation: RewriteVariation? = nil) {
        let cap = Capture(text: req.snapshot.text, source: req.snapshot.source, spans: req.snapshot.spans)
        start(TriggerFire(capture: cap, reason: .hotkey), snapshot: req.snapshot, variation: variation)
    }

    private func selectionBoxTick(_ sel: SelectionRequest, _ snap: FieldSnapshot?) {
        guard popup.isVisible else { return }
        guard snap != nil, let raw = capture.currentRawText, raw.fieldID == sel.field.fieldID else {
            showIssue(.targetNotFocused, disableApprove: false); return
        }
        if boxIssue == .targetNotFocused { clearIssue() }
        if !sel.stillValid(fieldText: raw.text), boxIssue != .fieldChanged {
            inflight?.cancel(); inflight = nil; listen.rewriteReady()
            popup.setHandler(closeOnlyHandler())
            showIssue(.fieldChanged, disableApprove: true)
        }
    }

    private var boxIssue: BoxIssue?
    private var boxFieldID: Int?
    private var approving = false

    private func showIssue(_ i: BoxIssue, disableApprove: Bool) {
        guard popup.isVisible, boxIssue != i else { return }
        boxIssue = i
        if disableApprove { popup.setStale(i.text) } else { popup.setStatus(i.text) }
    }

    private func clearIssue() { boxIssue = nil; popup.clearStatus() }

    @discardableResult
    private func restoreApproveIfSame(_ snap: FieldSnapshot) -> Bool {
        guard popup.isVisible, selMode == nil, inflight == nil, !approving,
              BoxPolicy.restoresApprove(issue: boxIssue, readyOriginal: popup.readyOriginal, text: snap.text,
                                        capturable: snap.capturable) else { return false }
        _ = session.textChanged(snap.text)
        pendingOriginal = snap.text
        if capture.watchedFieldID != snap.fieldID { capture.beginWatching(snap) }
        boxIssue = nil
        recovery.reset()
        popup.unstale()
        capture.debugNote("box restored: same text len=\(snap.text.count)")
        return true
    }

    private func closeOnlyHandler() -> (String) -> Void {
        { [weak self] decision in
            guard let self else { return }
            self.logBoxEnd(self.popup.endedBy.isEmpty ? decision : self.popup.endedBy, decision: decision)
            self.inflight?.cancel(); self.inflight = nil
            self.session.boxClosed()
            self.capture.endWatching()
        }
    }

    private var explicitAt: Date?

    private func parkBox(_ i: BoxIssue) {
        listen.rewriteReady()
        let asked = explicitAt.map { Date().timeIntervalSince($0) < config.requestTimeoutSec + 5 } ?? false
        explicitAt = nil
        if !popup.isVisible, asked, i == .serverOffline || i == .badOutput, !pendingOriginal.isEmpty {
            popup.show(original: pendingOriginal, near: lastAnchor, onDecision: closeOnlyHandler())
            session.boxShown()
            boxIssue = nil
            showIssue(i, disableApprove: true)
            return
        }
        guard popup.isVisible else { session.boxClosed(); return }
        popup.setHandler(closeOnlyHandler())
        boxIssue = nil
        showIssue(i, disableApprove: true)
    }

    private func interruptBox(_ i: BoxIssue) {
        inflight?.cancel(); inflight = nil
        if popup.isVisible { capture.endWatching(); parkBox(i) } else { dropPending() }
    }

    private var pendingOriginal = ""

    private func dropPending() {
        inflight?.cancel(); inflight = nil
        if popup.isVisible { return }
        session.boxClosed()
        capture.endWatching()
    }

    private func textChangedWhileActive(_ snap: FieldSnapshot) {
        pendingOriginal = snap.text
        guard case .cancel(let keepBox) = session.textChanged(snap.text) else { return }
        inflight?.cancel(); inflight = nil
        if keepBox, popup.isVisible, popup.stateName.hasPrefix("ready") { logBoxEnd("typed_on", decision: "none") }
        if keepBox { enterListening(snap) }
    }

    private func reload() {
        guard enabled, !pause.isPaused(), !approving else { return }
        popup.closeHistory()
        recovery.reset()
        if let sel = selMode, popup.isVisible {
            guard capture.currentRawText.map({ $0.fieldID == sel.field.fieldID && sel.stillValid(fieldText: $0.text) }) ?? false else {
                showIssue(.fieldChanged, disableApprove: true); return
            }
            inflight?.cancel(); inflight = nil
            runSelection(sel); return
        }
        selMode = nil
        Task { [weak self] in
            guard let self else { return }
            let snap = await self.capture.reload()
            await MainActor.run {
                guard let snap, snap.capturable else {
                    if snap == nil { self.showIssue(.targetNotFocused, disableApprove: false) }
                    else { self.showIssue(BoxPolicy.notCapturableIssue(snap), disableApprove: true) }
                    return
                }
                self.inflight?.cancel(); self.inflight = nil
                guard let fire = self.trigger.reload(Capture(text: snap.text, source: snap.source, spans: snap.spans), at: Date()) else {
                    self.parkBox(.tooShort); return
                }
                self.start(fire, snapshot: snap)
            }
        }
    }

    private final class Stream {
        var shown = false
        var latest = ""
        var shownAt = Date()
        var gen = 0
        var ttftMs = 0
        var result: RewriteResult?
        var variation: RewriteVariation?
        var temperature: Double?
        var seed: Int?
        var source = "direct"
    }

    private var spanLog: (original: String, spans: Provenance, plan: RewritePlan?)?

    private func start(_ fire: TriggerFire, snapshot: FieldSnapshot, variation: RewriteVariation? = nil) {

        guard fire.capture.text.count <= config.maxChars else { NSLog("PromptCoach: text over maxChars, not rewritten"); parkBox(.tooLong); return }
        let original = fire.capture.text
        pendingOriginal = fire.capture.text
        if variation == nil { versions.reset(original: original); lastFire = fire }
        spanLog = (original, fire.capture.spans, nil)
        let app = snapshot.bundleID, role = snapshot.role, source = fire.capture.source
        options.setApp(app)
        let reason = selMode.map { $0.trigger + ($0.copyOnly ? ":copy" : "") } ?? fire.reason.rawValue

        if status.isOffline && failover.localServer == nil {
            probeServer()
            parkBox(.serverOffline)
            record(source: source, app: app, role: role, original: original, rewrite: "", decision: "error", final: original,
                   latency: 0, version: config.modelVersionFallback, reason: reason + ":offline", method: "none")
            return
        }
        listen.rewriteStarted()
        let sel = selMode
        if sel == nil { popup.copyMode = false; popup.lockedTexts = RewritePlan(fire.capture.spans.lockingBrackets()).lockedTexts }
        let st = Stream()
        st.variation = variation
        if let v = variation { st.temperature = v.temperature(base: config.temperature); st.seed = v.seed }
        st.gen = session.begin(text: fire.capture.text)
        if sel == nil { capture.beginWatching(snapshot) }
        boxFieldID = sel?.field.fieldID ?? snapshot.fieldID; boxIssue = nil
        if popup.isVisible { popup.setRewriting() }
        if sel == nil { lastAnchor = nil }
        if sel == nil, let el = capture.current?.element {
            let box = ElementBox(el)
            anchorQueue.async { [weak self] in
                let r = AX.fieldAnchor(box.element)
                DispatchQueue.main.async { self?.lastAnchor = r }
            }
        }
        let t0 = Date()
        inflight = Task { [weak self] in
            guard let self else { return }
            do {

                let partial: @Sendable (String) -> Void = { text in
                    DispatchQueue.main.async { [weak self] in
                        guard let self else { return }
                        self.streamPartial(text, st, t0: t0, original: original, source: source, app: app, role: role, reason: reason)
                    }
                }
                let out: SpanRewriter.Output
                if variation == nil, sel == nil, self.config.trigger.speculate {

                    let f = try await self.spec.fetch(fire.capture.spans, onPartial: partial)
                    out = f.output
                    await MainActor.run { st.source = f.source.rawValue }
                } else {
                    self.spec.cancelInflight()
                    out = try await SpanRewriter(base: self.rewriter).rewrite(fire.capture.spans, variation: variation, outer: sel?.context,
                                                                              unlockOther: sel != nil, onPartial: partial)
                }
                let r = out.result
                if Task.isCancelled { return }
                await MainActor.run { if self.spanLog?.original == original { self.spanLog?.plan = out.plan; self.spanLog?.spans = out.spans } }
                await MainActor.run { self.streamDone(r, st, original: original, source: source, app: app, role: role, reason: reason) }
            } catch is CancellationError {
            } catch {
                await MainActor.run {
                    guard self.session.finish(st.gen) else { return }
                    self.inflight = nil
                    if (error as? RewriteError) == .promptEcho {
                        self.parkBox(.badOutput); self.boxIssue = .badOutput
                        self.record(source: source, app: app, role: role, original: original, rewrite: "", decision: "error",
                                    final: original, latency: 0, version: self.config.modelVersionFallback,
                                    reason: reason + ":prompt_echo", method: "none")
                        return
                    }
                    if case .notLocal(let host)? = error as? RewriteError {
                        self.parkBox(.notLocal(host)); self.boxIssue = .notLocal(host)
                        self.record(source: source, app: app, role: role, original: original, rewrite: "", decision: "error",
                                    final: original, latency: 0, version: self.config.modelVersionFallback,
                                    reason: reason + ":not_local", method: "none")
                        return
                    }
                    if (error as? RewriteError) == .lockedChanged {
                        self.parkBox(.fieldChanged); self.boxIssue = .fieldChanged
                        self.recovery.block(original)
                        self.record(source: source, app: app, role: role, original: original, rewrite: "", decision: "error",
                                    final: original, latency: 0, version: self.config.modelVersionFallback,
                                    reason: reason + ":locked_changed", method: "none")
                        return
                    }
                    self.status.reachable = false
                    self.parkBox(.serverOffline)
                    self.record(source: source, app: app, role: role, original: original, rewrite: "", decision: "error",
                                final: original, latency: 0, version: self.config.modelVersionFallback, reason: reason,
                                method: "none")
                    NSLog("PromptCoach: rewrite failed: \(error)")
                }
            }
        }
    }

    private func streamPartial(_ text: String, _ st: Stream, t0: Date, original: String, source: String, app: String, role: String, reason: String) {
        guard session.accepts(st.gen), inflight != nil, st.result == nil else { return }
        st.latest = text
        if st.shown { popup.update(text); return }
        st.shown = true
        explicitAt = nil
        boxIssue = nil
        st.shownAt = Date()
        st.ttftMs = Int(st.shownAt.timeIntervalSince(t0) * 1000)
        status.lastLatencyMs = st.ttftMs; status.reachable = true
        let anchor = lastAnchor
        let handler: (String) -> Void = { [weak self] decision in
            guard let self else { return }
            self.logBoxEnd(self.popup.endedBy.isEmpty ? decision : self.popup.endedBy, decision: decision)
            self.session.boxClosed()
            if decision != "approve" { self.capture.endWatching() }

            if st.result == nil { self.inflight?.cancel(); self.inflight = nil }
            let r = st.result.flatMap { _ in self.versions.current ?? st.result }
            let tta = decision == "timeout" ? nil : Int(Date().timeIntervalSince(st.shownAt) * 1000)
            if decision == "approve", let r {
                self.approve(r, original: original, source: source, app: app, role: role, reason: reason, tta: tta)
            } else {
                self.record(source: source, app: app, role: role, original: original, rewrite: r?.text ?? st.latest,
                            decision: decision == "approve" ? "deny" : decision, final: original,
                            latency: st.ttftMs, version: r?.modelVersion ?? self.config.modelVersionFallback, reason: reason,
                            method: "none", tta: tta, serve: r)
            }
        }

        if popup.isVisible { popup.restart(original: original, onDecision: handler) }
        else { popup.show(original: original, near: anchor, onDecision: handler) }
        session.boxShown()
    }

    private func streamDone(_ r: RewriteResult, _ st: Stream, original: String, source: String, app: String, role: String, reason: String) {
        guard session.finish(st.gen) else { return }
        inflight = nil
        listen.rewriteReady()
        st.result = r
        status.reachable = true
        if !st.shown { status.lastLatencyMs = r.latencyMs }
        if !st.shown {
            present(r, original: original, source: source, app: app, role: role, reason: reason, st: st)
            return
        }
        if st.variation != nil { acceptNewVersion(r, st); return }
        if r.text.trimmingCharacters(in: .whitespacesAndNewlines) == original.trimmingCharacters(in: .whitespacesAndNewlines) {
            record(source: source, app: app, role: role, original: original, rewrite: r.text, decision: "noop", final: original,
                   latency: st.ttftMs, version: r.modelVersion, reason: reason, method: "none")
            parkBox(.noChange)
            return
        }
        boxIssue = nil
        versions.add(r)
        lastBox = (r, original, source, app, role, reason)
        popup.complete(r.text, truncated: r.truncated)
        showVersions()
        noteReady(st)
    }

    private let metricQueue = DispatchQueue(label: "PromptCoach.metrics", qos: .utility)
    private func metric(_ o: [String: Any]) {
        var o = o; o["ts"] = ISO8601DateFormatter().string(from: Date())
        guard let d = try? JSONSerialization.data(withJSONObject: o, options: [.sortedKeys]) else { return }
        metricQueue.async {
            let p = NSString("~/cluster/prompt-coach/logs/spec-metrics.jsonl").expandingTildeInPath
            try? FileManager.default.createDirectory(atPath: (p as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
            if let h = FileHandle(forWritingAtPath: p) { h.seekToEndOfFile(); h.write(d); h.write(Data("\n".utf8)); try? h.close() }
            else { try? (d + Data("\n".utf8)).write(to: URL(fileURLWithPath: p)) }
        }
    }
    private func noteReady(_ st: Stream?) {
        guard let t = boxAppearedAt else { return }
        boxAppearedAt = nil
        let s = spec.stats
        metric(["event": "box_ready", "box_to_ready_ms": Int(Date().timeIntervalSince(t) * 1000), "source": st?.source ?? "direct",
                "requests": s.requests, "cache_hits": s.cacheHits, "joins": s.joins, "cancels": s.cancels])
    }
    private func endSessionMetrics(now: Date) {
        guard let t0 = typingStartedAt else { return }
        typingStartedAt = nil
        let s = spec.stats, dur = max(now.timeIntervalSince(t0), 1)
        metric(["event": "session_end", "typing_s": dur, "requests": s.requests, "requests_per_min": Double(s.requests) / dur * 60,
                "cache_hits": s.cacheHits, "joins": s.joins, "cancels": s.cancels])
    }

    private func acceptNewVersion(_ r: RewriteResult, _ st: Stream) {
        let t = r.text.trimmingCharacters(in: .whitespacesAndNewlines)
        let dup = versions.texts.contains { $0.trimmingCharacters(in: .whitespacesAndNewlines) == t } || t == versions.original.trimmingCharacters(in: .whitespacesAndNewlines)
        boxIssue = nil
        if dup, let cur = versions.current {
            if dupRetries < 3 {
                dupRetries += 1
                popup.setRewriting()
                DispatchQueue.main.async { [weak self] in self?.rewriteAgain(auto: true) }
                return
            }
            popup.complete(cur.text, truncated: cur.truncated)
            showVersions()
            popup.setStatus("No new wording found \u{2014} this version stays")
            return
        }
        dupRetries = 0
        versions.add(r, temperature: st.temperature, seed: st.seed)
        popup.complete(r.text, truncated: r.truncated)
        showVersions()
    }

    private func showVersions() { popup.setVersions(label: versions.label, shown: versions.shownNumber, count: versions.count) }

    private func rewriteAgain(auto: Bool = false) {
        popup.closeHistory()
        if !auto { dupRetries = 0 }
        if !auto, popup.isVisible, popup.stateName == "ready", versions.count >= 1 { logBoxEnd("replaced_by_rewrite", decision: "none") }
        if inflight != nil, popup.isVisible, versions.count >= 1 { inflight?.cancel(); inflight = nil }
        if let sel = selMode {
            guard enabled, !pause.isPaused(), !approving, popup.isVisible else { return }
            if versions.count >= 8 { popup.setStatus("8 versions made \u{2014} \u{2325}\u{2318}\u{2190} \u{2192} to pick one"); return }
            guard inflight == nil, boxIssue == nil, versions.count >= 1 else { reload(); return }
            runSelection(sel, variation: RewriteVariation(index: versions.count + 1, previous: versions.texts,
                                                          promptVersion: config.promptVersion(forIndex: versions.count + 1), attempt: dupRetries))
            return
        }
        guard enabled, !pause.isPaused(), !approving, popup.isVisible else { return }
        if versions.count >= 8 { popup.setStatus("8 versions made \u{2014} \u{2325}\u{2318}\u{2190} \u{2192} to pick one"); return }
        guard inflight == nil, boxIssue == nil, versions.count >= 1, let fire = lastFire, let snap = lastSnapshot, snap.capturable,
              snap.text == versions.original else { reload(); return }
        start(fire, snapshot: snap, variation: RewriteVariation(index: versions.count + 1, previous: versions.texts,
                                                         promptVersion: config.promptVersion(forIndex: versions.count + 1), attempt: dupRetries))
    }

    private func flipVersion(_ d: Int) {
        guard popup.isVisible, !approving, inflight == nil, boxIssue == nil, versions.step(d), let r = versions.current else { return }
        popup.complete(r.text, truncated: r.truncated)
        showVersions()
    }

    private func keyArrived(_ k: KeyInput) {
        if !(k.command && k.keyCode == 36) { popup.userActivity() }
        let ownFront = NSWorkspace.shared.frontmostApplication?.processIdentifier == ProcessInfo.processInfo.processIdentifier
        let inTarget = popup.isVisible && !approving && boxFieldID != nil && lastSnapshot?.fieldID == boxFieldID
        guard submitDetector.key(k, targetFocused: inTarget, frontIsOwnApp: ownFront) else { return }
        let keystroke = lastSnapshot?.keystroke ?? false, original = pendingOriginal, fieldID = boxFieldID
        DispatchQueue.main.asyncAfter(deadline: .now() + SubmitDetector.settleSec) { [weak self] in
            guard let self, self.popup.isVisible, !self.approving, self.boxFieldID == fieldID else { return }
            let field = self.lastSnapshot?.fieldID == fieldID ? self.lastSnapshot?.text : nil
            if SubmitDetector.verdict(original: original, field: field, keystrokeField: keystroke) == .submit { self.endSessionBySubmit() }
        }
    }

    func endSessionBySubmit() {
        guard popup.isVisible, !approving else { return }
        logBoxEnd("submit", decision: "stale")
        inflight?.cancel(); inflight = nil
        let r = versions.current
        if listen.phase != .listening, let s = lastFire?.capture, !versions.original.isEmpty {
            record(source: s.source, app: lastSnapshot?.bundleID ?? "", role: lastSnapshot?.role ?? "", original: versions.original,
                   rewrite: r?.text ?? "", decision: "stale", final: versions.original, latency: r?.latencyMs ?? 0,
                   version: r?.modelVersion ?? config.modelVersionFallback, reason: (lastFire?.reason.rawValue ?? "") + ":submit", method: "none")
        }
        popup.close(); session.boxClosed(); capture.endWatching(); boxIssue = nil
    }

    private func present(_ r: RewriteResult, original: String, source: String, app: String, role: String, reason: String, st: Stream? = nil) {
        if let st, st.variation != nil {
            popup.isVisible ? acceptNewVersion(r, st) : ()
            return
        }
        if r.text.trimmingCharacters(in: .whitespacesAndNewlines) == original.trimmingCharacters(in: .whitespacesAndNewlines) {
            record(source: source, app: app, role: role, original: original, rewrite: r.text, decision: "noop", final: original,
                   latency: r.latencyMs, version: r.modelVersion, reason: reason, method: "none")
            parkBox(.noChange)
            return
        }
        let anchor = lastAnchor
        defer { noteReady(st) }
        lastBox = (r, original, source, app, role, reason)
        let handler = doneHandler(r, original: original, source: source, app: app, role: role, reason: reason)
        if popup.isVisible { popup.restart(original: original, onDecision: handler) }
        else { popup.show(original: original, near: anchor, onDecision: handler) }
        session.boxShown()
        versions.add(r)
        popup.complete(r.text, truncated: r.truncated)
        showVersions()
        noteReady(st)
    }

    func openHistory() {
        let current = versions.texts.enumerated().map { (title: "This text \u{00B7} version \($0.offset + 1)", text: $0.element) }
        let log = self.log
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let past = HistoryModel.entries(from: log.readAll(), limit: 30)
                .filter { !current.map(\.text).contains($0.clean) }
                .map { (title: "\(HistoryModel.timeText($0.date)) \u{00B7} \($0.app)", text: $0.clean) }
            DispatchQueue.main.async { self?.popup.deliverHistory(current + past) }
        }
    }

    private func copyToClipboard(_ text: String) {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(text, forType: .string)
    }

    func useFromHistory(_ text: String) {
        let original = versions.original.isEmpty ? pendingOriginal : versions.original
        guard !approving else { return }
        guard !original.isEmpty || selMode != nil else {
            copyToClipboard(text); popup.setStatus("No field to write to \u{2014} copied to the clipboard"); return
        }
        logBoxEnd("used_history", decision: "approve")
        approving = true
        popup.guardUntilActivity = lastSnapshot?.keystroke ?? false
        let sel = selMode
        Task { [weak self] in
            guard let self else { return }
            let out: WriteOutcome
            if let sel { out = await self.capture.approveSelection(sel, text) } else { out = await self.capture.approve(text, original: original) }
            await MainActor.run {
                self.approving = false
                switch out {
                case .written(let m):
                    self.popup.close(); self.session.boxClosed(); self.selMode = nil
                    self.record(source: self.lastFire?.capture.source ?? "typed", app: self.lastSnapshot?.bundleID ?? "", role: self.lastSnapshot?.role ?? "",
                                original: original, rewrite: text, decision: "approve", final: text, latency: 0,
                                version: self.config.modelVersionFallback, reason: (self.lastFire?.reason.rawValue ?? "hotkey") + ":history", method: m.logValue)
                case .failed:
                    self.copyToClipboard(text)
                    self.popup.setStatus("The field changed \u{2014} copied to the clipboard instead")
                }
            }
        }
    }

    @objc func recallLast() {
        guard enabled, !approving, !popup.isVisible, let b = lastBox else { return }
        boxAuto = false
        if let el = capture.current?.element {
            let box = ElementBox(el)
            anchorQueue.async { [weak self] in let a = AX.fieldAnchor(box.element); DispatchQueue.main.async { self?.lastAnchor = a } }
        }
        popup.show(original: b.original, near: lastAnchor, onDecision: doneHandler(b.r, original: b.original, source: b.source, app: b.app, role: b.role, reason: b.reason + ":recall"))
        session.boxShown()
        popup.complete((versions.current ?? b.r).text, truncated: b.r.truncated)
        showVersions()
    }

    private func doneHandler(_ r: RewriteResult, original: String, source: String, app: String, role: String, reason: String) -> (String) -> Void {
        let shownAt = Date()
        return { [weak self] decision in
            guard let self else { return }
            self.logBoxEnd(self.popup.endedBy.isEmpty ? decision : self.popup.endedBy, decision: decision)
            self.session.boxClosed()
            if decision != "approve" { self.capture.endWatching() }
            let tta = decision == "timeout" ? nil : Int(Date().timeIntervalSince(shownAt) * 1000)
            let r = self.versions.current ?? r
            switch decision {
            case "approve": self.approve(r, original: original, source: source, app: app, role: role, reason: reason, tta: tta)
            default:
                self.record(source: source, app: app, role: role, original: original, rewrite: r.text, decision: decision,
                            final: original, latency: r.latencyMs, version: r.modelVersion, reason: reason, method: "none",
                            tta: tta, serve: r)
            }
        }
    }

    private func approve(_ r: RewriteResult, original: String, source: String, app: String, role: String, reason: String, tta: Int?) {
        approving = true
        popup.guardUntilActivity = lastSnapshot?.keystroke ?? false
        let sel = selMode
        Task { [weak self] in
            guard let self else { return }

            let out: WriteOutcome
            if let sel { out = await self.capture.approveSelection(sel, r.text) } else { out = await self.capture.approve(r.text, original: original) }
            await MainActor.run {
                self.approving = false
                switch out {
                case .written(let m):
                    self.popup.close()
                    self.session.boxClosed()
                    let e = self.record(source: source, app: app, role: role, original: original, rewrite: r.text, decision: "approve",
                                        final: r.text, latency: r.latencyMs, version: r.modelVersion, reason: reason,
                                        method: m.logValue, tta: tta, serve: r)
                    if sel == nil { self.beginWatch(e) }
                    self.selMode = nil
                case .failed(let why):
                    self.record(source: source, app: app, role: role, original: original, rewrite: r.text, decision: "error",
                                final: original, latency: r.latencyMs, version: r.modelVersion, reason: reason + ":" + why.rawValue,
                                method: "none", tta: tta, serve: r)
                    self.showWriteFailure(why, r, original: original, source: source, app: app, role: role, reason: reason)
                }
            }
        }
    }

    private func showWriteFailure(_ why: WriteFailure, _ r: RewriteResult, original: String, source: String, app: String, role: String, reason: String) {
        let (msg, retry) = BoxPolicy.writeFailure(why)
        let handler: (String) -> Void = { [weak self] decision in
            guard let self else { return }
            self.logBoxEnd(self.popup.endedBy.isEmpty ? decision : self.popup.endedBy, decision: decision)
            self.session.boxClosed()
            if decision == "approve" { self.approve(r, original: original, source: source, app: app, role: role, reason: reason, tta: nil) }
            else { self.capture.endWatching() }
        }
        boxIssue = nil
        if why == .textChanged || why == .notCapturable { boxIssue = .fieldChanged }
        if popup.isVisible {
            popup.showFailure(msg, retry: retry, onDecision: handler)
        } else {
            popup.show(original: original, near: lastAnchor, onDecision: handler)
            popup.complete(r.text, truncated: !retry)
            popup.setStatus(msg)
        }
        session.boxShown()
        if retry, selMode == nil, let snap = lastSnapshot { capture.beginWatching(snap) }
    }

    @discardableResult
    private func record(source: String, app: String, role: String, original: String, rewrite: String, decision: String,
                        final: String, latency: Int, version: String, reason: String, method: String,
                        tta: Int? = nil, serve: RewriteResult? = nil) -> CoachEvent {
        var e = CoachEvent(source: source, app: app, original: original, rewrite: rewrite, decision: decision, finalText: final,
                           latencyMs: latency, modelVersion: version, trigger: reason, fieldRole: role, writeMethod: method,
                           timeToActionMs: tta, arm: serve?.arm ?? config.arm, explore: serve?.explore ?? config.explore)
        if let s = spanLog, s.original == original {
            if s.spans.hasLocked || s.spans.hasSTT && s.spans.spans.contains(where: { $0.kind == .typed }) { e.spans = s.spans.logSpans }
            if s.spans.hasLocked, let p = s.plan { e.segments = p.loggedSegments }
        }

        e.promptVersion = (versions.original == original ? versions.current?.promptVersion : nil) ?? serve?.promptVersion ?? config.promptVersion(forIndex: 1)
        let shown = (versions.original == original ? versions.current : nil) ?? serve
        e.rewriteSize = shown?.rewriteSize ?? options.current.size.rawValue
        e.contextChars = shown?.contextChars ?? (options.current.hasContext ? options.current.trimmedContext.count : 0)
        if versions.original == original, versions.count > 1, decision != "noop" {
            e.versions = versions.logged
            if decision == "approve" { e.approvedVersion = versions.shownNumber }
        }
        e.endpoint = shown?.endpoint ?? serve?.endpoint
        e.hints = shown?.hints ?? serve?.hints
        if source == "stt", let a = audio.claim(eventID: e.id) { e.sttAudioRef = a.ref; e.sttRaw = a.raw }
        do { try log.append(e) } catch { NSLog("PromptCoach: event log write failed: \(error)") }
        return e
    }

    private func beginWatch(_ e: CoachEvent) {
        endWatch(final: nil)
        guard let id = lastSnapshot?.fieldID else { return }
        watch = (PostEditWatcher(rewrite: e.rewrite, windowSec: config.postEditWindowSec), id, e)
    }

    private func tickWatch(_ snap: FieldSnapshot?, at now: Date) {
        guard var w = watch else { return }
        let value = (snap?.fieldID == w.fieldID) ? snap?.text : nil
        let out = w.watcher.observe(value: value, at: now)
        watch?.watcher = w.watcher
        if let out { endWatch(final: out) }
    }

    private func endWatch(final out: PostEditWatcher.Outcome?) {
        guard let w = watch else { return }
        watch = nil
        var o = out
        if o == nil { var x = w.watcher; o = x.observe(value: nil) }
        if case .edited(let text)? = o {
            do { try log.append(w.event.withPostEdit(text)) } catch { NSLog("PromptCoach: post_edit write failed: \(error)") }
        }
    }

    private func buildMenu() {
        statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        statusItem.button?.title = "PC"
        let m = NSMenu()
        m.delegate = self
        toggleItem = NSMenuItem(title: "", action: #selector(toggle), keyEquivalent: "")
        toggleItem.target = self
        m.addItem(toggleItem)
        pauseItem = NSMenuItem(title: "", action: #selector(togglePause), keyEquivalent: ""); pauseItem.target = self
        m.addItem(pauseItem)
        m.addItem(.separator())
        reachItem = NSMenuItem(title: "", action: nil, keyEquivalent: ""); m.addItem(reachItem)
        latencyItem = NSMenuItem(title: "", action: nil, keyEquivalent: ""); m.addItem(latencyItem)
        m.addItem(.separator())
        for _ in 0..<3 { let i = NSMenuItem(title: "", action: nil, keyEquivalent: ""); statsItems.append(i); m.addItem(i) }
        m.addItem(.separator())
        excludeItem = NSMenuItem(title: "", action: #selector(toggleExcludeFrontApp), keyEquivalent: ""); excludeItem.target = self
        m.addItem(excludeItem)
        autoAppItem = NSMenuItem(title: "Show automatically in this app", action: #selector(toggleAutoFrontApp), keyEquivalent: ""); autoAppItem.target = self
        m.addItem(autoAppItem)
        autoAllItem = NSMenuItem(title: "Show automatically everywhere (old behaviour)", action: #selector(toggleAutoEverywhere), keyEquivalent: ""); autoAllItem.target = self
        m.addItem(autoAllItem)
        excludedMenu = NSMenuItem(title: "Excluded apps", action: nil, keyEquivalent: ""); excludedMenu.submenu = NSMenu()
        m.addItem(excludedMenu)
        let hist = NSMenuItem(title: "History\u{2026}", action: #selector(showHistory), keyEquivalent: ""); hist.target = self
        m.addItem(hist)
        m.addItem(.separator())
        let di = NSMenuItem(title: "Show changes as a diff", action: #selector(toggleDiff), keyEquivalent: ""); di.target = self
        diffItem = di
        m.addItem(di)
        let rc = NSMenuItem(title: "Show last rewrite again   \u{2303}\u{2325}B", action: #selector(recallLast), keyEquivalent: ""); rc.target = self
        m.addItem(rc)
        let extras = NSMenuItem(title: "Box extras", action: nil, keyEquivalent: ""); extras.submenu = NSMenu()
        for (t, sel) in [("Show chat context in the box", #selector(toggleContextPreview)), ("Show shortcut line in the box", #selector(toggleFooter)),
                         ("Box stays open (closes only on Use it, Dismiss or send)", #selector(toggleStaysOpen))] {
            let i = NSMenuItem(title: t, action: sel, keyEquivalent: ""); i.target = self; extras.submenu?.addItem(i); extraItems.append(i)
        }
        m.addItem(extras)
        let pl = NSMenuItem(title: "Box next to the text (off: top right)", action: #selector(togglePlacement), keyEquivalent: ""); pl.target = self
        placeItem = pl
        m.addItem(pl)
        let sizeMenu = NSMenuItem(title: "Rewrite length", action: nil, keyEquivalent: ""); sizeMenu.submenu = NSMenu()
        for sz in RewriteSize.allCases {
            let i = NSMenuItem(title: sz.label, action: #selector(pickSize(_:)), keyEquivalent: ""); i.target = self; i.representedObject = sz.rawValue
            sizeMenu.submenu?.addItem(i); sizeItems.append(i)
        }
        m.addItem(sizeMenu)
        let ctxMenu = NSMenuItem(title: "Chat context", action: nil, keyEquivalent: ""); ctxMenu.submenu = NSMenu()
        for (t, sel) in [("Use the clipboard as context", #selector(menuPasteContext)), ("Edit context\u{2026}", #selector(menuEditContext)), ("Clear context", #selector(menuClearContext))] {
            let i = NSMenuItem(title: t, action: sel, keyEquivalent: ""); i.target = self; ctxMenu.submenu?.addItem(i)
        }
        contextItem = ctxMenu
        m.addItem(ctxMenu)
        permItem = NSMenuItem(title: "", action: #selector(showOnboarding), keyEquivalent: ""); permItem.target = self
        m.addItem(permItem)
        m.addItem(.separator())
        let q = NSMenuItem(title: "Quit", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        m.addItem(q)
        statusItem.menu = m
        refreshMenu()
    }

    @objc func showHistory() { history.show() }
    @objc func togglePlacement() {
        PopupController.placement = PopupController.placement == .anchored ? .topRight : .anchored
        if PopupController.placement == .topRight { PopupController.forgetPlaces() }
        popup.redraw(); refreshMenu()
    }
    @objc func toggleContextPreview() { PopupController.showContextPreview.toggle(); popup.contextText = options.current.chatContext; popup.applyExtras(); popup.redraw(); refreshMenu() }
    @objc func toggleFooter() { PopupController.showFooter.toggle(); popup.applyExtras(); popup.redraw(); refreshMenu() }
    @objc func toggleStaysOpen() { PopupController.staysOpen.toggle(); popup.staysOpenChanged(); refreshMenu() }
    @objc func toggleDiff() { PopupController.showDiff.toggle(); popup.redraw(); refreshMenu() }
    @objc func pickSize(_ i: NSMenuItem) {
        guard let raw = i.representedObject as? String, let sz = RewriteSize(rawValue: raw) else { return }
        options.setSize(sz); optionsChanged(); refreshMenu()
    }
    @objc func menuPasteContext() { pasteContext(); refreshMenu() }
    @objc func menuEditContext() { contextWindow.show(text: options.current.chatContext) }
    @objc func menuClearContext() { options.setContext(""); optionsChanged(); refreshMenu() }

    private func refreshOptionItems() {
        diffItem?.state = PopupController.showDiff ? .on : .off
        let ex = [PopupController.showContextPreview, PopupController.showFooter, PopupController.staysOpen]
        for (i, on) in zip(extraItems, ex) { i.state = on ? .on : .off }
        placeItem?.state = PopupController.placement == .anchored ? .on : .off
        for i in sizeItems { i.state = (i.representedObject as? String) == options.current.size.rawValue ? .on : .off }
        let n = options.current.contextLines
        contextItem?.title = n == 0 ? "Chat context: none" : "Chat context: \(n) \(n == 1 ? "line" : "lines")"
    }

    private func optionsChanged() {
        popup.contextText = options.current.chatContext; popup.applyExtras()
        capture.debugNote("options size=\(options.current.size.rawValue) ctx=\(options.current.trimmedContext.count)")
        guard popup.isVisible else { return }
        reload()
    }

    private func pasteContext() {
        let t = NSPasteboard.general.string(forType: .string)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
        guard !t.isEmpty else { if popup.isVisible { popup.setStatus("Clipboard has no text") }; return }
        options.setContext(t)
        optionsChanged()
    }

    func menuNeedsUpdate(_ menu: NSMenu) { refreshMenu() }

    @objc func toggleAutoFrontApp() {
        guard let id = frontApp()?.bundleIdentifier else { return }
        autoShow.set(id, !autoShow.policy.appAllowed(id, terminal: false))
        statsStamp = ""; refreshMenu()
    }

    @objc func toggleAutoEverywhere() {
        autoShow.setEverywhere(!autoShow.policy.everywhere)
        statsStamp = ""; refreshMenu()
    }

    func refreshMenu() {
        toggleItem.title = enabled ? "On (click to turn off)" : "Off (click to turn on)"
        refreshOptionItems()
        let paused = pause.isPaused()
        statusItem.button?.title = !enabled ? "PC off" : paused ? "PC \u{23F8}" : status.reachable == false ? "PC offline" : "PC"
        pauseItem.title = paused ? "Paused \(pause.remainingMin()) min (click to resume)" : "Pause for 1 hour"
        reachItem.title = failover.refused.isEmpty ? status.reachText : "Refused (not home network): " + failover.refused.joined(separator: ", ")
        latencyItem.title = status.latencyText
        let warn = OnboardingMachine.warning(ax: PermissionProbe.ax(), input: PermissionProbe.input())
        permItem.title = warn.map { "\u{26A0}\u{FE0F} \($0): click to fix" } ?? "Setup and permissions\u{2026}"
        if warn != nil && enabled && !paused { statusItem.button?.title = "PC \u{26A0}\u{FE0F}" }
        if let app = frontApp() {
            let id = app.bundleIdentifier ?? ""
            let isDefault = config.denyBundleIDs.contains(id)
            excludeItem.title = (excludes.isExcluded(id, base: config.denyBundleIDs) ? "Included again: " : "Exclude: ") + (app.localizedName ?? id)
            if excludes.isExcluded(id, base: config.denyBundleIDs) { excludeItem.title = "Excluded: \(app.localizedName ?? id)" + (isDefault ? " (default)" : " (click to include)") }
            excludeItem.isEnabled = !id.isEmpty && !isDefault
        } else { excludeItem.title = "Exclude current app"; excludeItem.isEnabled = false }
        let pol = autoShow.policy
        if let app = frontApp(), let id = app.bundleIdentifier {
            autoAppItem.title = "Show automatically in \(app.localizedName ?? id)"
            autoAppItem.state = pol.appAllowed(id, terminal: false) ? .on : .off
            autoAppItem.isEnabled = !pol.everywhere
        } else { autoAppItem.title = "Show automatically in this app"; autoAppItem.isEnabled = false }
        autoAllItem.state = pol.everywhere ? .on : .off
        let sub = excludedMenu.submenu!
        sub.removeAllItems()
        for id in config.denyBundleIDs { let i = NSMenuItem(title: id + " (default)", action: nil, keyEquivalent: ""); i.isEnabled = false; sub.addItem(i) }
        for id in excludes.added {
            let i = NSMenuItem(title: id + " (click to remove)", action: #selector(removeExcluded(_:)), keyEquivalent: "")
            i.target = self; i.representedObject = id; sub.addItem(i)
        }
        let attrs = try? FileManager.default.attributesOfItem(atPath: log.path)
        let stamp = "\((attrs?[.size] as? Int) ?? -1)|\((attrs?[.modificationDate] as? Date)?.timeIntervalSince1970 ?? 0)|\(Calendar.current.startOfDay(for: Date()).timeIntervalSince1970)"
        guard stamp != statsStamp else { return }
        statsStamp = stamp
        let log = self.log
        DispatchQueue.global(qos: .utility).async { [weak self] in
            let s = CoachStats.compute(log.readAll())
            DispatchQueue.main.async {
                guard let self else { return }
                self.statsItems[0].title = "Today: \(s.todayCount) events"
                self.statsItems[1].title = "Approve rate: " + (s.approveRate.map { String(format: "%.0f%%", $0 * 100) } ?? "-")
                self.statsItems[2].title = "Model: \(s.modelVersion)"
            }
        }
    }

    private func frontApp() -> NSRunningApplication? {
        let a = NSWorkspace.shared.frontmostApplication
        return a?.processIdentifier == ProcessInfo.processInfo.processIdentifier ? nil : a
    }

    @objc private func toggleExcludeFrontApp() {
        guard let id = frontApp()?.bundleIdentifier else { return }
        excludes.toggle(id, base: config.denyBundleIDs)
        interruptBox(.excluded); refreshMenu()
    }

    @objc private func removeExcluded(_ s: NSMenuItem) {
        if let id = s.representedObject as? String { excludes.toggle(id, base: config.denyBundleIDs) }
        refreshMenu()
    }

    @objc private func togglePause() {
        if pause.isPaused() { pause.resume() } else { pause.pause(); interruptBox(.paused); endWatch(final: nil) }
        refreshMenu()
    }

    @objc private func toggle() {
        enabled.toggle()
        if !enabled { interruptBox(.paused); endWatch(final: nil) }
        refreshMenu()
    }
}
