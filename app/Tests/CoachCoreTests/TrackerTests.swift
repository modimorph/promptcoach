import XCTest
@testable import CoachCore

func typeString(_ s: String, into t: InputTracker, from start: Date, step: TimeInterval = 0.08) -> Date {
    var now = start
    var cur = t.text
    for ch in s {
        now = now.addingTimeInterval(step)
        t.key(KeyInput(chars: String(ch)), at: now)
        cur.append(ch)
        t.valueChanged(cur, at: now.addingTimeInterval(0.01))
    }
    return now
}

final class TrackerTests: XCTestCase {
    let t0 = Date(timeIntervalSince1970: 1_800_000_000)

    func testTypedTextIsCaptured() {
        let t = InputTracker()
        t.focusChanged(to: "", at: t0)
        _ = typeString("helo wrold how r u", into: t, from: t0)
        XCTAssertEqual(t.capture, Capture(text: "helo wrold how r u", source: "typed"))
    }

    func testBatchedTypedChars() {

        let t = InputTracker()
        t.focusChanged(to: "", at: t0)
        for (i, c) in "abc".enumerated() { t.key(KeyInput(chars: String(c)), at: t0.addingTimeInterval(Double(i) * 0.05)) }
        XCTAssertEqual(t.valueChanged("abc", at: t0.addingTimeInterval(0.2)), .typed)
        XCTAssertNotNil(t.capture)
    }

    func testCmdVPasteIsNeverCaptured() {
        let t = InputTracker()
        t.focusChanged(to: "", at: t0)
        t.key(KeyInput(chars: "v", command: true), at: t0)
        XCTAssertEqual(t.valueChanged("please summarise this long pasted paragraph", at: t0.addingTimeInterval(0.1)), .paste)
        XCTAssertNil(t.capture)
    }

    func testMenuPasteWithoutCmdVIsCaughtByClipboardMatch() {
        let t = InputTracker()
        t.focusChanged(to: "", at: t0)
        t.noteClipboard("copied from elsewhere", at: t0)
        XCTAssertEqual(t.valueChanged("copied from elsewhere", at: t0.addingTimeInterval(5)), .paste)
        XCTAssertNil(t.capture)
    }

    func testUnexplainedJumpIsTainted() {

        let t = InputTracker()
        t.focusChanged(to: "", at: t0)
        XCTAssertEqual(t.valueChanged("dragged in text here", at: t0), .other)
        XCTAssertNil(t.capture)
    }

    func testTypingAfterPasteIsTypedAndPasteStaysLocked() {
        let t = InputTracker()
        t.focusChanged(to: "", at: t0)
        t.key(KeyInput(chars: "v", command: true), at: t0)
        t.valueChanged("pasted block of words", at: t0.addingTimeInterval(0.1))
        let n = typeString(" and typed tail", into: t, from: t0.addingTimeInterval(2))
        XCTAssertEqual(t.capture?.spans.spans, [Span(.pasted, "pasted block of words"), Span(.typed, " and typed tail")])
        t.valueChanged("", at: n.addingTimeInterval(1))
        _ = typeString("fresh typed words now", into: t, from: n.addingTimeInterval(2))
        XCTAssertEqual(t.capture?.source, "typed")
    }

    func testFieldWithExistingTextIsNotOurs() {
        let t = InputTracker()
        t.focusChanged(to: "text that was already here", at: t0)
        XCTAssertNil(t.capture)
    }

    func testSTTIsCapturedAsStt() {
        let t = InputTracker()
        t.focusChanged(to: "", at: t0)
        t.noteSTT("write me a short summary", at: t0)
        XCTAssertEqual(t.valueChanged("write me a short summary", at: t0.addingTimeInterval(0.3)), .stt)
        XCTAssertEqual(t.capture, Capture(text: "write me a short summary", source: "stt"))
    }

    func testAutoPairIsTolerated() {
        let t = InputTracker()
        t.focusChanged(to: "", at: t0)
        t.key(KeyInput(chars: "("), at: t0)
        XCTAssertEqual(t.valueChanged("()", at: t0.addingTimeInterval(0.05)), .typed)
    }

    func testOwnWriteBackTaints() {
        let t = InputTracker()
        t.focusChanged(to: "", at: t0)
        _ = typeString("fix this please now", into: t, from: t0)
        t.markProgrammaticWrite(value: "Fix this, please.")
        XCTAssertNil(t.capture)
    }

    func testModifierKeysDoNotCountAsTyping() {
        XCTAssertFalse(KeyInput(chars: "a", command: true).insertsText)
        XCTAssertFalse(KeyInput(chars: "\u{F702}").insertsText)
        XCTAssertTrue(KeyInput(chars: "é", option: true).insertsText)
    }

    func testDiff() {
        let d = InputTracker.diff(old: "hello world", new: "hello brave world")
        XCTAssertEqual(d.inserted, "brave ")
        XCTAssertEqual(d.removed, 0)
    }
}
