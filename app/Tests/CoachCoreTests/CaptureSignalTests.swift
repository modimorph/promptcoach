import XCTest
@testable import CoachCore

final class CaptureSignalTests: XCTestCase {
    let t0 = Date(timeIntervalSince1970: 1_800_000_000)
    let wispr = KeyOrigin.synthetic(bundleID: "com.electron.wispr-flow.accessibility-mac-app")
    let transient = PasteboardChange(types: ["public.utf8-plain-text", "org.nspasteboard.TransientType"], text: nil)

    func fresh() -> InputTracker { let t = InputTracker(); t.focusChanged(to: "", at: t0); return t }
    func at(_ s: Double) -> Date { t0.addingTimeInterval(s) }

    func testWisprSyntheticCmdVIsSTT() {
        let t = fresh()
        t.voice(.holdStart, at: at(0)); t.voice(.holdEnd, at: at(2))
        t.noteClipboard(transient, at: at(2.5))
        t.key(KeyInput(chars: "v", keyCode: 9, command: true, origin: wispr), at: at(2.6))
        XCTAssertEqual(t.valueChanged("please fix the login bug today", at: at(2.7)), .stt)
        XCTAssertEqual(t.capture, Capture(text: "please fix the login bug today", source: "stt"))
    }

    func testTransientWriteWithoutKeyDuringVoiceIsSTT() {
        let t = fresh()
        t.voice(.holdStart, at: at(0)); t.voice(.holdEnd, at: at(1))
        t.noteClipboard(transient, at: at(1.5))
        XCTAssertEqual(t.valueChanged("dictated words here", at: at(1.6)), .stt)
    }

    func testHardwareLookingCmdVAfterTransientDuringVoiceIsSTT() {
        let t = fresh()
        t.voice(.holdStart, at: at(0)); t.voice(.holdEnd, at: at(1))
        t.noteClipboard(transient, at: at(1.2))
        t.key(KeyInput(chars: "v", command: true), at: at(1.3))
        XCTAssertEqual(t.valueChanged("hello from my voice", at: at(1.4)), .stt)
    }

    func testHumanCmdVOfCopiedTextIsPasteEvenDuringVoiceGrace() {
        let t = fresh()
        t.voice(.holdStart, at: at(0)); t.voice(.holdEnd, at: at(1))
        t.noteClipboard(PasteboardChange(types: ["public.utf8-plain-text"], text: "copied paragraph text"), at: at(1.5))
        t.key(KeyInput(chars: "v", command: true), at: at(2))
        XCTAssertEqual(t.valueChanged("copied paragraph text", at: at(2.1)), .paste)
        XCTAssertNil(t.capture)
    }

    func testTransientPasteWithoutVoiceIsPaste() {
        let t = fresh()
        t.noteClipboard(transient, at: at(0))
        t.key(KeyInput(chars: "v", command: true, origin: .synthetic(bundleID: "com.raycast.macos")), at: at(0.1))
        XCTAssertEqual(t.valueChanged("text from history", at: at(0.2)), .paste)
        XCTAssertNil(t.capture)
    }

    func testTransientWithoutKeyOrVoiceIsPaste() {
        let t = fresh()
        t.noteClipboard(transient, at: at(0))
        XCTAssertEqual(t.valueChanged("unknown insert", at: at(0.2)), .paste)
    }

    func testMenuPasteOfOldClipboardIsPaste() {
        let t = fresh()
        t.noteClipboard(PasteboardChange(types: ["public.utf8-plain-text"], text: "an old copied sentence"), at: at(0))
        XCTAssertEqual(t.valueChanged("an old copied sentence", at: at(300)), .paste)
    }

    func testMacDictationInsertDuringSessionIsSTT() {
        let t = fresh()
        var v = VoiceKeyInterpreter(config: CaptureConfig())
        var events: [VoiceEvent] = []
        events += v.voiceKey(isDown: true, at: at(0)); events += v.voiceKey(isDown: false, at: at(0.1))
        events += v.voiceKey(isDown: true, at: at(0.3)); events += v.voiceKey(isDown: false, at: at(0.4))
        XCTAssertTrue(events.contains(.sessionStart))
        for e in events { t.voice(e, at: at(0.4)) }
        XCTAssertEqual(t.valueChanged("write a note", at: at(20)), .stt)
        XCTAssertEqual(t.valueChanged("write a note to the team", at: at(25)), .stt)
        XCTAssertNotNil(t.capture)
    }

    func testUnexplainedInsertWithoutVoiceIsOther() {
        let t = fresh()
        XCTAssertEqual(t.valueChanged("dropped text", at: at(1)), .other)
        XCTAssertNil(t.capture)
    }

    func testInsertAfterGraceIsOther() {
        let t = fresh()
        t.voice(.holdStart, at: at(0)); t.voice(.holdEnd, at: at(1))
        XCTAssertEqual(t.valueChanged("late text", at: at(30)), .other)
    }

