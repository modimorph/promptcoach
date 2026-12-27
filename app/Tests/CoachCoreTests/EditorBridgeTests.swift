import XCTest
@testable import CoachCore

final class EditorBridgeTests: XCTestCase {

    func keys(_ b: inout KeyLineBuffer, _ s: String) { for c in s { b.apply(c == "\n" ? .newline : .insert(String(c), .typed)) } }

    func testClickMidPromptLeavesOnlyTheNewSentenceInTheKeyBuffer() {
        var b = KeyLineBuffer(); b.apply(.enter)
        keys(&b, "Let's do this:\n- We should list the steps.\n- So for each step we will pick which file to use")
        XCTAssertTrue(b.atLineStart, "after Enter the buffer is the whole input")
        b.restart(reason: "click")
        keys(&b, " Keep the chart at a lower resolution.")
        XCTAssertEqual(b.text, " Keep the chart at a lower resolution.", "the 23:02 box: one sentence, not the input")
        XCTAssertFalse(b.atLineStart)
        XCTAssertEqual(b.lastRestart, "click")
        XCTAssertEqual(b.lostSinceEnter, 1)
    }

    func testEditorReadResyncsTheBufferToTheWholeInputWithTheCaret() {
        var b = KeyLineBuffer(); b.apply(.enter)
        keys(&b, "Let's do this:\n- We should list the steps.\n- last line")
        b.restart(reason: "click")
        keys(&b, " Keep the chart at a lower resolution.")
        let whole = "Let's do this:\n- We should list the steps. Keep the chart at a lower resolution.\n- last line"
        XCTAssertTrue(b.resync(whole: Provenance([Span(.typed, whole)])))
        XCTAssertEqual(b.text, whole)
        XCTAssertTrue(b.atLineStart, "whole input again")
        XCTAssertEqual(b.cursor, Array(whole).firstIndex(of: "\n", after: 15)!, "caret right after the new sentence")
        keys(&b, " Thanks.")
        XCTAssertTrue(b.text.contains("resolution. Thanks.\n- last line"))
        let plan = TerminalReplacePlan(buffer: b, rewrite: "new")
        XCTAssertTrue(plan.safe)
        XCTAssertEqual(plan.backspaces, b.prov.count, "key fallback deletes the whole input")
    }

    func testResyncRefusesAnEmptyOrAmbiguousSegment() {
        var b = KeyLineBuffer(); b.restart(reason: "click")
        XCTAssertFalse(b.resync(whole: Provenance([Span(.typed, "abc abc")])), "nothing typed: caret unknown")
        keys(&b, "abc")
        XCTAssertFalse(b.resync(whole: Provenance([Span(.typed, "abc abc")])), "twice in the input: caret unknown")
        XCTAssertEqual(b.text, "abc")
        XCTAssertTrue(b.resync(whole: Provenance([Span(.typed, "x abc y")])))
        XCTAssertEqual(b.cursor, 5)
    }

    func testResyncKeepsSegmentKindsAndLockedPastes() {
        var b = KeyLineBuffer(); b.restart(reason: "paste")
        b.apply(.insert("dictated words", .stt))
        let whole = Provenance.fromWholeInput("typed start PASTED BLOCK dictated words", pasted: ["PASTED BLOCK"], stt: [])
        XCTAssertTrue(b.resync(whole: whole))
        XCTAssertEqual(b.prov.spans.map(\.kind), [.typed, .pasted, .typed, .stt])
        XCTAssertEqual(b.prov.spans[1].text, "PASTED BLOCK")
    }

    func testSetWholeAfterEditorWrite() {
        var b = KeyLineBuffer(); b.restart(reason: "click")
        b.setWhole(Provenance(locked: "rewritten prompt"))
        XCTAssertTrue(b.atLineStart); XCTAssertEqual(b.cursor, 16); XCTAssertEqual(b.prov.editableText, "")
    }

