import XCTest
@testable import CoachCore

final class DictationShiftTests: XCTestCase {
    let t0 = Date(timeIntervalSince1970: 1_800_000_000)
    let hs = KeyOrigin.synthetic(bundleID: "org.hammerspoon.Hammerspoon")
    let cmdV = { (o: KeyOrigin) in KeyInput(chars: "v", keyCode: 9, command: true, origin: o) }
    func at(_ s: Double) -> Date { t0.addingTimeInterval(s) }
    func fresh() -> InputTracker { let t = InputTracker(); t.focusChanged(to: "", at: t0); return t }

    func tap(_ i: inout ShiftDictationInterpreter, at s: Double, held: Double = 0.08) -> [DictationEvent] {
        _ = i.flags(shift: true, others: false, at: at(s))
        return i.flags(shift: false, others: false, at: at(s + held))
    }

    func testDoubleTapStartsSingleTapStops() {
        var i = ShiftDictationInterpreter(config: CaptureConfig())
        XCTAssertEqual(tap(&i, at: 0), [])
        XCTAssertEqual(tap(&i, at: 0.25), [.start])
        XCTAssertEqual(i.state, .recording)
        XCTAssertEqual(tap(&i, at: 20), [.stop])
        XCTAssertEqual(i.state, .idle)
    }

    func testSlowSecondTapOnlyReArms() {
        var i = ShiftDictationInterpreter(config: CaptureConfig())
        _ = tap(&i, at: 0)
        XCTAssertEqual(tap(&i, at: 0.8), [])
        XCTAssertEqual(tap(&i, at: 1.0), [.start])
    }

    func testShiftAsCapitalLetterModifierIsNotATap() {
        var i = ShiftDictationInterpreter(config: CaptureConfig())
        for s in [0.0, 0.4] {
            _ = i.flags(shift: true, others: false, at: at(s))
            _ = i.keyDown(keyCode: 0, at: at(s + 0.05))
            XCTAssertEqual(i.flags(shift: false, others: false, at: at(s + 0.1)), [])
        }
        XCTAssertEqual(i.state, .idle)
    }

    func testLongHoldAndShiftWithCmdAreNotTaps() {
        var i = ShiftDictationInterpreter(config: CaptureConfig())
        _ = tap(&i, at: 0, held: 0.4)
        XCTAssertEqual(tap(&i, at: 0.6, held: 0.4), [])
        _ = i.flags(shift: true, others: false, at: at(2))
        _ = i.flags(shift: true, others: true, at: at(2.05))
        _ = i.flags(shift: false, others: false, at: at(2.1))
        XCTAssertEqual(tap(&i, at: 2.2), [])
        XCTAssertEqual(i.state, .armed)
    }

    func testTypingAfterOneTapDisarms() {
        var i = ShiftDictationInterpreter(config: CaptureConfig())
        _ = tap(&i, at: 0)
        _ = i.keyDown(keyCode: 4, at: at(0.15))
        XCTAssertEqual(tap(&i, at: 0.3), [])
    }

    func testEscCancelsRecording() {
        var i = ShiftDictationInterpreter(config: CaptureConfig())
        _ = tap(&i, at: 0); _ = tap(&i, at: 0.2)
        XCTAssertEqual(i.keyDown(keyCode: 53, at: at(3)), [.cancel])
        XCTAssertEqual(i.state, .idle)
    }

    func testDisabledByEmptyKeyCodes() {
        var c = CaptureConfig(); c.dictationTapKeyCodes = []
        var i = ShiftDictationInterpreter(config: c)
        _ = tap(&i, at: 0)
        XCTAssertEqual(tap(&i, at: 0.2), [])
    }

    func testHammerspoonPasteAfterStopIsSTT() {
        let t = fresh()
        t.dictation(.start, at: at(0)); t.dictation(.stop, at: at(20))
        let text = "please check why the render queue is stuck on the pc"
        t.noteClipboard(text, at: at(39.9))
        t.key(cmdV(hs), at: at(40))
        XCTAssertTrue(t.lastPasteWasSTT)
        XCTAssertTrue(t.lastPasteWasDictation, "audio keep hook fires on this paste")
        XCTAssertEqual(t.valueChanged(text, at: at(40.1)), .stt)
        XCTAssertEqual(t.capture?.source, "stt")
        XCTAssertEqual(t.prov.spans, [Span(.stt, text)])
    }

    func testHumanPasteIsNotDictationAudio() {
        let t = fresh()
        t.noteClipboard("some copied text here", at: at(10))
        t.key(cmdV(hs), at: at(10.1))
        XCTAssertFalse(t.lastPasteWasDictation)
    }

