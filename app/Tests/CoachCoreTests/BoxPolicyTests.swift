import XCTest
@testable import CoachCore

final class BoxPolicyTests: XCTestCase {
    func testOnlyDenyApproveDoneAndSubmitClose() {
        for e in BoxEvent.allCases {
            let closes = BoxPolicy.outcome(e) == .close
            XCTAssertEqual(closes, e == .deny || e == .approveDone || e == .submitInTarget, "\(e)")
        }
    }

    func testTimeoutStays() { assertStays(.timeout) }
    func testPlainEscStays() { assertStays(.plainEsc) }
    func testFocusLossStays() { assertStays(.focusLost, .targetNotFocused); assertStays(.fieldLostFocus, .targetNotFocused) }
    func testAppChangeStays() { assertStays(.appChanged, .targetNotFocused) }
    func testSubmitStays() { assertStays(.submit, .fieldChanged) }
    func testTypingStays() { assertStays(.typing, .fieldChanged) }
    func testPasteStays() { assertStays(.pasteLanded, .fieldChanged); assertStays(.lockedChanged, .fieldChanged) }
    func testServerErrorStays() { assertStays(.serverError, .serverOffline) }
    func testNoChangeStays() { assertStays(.noChange, .noChange) }
    func testSleepWakeAndScreenStay() { assertStays(.sleepWake); assertStays(.screenChange) }
    func testRetriggerAndReloadStay() { assertStays(.retrigger); assertStays(.reload) }
    func testMenuAndPauseStay() {
        assertStays(.menuPause, .paused); assertStays(.menuOff, .paused); assertStays(.pauseFile, .paused); assertStays(.menuExclude, .excluded)
    }
    func testFailedApproveStays() { assertStays(.approveFailed, .replaceFailed) }

    func testKeyMap() {
        XCTAssertEqual(BoxPolicy.escKeyCode, 53)
        XCTAssertEqual(BoxPolicy.denyModifiers, 2048, "Deny is Option+Esc, never plain Esc")
        XCTAssertNotEqual(BoxPolicy.denyModifiers, 0)
        XCTAssertEqual(BoxPolicy.returnKeyCode, 36)
        XCTAssertEqual(BoxPolicy.approveModifiers, 256, "Approve stays Cmd+Return")
    }

    func testStateLines() {
        XCTAssertEqual(BoxIssue.fieldChanged.text, "Field changed \u{2014} rewriting soon")
        XCTAssertEqual(BoxIssue.targetNotFocused.text, "Field not focused \u{2014} click it, then Use it")
        XCTAssertEqual(BoxIssue.serverOffline.text, "PC offline \u{2014} your text is unchanged. \u{2318}R to retry")
    }

    func testWriteFailureMapsToStateLines() {
        XCTAssertEqual(BoxPolicy.writeFailure(.focusMoved).text, BoxIssue.targetNotFocused.text)
        XCTAssertTrue(BoxPolicy.writeFailure(.focusMoved).retry, "Approve stays on: the field is re-checked at Approve")
        XCTAssertEqual(BoxPolicy.writeFailure(.textChanged).text, BoxIssue.fieldChanged.text)
        XCTAssertFalse(BoxPolicy.writeFailure(.textChanged).retry)
        XCTAssertEqual(BoxPolicy.writeFailure(.notCapturable).text, BoxIssue.fieldChanged.text)
        XCTAssertEqual(BoxPolicy.writeFailure(.verifyFailed).text, BoxIssue.replaceFailed.text)
    }

    private func assertStays(_ e: BoxEvent, _ issue: BoxIssue? = nil, file: StaticString = #filePath, line: UInt = #line) {
        XCTAssertEqual(BoxPolicy.outcome(e), .stay(issue), "\(e)", file: file, line: line)
    }

    func testFooterListsEveryBoxKey() {
        for k in ["\u{2325}Esc", "\u{2318}R", "\u{2318}\u{21A9}", "\u{2325}\u{2318}\u{2190}\u{2192}", "\u{2325}\u{2318}E", "\u{2303}\u{2325}B"] {
            XCTAssertTrue(BoxPolicy.footer.contains(k), k)
        }
    }
}
