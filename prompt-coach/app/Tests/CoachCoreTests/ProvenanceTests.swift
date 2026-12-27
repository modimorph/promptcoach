import XCTest
@testable import CoachCore

final class ProvenanceTests: XCTestCase {
    let t0 = Date(timeIntervalSince1970: 1_800_000_000)

    private func paste(_ s: String, into t: InputTracker, at now: Date) {
        t.noteClipboard(PasteboardChange(types: ["public.utf8-plain-text"], text: s), at: now)
        t.key(KeyInput(chars: "v", command: true), at: now.addingTimeInterval(0.05))
        t.valueChanged(t.text + s, at: now.addingTimeInterval(0.1))
    }

    func testTypePasteTypeKeepsThreeSpans() {
        let t = InputTracker(); t.focusChanged(to: "", at: t0)
        var n = typeString("pls fix ", into: t, from: t0)
        paste("ERROR 42 at line 7", into: t, at: n.addingTimeInterval(0.5))
        n = typeString(" and explain wy", into: t, from: n.addingTimeInterval(2))
        XCTAssertEqual(t.prov.spans, [Span(.typed, "pls fix "), Span(.pasted, "ERROR 42 at line 7"), Span(.typed, " and explain wy")])
        XCTAssertEqual(t.prov.text, t.text)
    }

    func testTypedCharsAndPasteInOnePollLockOnlyTheClipboardText() {
        let t = InputTracker(); t.focusChanged(to: "", at: t0)
        var n = typeString("pls check this err", into: t, from: t0)
        for ch in "or " { n = n.addingTimeInterval(0.03); t.key(KeyInput(chars: String(ch)), at: n) }
        t.noteClipboard(PasteboardChange(types: ["public.utf8-plain-text"], text: "TypeError: x"), at: n)
        t.key(KeyInput(chars: "v", command: true), at: n.addingTimeInterval(0.02))
        t.valueChanged("pls check this error TypeError: x", at: n.addingTimeInterval(0.05))
        XCTAssertEqual(t.prov.spans, [Span(.typed, "pls check this error "), Span(.pasted, "TypeError: x")])
    }

    func testReturnInTextAreaIsTyped() {
        let t = InputTracker(); t.focusChanged(to: "", at: t0)
        let n = typeString("first line", into: t, from: t0)
        t.key(KeyInput(chars: "\r", keyCode: 36, shift: true), at: n.addingTimeInterval(0.1))
        t.valueChanged("first line\n", at: n.addingTimeInterval(0.12))
        XCTAssertEqual(t.prov.spans, [Span(.typed, "first line\n")])
    }

    func testBackspaceAcrossBoundaryShrinksPasteKeepsRestLocked() {
        var p = Provenance([Span(.typed, "ab "), Span(.pasted, "XYZ"), Span(.typed, " cd")])
        p.replace(4..<7, with: "", kind: .typed)
        XCTAssertEqual(p.spans, [Span(.typed, "ab "), Span(.pasted, "X"), Span(.typed, "cd")])
    }

    func testBackspaceDeletesWholePaste() {
        var p = Provenance([Span(.typed, "ab "), Span(.pasted, "XYZ")])
        p.replace(3..<6, with: "", kind: .typed)
        XCTAssertEqual(p.spans, [Span(.typed, "ab ")])
    }

    func testEditInsidePastedSpanSplitsIt() {
        let t = InputTracker(); t.focusChanged(to: "", at: t0)
        paste("hello world", into: t, at: t0)
        t.key(KeyInput(chars: "X"), at: t0.addingTimeInterval(1))
        t.valueChanged("hello Xworld", at: t0.addingTimeInterval(1.01))
        XCTAssertEqual(t.prov.spans, [Span(.pasted, "hello "), Span(.typed, "X"), Span(.pasted, "world")])
    }

    func testSTTInsertBetweenTypedText() {
        var p = Provenance([Span(.typed, "fix  now")])
        p.replace(4..<4, with: "the login page", kind: .stt)
        XCTAssertEqual(p.spans, [Span(.typed, "fix "), Span(.stt, "the login page"), Span(.typed, " now")])
        XCTAssertTrue(p.hasSTT)
    }

    func testPreExistingTextIsLockedOther() {
        let t = InputTracker(); t.focusChanged(to: "old draft", at: t0)
        XCTAssertEqual(t.prov.spans, [Span(.other, "old draft")])
        XCTAssertNil(t.capture)
        _ = typeString(" new words here", into: t, from: t0)
        XCTAssertEqual(t.capture?.editableText, " new words here")
    }