    func testWholeInputLocksHumanPastesAndBracketsKeepsTypedAndSTT() {
        let text = "Let's do this:\n- see [Image #2] and LOG LINE 42\n- dictated part here"
        let p = Provenance.fromWholeInput(text, pasted: ["LOG LINE 42"], stt: ["dictated part here"])
        XCTAssertEqual(p.text, text)
        XCTAssertEqual(p.spans.first { $0.kind == .pasted }?.text, "LOG LINE 42")
        XCTAssertEqual(p.spans.first { $0.kind == .stt }?.text, "dictated part here")
        let locked = p.lockingBrackets()
        XCTAssertTrue(locked.spans.contains { $0.kind == .bracket && $0.text == "[Image #2]" })
        let plan = RewritePlan(locked)
        XCTAssertTrue(plan.lockedIntact(in: plan.spliced()))
    }

    func testWholeInputIgnoresBlankAndUnknownPastes() {
        let p = Provenance.fromWholeInput("abc def", pasted: ["   ", "zzz"], stt: [])
        XCTAssertEqual(p.spans, [Span(.typed, "abc def")])
    }

    func testEmptyTerminalBufferShowsCaretMovedNotRewritingSoon() {
        let empty = FieldSnapshot(fieldID: 1, bundleID: "com.stablyai.orca", role: "terminal", text: "", range: NSRange(location: 0, length: 0),
                                  source: "typed", capturable: false, keystroke: true)
        XCTAssertEqual(BoxPolicy.notCapturableIssue(empty), .caretMoved)
        XCTAssertNotEqual(BoxIssue.caretMoved.text, BoxIssue.fieldChanged.text)
        var pasted = empty; pasted.keystroke = false; pasted.text = "x"
        XCTAssertEqual(BoxPolicy.notCapturableIssue(pasted), .fieldChanged)
        XCTAssertEqual(BoxPolicy.notCapturableIssue(nil), .targetNotFocused)
        XCTAssertTrue(StaleRecovery.recoverable(.caretMoved))
    }

    func testTriggerFiresAgainForTheSameTextAfterAnUnreadableSpell() {
        let e = TriggerEngine(config: TriggerConfig())
        let t0 = Date(timeIntervalSince1970: 1000)
        let c = Capture(text: "please plan which image to use for each video", source: "typed")
        XCTAssertNil(e.poll(c, at: t0))
        XCTAssertNotNil(e.poll(c, at: t0.addingTimeInterval(2.0)), "first fire")
        XCTAssertNil(e.poll(c, at: t0.addingTimeInterval(5)), "once per text")
        e.observe(nil, at: t0.addingTimeInterval(6))
        XCTAssertNil(e.poll(c, at: t0.addingTimeInterval(7)))
        XCTAssertNotNil(e.poll(c, at: t0.addingTimeInterval(9.0)), "same text back: fires after the pause")
    }

    func testEditorReadKeepsTheTimeOfTheLastKey() {
        let e = TriggerEngine(config: TriggerConfig())
        let lastKey = Date(timeIntervalSince1970: 2000)
        let partial = Capture(text: "keep the chart small please", source: "typed")
        XCTAssertNil(e.poll(partial, at: lastKey))
        var whole = Capture(text: "Let's do this:\n- a\n- keep the chart small please", source: "typed")
        whole.quietSince = lastKey
        XCTAssertNil(e.poll(whole, at: lastKey.addingTimeInterval(1.5)), "read arrived 1.5 s after the last key")
        XCTAssertNotNil(e.poll(whole, at: lastKey.addingTimeInterval(2.0)), "fires 2 s after the last key, not 2 s after the read")
    }

