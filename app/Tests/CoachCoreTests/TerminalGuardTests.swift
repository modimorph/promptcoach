import XCTest
@testable import CoachCore

final class TerminalGuardTests: XCTestCase {

    static func editorFile(lastResponse: String, input: String) -> String {
        "# \u{2500}\u{2500}\u{2500} Claude's last response (for reference; removed on save) \u{2500}\u{2500}\u{2500}\n"
            + lastResponse.split(separator: "\n", omittingEmptySubsequences: false).map { $0.isEmpty ? "#" : "# \($0)" }.joined(separator: "\n")
            + "\n" + ClaudeEditorFile.replyMarker + "\n\n" + input
    }
    static let response = "That notification is stale.\n\nBoth PRs still wait on you:\n1. #44: merge it.\n\nLeast confident: the patch."
    static let input = "Before lunch we tidy both lists, then what? Could you draft a brief note that covers the week"

    static let screen = """
    ✻ Worked for 9s · done Monday 10:15
      ⎿  Read notes/plan.md (12 lines)
    ⏺ Task "S15 run" completed in background
    ※ recap: Goal: tidy the notes.
    ──────────────────────────────────────────────── main ─
    ❯ Before lunch we tidy both lists, then what?
    ────────────────────────────────────────────────────────────────
      Sample Project Folder Model 9 effort:high [###-------] 35%
      ⏵⏵ bypass permissions on (shift+tab to cycle)
    """

    func testEditorFileKeepsOnlyThePrompt() {
        let f = Self.editorFile(lastResponse: Self.response, input: Self.input)
        XCTAssertEqual(ClaudeEditorFile.parse(f), .prompt(Self.input))
        XCTAssertEqual(ClaudeEditorFile.parse(Self.input), .prompt(Self.input))
        XCTAssertEqual(ClaudeEditorFile.parse(f + "\n"), .prompt(Self.input + "\n"))

        let md = "# Plan\n- a\n- b"
        XCTAssertEqual(ClaudeEditorFile.parse(Self.editorFile(lastResponse: "ok", input: md)), .prompt(md))

        let broken = f.replacingOccurrences(of: ClaudeEditorFile.replyMarker, with: "# --- type below ---")
        XCTAssertEqual(ClaudeEditorFile.parse(broken), .prompt(Self.input))

        if case .unsafe = ClaudeEditorFile.parse("text\n" + broken) {} else { XCTFail("phrase outside the header must be unsafe") }
    }

    func testBridgeReadReturnsPromptOnly() throws {
        let dir = NSTemporaryDirectory() + "pcguard-" + UUID().uuidString
        let files = EditorBridgeFiles(dir: dir)
        try files.ensureDir()
        defer { try? FileManager.default.removeItem(atPath: dir) }
        let n = EditorBridgeFiles.nonce()
        try Self.editorFile(lastResponse: Self.response, input: Self.input).write(toFile: dir + "/read-" + n, atomically: true, encoding: .utf8)
        XCTAssertEqual(files.result(.read, nonce: n), .read(Self.input))
    }

    func testGuardRejectsScreenAndHeader() {
        XCTAssertFalse(TerminalInputGuard.check(text: Self.screen, observed: nil).ok)
        XCTAssertFalse(TerminalInputGuard.check(text: Self.editorFile(lastResponse: Self.response, input: Self.input), observed: nil).ok)
        for line in Self.screen.split(separator: "\n") where !line.contains("Before lunch we") {
            XCTAssertFalse(TerminalInputGuard.check(text: "fix it\n" + line, observed: nil).ok, "line passed: \(line)")
        }
    }

    func testGuardPassesRealPrompts() {
        for p in [Self.input, "Let's do this:\n* plan the shots\n* see [Image #3] for the look", "# Plan\n- step 1 -> step 2",
                  "use a 3x3 grid | col a | col b |", "the ratio is 16:9 at 1K, 10% faster"] {
            XCTAssertTrue(TerminalInputGuard.check(text: p, observed: nil).ok, p)
            XCTAssertTrue(TerminalInputGuard.check(text: p, observed: p.count).ok, p)
        }
    }

