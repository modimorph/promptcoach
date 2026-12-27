import XCTest
@testable import CoachCore

final class StuckBoxTests: XCTestCase {
    let t0 = Date(timeIntervalSince1970: 2_000_000)
    func at(_ s: Double) -> Date { t0.addingTimeInterval(s) }
    let original = "Which tasks are open? Let's close the old ones: [Image #38]"

    func termSnap(_ text: String, capturable: Bool) -> FieldSnapshot {
        FieldSnapshot(fieldID: 7, bundleID: "com.stablyai.orca", role: "terminal", text: text,
                      range: NSRange(location: 0, length: (text as NSString).length), source: "typed", capturable: capturable, keystroke: true)
    }

    func testFailedReadRetriesWhileBoxIsOpen() {
        var r = EditorReadRetry()
        let seq = 5309
        XCTAssertFalse(r.due(seq: seq, boxOpen: true, idleMs: 1200, lastInput: at(0), now: at(1.0)), "not before the idle time")
        XCTAssertTrue(r.due(seq: seq, boxOpen: true, idleMs: 1200, lastInput: at(0), now: at(1.2)))
        r.tried(seq: seq, now: at(1.2))
        XCTAssertFalse(r.due(seq: seq, boxOpen: true, idleMs: 1200, lastInput: at(0), now: at(2.0)), "spaced, not every poll")
        XCTAssertTrue(r.due(seq: seq, boxOpen: true, idleMs: 1200, lastInput: at(0), now: at(2.7)), "second try 1.5 s later")
        r.tried(seq: seq, now: at(2.7))
        XCTAssertFalse(r.due(seq: seq, boxOpen: true, idleMs: 1200, lastInput: at(0), now: at(5.0)))
        XCTAssertTrue(r.due(seq: seq, boxOpen: true, idleMs: 1200, lastInput: at(0), now: at(5.7)), "third try 3 s later")
        r.tried(seq: seq, now: at(5.7))
        r.succeeded(seq: seq)
        XCTAssertFalse(r.due(seq: seq, boxOpen: true, idleMs: 1200, lastInput: at(0), now: at(60)), "a stored read ends the tries")
    }

    func testRetriesAreCappedAndNoBoxMeansOneTry() {
        var r = EditorReadRetry()
        for s in [1.2, 2.7, 5.7, 11.7] {
            XCTAssertTrue(r.due(seq: 1, boxOpen: true, idleMs: 1200, lastInput: at(0), now: at(s)), "try at \(s)")
            r.tried(seq: 1, now: at(s))
        }
        XCTAssertFalse(r.due(seq: 1, boxOpen: true, idleMs: 1200, lastInput: at(0), now: at(100)), "at most 4 tries per key sequence")
        XCTAssertTrue(r.due(seq: 2, boxOpen: true, idleMs: 1200, lastInput: at(100), now: at(101.2)), "a new key starts over")

        var n = EditorReadRetry()
        n.tried(seq: 1, now: at(1.2))
        XCTAssertFalse(n.due(seq: 1, boxOpen: false, idleMs: 1200, lastInput: at(0), now: at(30)), "no box: one try, as before")
    }

    func testStuckCaretMovedRecoversWhenWholeInputMatches() {

        let lost = termSnap("", capturable: false)
        let issue = BoxPolicy.notCapturableIssue(lost)
        XCTAssertEqual(issue, .caretMoved)
        XCTAssertFalse(BoxPolicy.restoresApprove(issue: issue, readyOriginal: original, text: lost.text, capturable: lost.capturable))

        let back = termSnap(original, capturable: true)
        XCTAssertTrue(BoxPolicy.restoresApprove(issue: issue, readyOriginal: original, text: back.text, capturable: back.capturable))

        XCTAssertTrue(BoxPolicy.restoresApprove(issue: .fieldChanged, readyOriginal: original, text: original, capturable: true))
        XCTAssertTrue(BoxPolicy.restoresApprove(issue: .targetNotFocused, readyOriginal: original, text: original, capturable: true))
    }

    func testNoRestoreForOtherTextOrOtherIssues() {
        XCTAssertFalse(BoxPolicy.restoresApprove(issue: .caretMoved, readyOriginal: original, text: original + " more", capturable: true),
                       "new text needs a new rewrite")
        XCTAssertFalse(BoxPolicy.restoresApprove(issue: .caretMoved, readyOriginal: nil, text: original, capturable: true),
                       "no complete rewrite in the box (listening, rewriting, cut answer)")
        for i: BoxIssue in [.noChange, .serverOffline, .paused, .excluded, .tooLong, .tooShort, .replaceFailed, .unsafeRead, .badOutput] {
            XCTAssertFalse(BoxPolicy.restoresApprove(issue: i, readyOriginal: original, text: original, capturable: true), "\(i)")
        }
        XCTAssertFalse(BoxPolicy.restoresApprove(issue: nil, readyOriginal: original, text: original, capturable: true), "nothing to restore")
    }

