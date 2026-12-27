import Foundation
import CoachCore

let args = CommandLine.arguments
func opt(_ k: String, _ d: String) -> String { args.firstIndex(of: k).map { args[$0 + 1] } ?? d }

if let i = args.firstIndex(of: "--term-plan"), i + 3 < args.count {
    var b = KeyLineBuffer(); b.apply(.enter)
    for ch in args[i + 1] { b.apply(ch == "\n" ? .newline : .insert(String(ch), .typed)) }
    guard let r = TerminalSelectionMatch.locate(args[i + 2], in: b.text),
          let p = TerminalSelectionPlan(buffer: b, range: r, rewrite: args[i + 3]) else { print("NOPLAN"); exit(3) }
    print("\(p.lefts) \(p.rights) \(p.backspaces)|\(p.text)")
    exit(0)
}

if let i = args.firstIndex(of: "--sel-whole"), i + 3 < args.count {
    func file(_ p: String) -> String { (try? String(contentsOfFile: p, encoding: .utf8)) ?? "" }
    let whole = file(args[i + 1])
    let prov = Provenance([Span(.typed, whole)])
    let field = FieldSnapshot(fieldID: 1, bundleID: "test", role: "terminal", text: "", range: NSRange(location: 0, length: 0),
                              source: "typed", capturable: true, keystroke: true)
    guard let req = SelectionRequest.terminalWhole(field: field, whole: prov, selected: file(args[i + 2]), trigger: "selection"),
          let new = req.replacingSelection(with: file(args[i + 3])) else { print("NOTFOUND"); exit(3) }
    print(new, terminator: "")
    exit(0)
}

if let i = args.firstIndex(of: "--editor-call"), i + 2 < args.count {
    let files = EditorBridgeFiles(dir: args[i + 2])
    let mode = EditorBridgeFiles.Mode(rawValue: args[i + 1]) ?? .read
    let n = EditorBridgeFiles.nonce()
    let expect = i + 3 < args.count ? try? String(contentsOfFile: args[i + 3], encoding: .utf8) : nil
    let new = i + 4 < args.count ? try? String(contentsOfFile: args[i + 4], encoding: .utf8) : nil
    try files.prepare(mode, nonce: n, expect: expect, new: new)
    print("ARMED"); fflush(stdout)
    var r: EditorBridgeFiles.Result?
    for _ in 0..<130 where r == nil { usleep(30_000); r = files.result(mode, nonce: n) }
    if r == nil { _ = files.withdraw() }
    files.cleanup(n)
    let out = args[i + 2] + "/out.txt"
    switch r {
    case .read(let t)?: try t.write(toFile: out, atomically: true, encoding: .utf8); print("read \(t.count)")
    case .written?: print("written")
    case .changed(let t)?: try (t ?? "").write(toFile: out, atomically: true, encoding: .utf8); print("changed \(t?.count ?? -1)")
    case .unsafe(let why)?: print("unsafe \(why)")
    case nil: print("none")
    }
    exit(0)
}

if let i = args.firstIndex(of: "--guard"), i + 1 < args.count {
    let raw = (try? String(contentsOfFile: args[i + 1], encoding: .utf8)) ?? ""
    let observed = i + 2 < args.count ? Int(args[i + 2]) : nil
    let v = TerminalInputGuard.check(text: raw, observed: observed)
    print(v.ok ? "PASS" : "REJECT \(v.reason)")
    exit(v.ok ? 0 : 3)
}
var cfg = CoachConfig()
cfg.serverURL = opt("--url", "http://127.0.0.1:8099/v1")
cfg.requestTimeoutSec = 3
let logPath = opt("--log", "/tmp/promptcoach-demo-events.jsonl")
try? FileManager.default.removeItem(atPath: logPath)
let log = EventLog(path: logPath)
let rewriter = OpenAIRewriter(config: cfg)

var clock = Date()
func tick(_ s: Double) { clock = clock.addingTimeInterval(s) }

func typeText(_ s: String, _ t: InputTracker) {
    var cur = t.text
    for ch in s { tick(0.09); t.key(KeyInput(chars: String(ch)), at: clock); cur.append(ch); t.valueChanged(cur, at: clock) }
}

func waitForPause(_ t: InputTracker, _ e: TriggerEngine) -> TriggerFire? {
    for _ in 0..<40 { tick(0.15); if let f = e.poll(t.capture, at: clock) { return f } }
    return nil
}