    func testLengthRule() {
        XCTAssertFalse(TerminalInputGuard.check(text: String(repeating: "word ", count: 200), observed: 16).ok)
        XCTAssertTrue(TerminalInputGuard.check(text: String(repeating: "word ", count: 200), observed: nil).ok)
        XCTAssertTrue(TerminalInputGuard.check(text: String(repeating: "word ", count: 20), observed: 100).ok)
    }

    func testOwnPasteIsExemptButOnlyByExactText() {
        let prov = Provenance([Span(.typed, "Odd, see that?\n\n"), Span(.pasted, Self.screen), Span(.typed, "\nBelow is the dump:")])
        XCTAssertTrue(TerminalInputGuard.check(prov, observed: nil).ok)
        XCTAssertTrue(TerminalInputGuard.checkWrite(target: prov, rewrite: "Odd, see that?\n\n" + Self.screen + "\nBelow is the dump:").ok)

        XCTAssertFalse(TerminalInputGuard.checkWrite(target: prov, rewrite: "Odd, see that? ⏺ Task done").ok)

        let leaked = Provenance([Span(.typed, Self.editorFile(lastResponse: Self.response, input: Self.input))])
        XCTAssertFalse(TerminalInputGuard.check(leaked, observed: 16).ok)
        XCTAssertFalse(TerminalInputGuard.checkWrite(target: leaked, rewrite: Self.input).ok)
    }

    func testBoxSaysUnsafe() {
        var s = FieldSnapshot(fieldID: 1, bundleID: "com.stablyai.orca", role: "terminal", text: "x", range: NSRange(location: 0, length: 1),
                              source: "typed", capturable: false, keystroke: true)
        s.unsafeRead = true
        XCTAssertEqual(BoxPolicy.notCapturableIssue(s), .unsafeRead)
        XCTAssertEqual(BoxIssue.unsafeRead.text.hasPrefix("couldn't read the input safely"), true)
        XCTAssertFalse(StaleRecovery.recoverable(.unsafeRead))
    }

    func testHelperWriteComparesPromptPart() throws {
        let app = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
        let helper = app.appendingPathComponent("tools/pc-editor").path
        let dir = NSTemporaryDirectory() + "pcguard-" + UUID().uuidString
        let files = EditorBridgeFiles(dir: dir)
        try files.ensureDir()
        defer { try? FileManager.default.removeItem(atPath: dir) }
        func run(_ file: String, expect: String, new: String) throws -> (EditorBridgeFiles.Result?, String) {
            let f = dir + "/prompt.md"
            try file.write(toFile: f, atomically: true, encoding: .utf8)
            let n = EditorBridgeFiles.nonce()
            try files.prepare(.write, nonce: n, expect: expect, new: new)
            let p = Process(); p.executableURL = URL(fileURLWithPath: "/bin/bash"); p.arguments = [helper, f]
            p.environment = ["PROMPTCOACH_EDITOR_DIR": dir, "PATH": "/usr/bin:/bin", "PROMPTCOACH_REAL_EDITOR": "/usr/bin/true"]
            try p.run(); p.waitUntilExit()
            let r = files.result(.write, nonce: n); files.cleanup(n)
            return (r, try String(contentsOfFile: f, encoding: .utf8))
        }
        let file = Self.editorFile(lastResponse: Self.response, input: Self.input)
        var (r, after) = try run(file, expect: Self.input, new: "Rewritten.")
        XCTAssertEqual(r, .written); XCTAssertEqual(after, "Rewritten.")
        (r, after) = try run(file, expect: Self.input + " more", new: "Rewritten.")
        XCTAssertEqual(r, .changed(Self.input)); XCTAssertEqual(after, file)
        (r, after) = try run(Self.input, expect: Self.input, new: "Rewritten.")
        XCTAssertEqual(r, .written); XCTAssertEqual(after, "Rewritten.")
        let broken = file.replacingOccurrences(of: ClaudeEditorFile.replyMarker, with: "# --- type below ---")
        (r, after) = try run(broken, expect: Self.input, new: "Rewritten.")
        if case .unsafe? = r {} else { XCTFail("unsafe expected, got \(String(describing: r))") }
        XCTAssertEqual(after, broken)
    }
}

