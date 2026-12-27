import XCTest
@testable import CoachCore

final class DiffModelTests: XCTestCase {
    func runs(_ a: String, _ b: String) -> [(String, DiffStyle)] { DiffModel.runs(original: a, rewrite: b).map { ($0.text, $0.style) } }

    func testIdentical() {
        let s = DiffModel.segments(original: "keep every detail", rewrite: "keep every detail")
        XCTAssertEqual(s, [DiffSegment("keep every detail", .same)])
        XCTAssertTrue(DiffModel.stats(s).isIdentical)
    }

    func testReplacementIsMarkedChangedRedBeforeGreen() {
        let r = runs("helo wrold", "hello world")
        XCTAssertEqual(r.map(\.1), [.deletedChanged, .insertedChanged])
        XCTAssertEqual(r[0].0, "helo wrold")
        XCTAssertEqual(r[1].0, "hello world")
    }

    func testPureInsertAndDeleteAreNotChanged() {
        XCTAssertEqual(runs("fix the bug", "fix the login bug").map(\.1), [.plain, .inserted, .plain])
        XCTAssertEqual(runs("fix the very bug", "fix the bug").map(\.1), [.plain, .deleted, .plain])
    }

    func testBothSidesRebuildExactly() {
        let a = "i wnat to fix teh login thing pls\nand also the colors"
        let b = "I want to fix the login feature, please.\nAlso the colors"
        let s = DiffModel.segments(original: a, rewrite: b)
        XCTAssertEqual(DiffModel.oldSide(s).trimmingCharacters(in: .whitespacesAndNewlines), a)
        XCTAssertEqual(DiffModel.newSide(s).trimmingCharacters(in: .whitespacesAndNewlines), b)
    }

    func testStatsCountWords() {
        let s = DiffModel.segments(original: "a b c d", rewrite: "a x y d")
        let st = DiffModel.stats(s)
        XCTAssertEqual(st.removedWords, 2); XCTAssertEqual(st.addedWords, 2); XCTAssertEqual(st.changedWords, 2)
    }

    func testWhitespaceOnlyChangeIsNoDiff() {
        XCTAssertTrue(DiffModel.stats(DiffModel.segments(original: "a  b", rewrite: "a b")).isIdentical)
    }

    func testTenSentenceParagraphKeepsOrderAndSpeed() {
        let a = (1...10).map { "sentense \($0) is abt teh thing" }.joined(separator: ". ")
        let b = (1...10).map { "Sentence \($0) is about the feature" }.joined(separator: ". ")
        let t0 = Date()
        let s = DiffModel.segments(original: a, rewrite: b)
        XCTAssertLessThan(Date().timeIntervalSince(t0), 0.5)
        XCTAssertEqual(s.first?.kind, .removed)
        XCTAssertEqual(DiffModel.newSide(s).trimmingCharacters(in: .whitespaces), b)
    }

    func testEmptyInputs() {
        XCTAssertEqual(DiffModel.segments(original: "", rewrite: "hi there"), [DiffSegment("hi there", .added)])
        XCTAssertEqual(DiffModel.segments(original: "hi", rewrite: "").map(\.kind), [.removed])
    }
}

final class PopupGeometryTests: XCTestCase {
    let a = ScreenInfo(frame: CGRect(x: 0, y: 0, width: 1512, height: 982), visibleFrame: CGRect(x: 0, y: 0, width: 1512, height: 944))
    let b = ScreenInfo(frame: CGRect(x: 1512, y: -98, width: 1920, height: 1080), visibleFrame: CGRect(x: 1512, y: -98, width: 1920, height: 1042))
    let size = CGSize(width: 460, height: 200)

    func testTopRightUnderMenuBar() {
        let o = PopupGeometry.origin(size: size, screen: a)
        XCTAssertEqual(o.x, 1512 - 460 - PopupGeometry.margin)
        XCTAssertEqual(o.y + size.height, 944 - PopupGeometry.topGap)
    }

    func testFullScreenAppBarHiddenSitsAtCornerTop() {
        let fs = ScreenInfo(frame: a.frame, visibleFrame: a.frame)
        let o = PopupGeometry.origin(size: size, screen: fs)
        XCTAssertEqual(o.y + size.height, 982 - PopupGeometry.topGap)
    }

    func testScreenOfTheActiveWindow() {
        let onB = CGRect(x: 2000, y: 400, width: 300, height: 20)
        XCTAssertEqual(PopupGeometry.screenIndex(anchor: onB, mouse: CGPoint(x: 10, y: 10), screens: [a, b]), 1)
        let f = PopupGeometry.frame(size: size, anchor: onB, mouse: .zero, screens: [a, b])
        XCTAssertTrue(b.visibleFrame.contains(f))
        XCTAssertEqual(f.maxX, b.visibleFrame.maxX - PopupGeometry.margin)
    }

    func testFallsBackToMouseThenFirstScreen() {
        XCTAssertEqual(PopupGeometry.screenIndex(anchor: nil, mouse: CGPoint(x: 2500, y: 300), screens: [a, b]), 1)
        XCTAssertEqual(PopupGeometry.screenIndex(anchor: nil, mouse: CGPoint(x: -5000, y: 0), screens: [a, b]), 0)
        XCTAssertEqual(PopupGeometry.screenIndex(anchor: .zero, mouse: CGPoint(x: 10, y: 10), screens: [a, b]), 0)
    }

