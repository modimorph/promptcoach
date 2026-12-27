import XCTest
@testable import CoachCore

final class StaleRecoveryTests: XCTestCase {
    let t0 = Date(timeIntervalSince1970: 1_000_000)
    func at(_ s: Double) -> Date { t0.addingTimeInterval(s) }
    let text = "please fix the login page before friday"

    func step(_ r: inout StaleRecovery, _ issue: BoxIssue?, cap: Bool = true, t txt: String? = nil, eligible: Bool = true, inflight: Bool = false, _ s: Double) -> Bool {
        r.poll(issue: issue, capturable: cap, text: txt ?? text, eligible: eligible, inflight: inflight, now: at(s), pauseMs: 2000)
    }

    func testStuckFieldChangedReRunsAfterTwoSeconds() {
        var r = StaleRecovery()
        XCTAssertFalse(step(&r, .fieldChanged, 0))
        XCTAssertFalse(step(&r, .fieldChanged, 1.9), "not before the 2 s pause")
        XCTAssertTrue(step(&r, .fieldChanged, 2.0), "the same text stayed 2 s: rewrite again")
        XCTAssertFalse(step(&r, .fieldChanged, 2.1), "one run, not one per poll")
    }

    func testTaintThenCapturableAgainWithSameTextReRuns() {
        var r = StaleRecovery()
        XCTAssertFalse(step(&r, .fieldChanged, 0))
        XCTAssertTrue(step(&r, .fieldChanged, 2.0))
        XCTAssertFalse(step(&r, .fieldChanged, cap: false, 10))
        XCTAssertFalse(step(&r, .fieldChanged, cap: false, 20))
        XCTAssertFalse(step(&r, .fieldChanged, 30), "capturable again: the pause starts now, not from the old time")
        XCTAssertFalse(step(&r, .fieldChanged, 31.9))
        XCTAssertTrue(step(&r, .fieldChanged, 32.0))
    }

    func testTypingRestartsThePause() {
        var r = StaleRecovery()
        XCTAssertFalse(step(&r, .fieldChanged, 0))
        XCTAssertFalse(step(&r, .fieldChanged, t: "\(text) now", 1.5))
        XCTAssertFalse(step(&r, .fieldChanged, t: "\(text) now", 3.4))
        XCTAssertTrue(step(&r, .fieldChanged, t: "\(text) now", 3.5))
    }

    func testNoRunWhileOneRunsOrWithoutIssue() {
        var r = StaleRecovery()
        XCTAssertFalse(step(&r, nil, 0)); XCTAssertFalse(step(&r, nil, 5))
        XCTAssertFalse(step(&r, .fieldChanged, inflight: true, 0)); XCTAssertFalse(step(&r, .fieldChanged, inflight: true, 9))
        XCTAssertFalse(step(&r, .serverOffline, 20)); XCTAssertFalse(step(&r, .serverOffline, 30), "needs the user or time, not this rule")
        XCTAssertFalse(step(&r, .paused, 40)); XCTAssertFalse(step(&r, .paused, 50))
    }

    func testFailedRunIsNotRepeatedForTheSameText() {
        var r = StaleRecovery()
        XCTAssertFalse(step(&r, .fieldChanged, 0)); XCTAssertTrue(step(&r, .fieldChanged, 2))
        r.block(text)
        XCTAssertFalse(step(&r, .fieldChanged, 3)); XCTAssertFalse(step(&r, .fieldChanged, 60), "no endless loop")
        XCTAssertFalse(step(&r, .fieldChanged, t: "\(text)!", 61))
        XCTAssertTrue(step(&r, .fieldChanged, t: "\(text)!", 63))
    }

    func testTooShortWaitsForEligibleText() {
        var r = StaleRecovery()
        XCTAssertFalse(step(&r, .tooShort, t: "fix it", eligible: false, 0))
        XCTAssertFalse(step(&r, .tooShort, t: "fix it", eligible: false, 30))
        XCTAssertFalse(step(&r, .tooShort, t: text, 31))
        XCTAssertTrue(step(&r, .tooShort, t: text, 33))
    }

    func testResetOnReload() {
        var r = StaleRecovery()
        XCTAssertFalse(step(&r, .fieldChanged, 0)); r.block(text); r.reset()
        XCTAssertFalse(step(&r, .fieldChanged, 1)); XCTAssertTrue(step(&r, .fieldChanged, 3))
    }

    func testOnlyTwoIssuesAreRecoverable() {
        let all: [BoxIssue] = [.fieldChanged, .targetNotFocused, .serverOffline, .paused, .excluded, .noChange, .replaceFailed, .tooShort, .tooLong]
        XCTAssertEqual(all.filter { StaleRecovery.recoverable($0) }, [.fieldChanged, .tooShort])
        XCTAssertFalse(StaleRecovery.recoverable(nil))
    }

    func testTextStaysAtLeast85PercentAndPassesWCAGAA() {
        XCTAssertGreaterThanOrEqual(PopupPalette.minAlpha, 0.8)

        XCTAssertGreaterThanOrEqual(PopupPalette.contrast(textGray: 0, alpha: PopupPalette.minAlpha, backgroundGray: 0.93), 4.5)
        XCTAssertGreaterThanOrEqual(PopupPalette.contrast(textGray: 1, alpha: PopupPalette.minAlpha, backgroundGray: 0.17), 4.5)

        XCTAssertGreaterThanOrEqual(PopupPalette.contrast(textGray: 0, alpha: PopupPalette.minAlpha, backgroundGray: 0.75), 4.5)
        XCTAssertGreaterThanOrEqual(PopupPalette.contrast(textGray: 1, alpha: PopupPalette.minAlpha, backgroundGray: 0.35), 4.5)

        XCTAssertLessThan(PopupPalette.contrast(textGray: 0, alpha: 0.5, backgroundGray: 0.75), 4.5)
    }
}