    func testAutoStopWithoutStopTapStillSTT() {
        let t = fresh()
        t.dictation(.start, at: at(0))
        t.noteClipboard("a long dictated prompt", at: at(330.3))
        t.key(cmdV(hs), at: at(330.4))
        XCTAssertEqual(t.valueChanged("a long dictated prompt", at: at(330.5)), .stt)
    }

    func testPasteWithZeroSourcePIDAfterStopIsSTT() {
        let t = fresh()
        t.dictation(.start, at: at(0)); t.dictation(.stop, at: at(5))
        t.noteClipboard("dictated words here", at: at(7.2))
        t.key(cmdV(.hardware), at: at(7.25))
        XCTAssertEqual(t.valueChanged("dictated words here", at: at(7.3)), .stt)
    }

    func testHumanPasteWhileRecordingIsPasted() {
        let t = fresh()
        t.noteClipboard("copied log line from before", at: at(-30))
        t.dictation(.start, at: at(0))
        t.key(cmdV(.hardware), at: at(4))
        XCTAssertEqual(t.valueChanged("copied log line from before", at: at(4.1)), .paste)
        XCTAssertEqual(t.prov.spans.map(\.kind), [.pasted])
    }

    func testHumanPasteOfOldClipboardAfterStopIsPasted() {
        let t = fresh()
        t.noteClipboard("copied earlier", at: at(-10))
        t.dictation(.start, at: at(0)); t.dictation(.stop, at: at(5))
        t.key(cmdV(.hardware), at: at(6))
        XCTAssertEqual(t.valueChanged("copied earlier", at: at(6.1)), .paste)
    }

    func testSyntheticPasteWithoutDictationIsPasted() {
        let t = fresh()
        t.noteClipboard("snippet text", at: at(0.9))
        t.key(cmdV(hs), at: at(1))
        XCTAssertEqual(t.valueChanged("snippet text", at: at(1.1)), .paste)
    }

    func testCancelClosesWindow() {
        let t = fresh()
        t.dictation(.start, at: at(0)); t.dictation(.cancel, at: at(3))
        t.noteClipboard("x y z", at: at(3.9))
        t.key(cmdV(hs), at: at(4))
        XCTAssertEqual(t.valueChanged("x y z", at: at(4.1)), .paste)
    }

    func testOnePastePerDictationAndAwaitWindowEnds() {
        let t = fresh()
        t.dictation(.start, at: at(0)); t.dictation(.stop, at: at(5))
        t.noteClipboard("first dictation", at: at(7))
        t.key(cmdV(hs), at: at(7.05))
        XCTAssertEqual(t.valueChanged("first dictation", at: at(7.1)), .stt)
        t.noteClipboard("second thing", at: at(9))
        t.key(cmdV(hs), at: at(9.05))
        XCTAssertEqual(t.valueChanged("first dictationsecond thing", at: at(9.1)), .paste)

        let u = fresh()
        u.dictation(.start, at: at(0)); u.dictation(.stop, at: at(5))
        u.noteClipboard("too late", at: at(70)); u.key(cmdV(hs), at: at(70.05))
        XCTAssertEqual(u.valueChanged("too late", at: at(70.1)), .paste)
    }

    func testTypedThenDictatedKeepsBothEditable() {
        let t = fresh()
        var cur = ""
        for (n, ch) in "fix ".enumerated() { t.key(KeyInput(chars: String(ch)), at: at(Double(n) * 0.1)); cur.append(ch); t.valueChanged(cur, at: at(Double(n) * 0.1)) }
        t.dictation(.start, at: at(1)); t.dictation(.stop, at: at(6))
        t.noteClipboard("the login page please", at: at(8))
        t.key(cmdV(hs), at: at(8.05))
        XCTAssertEqual(t.valueChanged("fix the login page please", at: at(8.1)), .stt)
        XCTAssertEqual(t.prov.spans, [Span(.typed, "fix "), Span(.stt, "the login page please")])
        XCTAssertFalse(t.prov.hasLocked)
    }

    func testTerminalDictationJoinsSegmentAsSTT() {
        let t = fresh()
        var b = KeyLineBuffer()
        for ch in "run " { b.apply(.insert(String(ch), .typed)) }
        t.dictation(.start, at: at(0)); t.dictation(.stop, at: at(5))
        let text = "the tests and tell me what failed"
        t.noteClipboard(text, at: at(7)); t.key(cmdV(hs), at: at(7.02))
        XCTAssertTrue(t.lastPasteWasSTT)
        b.apply(KeyLineBuffer.classify(cmdV(hs), pasteText: text, pasteKind: t.lastPasteWasSTT ? .stt : .pasted))
        XCTAssertEqual(b.text, "run the tests and tell me what failed")
        XCTAssertEqual(b.prov.spans.map(\.kind), [.typed, .stt])
        XCTAssertEqual(TerminalReplacePlan(buffer: b, rewrite: "Run the tests and list the failures.").backspaces, 37)
    }

