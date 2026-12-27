import XCTest
@testable import CoachCore

final class SelectionTests: XCTestCase {
    final class Upper: Rewriter, @unchecked Sendable {
        var calls: [(String, RewriteContext?)] = []
        var echo: String? = nil
        func rewrite(_ text: String, onPartial: (@Sendable (String) -> Void)?) async throws -> RewriteResult {
            try await rewrite(text, context: nil, onPartial: onPartial)
        }
        func rewrite(_ text: String, context: RewriteContext?, onPartial: (@Sendable (String) -> Void)?) async throws -> RewriteResult {
            calls.append((text, context))
            return RewriteResult(text: echo ?? text.uppercased(), latencyMs: 1, modelVersion: "m")
        }
    }
    func sub(_ s: String, _ r: Range<Int>) -> String { String(Array(s)[r]) }

    func testBalancedBracketsLocked() {
        let s = "see [Pasted text #22] and [Image #24] ok"
        XCTAssertEqual(BracketLock.ranges(s).map { sub(s, $0) }, ["[Pasted text #22]", "[Image #24]"])
    }

    func testNestedBracketsLockOuterPair() {
        let s = "a [x [y] z] b"
        XCTAssertEqual(BracketLock.ranges(s).map { sub(s, $0) }, ["[x [y] z]"])
    }

    func testUnbalancedOpenLocksToEndOfToken() {
        let s = "fix [broken thing and [link] now"
        XCTAssertEqual(BracketLock.ranges(s).map { sub(s, $0) }, ["[broken", "[link]"])
        let t = "end with [tail"
        XCTAssertEqual(BracketLock.ranges(t).map { sub(t, $0) }, ["[tail"])
    }

    func testStrayCloseLocksFromTokenStart() {
        let s = "list item1] and more"
        XCTAssertEqual(BracketLock.ranges(s).map { sub(s, $0) }, ["item1]"])
    }

    func testNoBrackets() { XCTAssertEqual(BracketLock.ranges("plain text"), []) }

    func testLockingBracketsKeepsPastedKind() {
        let p = Provenance([Span(.typed, "pls see [Image #1] "), Span(.pasted, "[log]")]).lockingBrackets()
        XCTAssertEqual(p.spans.map(\.kind), [.typed, .bracket, .typed, .pasted])
        XCTAssertEqual(p.spans.map(\.text), ["pls see ", "[Image #1]", " ", "[log]"])
    }

    func testWholeFieldRewriteKeepsBracketsByteIdentical() async throws {
        let r = Upper()
        let p = Provenance([Span(.typed, "pls look at [Pasted text #22 +4 lines] and fix the bug [Image #24] thx")])
        let out = try await SpanRewriter(base: r).rewrite(p, onPartial: nil)
        XCTAssertEqual(out.result.text, "PLS LOOK AT [Pasted text #22 +4 lines] AND FIX THE BUG [Image #24] thx")
        XCTAssertEqual(r.calls.map(\.0), ["pls look at", "and fix the bug"])
        XCTAssertTrue(out.plan.lockedIntact(in: out.result.text))
        XCTAssertEqual(out.spans.spans.filter { $0.kind == .bracket }.map(\.text), ["[Pasted text #22 +4 lines]", "[Image #24]"])
        XCTAssertEqual(out.plan.lockedTexts.filter { $0.contains("[") }, ["[Pasted text #22 +4 lines]", "[Image #24]"])
    }

    func testUnbalancedBracketIsLockedInRewrite() async throws {
        let r = Upper()
        let out = try await SpanRewriter(base: r).rewrite(Provenance([Span(.typed, "check the [draft file please now")]), onPartial: nil)
        XCTAssertEqual(out.result.text, "CHECK THE [draft FILE PLEASE NOW")
    }

    func testOnlyBracketsIsNoChangeNotAnError() async throws {
        let r = Upper()
        let out = try await SpanRewriter(base: r).rewrite(Provenance([Span(.typed, "[Image #3]")]), onPartial: nil)
        XCTAssertEqual(out.result.text, "[Image #3]"); XCTAssertTrue(r.calls.isEmpty)
    }

    func testModelEchoingLockedTextIsRefused() async throws {
        let r = Upper(); r.echo = "pls look at [Pasted text #22 +4 lines] dup"
        let out = try await SpanRewriter(base: r).rewrite(Provenance([Span(.typed, "pls look at [Pasted text #22 +4 lines] and fix the bug")]), onPartial: nil)

        XCTAssertTrue(out.result.text.contains("[Pasted text #22 +4 lines]"))
        XCTAssertEqual(out.result.text.components(separatedBy: "[Pasted text #22 +4 lines]").count, 2)
    }