    func testLogSpansUseCodePointOffsets() {
        let p = Provenance([Span(.typed, "é👍 a"), Span(.pasted, "b")])
        XCTAssertEqual(p.logSpans, [LoggedSpan(kind: "typed", start: 0, end: 4), LoggedSpan(kind: "pasted", start: 4, end: 5)])
    }

    func testPlanSplicesOnlyEditableAndKeepsLockedBytes() {
        let p = Provenance([Span(.typed, "pls fix "), Span(.pasted, "ERROR 42  at line 7\n"), Span(.typed, " and explain wy ")])
        var plan = RewritePlan(p)
        XCTAssertEqual(plan.targets, [0, 2])
        XCTAssertEqual(plan.core(2), "and explain wy")
        plan.setRewrite(0, "Please fix")
        plan.setRewrite(2, "and explain why.")
        let out = plan.spliced()
        XCTAssertEqual(out, "Please fix ERROR 42  at line 7\n and explain why. ")
        XCTAssertTrue(plan.lockedIntact(in: out))
        XCTAssertFalse(plan.lockedIntact(in: out.replacingOccurrences(of: "42  at", with: "42 at")))
    }

    func testRewriteThatEchoesLockedTextIsRefused() {
        let p = Provenance([Span(.typed, "summarise this "), Span(.pasted, "the quarterly revenue report body")])
        var plan = RewritePlan(p)
        XCTAssertFalse(plan.setRewrite(0, "Summarise the quarterly revenue report body"))
        XCTAssertEqual(plan.spliced(), p.text)
    }

    func testOneWordSegmentNextToPasteIsKept() {
        let p = Provenance([Span(.pasted, "hello "), Span(.typed, "X"), Span(.pasted, "world")])
        XCTAssertEqual(RewritePlan(p).targets, [])
    }

    func testTriggerCountsOnlyEditableText() {
        let e = TriggerEngine(config: TriggerConfig())
        let longPaste = Capture(text: "a very long pasted block of many words ok", source: "typed",
                                spans: Provenance([Span(.pasted, "a very long pasted block of many words"), Span(.typed, " ok")]))
        XCTAssertFalse(e.eligible(longPaste))
    }

    func testSpanRewriterSplicesAndSendsContext() async throws {
        final class Rec: Rewriter, @unchecked Sendable {
            var calls: [(String, RewriteContext?)] = []
            func rewrite(_ text: String, onPartial: (@Sendable (String) -> Void)?) async throws -> RewriteResult {
                try await rewrite(text, context: nil, onPartial: onPartial)
            }
            func rewrite(_ text: String, context: RewriteContext?, onPartial: (@Sendable (String) -> Void)?) async throws -> RewriteResult {
                calls.append((text, context))
                return RewriteResult(text: text.uppercased(), latencyMs: 5, modelVersion: "m")
            }
        }
        let rec = Rec()
        let p = Provenance([Span(.typed, "pls fix "), Span(.pasted, "Err x"), Span(.stt, " and tell me wy")])
        let out = try await SpanRewriter(base: rec).rewrite(p, onPartial: nil)
        XCTAssertEqual(out.result.text, "PLS FIX Err x AND TELL ME WY")
        XCTAssertEqual(rec.calls.map(\.0), ["pls fix", "and tell me wy"])
        XCTAssertEqual(rec.calls[0].1, RewriteContext(before: "", after: "Err x and tell me wy"))
        XCTAssertEqual(out.plan.loggedSegments.map(\.kind), ["typed", "stt"])
    }

    func testSpanRewriterAllTypedIsOneCallLikeBefore() async throws {
        final class Rec: Rewriter, @unchecked Sendable {
            var n = 0
            func rewrite(_ text: String, onPartial: (@Sendable (String) -> Void)?) async throws -> RewriteResult {
                n += 1; return RewriteResult(text: "Fixed.", latencyMs: 1, modelVersion: "m")
            }
        }
        let rec = Rec()
        let out = try await SpanRewriter(base: rec).rewrite(Provenance([Span(.typed, "fix it pls")]), onPartial: nil)
        XCTAssertEqual(rec.n, 1); XCTAssertEqual(out.result.text, "Fixed.")
    }