    func testMixedTypedAndDictatedFieldIsCapturedWhole() {
        let t = fresh()
        let end = typeString("fix ", into: t, from: at(0))
        t.voice(.holdStart, at: end.addingTimeInterval(0.2)); t.voice(.holdEnd, at: end.addingTimeInterval(2))
        t.noteClipboard(transient, at: end.addingTimeInterval(2.2))
        t.key(KeyInput(chars: "v", command: true, origin: wispr), at: end.addingTimeInterval(2.3))
        t.valueChanged("fix the login page", at: end.addingTimeInterval(2.4))
        _ = typeString(" now", into: t, from: end.addingTimeInterval(3))
        XCTAssertEqual(t.capture?.text, "fix the login page now")
        XCTAssertEqual(t.capture?.source, "stt")
        XCTAssertEqual(t.capture?.spans.spans, [Span(.typed, "fix "), Span(.stt, "the login page"), Span(.typed, " now")])
    }

    func testTypedPlusPastedChunkIsLocked() {
        let t = fresh()
        let end = typeString("summarise ", into: t, from: at(0))
        t.noteClipboard(PasteboardChange(types: ["public.utf8-plain-text"], text: "long report body"), at: end)
        t.key(KeyInput(chars: "v", command: true), at: end.addingTimeInterval(0.1))
        t.valueChanged("summarise long report body", at: end.addingTimeInterval(0.2))
        _ = typeString(" please", into: t, from: end.addingTimeInterval(1))
        XCTAssertEqual(t.capture?.spans.spans, [Span(.typed, "summarise "), Span(.pasted, "long report body"), Span(.typed, " please")])
        XCTAssertEqual(t.capture?.editableText, "summarise  please")
    }

    func testTypingClipboardWordStaysTyped() {
        let t = fresh()
        t.noteClipboard(PasteboardChange(types: ["public.utf8-plain-text"], text: "the"), at: at(0))
        for (i, c) in "the".enumerated() { t.key(KeyInput(chars: String(c)), at: at(1 + Double(i) * 0.03)) }
        XCTAssertEqual(t.valueChanged("the", at: at(1.2)), .typed)
    }

    func testTransientTypesSet() {
        XCTAssertTrue(PasteboardChange(types: ["org.nspasteboard.ConcealedType"], text: nil).isTransient)
        XCTAssertFalse(PasteboardChange(types: ["public.utf8-plain-text"], text: "x").isTransient)
    }

    func testFnHoldGivesHoldStartAndEnd() {
        var v = VoiceKeyInterpreter(config: CaptureConfig())
        XCTAssertEqual(v.voiceKey(isDown: true, at: at(0)), [.holdStart])
        XCTAssertEqual(v.voiceKey(isDown: false, at: at(2)), [.holdEnd])
    }

    func testFnAsModifierCancels() {
        var v = VoiceKeyInterpreter(config: CaptureConfig())
        _ = v.voiceKey(isDown: true, at: at(0))
        XCTAssertEqual(v.keyDown(keyCode: 123, at: at(0.1)), [.cancel])
        XCTAssertEqual(v.voiceKey(isDown: false, at: at(0.2)), [])
    }

    func testFnSpaceStartsHandsFreeAndFnTapEndsIt() {
        var v = VoiceKeyInterpreter(config: CaptureConfig())
        _ = v.voiceKey(isDown: true, at: at(0))
        XCTAssertEqual(v.keyDown(keyCode: 49, at: at(0.1)), [.sessionStart])
        XCTAssertEqual(v.voiceKey(isDown: false, at: at(0.3)), [])
        XCTAssertTrue(v.sessionOpen)
        _ = v.voiceKey(isDown: true, at: at(10))
        XCTAssertEqual(v.voiceKey(isDown: false, at: at(10.1)), [.sessionEnd])
    }

    func testEscEndsSession() {
        var v = VoiceKeyInterpreter(config: CaptureConfig())
        _ = v.voiceKey(isDown: true, at: at(0)); _ = v.voiceKey(isDown: false, at: at(0.1))
        _ = v.voiceKey(isDown: true, at: at(0.3)); _ = v.voiceKey(isDown: false, at: at(0.4))
        XCTAssertEqual(v.keyDown(keyCode: 53, at: at(5)), [.sessionEnd])
    }

    func testCaptureConfigLoadsFromCaptureKey() throws {
        let p = NSTemporaryDirectory() + "pc-capture-\(UUID().uuidString).json"
        try #"{"serverURL":"http://x","capture":{"voiceGraceSec":3,"sttBundleIDs":["a.b"]}}"#.write(toFile: p, atomically: true, encoding: .utf8)
        let c = CaptureConfig.load(path: p)
        XCTAssertEqual(c.voiceGraceSec, 3); XCTAssertEqual(c.sttBundleIDs, ["a.b"]); XCTAssertEqual(c.voiceKeyCodes, [63])
        XCTAssertEqual(CaptureConfig.load(path: "/nonexistent").voiceGraceSec, 10)
    }
}