final class PromptEchoTests: XCTestCase {
    func testEchoOfSharedPrompts() throws {
        let dir = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().appendingPathComponent("lab/prompts")
        for v in ["rewrite_v0.txt", "rewrite_v6.txt"] {
            let sys = try String(contentsOf: dir.appendingPathComponent(v), encoding: .utf8)
            XCTAssertTrue(PromptEcho.isEcho(output: sys, system: sys, input: "hey"), v)
            let half = String(sys.prefix(sys.count / 2))
            XCTAssertTrue(PromptEcho.isEcho(output: half + " Sure, here is my rewrite.", system: sys, input: "hey"), v)
            XCTAssertFalse(PromptEcho.isEcho(output: "Before lunch we tidy both lists, then what? Could you draft a brief note that covers the week?", system: sys, input: "before lunch we tidy both lists then what"), v)
            XCTAssertFalse(PromptEcho.isEcho(output: "Hey.", system: sys, input: "hey"), v)
        }
    }
    func testInputQuotingThePromptIsNotEcho() {
        let sys = "You rewrite the user's text into clear, correct English. Keep the meaning and every fact."
        let input = "you rewrite the user's text into clear correct english keep the meaning and every fact please"
        XCTAssertFalse(PromptEcho.isEcho(output: "You rewrite the user's text into clear, correct English. Keep the meaning and every fact, please.", system: sys, input: input))
    }
}

final class EditorHeaderShapeTests: XCTestCase {
    static func longResponse() -> String {
        (1...60).map { i in i % 7 == 0 ? "" : (i % 3 == 0 ? "  - **Item \(i):** nested detail with `code` and a link https://x.y/\(i)" : "- **Label \(i):** one sentence about step \(i).") }
            .joined(separator: "\n") + "\n\nLeast confident: the last step."
    }
    func realShape(_ input: String, dashes: Int = 3) -> String {
        var lines = Self.longResponse().components(separatedBy: "\n")
        lines = Array(lines.suffix(50)); lines.insert("\u{2026} (earlier output truncated)", at: 0)
        let d = String(repeating: "\u{2500}", count: dashes)
        return "# \(d) Claude's last response (for reference; removed on save) \(d)\n" + lines.map { $0.isEmpty ? "#" : "# \($0)" }.joined(separator: "\n")
            + "\n" + ClaudeEditorFile.replyMarker + "\n\n" + input
    }
    let typed = "LET'S START NOW AND DRAFT A PLAN FOR A SHORT CLEAN DEMO OF THE NEW TOOL."

    func testRealShapeKeepsOnlyTyped() {
        XCTAssertEqual(ClaudeEditorFile.parse(realShape(typed)), .prompt(typed))
        XCTAssertEqual(ClaudeEditorFile.parse(realShape(typed, dashes: 4)), .prompt(typed))
    }
    func testOtherVersionHeaderStripped() {

        let f = realShape(typed).replacingOccurrences(of: ClaudeEditorFile.replyMarker, with: "# \u{2500}\u{2500}\u{2500}\u{2500} type below \u{2500}\u{2500}\u{2500}\u{2500}")
        XCTAssertEqual(ClaudeEditorFile.parse(f), .prompt(typed))
        let curly = f.replacingOccurrences(of: "Claude's", with: "Claude\u{2019}s")
        XCTAssertEqual(ClaudeEditorFile.parse(curly), .prompt(typed))

        XCTAssertEqual(ClaudeEditorFile.parse("# Plan\nstep one"), .prompt("# Plan\nstep one"))
    }
    func testGuardRejectsAnyHeaderOrLeadingHashRun() {
        XCTAssertFalse(TerminalInputGuard.check(text: realShape(typed), observed: nil).ok)
        XCTAssertFalse(TerminalInputGuard.check(text: "# a\n# b\n# c\nmy text", observed: nil).ok)
        XCTAssertFalse(TerminalInputGuard.check(text: "see (for reference; removed on save) here", observed: nil).ok)
        XCTAssertTrue(TerminalInputGuard.check(text: "# Plan\n- one\n- two", observed: nil).ok)
        XCTAssertTrue(TerminalInputGuard.check(text: typed, observed: nil).ok)
    }
}
