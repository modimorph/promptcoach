import XCTest
@testable import CoachCore

final class Fix20261122Tests: XCTestCase {
    final class Upper: Rewriter, @unchecked Sendable {
        var calls: [String] = []
        func rewrite(_ text: String, onPartial: (@Sendable (String) -> Void)?) async throws -> RewriteResult {
            try await rewrite(text, context: nil, onPartial: onPartial)
        }
        func rewrite(_ text: String, context: RewriteContext?, onPartial: (@Sendable (String) -> Void)?) async throws -> RewriteResult {
            calls.append(text)
            return RewriteResult(text: text.uppercased(), latencyMs: 1, modelVersion: "m")
        }
    }

    func field(_ text: String = "") -> FieldSnapshot {
        FieldSnapshot(fieldID: 7, bundleID: "com.stablyai.orca", role: "terminal", text: text,
                      range: NSRange(location: 0, length: 0), source: "typed", capturable: true, keystroke: true)
    }

    func testSelectionTakesOverWholeFieldBox() {

        XCTAssertTrue(BoxPolicy.autoSelectionStarts(approving: false, boxVisible: true, sameSelectionShown: false))
        XCTAssertTrue(BoxPolicy.autoSelectionStarts(approving: false, boxVisible: false, sameSelectionShown: false))
    }

    func testSelectionNeverDuringApproveOrForTheSameSelection() {
        XCTAssertFalse(BoxPolicy.autoSelectionStarts(approving: true, boxVisible: true, sameSelectionShown: false))
        XCTAssertFalse(BoxPolicy.autoSelectionStarts(approving: false, boxVisible: true, sameSelectionShown: true))
    }

    func testShiftClickSelectsInTextFieldsOnly() {
        XCTAssertTrue(SelectionGestures.mouseIsSelect(distance: 0, clickState: 1, shift: true, terminal: false))
        XCTAssertFalse(SelectionGestures.mouseIsSelect(distance: 0, clickState: 1, shift: true, terminal: true))
        XCTAssertFalse(SelectionGestures.mouseIsSelect(distance: 0, clickState: 1, shift: false, terminal: false))
        XCTAssertTrue(SelectionGestures.mouseIsSelect(distance: 40, clickState: 1, shift: true, terminal: true))
        XCTAssertTrue(SelectionGestures.mouseIsSelect(distance: 0, clickState: 2, shift: false, terminal: true))
    }

    func testShiftArrowsAndCmdAAreSelectKeys() {
        var g = SelectionGestures()
        g.key(KeyInput(chars: "", keyCode: 123, shift: true)); XCTAssertTrue(g.lastWasSelect)
        g.key(KeyInput(chars: "a", keyCode: 0)); XCTAssertFalse(g.lastWasSelect)
        g.mouseSelect(); XCTAssertTrue(g.lastWasSelect)
    }

    func testFragmentWaitsWhileTheFirstReadIsDue() {
        let r = EditorReadRetry()
        XCTAssertTrue(r.firstReadPending(seq: 5))
        XCTAssertTrue(BoxPolicy.waitsForWholeRead(keystroke: true, whole: false, capturable: true, wholeReadPending: r.firstReadPending(seq: 5)))
    }

    func testFailedFirstReadEndsTheWait() {
        var r = EditorReadRetry()
        r.tried(seq: 5, now: Date())
        XCTAssertFalse(r.firstReadPending(seq: 5))
        XCTAssertTrue(r.firstReadPending(seq: 6))
    }

    func testSucceededReadEndsTheWait() {
        var r = EditorReadRetry()
        r.tried(seq: 9, now: Date()); r.succeeded(seq: 9)
        XCTAssertFalse(r.firstReadPending(seq: 9))
    }

    func testWholeAndNonTerminalSnapshotsNeverWait() {
        XCTAssertFalse(BoxPolicy.waitsForWholeRead(keystroke: true, whole: true, capturable: true, wholeReadPending: true))
        XCTAssertFalse(BoxPolicy.waitsForWholeRead(keystroke: false, whole: false, capturable: true, wholeReadPending: true))
        XCTAssertFalse(BoxPolicy.waitsForWholeRead(keystroke: true, whole: false, capturable: true, wholeReadPending: false))
        XCTAssertFalse(BoxPolicy.waitsForWholeRead(keystroke: true, whole: false, capturable: false, wholeReadPending: true))
    }