    func testAnchorStraddlingTwoScreensTakesBiggerOverlap() {
        let r = CGRect(x: 1400, y: 300, width: 400, height: 30)
        XCTAssertEqual(PopupGeometry.screenIndex(anchor: r, mouse: .zero, screens: [a, b]), 1)
    }

    func testAlwaysInsideVisibleFrameEvenWhenTall() {
        let tall = CGSize(width: 460, height: 2000)
        let o = PopupGeometry.origin(size: tall, screen: a)
        XCTAssertGreaterThanOrEqual(o.y, a.visibleFrame.minY)
    }

    func testHeightCapsAt60PercentOfScreen() {
        XCTAssertEqual(PopupGeometry.maxTextHeight(screen: a), 944 * 0.6 - PopupGeometry.chromeHeight, accuracy: 0.01)
        XCTAssertEqual(PopupGeometry.textHeight(content: 5000, maximum: 300), 300)
        XCTAssertEqual(PopupGeometry.textHeight(content: 10, maximum: 300), 44)
        XCTAssertEqual(PopupGeometry.textHeight(content: 120, maximum: 300), 120)
    }

    func testWidthInSpec() { XCTAssertTrue((420...480).contains(Double(PopupGeometry.width))) }

    func testTimingSpecDefaultPauseIs2000AndWithin3s() {
        let c = CoachConfig()
        XCTAssertEqual(c.trigger.pauseMs, 2000)
        XCTAssertTrue(PopupGeometry.withinSpec(pauseMs: c.trigger.pauseMs, firstTokenMs: 900))
        XCTAssertFalse(PopupGeometry.withinSpec(pauseMs: c.trigger.pauseMs, firstTokenMs: 1600))
    }
}

final class RewriteSessionTests: XCTestCase {
    func testLateAnswerFromCancelledRequestIsDropped() {
        var s = RewriteSession()
        let g1 = s.begin(text: "one two three four")
        XCTAssertTrue(s.accepts(g1))
        XCTAssertEqual(s.textChanged("one two three four five"), .cancel(keepBox: false))
        XCTAssertFalse(s.accepts(g1))
        XCTAssertFalse(s.finish(g1))
        let g2 = s.begin(text: "one two three four five")
        XCTAssertTrue(s.accepts(g2)); XCTAssertFalse(s.accepts(g1))
    }

    func testTypingWithBoxOpenKeepsBoxAndAsksForRewritingState() {
        var s = RewriteSession()
        let g = s.begin(text: "a b c d")
        XCTAssertTrue(s.finish(g)); s.boxShown()
        XCTAssertEqual(s.textChanged("a b c d e"), .cancel(keepBox: true))
        XCTAssertEqual(s.textChanged("a b c d e"), .none)
        XCTAssertEqual(s.textChanged("a b c d e f"), .cancel(keepBox: true))
    }

    func testSameTextOrIdleDoesNothing() {
        var s = RewriteSession()
        XCTAssertEqual(s.textChanged("x"), .none)
        let g = s.begin(text: "x y z w"); _ = g
        XCTAssertEqual(s.textChanged("x y z w"), .none)
    }

    func testReloadStartsANewGeneration() {
        var s = RewriteSession()
        let g1 = s.begin(text: "a b c d"); s.finish(g1); s.boxShown()
        let g2 = s.begin(text: "a b c d")
        XCTAssertNotEqual(g1, g2)
        XCTAssertTrue(s.accepts(g2)); XCTAssertFalse(s.accepts(g1))
    }

    func testDenyClosesAndInvalidatesInFlight() {
        var s = RewriteSession()
        let g = s.begin(text: "a b c d"); s.boxShown()
        s.boxClosed()
        XCTAssertFalse(s.accepts(g)); XCTAssertFalse(s.boxVisible)
        XCTAssertEqual(s.textChanged("a b c d e"), .none)
    }

    func testDebounceThenRerunUsesFullUpdatedText() {
        var s = RewriteSession()
        let g1 = s.begin(text: "fix the login"); s.finish(g1); s.boxShown()
        _ = s.textChanged("fix the login bug")
        _ = s.textChanged("fix the login bug on phone")
        let t = TriggerEngine(config: { var c = TriggerConfig(); c.mode = .pause; c.pauseMs = 1500; return c }())
        func cap(_ x: String) -> Capture { Capture(text: x, source: "typed") }
        let t0 = Date()
        XCTAssertNil(t.poll(cap("fix the login bug on phone"), at: t0))
        XCTAssertNil(t.poll(cap("fix the login bug on phone"), at: t0.addingTimeInterval(1.0)))
        let fire = t.poll(cap("fix the login bug on phone"), at: t0.addingTimeInterval(1.6))
        XCTAssertEqual(fire?.capture.text, "fix the login bug on phone")
        let g2 = s.begin(text: fire!.capture.text)
        XCTAssertTrue(s.accepts(g2)); XCTAssertFalse(s.accepts(g1))
    }

    func testTriggerReloadBypassesPauseAndModeButKeepsQualityRule() {
        let t = TriggerEngine(config: { var c = TriggerConfig(); c.mode = .pause; return c }())
        XCTAssertNotNil(t.reload(Capture(text: "fix the login bug", source: "typed"), at: Date()))
        XCTAssertNil(t.reload(Capture(text: "hi", source: "typed"), at: Date()))
        XCTAssertNil(t.reload(nil, at: Date()))
    }
}