    func testAXSelectionWithBracketsRewritesOnlyTheSelection() async throws {
        let value = "Hello team. Can we also have the tool redo wording [Image #2] the text I chose? Thanks."
        let ns = value as NSString
        let range = ns.range(of: "we also have the tool redo wording [Image #2] the text I chose")
        let field = FieldSnapshot(fieldID: 7, bundleID: "com.apple.TextEdit", role: "AXTextArea", text: value,
                                  range: NSRange(location: 0, length: ns.length), source: "typed", capturable: true)
        let req = try XCTUnwrap(SelectionRequest.ax(field: field, value: value, range: range, prov: Provenance(locked: value), trigger: "selection"))
        XCTAssertEqual(req.snapshot.text, "we also have the tool redo wording [Image #2] the text I chose")
        XCTAssertEqual(req.context.before, "Hello team. Can ")
        let r = Upper()

        let out = try await SpanRewriter(base: r).rewrite(req.snapshot.spans, outer: req.context, unlockOther: true, onPartial: nil)
        XCTAssertEqual(out.result.text, "WE ALSO HAVE THE TOOL REDO WORDING [Image #2] THE TEXT I CHOSE")
        XCTAssertEqual(r.calls.first?.1?.before, "Hello team. Can ")

        let f = FakeField(value); f.sel = range
        let env = FakeEnv(f)
        let w = await ReplaceEngine(config: CaptureConfig()).replace(req.snapshot, with: out.result.text, in: f, env: env)
        XCTAssertEqual(w, .written(.axSelectedText))
        XCTAssertEqual(f.value, "Hello team. Can WE ALSO HAVE THE TOOL REDO WORDING [Image #2] THE TEXT I CHOSE? Thanks.")
    }

    func testAXSelectionKeepsPastedSpanLocked() async throws {
        let value = "intro fix this pasted-log-line now please"
        let prov = Provenance([Span(.typed, "intro fix this "), Span(.pasted, "pasted-log-line"), Span(.typed, " now please")])
        let field = FieldSnapshot(fieldID: 1, bundleID: "b", role: "AXTextField", text: value, range: NSRange(location: 0, length: 40),
                                  source: "typed", capturable: true, spans: prov)
        let req = try XCTUnwrap(SelectionRequest.ax(field: field, value: value, range: (value as NSString).range(of: "fix this pasted-log-line now please"), prov: prov, trigger: "selection"))
        XCTAssertEqual(req.snapshot.spans.spans.map(\.kind), [.typed, .pasted, .typed])
        let out = try await SpanRewriter(base: Upper()).rewrite(req.snapshot.spans, outer: req.context, unlockOther: true, onPartial: nil)
        XCTAssertEqual(out.result.text, "FIX THIS pasted-log-line NOW PLEASE")
    }

    func testAXSelectionMovedTextIsNotWritten() async {
        let value = "one two three four"
        let range = (value as NSString).range(of: "two three")
        let field = FieldSnapshot(fieldID: 1, bundleID: "b", role: "AXTextField", text: value, range: NSRange(location: 0, length: 18), source: "typed", capturable: true)
        let req = SelectionRequest.ax(field: field, value: value, range: range, prov: Provenance(locked: value), trigger: "selection")!
        XCTAssertTrue(req.stillValid(fieldText: value)); XCTAssertFalse(req.stillValid(fieldText: value + " x"))
        let f = FakeField("zero one two three two three four")
        f.sel = NSRange(location: 0, length: 0)
        let w = await ReplaceEngine(config: CaptureConfig()).replace(req.snapshot, with: "TWO THREE", in: f, env: FakeEnv(f))
        XCTAssertEqual(w, .failed(.textChanged))
    }

    func testOmniboxAutocompleteTailIsNotASelection() {
        var g = SelectionGestures()
        g.key(KeyInput(chars: "a", keyCode: 0))
        XCTAssertFalse(g.lastWasSelect)
        g.key(KeyInput(chars: "", keyCode: 123, shift: true))
        XCTAssertTrue(g.lastWasSelect)
        g.key(KeyInput(chars: "c", keyCode: 8, command: true))
        XCTAssertTrue(g.lastWasSelect)
        g.key(KeyInput(chars: "x", keyCode: 7)); XCTAssertFalse(g.lastWasSelect)
        g.mouseSelect(); XCTAssertTrue(g.lastWasSelect)
        g.mouseClick(); XCTAssertFalse(g.lastWasSelect)
        g.key(KeyInput(chars: "a", keyCode: 0, command: true)); XCTAssertTrue(g.lastWasSelect)
    }

