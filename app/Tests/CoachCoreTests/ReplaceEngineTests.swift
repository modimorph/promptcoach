import XCTest
@testable import CoachCore

final class FakeField: TextFieldAccess {
    let bundleID: String
    let isWebContent: Bool
    var value: String?
    var sel = NSRange(location: 0, length: 0)
    var axSelectionWorks = true
    var axSelectedTextWorks = true
    var axSelectedTextLies = false
    var axValueWorks = true
    var keysWork = true
    var autocompleteTail: String? = nil
    var mangle = false

    init(_ value: String, bundle: String = "com.apple.TextEdit", web: Bool = false) {
        self.value = value; bundleID = bundle; isWebContent = web
        sel = NSRange(location: (value as NSString).length, length: 0)
    }
    func readValue() -> String? { value }
    func readSelectedRange() -> NSRange? { value == nil ? nil : sel }
    func setSelectedRange(_ r: NSRange) -> Bool { guard axSelectionWorks else { return false }; sel = r; return true }
    func setSelectedText(_ s: String) -> Bool {
        if axSelectedTextLies { return true }
        guard axSelectedTextWorks else { return false }
        insert(s); return true
    }
    func setValue(_ s: String) -> Bool { guard axValueWorks else { return false }; value = s; return true }
    func isSame(as other: TextFieldAccess) -> Bool { other === self }

    func insert(_ s: String) {
        let ns = (value ?? "") as NSString
        let text = mangle ? s.uppercased() : s
        value = ns.replacingCharacters(in: sel, with: text)
        sel = NSRange(location: sel.location + (text as NSString).length, length: 0)
        if let tail = autocompleteTail {
            let base = value! as NSString
            value = (base as String) + tail
            sel = NSRange(location: base.length, length: (tail as NSString).length)
        }
    }
}

final class FakeEnv: WriteEnvironment {
    var focused: FakeField?
    var clipboard = "user clip"
    var saved: String?
    var log: [String] = []
    init(_ f: FakeField?) { focused = f }
    func focusedField() -> TextFieldAccess? { focused }
    func sendSelectAll() {
        log.append("cmdA"); guard let f = focused, f.keysWork else { return }
        f.sel = NSRange(location: 0, length: ((f.value ?? "") as NSString).length)
    }
    func sendShiftLeft(_ count: Int) {
        log.append("shiftLeft\(count)"); guard let f = focused, f.keysWork else { return }
        let n = min(count, f.sel.location)
        f.sel = NSRange(location: f.sel.location - n, length: f.sel.length + n)
    }
    func sendPaste() { log.append("cmdV"); guard let f = focused, f.keysWork else { return }; f.insert(clipboard) }
    func setClipboard(_ text: String) { saved = clipboard; clipboard = text; log.append("clip") }
    func restoreClipboard() { if let s = saved { clipboard = s }; log.append("restore") }
    func pause(ms: Int) async {}
}

final class ReplaceEngineTests: XCTestCase {
    let engine = ReplaceEngine(config: CaptureConfig())

    func snap(_ f: FakeField, _ text: String? = nil, range: NSRange? = nil) -> FieldSnapshot {
        let t = text ?? f.value!
        return FieldSnapshot(fieldID: 1, bundleID: f.bundleID, role: "AXTextArea", text: t,
                             range: range ?? NSRange(location: 0, length: (t as NSString).length), source: "typed", capturable: true)
    }

    func testNativeUsesAXSelectedText() async {
        let f = FakeField("helo wrold how r u"); let env = FakeEnv(f)
        let out = await engine.replace(snap(f), with: "Hello world, how are you?", in: f, env: env)
        XCTAssertEqual(out, .written(.axSelectedText))
        XCTAssertEqual(f.value, "Hello world, how are you?")
        XCTAssertEqual(env.log, [])
        XCTAssertEqual(env.clipboard, "user clip")
    }

    func testReplacesOnlyTheRange() async {
        let f = FakeField("Dear team,\npls fix bug\nThanks"); let env = FakeEnv(f)
        let r = NSRange(location: 11, length: 11)
        let out = await engine.replace(snap(f, "pls fix bug", range: r), with: "Please fix the bug.", in: f, env: env)
        XCTAssertEqual(out, .written(.axSelectedText))
        XCTAssertEqual(f.value, "Dear team,\nPlease fix the bug.\nThanks")
    }