func scenario(_ name: String, decision: String?, postEdit: String? = nil, setup: (InputTracker) -> Void) async {
    print("\n== \(name)")
    let t = InputTracker(), e = TriggerEngine(config: cfg.trigger)
    t.focusChanged(to: "", at: clock)
    setup(t)
    guard let fire = waitForPause(t, e) else { print("   no popup (correct if the text was pasted)"); return }
    print("   trigger: \(fire.reason.rawValue), source: \(fire.capture.source)")
    let shownAt = clock
    do {
        let out = try await SpanRewriter(base: rewriter).rewrite(fire.capture.spans, onPartial: nil)
        let r = out.result
        print("   original: \(fire.capture.text)")
        print("   rewrite : \(r.text)   [\(r.latencyMs) ms, \(r.modelVersion)]")
        let d = decision ?? "deny"
        tick(1.7)
        let tta = Int(clock.timeIntervalSince(shownAt) * 1000)
        print("   user presses: \(d == "approve" ? "Approve (Cmd+Return)" : "Deny (Esc)")")
        var ev = CoachEvent(ts: clock, source: fire.capture.source, app: "demo.TextEdit", original: fire.capture.text,
                                  rewrite: r.text, decision: d, finalText: d == "approve" ? r.text : fire.capture.text,
                                  latencyMs: r.latencyMs, modelVersion: r.modelVersion, trigger: fire.reason.rawValue,
                                  fieldRole: "AXTextArea", writeMethod: d == "approve" ? "ax" : "none",
                                  timeToActionMs: tta, arm: r.arm ?? cfg.arm, explore: r.explore ?? cfg.explore)
        if fire.capture.spans.hasLocked { ev.spans = fire.capture.spans.logSpans; ev.segments = out.plan.loggedSegments }
        try log.append(ev)
        print("   time_to_action_ms=\(tta) arm=\(ev.arm ?? "-") explore=\(ev.explore.map(String.init) ?? "-")")
        if postEdit != nil, d == "approve" {

            var w = PostEditWatcher(rewrite: r.text, started: clock, windowSec: cfg.postEditWindowSec)
            tick(2); w.key(at: clock); tick(3)
            _ = w.observe(value: postEdit, at: clock); tick(1)
            if case .edited(let t)? = w.observe(value: nil, at: clock) {
                try log.append(ev.withPostEdit(t, at: clock))
                print("   post_edit logged (same id, later ts)")
            }
        }
    } catch { print("   rewrite error: \(error)") }
}

await scenario("1. typed text, pause, Approve, then keyboard edit (post_edit)", decision: "approve", postEdit: "Hello world, how are you doing today?") { typeText("helo wrold how r u today", $0) }
await scenario("2. pasted text (Cmd+V), must NOT popup", decision: nil) {
    $0.key(KeyInput(chars: "v", command: true), at: clock); tick(0.1)
    $0.valueChanged("pls summarise this pasted paragraph for me", at: clock)
}
await scenario("3. typed text, pause, Deny", decision: "deny") { typeText("wnat teh best way to learn rust", $0) }
await scenario("4. speech-to-text insert, Approve", decision: "approve") {
    $0.noteSTT("ARMHDR write a short email to my team", at: clock); tick(0.3); $0.valueChanged("ARMHDR write a short email to my team", at: clock)
}
await scenario("5. typed after a paste: only the typed part is rewritten, the paste stays verbatim", decision: "deny") {
    $0.key(KeyInput(chars: "v", command: true), at: clock); tick(0.1); $0.valueChanged("pasted words here", at: clock)
    tick(3); typeText(" and then I typed more words", $0)
}
await scenario("6. double-Shift dictation (Hammerspoon + local ASR): clipboard + posted Cmd+V is STT, Approve", decision: "approve") {
    let hs = KeyOrigin.synthetic(bundleID: "org.hammerspoon.Hammerspoon")
    $0.dictation(.start, at: clock); tick(12); $0.dictation(.stop, at: clock); tick(2.3)
    $0.noteClipboard("check the print queue on the server and tell me why it is stuck", at: clock); tick(0.02)
    $0.key(KeyInput(chars: "v", keyCode: 9, command: true, origin: hs), at: clock); tick(0.1)
    $0.valueChanged("check the print queue on the server and tell me why it is stuck", at: clock)
}
await scenario("7. human Cmd+V while dictation records: stays pasted, must NOT popup", decision: nil) {
    $0.noteClipboard("a copied stack trace line", at: clock); tick(30)
    $0.dictation(.start, at: clock); tick(3)
    $0.key(KeyInput(chars: "v", keyCode: 9, command: true), at: clock); tick(0.1)
    $0.valueChanged("a copied stack trace line", at: clock)
}