    let ps = """
    38219     1     0 Fri Nov 20 09:00:00 2026 ??       /Users/z/Library/Application Support/orca/daemon-host/x/Orca Terminal Host.app/Contents/MacOS/orca-terminal-host
    75084 38219 75202 Fri Nov 20 22:00:00 2026 ttys004  /usr/bin/login
    75119 75084 75202 Fri Nov 20 22:00:00 2026 ttys004  -/bin/zsh
    75202 75119 75202 Fri Nov 20 23:40:00 2026 ttys004  claude
    62523 38219 62544 Fri Nov 20 22:00:00 2026 ttys008  /usr/bin/login
    62544 62523 62544 Fri Nov 20 22:00:00 2026 ttys008  -/bin/zsh
    1702      1     0 Fri Nov 20 08:00:00 2026 ??       tmux
    10113  1702 10113 Fri Nov 20 23:41:00 2026 ttys003  /Users/z/.local/bin/claude
    70545 69711 70545 Fri Nov 20 21:00:00 2026 ttys009  claude
    69711 69709 70545 Fri Nov 20 21:00:00 2026 ttys009  -/bin/zsh
    69709 38219 70545 Fri Nov 20 21:00:00 2026 ttys009  /usr/bin/login
    """
    func date(_ hms: String) -> Date {
        let f = DateFormatter(); f.locale = Locale(identifier: "en_US_POSIX"); f.dateFormat = "yyyy-MM-dd HH:mm:ss"
        return f.date(from: "2026-11-20 " + hms)!
    }

    func testParsePsWithSpacesInThePath() {
        let p = ClaudePaneDetector.parse(ps: ps)
        XCTAssertEqual(p.count, 11)
        XCTAssertTrue(p[0].comm.hasSuffix("orca-terminal-host"))
        XCTAssertEqual(p[3].tty, "ttys004"); XCTAssertEqual(p[3].tpgid, 75202); XCTAssertEqual(p[3].started, date("23:40:00"))
    }

    func verdict(atime: [String: String], installed: String? = "23:30:00", lastKey: String = "23:50:00") -> ClaudePaneDetector.Verdict {
        ClaudePaneDetector.decide(procs: ClaudePaneDetector.parse(ps: ps), atime: atime.mapValues(date), frontPID: 41568,
                                  frontName: "Orca", lastKey: date(lastKey), installedAt: installed.map(date))
    }

    func testClaudePaneInOrcaStartedAfterInstallIsOK() {
        let v = verdict(atime: ["ttys004": "23:50:00", "ttys008": "22:10:00", "ttys009": "22:00:00"])
        XCTAssertTrue(v.ok, v.why); XCTAssertEqual(v.tty, "ttys004")
    }

    func testShellPaneIsNotOK() {
        XCTAssertFalse(verdict(atime: ["ttys008": "23:50:00", "ttys004": "20:00:00"]).ok, "zsh: Ctrl+G = send-break clears the line")
    }

    func testClaudeStartedBeforeInstallIsNotOK() {
        let v = verdict(atime: ["ttys009": "23:49:59"])
        XCTAssertFalse(v.ok, "a running claude does not reload settings env: its Ctrl+G would open VS Code"); XCTAssertEqual(v.tty, "ttys009")
    }

    func testOtherAppsPanesAndStaleTtysAreIgnored() {
        XCTAssertFalse(verdict(atime: ["ttys003": "23:50:00"]).ok, "tmux pane of another app: not the front app")
        XCTAssertFalse(verdict(atime: ["ttys004": "23:40:00"]).ok, "no key read in the last 2 s")
        XCTAssertFalse(verdict(atime: ["ttys004": "23:50:00"], installed: nil).ok, "helper not installed")
        XCTAssertFalse(verdict(atime: ["ttys004": "23:50:00", "ttys008": "23:50:01"]).ok, "two panes read keys, one is a shell: unsure")
    }

    var dir = ""
    var helper: String { URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
        .deletingLastPathComponent().appendingPathComponent("tools/pc-editor").path }

    override func setUp() {
        dir = NSTemporaryDirectory() + "pc-editor-test-" + UUID().uuidString
        try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
    }
    override func tearDown() { try? FileManager.default.removeItem(atPath: dir) }