    func testLatePasteGetsNoSecondMethod() async {
        let f = FakeField("pls check", bundle: "com.google.Chrome"); f.keysWork = false; let env = FakeEnv(f)
        let out = await engine.replace(snap(f), with: "Please check.", in: f, env: env)
        XCTAssertEqual(out, .failed(.noMethod))
        XCTAssertEqual(f.value, "pls check")
        XCTAssertEqual(env.log, ["cmdA", "clip", "cmdV", "restore"])
    }

    func testSplicedTextKeepsPastedSpan() async {
        let f = FakeField("pls fix LOG 42  x and why"); let env = FakeEnv(f)
        let out = await engine.replace(snap(f), with: "Please fix LOG 42  x and explain why.", in: f, env: env)
        XCTAssertEqual(out, .written(.axSelectedText))
        XCTAssertTrue(f.value!.contains("LOG 42  x"))
    }

    func testFallsBackToAXValue() async {
        let f = FakeField("pls fix"); f.axSelectedTextWorks = false; let env = FakeEnv(f)
        let out = await engine.replace(snap(f), with: "Please fix.", in: f, env: env)
        XCTAssertEqual(out, .written(.axValue)); XCTAssertEqual(f.value, "Please fix.")
    }

    func testWebContentUsesKeysAndRestoresClipboard() async {
        let f = FakeField("pls check build", bundle: "com.tinyspeck.slackmacgap", web: true); let env = FakeEnv(f)
        let out = await engine.replace(snap(f), with: "Please check the build.", in: f, env: env)
        XCTAssertEqual(out, .written(.keysClipboard))
        XCTAssertEqual(f.value, "Please check the build.")
        XCTAssertEqual(env.log, ["cmdA", "clip", "cmdV", "restore"])
        XCTAssertEqual(env.clipboard, "user clip")
    }

    func testWebContentNeverUsesAXValue() {
        let f = FakeField("x", web: true)
        XCTAssertFalse(engine.order(for: f).contains(.axValue))
    }

    func testWebFieldThatIgnoresEverythingFailsCleanly() async {
        let f = FakeField("pls check", web: true); f.keysWork = false; f.axSelectedTextLies = true; let env = FakeEnv(f)
        let out = await engine.replace(snap(f), with: "Please check.", in: f, env: env)
        XCTAssertEqual(out, .failed(.noMethod)); XCTAssertEqual(f.value, "pls check")
        XCTAssertEqual(env.clipboard, "user clip")
    }

    func testShiftLeftSelectionForPartialSpan() async {
        let f = FakeField("Hi Ana, pls send report", web: true); f.axSelectionWorks = false; let env = FakeEnv(f)
        let r = NSRange(location: 8, length: 15)
        let out = await engine.replace(snap(f, "pls send report", range: r), with: "please send the report", in: f, env: env)
        XCTAssertEqual(out, .written(.keysClipboard))
        XCTAssertEqual(f.value, "Hi Ana, please send the report")
        XCTAssertTrue(env.log.contains("shiftLeft15"))
    }

    func testOmniboxWithAutocompleteTail() async {
        let f = FakeField("best pizza neer me", bundle: "com.google.Chrome"); f.autocompleteTail = "nu"; let env = FakeEnv(f)
        let out = await engine.replace(snap(f), with: "best pizza near me", in: f, env: env)
        XCTAssertEqual(out, .written(.keysClipboard))
        XCTAssertEqual(f.value, "best pizza near menu")
    }

    func testOmniboxCaptureWithTailAtApprove() async {
        let f = FakeField("weather istanbul tmrw"); let env = FakeEnv(f)
        let f2 = FakeField("weather istanbul tmrw", bundle: "com.google.Chrome"); env.focused = f2
        f2.value = "weather istanbul tmrw forecast"; f2.sel = NSRange(location: 21, length: 9)
        _ = f
        let out = await engine.replace(snap(f2, "weather istanbul tmrw"), with: "weather Istanbul tomorrow", in: f2, env: env)
        XCTAssertEqual(out, .written(.keysClipboard))
        XCTAssertEqual(f2.value, "weather Istanbul tomorrow")
        XCTAssertEqual(env.log.first, "cmdA")
    }

    func testFocusMovedWritesNothing() async {
        let f = FakeField("pls fix"); let other = FakeField("other field text"); let env = FakeEnv(other)
        let out = await engine.replace(snap(f), with: "Please fix.", in: f, env: env)
        XCTAssertEqual(out, .failed(.focusMoved))
        XCTAssertEqual(f.value, "pls fix"); XCTAssertEqual(other.value, "other field text"); XCTAssertEqual(env.log, [])
    }

