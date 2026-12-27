import XCTest
@testable import CoachCore

final class ListenMachineTests: XCTestCase {
    private let t0 = Date(timeIntervalSince1970: 1_000_000)
    private func at(_ s: Double) -> Date { t0.addingTimeInterval(s) }
    private func cap(_ text: String) -> Capture { Capture(text: text, source: "typed") }

    func testFirstSightOfAFieldIsNotTypingThenTypingOpensListening() {
        var m = ListenMachine()
        XCTAssertEqual(m.snapshot(fieldID: 1, text: "old text in the field", editableWords: 0), .none, "focus into a field with text: no box")
        XCTAssertEqual(m.phase, .idle)
        XCTAssertEqual(m.snapshot(fieldID: 1, text: "old text in the field and", editableWords: 1), .show(words: 1))
        XCTAssertEqual(m.phase, .listening)
    }

    func testListeningRewritingReadyAndBack() {
        var m = ListenMachine()
        _ = m.snapshot(fieldID: 1, text: "", editableWords: 0)
        XCTAssertEqual(m.snapshot(fieldID: 1, text: "pls fix", editableWords: 2), .show(words: 2))
        XCTAssertEqual(m.textChanged(editableWords: 5), .listening(words: 5), "live count while typing")
        m.rewriteStarted()
        XCTAssertEqual(m.phase, .rewriting)
        m.rewriteReady()
        XCTAssertEqual(m.phase, .ready)
        XCTAssertEqual(m.textChanged(editableWords: 6), .listening(words: 6), "typing after ready: back to listening")
        XCTAssertEqual(m.phase, .listening)
    }

    func testTypingDuringARewriteCancelsItAndGoesBackToListening() {
        var m = ListenMachine()
        _ = m.snapshot(fieldID: 1, text: "", editableWords: 0)
        _ = m.snapshot(fieldID: 1, text: "fix the build", editableWords: 3)
        m.rewriteStarted()
        XCTAssertEqual(m.textChanged(editableWords: 4), .cancelRequest(words: 4))
        XCTAssertEqual(m.phase, .listening)
        m.rewriteReady()
        XCTAssertEqual(m.phase, .listening)
        m.rewriteStarted(); m.rewriteReady()
        XCTAssertEqual(m.phase, .ready)
    }

    func testPauseIsTwoSecondsAndTypingRestartsIt() {
        let c = TriggerConfig()
        XCTAssertEqual(c.pauseMs, 2000)
        let e = TriggerEngine(config: c)
        let text = "please fix the failing build today"
        XCTAssertNil(e.poll(cap(text), at: at(0)))
        XCTAssertNil(e.poll(cap(text), at: at(1.9)), "1.9 s of silence: still listening")
        XCTAssertNotNil(e.poll(cap(text), at: at(2.0)), "2.0 s: the rewrite starts")

        let more = text + " now"
        XCTAssertNil(e.poll(cap(more), at: at(2.5)))
        XCTAssertNil(e.poll(cap(more), at: at(4.4)))
        XCTAssertNotNil(e.poll(cap(more), at: at(4.5)))

        XCTAssertNil(e.poll(cap(text), at: at(5.0)))
        XCTAssertNotNil(e.poll(cap(text), at: at(7.0)))
    }

    func testPastedOnlyTextNeverOpensTheBox() {
        var m = ListenMachine()
        _ = m.snapshot(fieldID: 1, text: "", editableWords: 0)
        XCTAssertEqual(m.snapshot(fieldID: 1, text: "a long pasted block of text", editableWords: 0), .none)
        XCTAssertEqual(m.phase, .idle)
    }

    func testTextTheLastSessionWroteIsNotTypingAndNewTypingIs() {
        var m = ListenMachine()
        _ = m.snapshot(fieldID: 1, text: "", editableWords: 0)
        _ = m.snapshot(fieldID: 1, text: "helo wrold", editableWords: 2)
        m.rewriteStarted(); m.rewriteReady()
        m.closed(quietTexts: ["helo wrold", "Hello world.", ""])
        XCTAssertEqual(m.snapshot(fieldID: 1, text: "helo wrold", editableWords: 2), .none, "the field before the replace lands")
        XCTAssertEqual(m.snapshot(fieldID: 1, text: "Hello world.", editableWords: 2), .none, "the replaced text is not typing")
        XCTAssertEqual(m.phase, .idle)
        XCTAssertEqual(m.snapshot(fieldID: 1, text: "Hello world. and more", editableWords: 4), .show(words: 4), "new typing opens a new box")
    }

    func testAnotherFieldStartsFresh() {
        var m = ListenMachine()
        _ = m.snapshot(fieldID: 1, text: "", editableWords: 0)
        _ = m.snapshot(fieldID: 1, text: "typing here", editableWords: 2)
        m.closed(quietTexts: ["typing here"])
        XCTAssertEqual(m.snapshot(fieldID: 2, text: "other field has text", editableWords: 4), .none)
    }

    func testPillTextsForTheThreePhases() {
        XCTAssertTrue(PopupLayoutStore.pillText(rewriting: true, removed: 0, added: 0, identical: false, message: nil, listeningWords: 7).contains("listening\u{2026} 7 words"))
        XCTAssertTrue(PopupLayoutStore.pillText(rewriting: true, removed: 0, added: 0, identical: false, message: nil).contains("rewriting"))
        XCTAssertTrue(PopupLayoutStore.pillText(rewriting: false, removed: 2, added: 3, identical: false, message: nil).contains("ready"))
        XCTAssertTrue(PopupLayoutStore.pillText(rewriting: true, removed: 0, added: 0, identical: false, message: nil, listeningWords: 1).contains("1 word"))
    }
}