    func testVersionFlipKeyWouldEmptyTheSegmentAndIsNowOurs() {
        var b = KeyLineBuffer()
        for ch in "close the stale sessions now" { b.apply(.insert(String(ch), .typed)) }
        XCTAssertFalse(b.text.isEmpty)
        let flip = KeyInput(chars: "", keyCode: 124, command: true, option: true)
        XCTAssertEqual(KeyLineBuffer.classify(flip, pasteText: nil), .unknown, "the buffer alone would restart on it")
        XCTAssertTrue(BoxPolicy.isOwnBoxKey(keyCode: 124, command: true, option: true, control: false), "so capture drops it first")
        XCTAssertTrue(BoxPolicy.isOwnBoxKey(keyCode: 123, command: true, option: true, control: false))
    }

    func testOwnBoxKeys() {
        let own: [(Int, Bool, Bool, Bool)] = [(36, true, false, false), (76, true, false, false), (15, true, false, false),
                                             (15, true, true, false), (14, true, true, false), (53, false, true, false), (15, false, true, true)]
        for (k, c, o, ctl) in own { XCTAssertTrue(BoxPolicy.isOwnBoxKey(keyCode: k, command: c, option: o, control: ctl), "\(k) \(c) \(o) \(ctl)") }
        let theirs: [(Int, Bool, Bool, Bool)] = [(9, true, false, false), (9, false, false, true), (53, false, false, false),
                                                (123, false, false, false), (124, true, false, false), (36, false, false, false), (14, true, false, false)]
        for (k, c, o, ctl) in theirs { XCTAssertFalse(BoxPolicy.isOwnBoxKey(keyCode: k, command: c, option: o, control: ctl), "\(k) \(c) \(o) \(ctl)") }
    }

    func typing(_ m: inout ListenMachine, words: [String], over secs: Double, earlyAfter: TimeInterval?, cachedFrom: Double?) -> Double? {
        _ = m.snapshot(fieldID: 1, text: "", editableWords: 0, now: at(0), boxDelay: 7)
        var text = ""
        let step = secs / Double(words.count)
        for (i, w) in words.enumerated() {
            text += (text.isEmpty ? "" : " ") + w
            let t = Double(i + 1) * step
            if case .show = m.snapshot(fieldID: 1, text: text, editableWords: i + 1, now: at(t), boxDelay: 7, earlyAfter: nil) { return t }
        }
        var t = secs
        while t < 20 {
            t += 0.15
            let ready = cachedFrom.map { t >= $0 } ?? false
            if case .show = m.snapshot(fieldID: 1, text: text, editableWords: words.count, now: at(t), boxDelay: 7,
                                       earlyAfter: ready ? earlyAfter : nil) { return t }
        }
        return nil
    }

    func testShortPromptBoxOpensOneSecondAfterThePauseNotAtSevenSeconds() {
        let words = "what are all these sessions lets close the stale ones".split(separator: " ").map(String.init)
        var old = ListenMachine()
        let tOld = typing(&old, words: words, over: 3.0, earlyAfter: nil, cachedFrom: 3.8)!
        var new = ListenMachine()
        let tNew = typing(&new, words: words, over: 3.0, earlyAfter: 1.0, cachedFrom: 3.8)!
        XCTAssertEqual(tOld, 0.3 + 7.0, accuracy: 0.2, "old rule: 7 s after typing started (first word at 0.3 s)")
        XCTAssertEqual(tNew, 4.0, accuracy: 0.2, "new: 1 s after the last key, the cached diff shows at once")
    }

    func testNoEarlyOpenWhileTypingOrWithoutACachedRewrite() {
        var m = ListenMachine()
        _ = m.snapshot(fieldID: 1, text: "", editableWords: 0, now: at(0))
        var text = ""
        for i in 0..<20 {
            text += "w\(i) "
            if case .show = m.snapshot(fieldID: 1, text: text, editableWords: i + 1, now: at(Double(i) * 0.3), boxDelay: 7, earlyAfter: 1.0) {
                XCTFail("opened while typing at \(Double(i) * 0.3) s")
            }
        }
        var n = ListenMachine()
        let words = "fix the login page before friday please".split(separator: " ").map(String.init)
        XCTAssertEqual(typing(&n, words: words, over: 2.1, earlyAfter: 1.0, cachedFrom: nil)!, 0.3 + 7.0, accuracy: 0.2,
                       "no cached rewrite: the 7 s rule only")
    }

    func testConfigKeyBoxEarlyIdleMs() throws {
        let c = try JSONDecoder().decode(TriggerConfig.self, from: Data(#"{"boxEarlyIdleMs": 0}"#.utf8))
        XCTAssertEqual(c.boxEarlyIdleMs, 0)
        XCTAssertEqual(TriggerConfig().boxEarlyIdleMs, 1000)
    }
}
