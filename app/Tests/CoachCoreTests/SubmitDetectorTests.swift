import XCTest
@testable import CoachCore

final class SubmitDetectorTests: XCTestCase {
    private func ret(shift: Bool = false, option: Bool = false, control: Bool = false, command: Bool = false, code: UInt16 = 36) -> KeyInput {
        KeyInput(chars: "\r", keyCode: code, command: command, control: control, option: option, shift: shift)
    }
    private func candidate(_ k: KeyInput, target: Bool = true, own: Bool = false, _ d: inout SubmitDetector) -> Bool {
        d.key(k, targetFocused: target, frontIsOwnApp: own)
    }

    func testPlainReturnInTargetIsCandidate() { var d = SubmitDetector(); XCTAssertTrue(candidate(ret(), &d)) }
    func testKeypadEnterIsCandidate() { var d = SubmitDetector(); XCTAssertTrue(candidate(ret(code: 76), &d)) }
    func testShiftReturnIsNewline() { var d = SubmitDetector(); XCTAssertFalse(candidate(ret(shift: true), &d)) }
    func testOptionReturnIsNewline() { var d = SubmitDetector(); XCTAssertFalse(candidate(ret(option: true), &d)) }
    func testControlReturnNotCounted() { var d = SubmitDetector(); XCTAssertFalse(candidate(ret(control: true), &d)) }
    func testCommandReturnIsOurApproveKeyNotSubmit() { var d = SubmitDetector(); XCTAssertFalse(candidate(ret(command: true), &d)) }
    func testReturnInBoxControlsIsNotSubmit() {
        var d = SubmitDetector()
        XCTAssertFalse(candidate(ret(), target: true, own: true, &d), "this app is in front: the key went to our own window")
        XCTAssertFalse(candidate(ret(), target: false, &d), "focus is not the watched field")
    }
    func testBackslashThenReturnIsNewlineInClaudeCode() {
        var d = SubmitDetector()
        _ = candidate(KeyInput(chars: "\\", keyCode: 42), &d)
        XCTAssertFalse(candidate(ret(), &d))
        XCTAssertTrue(candidate(ret(), &d), "the next plain Enter is a normal submit")
    }
    func testBackslashThenOtherKeyThenReturnIsSubmit() {
        var d = SubmitDetector()
        _ = candidate(KeyInput(chars: "\\", keyCode: 42), &d)
        _ = candidate(KeyInput(chars: "a", keyCode: 0), &d)
        XCTAssertTrue(candidate(ret(), &d))
    }
    func testNonReturnKeysNeverCandidate() { var d = SubmitDetector(); XCTAssertFalse(candidate(KeyInput(chars: "a", keyCode: 0), &d)) }

    func testVerdictEmptiedFieldIsSubmit() {
        XCTAssertEqual(SubmitDetector.verdict(original: "pls fix", field: "", keystrokeField: false), .submit)
        XCTAssertEqual(SubmitDetector.verdict(original: "pls fix", field: " \n", keystrokeField: false), .submit)
    }
    func testVerdictNewlineInMultilineFieldStaysOpen() {
        XCTAssertEqual(SubmitDetector.verdict(original: "pls fix", field: "pls fix\n", keystrokeField: false), .keepOpen)
    }
    func testVerdictUnchangedOrUnreadableStaysOpen() {
        XCTAssertEqual(SubmitDetector.verdict(original: "pls fix", field: "pls fix", keystrokeField: false), .keepOpen)
        XCTAssertEqual(SubmitDetector.verdict(original: "pls fix", field: nil, keystrokeField: false), .keepOpen, "unsure: keep the box")
        XCTAssertEqual(SubmitDetector.verdict(original: "", field: "", keystrokeField: false), .keepOpen)
    }
    func testVerdictTerminalCandidateIsSubmit() {
        XCTAssertEqual(SubmitDetector.verdict(original: "pls fix", field: nil, keystrokeField: true), .submit)
    }
    func testSubmitIsASessionEndThatClosesTheBox() {
        XCTAssertEqual(BoxPolicy.outcome(.submitInTarget), .close)
        XCTAssertEqual(BoxPolicy.outcome(.submit), .stay(.fieldChanged), "a field that merely emptied (no Enter seen) stays")
    }
}