    func testSnapshotFlagDefaultsOff() {
        XCTAssertFalse(field("x").wholeReadPending)
    }

    func testSelectionFoundInWholeInputAfterAClick() throws {

        let whole = Provenance([Span(.typed, "Can we also have the tool redo wording the text I chose\nand keep the rest")])
        let req = try XCTUnwrap(SelectionRequest.terminalWhole(field: field(), whole: whole, selected: "we also have the tool redo wording",
                                                               trigger: "selection"))
        XCTAssertTrue(req.wholeInput)
        XCTAssertFalse(req.copyOnly)
        XCTAssertEqual(req.snapshot.text, "we also have the tool redo wording")
        XCTAssertEqual(req.fieldValue, whole.text)
        XCTAssertTrue(req.field.whole)
        XCTAssertEqual(req.context.before, "Can ")
        XCTAssertEqual(req.replacingSelection(with: "could the tool also fix this part"),
                       "Can could the tool also fix this part the text I chose\nand keep the rest")
    }

    func testSelectionWithPromptMarkerAndWrappedLines() throws {

        let whole = Provenance([Span(.typed, "first line here and then the second part of it")])
        let req = try XCTUnwrap(SelectionRequest.terminalWhole(field: field(), whole: whole, selected: "❯ first line here and\nthen the",
                                                               trigger: "selection"))
        XCTAssertEqual(req.snapshot.text, "first line here and then the")
    }

    func testSelectionNotInInputOrTwiceIsDropped() {
        let whole = Provenance([Span(.typed, "the box and the box")])
        XCTAssertNil(SelectionRequest.terminalWhole(field: field(), whole: whole, selected: "the box", trigger: "selection"))
        XCTAssertNil(SelectionRequest.terminalWhole(field: field(), whole: whole, selected: "output text", trigger: "selection"))
    }

    func testOnlyPastedTextSelectedIsDropped() {
        let whole = Provenance([Span(.typed, "look at "), Span(.pasted, "ERROR 42 in module"), Span(.typed, " please")])
        XCTAssertNil(SelectionRequest.terminalWhole(field: field(), whole: whole, selected: "ERROR 42 in module", trigger: "selection"))
    }

    func testOwnEarlierRewriteIsSelectable() throws {

        let whole = Provenance(locked: "Please plan the shots first and then render")
        let req = try XCTUnwrap(SelectionRequest.terminalWhole(field: field(), whole: whole, selected: "plan the shots first", trigger: "selection"))
        XCTAssertEqual(req.snapshot.spans.spans.map(\.kind), [.other])
    }

    func testLockedSpanInsideTheSelectionSurvives() async throws {
        let whole = Provenance([Span(.typed, "fix this "), Span(.pasted, "[Image #3]"), Span(.typed, " now please and later")])
        let req = try XCTUnwrap(SelectionRequest.terminalWhole(field: field(), whole: whole, selected: "fix this [Image #3] now please",
                                                               trigger: "selection"))
        let r = Upper()
        let out = try await SpanRewriter(base: r).rewrite(req.snapshot.spans, outer: req.context, unlockOther: true, onPartial: nil)
        XCTAssertTrue(out.result.text.contains("[Image #3]"))
        XCTAssertFalse(r.calls.contains { $0.contains("[Image #3]") })
        let new = try XCTUnwrap(req.replacingSelection(with: out.result.text))
        XCTAssertTrue(new.hasSuffix(" and later"))
        XCTAssertTrue(new.hasPrefix("FIX THIS"))
    }

    func testStaleWholeIsRejected() throws {
        let whole = Provenance([Span(.typed, "alpha beta gamma delta")])
        let req = try XCTUnwrap(SelectionRequest.terminalWhole(field: field(), whole: whole, selected: "beta gamma", trigger: "selection"))
        XCTAssertTrue(req.stillValid(fieldText: "alpha beta gamma delta"))
        XCTAssertFalse(req.stillValid(fieldText: "alpha beta gamma delta Z"))
    }

    func testReplacingSelectionRejectsABadRange() {
        var req = SelectionRequest.terminal(field: field("abc"), buffer: KeyLineBuffer(), selected: "zz", range: nil, copyReason: "x", trigger: "selection")
        XCTAssertNil(req.replacingSelection(with: "q"))
        req.snapshot.range = NSRange(location: 2, length: 5); req.fieldValue = "abc"
        XCTAssertNil(req.replacingSelection(with: "q"))
    }
}