    func testNoFocusWritesNothing() async {
        let f = FakeField("pls fix"); let env = FakeEnv(nil)
        let o = await engine.replace(snap(f), with: "x", in: f, env: env); XCTAssertEqual(o, .failed(.focusMoved))
    }

    func testTextChanged() async {
        let f = FakeField("something else now"); let env = FakeEnv(f)
        let o = await engine.replace(snap(f, "pls fix"), with: "Please fix.", in: f, env: env); XCTAssertEqual(o, .failed(.textChanged))
        XCTAssertEqual(f.value, "something else now")
    }

    func testAmbiguousTextRefused() async {
        let f = FakeField("go go"); let env = FakeEnv(f)
        let out = await engine.replace(snap(f, "go", range: NSRange(location: 1, length: 2)), with: "Go", in: f, env: env)
        XCTAssertEqual(out, .failed(.textChanged))
    }

    func testRangeRelocated() async {
        let f = FakeField("Hi! pls fix"); let env = FakeEnv(f)
        let out = await engine.replace(snap(f, "pls fix", range: NSRange(location: 0, length: 7)), with: "Please fix.", in: f, env: env)
        XCTAssertEqual(out, .written(.axSelectedText)); XCTAssertEqual(f.value, "Hi! Please fix.")
    }

    func testWrongResultStops() async {
        let f = FakeField("pls fix", web: true); f.mangle = true; let env = FakeEnv(f)
        let out = await engine.replace(snap(f), with: "Please fix.", in: f, env: env)
        XCTAssertEqual(out, .failed(.verifyFailed))
        XCTAssertEqual(env.log.filter { $0 == "cmdV" }.count, 1)
    }

    func testUnreadableAndNotCapturable() async {
        let f = FakeField("x"); f.value = nil; let env = FakeEnv(f)
        let o1 = await engine.replace(snap(f, "x"), with: "y", in: f, env: env); XCTAssertEqual(o1, .failed(.unreadable))
        var s = snap(FakeField("pls")); s.capturable = false
        let g = FakeField("pls")
        let o2 = await engine.replace(s, with: "Please", in: g, env: FakeEnv(g)); XCTAssertEqual(o2, .failed(.notCapturable))
    }

    func testWatchEmitsOnlyForWatchedFieldChanges() {
        var w = FieldWatch()
        let a = FieldSnapshot(fieldID: 1, bundleID: "b", role: "r", text: "pls fix", range: NSRange(location: 0, length: 7), source: "typed", capturable: true)
        w.begin(a)
        XCTAssertNil(w.observe(a))
        var b = a; b.text = "pls fix the bug"; b.range.length = 15
        XCTAssertEqual(w.observe(b), b)
        XCTAssertNil(w.observe(b))
        var other = b; other.fieldID = 2; other.text = "elsewhere"
        XCTAssertNil(w.observe(other))
        XCTAssertEqual(w.approveTarget, b)
        var tainted = b; tainted.capturable = false
        XCTAssertEqual(w.observe(tainted)?.capturable, false)
        w.end(); XCTAssertNil(w.approveTarget)
    }

    func testApproveUsesCurrentText() async {
        let f = FakeField("pls fix"); let env = FakeEnv(f)
        var w = FieldWatch(); w.begin(snap(f))
        f.value = "pls fix the login"; f.sel = NSRange(location: 17, length: 0)
        _ = w.observe(snap(f))
        let out = await engine.replace(w.approveTarget!, with: "Please fix the login.", in: f, env: env)
        XCTAssertEqual(out, .written(.axSelectedText)); XCTAssertEqual(f.value, "Please fix the login.")
    }

    func testPollGateSkipsWhileReadInFlight() {
        var g = PollGate(); let t = Date(timeIntervalSince1970: 0)
        XCTAssertTrue(g.begin(at: t))
        XCTAssertFalse(g.begin(at: t.addingTimeInterval(0.15)))
        XCTAssertEqual(g.end(at: t.addingTimeInterval(0.3)), 0.3, accuracy: 1e-6)
        XCTAssertEqual(g.slowReads, 1)
        XCTAssertTrue(g.begin(at: t.addingTimeInterval(0.45)))
        XCTAssertTrue(g.begin(at: t.addingTimeInterval(3)))
    }
}