    func testHoldFiresOnceAfterOneSecondStill() {
        var h = SelectionHold(holdMs: 1000)
        let t = Date(timeIntervalSince1970: 0)
        let k = SelectionKey(fieldID: 1, location: 2, length: 5, text: "hello")
        XCTAssertFalse(h.observe(k, at: t))
        XCTAssertFalse(h.observe(k, at: t.addingTimeInterval(0.9)))
        XCTAssertTrue(h.observe(k, at: t.addingTimeInterval(1.0)))
        XCTAssertFalse(h.observe(k, at: t.addingTimeInterval(2.0)))
        var k2 = k; k2.length = 6; k2.text = "hello!"
        XCTAssertFalse(h.observe(k2, at: t.addingTimeInterval(2.1)))
        XCTAssertTrue(h.observe(k2, at: t.addingTimeInterval(3.2)))
        XCTAssertFalse(h.observe(nil, at: t.addingTimeInterval(3.3)))
        XCTAssertFalse(h.pending)
    }

    func testSelectionConfigEligibilityAndDecode() throws {
        let c = SelectionConfig()
        XCTAssertTrue(c.eligible("re writing")); XCTAssertFalse(c.eligible("word")); XCTAssertFalse(c.eligible("a b"))
        let d = try JSONDecoder().decode(CoachConfig.self, from: Data(#"{"selection":{"mode":"hotkey","holdMs":1500}}"#.utf8))
        XCTAssertEqual(d.selection.mode, .hotkey); XCTAssertEqual(d.selection.holdMs, 1500); XCTAssertTrue(d.selection.autoRewrite)
        XCTAssertEqual(CoachConfig().selection.mode, .auto)
    }

    private func typed(_ s: String) -> KeyLineBuffer {
        var b = KeyLineBuffer(); b.apply(.enter)
        for ch in s { b.apply(ch == "\n" ? .newline : .insert(String(ch), .typed)) }
        return b
    }

    func testTerminalMatchUniqueAndWhitespaceTolerant() {
        let seg = "Can we also have the tool redo wording the text I chose"
        let r = TerminalSelectionMatch.locate("we also have the tool redo wording", in: seg)
        XCTAssertEqual(r.map { sub(seg, $0) }, "we also have the tool redo wording")

        XCTAssertEqual(TerminalSelectionMatch.locate("have the tool\n  redo wording", in: seg).map { sub(seg, $0) }, "have the tool redo wording")
        XCTAssertNil(TerminalSelectionMatch.locate("the", in: "the cat and the dog"))
        XCTAssertNil(TerminalSelectionMatch.locate("Claude Code v2.1.32", in: seg))
        XCTAssertEqual(TerminalSelectionMatch.locate("❯ Can we also", in: seg).map { sub(seg, $0) }, "Can we also")
    }

    func testTerminalPlanSingleLineMatchesTmuxMeasurement() {

        let b = typed("Can we also have the tool redo wording the text I chose")
        let r = TerminalSelectionMatch.locate("we also have the tool redo wording", in: b.text)!
        let p = TerminalSelectionPlan(buffer: b, range: r, rewrite: "could the tool also fix this part")!
        XCTAssertEqual(p.lefts, 17); XCTAssertEqual(p.rights, 0); XCTAssertEqual(p.backspaces, 34)
        XCTAssertEqual(p.text, "could the tool also fix this part")
    }

    func testTerminalPlanAcrossNewline() {

        let b = typed("line one alpha\nline two beta\nline three gamma")
        let r = TerminalSelectionMatch.locate("alpha\nline two", in: b.text)!
        let p = TerminalSelectionPlan(buffer: b, range: r, rewrite: "ALPHA\nTWO")!
        XCTAssertEqual(p.lefts, 22); XCTAssertEqual(p.backspaces, 14); XCTAssertEqual(p.text, "ALPHA\nTWO")
        let q = TerminalSelectionPlan(buffer: typed("one two three"), range: 4..<7, rewrite: "2\n2")!
        XCTAssertEqual(q.text, "2 2")
    }

    func testTerminalPlanCaretBeforeSelectionUsesRight() {
        var b = typed("alpha beta gamma")
        for _ in 0..<12 { b.apply(.left) }
        let p = TerminalSelectionPlan(buffer: b, range: 6..<10, rewrite: "BETA")!
        XCTAssertEqual(p.rights, 6); XCTAssertEqual(p.lefts, 0); XCTAssertEqual(p.backspaces, 4)
    }

    func testTerminalPlanRefusesCollapsedBlock() {
        var b = KeyLineBuffer(); b.apply(.enter)
        for ch in "say " { b.apply(.insert(String(ch), .typed)) }
        b.apply(.insert(String(repeating: "x", count: 900), .stt))
        for ch in " then stop" { b.apply(.insert(String(ch), .typed)) }
        XCTAssertNil(TerminalSelectionPlan(buffer: b, range: 0..<3, rewrite: "SAY"))
        XCTAssertNotNil(TerminalSelectionPlan(buffer: b, range: (b.prov.count - 4)..<b.prov.count, rewrite: "STOP"))
    }

    func testTerminalRequestCopyOnlyWhenNotInInput() {
        let b = typed("fix the render queue now")
        let f = FieldSnapshot(fieldID: 3, bundleID: "com.stablyai.orca", role: "terminal", text: b.text, range: NSRange(location: 0, length: 24),
                              source: "typed", capturable: true, spans: b.prov, keystroke: true)
        let sel = "see [Pasted text #2 +9 lines] above"
        let req = SelectionRequest.terminal(field: f, buffer: b, selected: sel, range: TerminalSelectionMatch.locate(sel, in: b.text), copyReason: nil, trigger: "selection_hotkey")
        XCTAssertTrue(req.copyOnly); XCTAssertEqual(req.snapshot.text, sel)
        let ok = SelectionRequest.terminal(field: f, buffer: b, selected: "render queue", range: TerminalSelectionMatch.locate("render queue", in: b.text), copyReason: nil, trigger: "selection")
        XCTAssertFalse(ok.copyOnly); XCTAssertEqual(ok.snapshot.text, "render queue"); XCTAssertEqual(ok.generation, b.generation)
        XCTAssertEqual(ok.context, RewriteContext(before: "fix the ", after: " now"))
    }

    func testGeometryNearCaret() {
        let caret = CGRect(x: 100, y: 800, width: 8, height: 17)
        let seg = "short prompt"
        XCTAssertTrue(TerminalSelectionGeometry.nearCaret(down: CGPoint(x: 20, y: 805), up: CGPoint(x: 90, y: 806), caret: caret, segment: seg, cursor: 12))
        XCTAssertFalse(TerminalSelectionGeometry.nearCaret(down: CGPoint(x: 20, y: 300), up: CGPoint(x: 90, y: 300), caret: caret, segment: seg, cursor: 12))
        XCTAssertTrue(TerminalSelectionGeometry.nearCaret(down: .zero, up: .zero, caret: .zero, segment: seg, cursor: 0))
    }

    func testClaudeCodeTokensMeasuredSet() {
        let s = "a [Image #24] b [Pasted text #3 +2 lines] c [...Truncated text #2 +5 lines...] d [link] [Image 24] [image #2]"
        XCTAssertEqual(ClaudeCodeTokens.ranges(in: s).map { sub(s, $0) }, ["[Image #24]", "[Pasted text #3 +2 lines]", "[...Truncated text #2 +5 lines...]"])
    }

    func testPlansRefuseToCrossAClaudeCodeToken() {

        let b = typed("please read [Image #24] and fix the layout bug now")
        let r = TerminalSelectionMatch.locate("read [Image #24] and fix the layout", in: b.text)!
        XCTAssertNil(TerminalSelectionPlan(buffer: b, range: r, rewrite: "x"))
        let r2 = TerminalSelectionMatch.locate("layout bug", in: b.text)!
        XCTAssertNotNil(TerminalSelectionPlan(buffer: b, range: r2, rewrite: "x"))
        XCTAssertNotNil(TerminalSelectionPlan(buffer: typed("fix the [link] text now"), range: 4..<14, rewrite: "x"))
        XCTAssertTrue(TerminalReplacePlan(buffer: b, rewrite: "x").safe)
        var mid = KeyLineBuffer(); for ch in "see [Image #2] now" { mid.apply(.insert(String(ch), .typed)) }
        XCTAssertFalse(TerminalReplacePlan(buffer: mid, rewrite: "x").safe)
    }

    func testBufferRestartsWhenAKeyCrossesAToken() {
        var b = typed("see [Image #2]")
        let g = b.generation
        b.apply(.backspace)
        XCTAssertEqual(b.text, ""); XCTAssertGreaterThan(b.generation, g)
        var c = typed("x [Image #2] y")
        c.apply(.left); c.apply(.left); XCTAssertEqual(c.cursor, 12)
        c.apply(.left); XCTAssertEqual(c.text, "")
    }

    func testLockedTextRanges() {
        let r = LockedText.ranges(of: ["[Image #2]", " [Image #2] "], in: "a [Image #2] b [Image #2]")
        XCTAssertEqual(r, [NSRange(location: 2, length: 10), NSRange(location: 15, length: 10)])
    }
}