    func testSystemPromptCarriesContextOnlyWithLockedText() {
        XCTAssertEqual(OpenAIRewriter.systemPrompt("S", context: nil), "S")
        let s = OpenAIRewriter.systemPrompt("S", context: RewriteContext(before: "A", after: "B"))
        XCTAssertTrue(s.hasPrefix("S\n\n") && s.contains("<<<A>>>") && s.contains("<<<B>>>"))
    }

    private func keys(_ s: String) -> [KeyLineBuffer.Key] { s.map { .insert(String($0), .typed) } }

    func testLineBufferTypingBackspaceArrows() {
        var b = KeyLineBuffer()
        keys("helo wrold").forEach { b.apply($0) }
        b.apply(.backspace); b.apply(.left); b.apply(.left)
        b.apply(.insert("X", .typed))
        XCTAssertEqual(b.text, "helo wrXol"); XCTAssertEqual(b.cursor, 8)
        let plan = TerminalReplacePlan(buffer: b, rewrite: "Hello world.")
        XCTAssertEqual(plan.rightPresses, 2); XCTAssertEqual(plan.backspaces, 10)
    }

    func testLineBufferEnterAndUnknownKeysStartNewSegment() {
        var b = KeyLineBuffer()
        keys("first prompt").forEach { b.apply($0) }
        b.apply(.enter); XCTAssertEqual(b.text, "")
        keys("abc").forEach { b.apply($0) }
        b.apply(KeyLineBuffer.classify(KeyInput(chars: "", keyCode: 126), pasteText: nil))
        XCTAssertEqual(b.text, "")
        keys(" more words").forEach { b.apply($0) }
        XCTAssertEqual(b.text, " more words")
        b.apply(.left); b.apply(.right); b.apply(.right)
        XCTAssertEqual(b.text, "")
    }

    func testLineBufferPasteStartsNewSegmentSTTJoins() {
        var b = KeyLineBuffer()
        keys("see ").forEach { b.apply($0) }
        b.apply(KeyLineBuffer.classify(KeyInput(chars: "v", command: true), pasteText: "log line"))
        XCTAssertEqual(b.text, "")
        keys("why ").forEach { b.apply($0) }
        b.apply(.insert("it fails on login", .stt))
        XCTAssertEqual(b.prov.spans, [Span(.typed, "why "), Span(.stt, "it fails on login")])
        b.apply(.insert("line one\nline two", .stt))
        XCTAssertEqual(b.text, "why it fails on loginline one\nline two")
    }

    func testLineBufferShiftEnterNewlineAndCtrlKeys() {
        var b = KeyLineBuffer()
        keys("a").forEach { b.apply($0) }
        b.apply(KeyLineBuffer.classify(KeyInput(chars: "\r", keyCode: 36, shift: true), pasteText: nil))
        keys("b").forEach { b.apply($0) }
        XCTAssertEqual(b.text, "a\nb")
        b.apply(KeyLineBuffer.classify(KeyInput(chars: "c", keyCode: 8, command: true), pasteText: nil))
        XCTAssertEqual(b.text, "a\nb")
        b.apply(KeyLineBuffer.classify(KeyInput(chars: "\u{15}", keyCode: 32, control: true), pasteText: nil))
        XCTAssertEqual(b.text, "")
        b.apply(KeyLineBuffer.classify(KeyInput(chars: "", keyCode: 51, option: true), pasteText: nil))
        XCTAssertEqual(b.text, "")
    }

    func testBackslashEnterIsANewlineNotASubmit() {
        var b = KeyLineBuffer()
        keys("line one \\").forEach { b.apply($0) }
        b.apply(.enter)
        keys("line two").forEach { b.apply($0) }
        XCTAssertEqual(b.text, "line one \nline two")
        XCTAssertEqual(TerminalReplacePlan(buffer: b, rewrite: "Line one.\nLine two.").backspaces, 18)
    }

    func testTerminalPlanFlattensNewNewlines() {
        var b = KeyLineBuffer(); keys("one line").forEach { b.apply($0) }
        XCTAssertEqual(TerminalReplacePlan(buffer: b, rewrite: "One\nline.").text, "One line.")
        var m = KeyLineBuffer(); m.apply(.insert("a", .typed)); m.apply(.newline); m.apply(.insert("b", .typed))
        XCTAssertEqual(TerminalReplacePlan(buffer: m, rewrite: "A.\nB.").text, "A.\nB.")
    }
}