    func runHelper(on prompt: String) throws -> String {
        let file = dir + "/claude-prompt.md"
        try Data(prompt.utf8).write(to: URL(fileURLWithPath: file))
        let stub = dir + "/real-editor.sh"
        try "#!/bin/bash\nprintf '+passthrough' >> \"$1\"\n".write(toFile: stub, atomically: true, encoding: .utf8)
        chmod(stub, 0o755)
        let p = Process(); p.executableURL = URL(fileURLWithPath: helper); p.arguments = [file]
        p.environment = ["PROMPTCOACH_EDITOR_DIR": dir + "/ed", "PROMPTCOACH_REAL_EDITOR": stub, "PATH": "/usr/bin:/bin"]
        try p.run(); p.waitUntilExit()
        XCTAssertEqual(p.terminationStatus, 0)
        return try String(contentsOfFile: file, encoding: .utf8)
    }

    func testHelperReadReturnsTheExactInputAndLeavesItUnchanged() throws {
        let files = EditorBridgeFiles(dir: dir + "/ed"), n = EditorBridgeFiles.nonce()
        let prompt = "Let's do this:\n- line [Image #1]\n- ünïcode line with no trailing newline"
        try files.prepare(.read, nonce: n)
        XCTAssertEqual(try runHelper(on: prompt), prompt)
        XCTAssertEqual(files.result(.read, nonce: n), .read(prompt))
        XCTAssertFalse(files.withdraw(), "one-shot: the request was used")
        XCTAssertEqual(try runHelper(on: "next"), "next+passthrough", "the next Ctrl+G is the user's own: real editor")
    }

    func testHelperWriteIsCompareAndSwap() throws {
        let files = EditorBridgeFiles(dir: dir + "/ed")
        let n1 = EditorBridgeFiles.nonce()
        try files.prepare(.write, nonce: n1, expect: "old prompt", new: "new prompt\nline 2")
        XCTAssertEqual(try runHelper(on: "old prompt"), "new prompt\nline 2")
        XCTAssertEqual(files.result(.write, nonce: n1), .written)
        let n2 = EditorBridgeFiles.nonce()
        try files.prepare(.write, nonce: n2, expect: "old prompt", new: "SHOULD NOT APPEAR")
        XCTAssertEqual(try runHelper(on: "old prompt plus what was typed"), "old prompt plus what was typed", "nothing lost")
        XCTAssertEqual(files.result(.write, nonce: n2), .changed("old prompt plus what was typed"))
    }

    func testHelperWithoutOrWithStaleRequestPassesThrough() throws {
        XCTAssertEqual(try runHelper(on: "abc"), "abc+passthrough")
        let files = EditorBridgeFiles(dir: dir + "/ed"), n = EditorBridgeFiles.nonce()
        try files.prepare(.read, nonce: n, ttl: -10)
        XCTAssertEqual(try runHelper(on: "abc"), "abc+passthrough", "an old request never hijacks the user's Ctrl+G")
        XCTAssertNil(files.result(.read, nonce: n))
        XCTAssertFalse(FileManager.default.fileExists(atPath: dir + "/ed/request"), "and it is gone")
    }

    func testWithdrawBeforeTheHelperRanMeansNothingHappened() throws {
        let files = EditorBridgeFiles(dir: dir + "/ed"), n = EditorBridgeFiles.nonce()
        try files.prepare(.read, nonce: n)
        XCTAssertTrue(files.withdraw())
        XCTAssertEqual(try runHelper(on: "abc"), "abc+passthrough")
    }

    func testRequestFilesArePrivate() throws {
        let files = EditorBridgeFiles(dir: dir + "/ed")
        try files.prepare(.write, nonce: "n1", expect: "a", new: "b")
        let mode = (try FileManager.default.attributesOfItem(atPath: dir + "/ed"))[.posixPermissions] as? Int
        XCTAssertEqual(mode, 0o700)
        let fmode = (try FileManager.default.attributesOfItem(atPath: dir + "/ed/new-n1"))[.posixPermissions] as? Int
        XCTAssertEqual(fmode, 0o600)
    }
}

private extension Array where Element == Character {
    func firstIndex(of c: Character, after i: Int) -> Int? { (i..<count).first { self[$0] == c } }
}
