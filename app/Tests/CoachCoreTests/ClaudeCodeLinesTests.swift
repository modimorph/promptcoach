import XCTest
@testable import CoachCore

final class ClaudeCodeLinesTests: XCTestCase {
    let bullets = "Please do three things:\n- fix the save\n- add the export\n- check the login"

    func testClaudeCodeKeepsTheLinesByDefault() throws {
        XCTAssertEqual(ClaudeCodeLines.text(rewrite: bullets, original: "pls do three things fix save add export check login", keepLines: true), bullets)
        XCTAssertTrue(try JSONDecoder().decode(CoachConfig.self, from: Data("{}".utf8)).claudeCodeKeepsLines)
    }

    func testSwitchOffGivesTheOneLineRuleLikeOtherTerminals() throws {
        XCTAssertEqual(ClaudeCodeLines.text(rewrite: bullets, original: "pls do three things", keepLines: false),
                       "Please do three things: - fix the save - add the export - check the login")
        XCTAssertEqual(ClaudeCodeLines.text(rewrite: "a\nb", original: "x\ny", keepLines: false), "a\nb")
        XCTAssertFalse(try JSONDecoder().decode(CoachConfig.self, from: Data(#"{"claudeCodeKeepsLines": false}"#.utf8)).claudeCodeKeepsLines)
    }

    func testOtherTerminalsStayOnOneLine() {
        var b = KeyLineBuffer(); b.setWhole(Provenance([Span(.typed, "pls do three things")]))
        XCTAssertFalse(TerminalReplacePlan(buffer: b, rewrite: bullets).text.contains("\n"))
    }

    func testCtrlJFallbackGuards() throws {
        XCTAssertTrue(ClaudeCodeLines.ctrlJSafe("Fix it:\n- a\n/compact stays\n!ls stays", atLineStart: true))
        XCTAssertFalse(ClaudeCodeLines.ctrlJSafe("!ls\n- a", atLineStart: true))
        XCTAssertFalse(ClaudeCodeLines.ctrlJSafe("/compact\n- a", atLineStart: true))
        XCTAssertFalse(ClaudeCodeLines.ctrlJSafe("/compact\n- a", atLineStart: false))
        XCTAssertFalse(ClaudeCodeLines.ctrlJSafe(Array(repeating: "x", count: 201).joined(separator: "\n"), atLineStart: false))
        XCTAssertFalse(try JSONDecoder().decode(CoachConfig.self, from: Data("{}".utf8)).claudeCodeFallbackLines)
    }
}