do {
    print("\n== 8. Rewrite button: two versions, flip back, Approve version 1")
    let t = InputTracker(), e = TriggerEngine(config: cfg.trigger)
    t.focusChanged(to: "", at: clock)
    typeText("shud we merge teh branch now", t)
    if let fire = waitForPause(t, e) {
        var store = VersionStore(); store.reset(original: fire.capture.text)
        let o1 = try await SpanRewriter(base: rewriter).rewrite(fire.capture.spans, onPartial: nil)
        store.add(o1.result)
        let var2 = RewriteVariation(index: 2, previous: store.texts, promptVersion: cfg.promptVersion(forIndex: 2))
        let o2 = try await SpanRewriter(base: rewriter).rewrite(fire.capture.spans, variation: var2, onPartial: nil)
        store.add(o2.result, temperature: var2.temperature(base: cfg.temperature), seed: var2.seed)
        print("   \(store.label ?? "-"): v1 = \(o1.result.text) | v2 = \(o2.result.text)")
        store.step(-1)
        tick(2)
        var ev = CoachEvent(ts: clock, source: fire.capture.source, app: "demo.TextEdit", original: fire.capture.text,
                            rewrite: store.current!.text, decision: "approve", finalText: store.current!.text,
                            latencyMs: o1.result.latencyMs, modelVersion: o1.result.modelVersion, trigger: fire.reason.rawValue,
                            fieldRole: "AXTextArea", writeMethod: "ax", timeToActionMs: 2000, arm: cfg.arm, explore: cfg.explore)
        ev.versions = store.logged; ev.approvedVersion = store.shownNumber; ev.promptVersion = store.current?.promptVersion
        try log.append(ev)
        print("   approved version \(store.shownNumber) of \(store.count)")
    } else { print("   no popup") }
}

do {
    print("\n== 9. selection with a [Image #2] span: rewrite only the selection, bracket span locked")
    let value = "Hello team. Can we also have the tool redo wording [Image #2] the text I chose? Thanks."
    let range = (value as NSString).range(of: "we also have the tool redo wording [Image #2] the text I chose")
    let field = FieldSnapshot(fieldID: 9, bundleID: "demo.TextEdit", role: "AXTextArea", text: value,
                              range: NSRange(location: 0, length: (value as NSString).length), source: "typed", capturable: true,
                              spans: Provenance(locked: value))
    if let req = SelectionRequest.ax(field: field, value: value, range: range, prov: Provenance(locked: value), trigger: "selection") {
        let out = try await SpanRewriter(base: rewriter).rewrite(req.snapshot.spans, outer: req.context, unlockOther: true, onPartial: nil)
        print("   selection: \(req.snapshot.text)")
        print("   rewrite  : \(out.result.text)   locked intact: \(out.plan.lockedIntact(in: out.result.text))")
        tick(2)
        var ev = CoachEvent(ts: clock, source: "typed", app: "demo.TextEdit", original: req.snapshot.text, rewrite: out.result.text,
                            decision: "approve", finalText: out.result.text, latencyMs: out.result.latencyMs,
                            modelVersion: out.result.modelVersion, trigger: req.trigger, fieldRole: "AXTextArea", writeMethod: "ax",
                            timeToActionMs: 2000, arm: cfg.arm, explore: cfg.explore)
        ev.spans = out.spans.logSpans; ev.segments = out.plan.loggedSegments
        try log.append(ev)
    } else { print("   no selection request") }
}

print("\n== event log (\(logPath))")
for l in (try? String(contentsOfFile: logPath, encoding: .utf8))?.split(separator: "\n") ?? [] { print(l) }
let s = CoachStats.compute(log.readAll(), now: Date())
print("\n== stats: today=\(s.todayCount) approved=\(s.approved) denied=\(s.denied) approveRate=\(s.approveRate.map { String(format: "%.0f%%", $0 * 100) } ?? "-") model=\(s.modelVersion)")