    func testTerminalHumanPasteStillStartsNewSegment() {
        let t = fresh()
        t.noteClipboard("old", at: at(-5))
        t.key(cmdV(.hardware), at: at(1))
        XCTAssertFalse(t.lastPasteWasSTT)
    }

    private func long(_ n: Int) -> String { String(String(repeating: "alpha beta gamma delta epsilon ", count: 200).prefix(n)) }
    private func typed(_ s: String, _ b: inout KeyLineBuffer) { for ch in s { b.apply(.insert(String(ch), .typed)) } }

    func testCollapseRuleMatchesMeasurement() {
        XCTAssertFalse(KeyLineBuffer.collapses(long(800)))
        XCTAssertTrue(KeyLineBuffer.collapses(long(801)))
        XCTAssertFalse(KeyLineBuffer.collapses("a\nb\nc"))
        XCTAssertTrue(KeyLineBuffer.collapses("a\nb\nc\nd"))
    }

    func testLongDictationAfterEnterIsKeptWhole() {
        var b = KeyLineBuffer()
        b.apply(.enter)
        b.apply(.insert(long(1090), .stt))
        XCTAssertEqual(b.text.count, 1090)
        XCTAssertEqual(b.prov.spans.map(\.kind), [.stt])
        XCTAssertEqual(b.blocks, [.init(start: 0, count: 1090)])
        XCTAssertEqual(b.displayCount, 1)
        let p = TerminalReplacePlan(buffer: b, rewrite: "Short rewrite.")
        XCTAssertEqual(p.rightPresses, 0)
        XCTAssertEqual(p.backspaces, 1090)
    }

    func testTypedAroundBlockNotAtLineStartUsesOneBackspacePerToken() {
        var b = KeyLineBuffer()
        b.restart()
        typed("run ", &b); b.apply(.insert(long(1000), .stt)); typed(" now", &b)
        XCTAssertEqual(b.text.count, 1008)
        XCTAssertEqual(b.prov.spans.map(\.kind), [.typed, .stt, .typed])
        let p = TerminalReplacePlan(buffer: b, rewrite: "x")
        XCTAssertEqual(p.backspaces, 9)
        XCTAssertEqual(p.rightPresses, 0)
    }

    func testBackspaceOverBlockRemovesItWhole() {
        var b = KeyLineBuffer()
        b.apply(.enter); typed("run ", &b); b.apply(.insert(long(900), .stt)); typed(" ok", &b)
        for _ in 0..<3 { b.apply(.backspace) }
        XCTAssertEqual(b.text.count, 904)
        b.apply(.backspace)
        XCTAssertEqual(b.text, "run ")
        XCTAssertEqual(b.blocks, [])
        typed("more", &b)
        XCTAssertEqual(b.text, "run more")
    }

    func testArrowOverBlockStartsNewSegment() {
        var b = KeyLineBuffer()
        b.apply(.enter); b.apply(.insert(long(900), .stt))
        b.apply(.left)
        XCTAssertEqual(b.text, ""); XCTAssertFalse(b.atLineStart)
        var c = KeyLineBuffer()
        c.apply(.enter); c.apply(.insert(long(900), .stt)); typed("ab", &c)
        c.apply(.left); c.apply(.left)
        XCTAssertEqual(c.cursor, 900)
        c.apply(.left)
        XCTAssertEqual(c.text, "")
    }

    func testShortDictationStaysInlineCharByChar() {
        var b = KeyLineBuffer()
        b.restart(); typed("fix ", &b)
        b.apply(.insert("the login page please", .stt))
        XCTAssertEqual(b.blocks, [])
        XCTAssertEqual(TerminalReplacePlan(buffer: b, rewrite: "Fix the login page.").backspaces, 25)
    }

    func testCtrlCSetsLineStartClickDoesNot() {
        var b = KeyLineBuffer()
        XCTAssertFalse(b.atLineStart)
        b.apply(.interrupt); XCTAssertTrue(b.atLineStart)
        typed("x", &b); XCTAssertTrue(b.atLineStart)
        b.apply(.unknown); XCTAssertFalse(b.atLineStart)
        b.apply(.enter); b.restart(); XCTAssertFalse(b.atLineStart)
    }

    func testConfigKeysDecode() throws {
        let j = #"{"dictationTapKeyCodes":[60],"dictationAwaitSec":90}"#
        let c = try JSONDecoder().decode(CaptureConfig.self, from: Data(j.utf8))
        XCTAssertEqual(c.dictationTapKeyCodes, [60])
        XCTAssertEqual(c.dictationAwaitSec, 90)
        XCTAssertEqual(c.dictationDoubleTap, 0.5)
    }
}
