import XCTest
@testable import CoachCore

final class SpeculativeTests: XCTestCase {
    private let t0 = Date(timeIntervalSince1970: 2_000_000)
    private func at(_ s: Double) -> Date { t0.addingTimeInterval(s) }
    private func prov(_ s: String) -> Provenance { Provenance([Span(.typed, s)]) }

    func testWaitsForTheShortPauseThenStarts() {
        var s = SpecScheduler()
        XCTAssertEqual(s.tick(key: "a", words: 3, eligible: true, cached: false, now: at(0)), .none, "just typed: wait for the pause")
        XCTAssertEqual(s.tick(key: "a", words: 3, eligible: true, cached: false, now: at(0.39)), .none)
        XCTAssertEqual(s.tick(key: "a", words: 3, eligible: true, cached: false, now: at(0.41)), .start, "400 ms of quiet")
    }

    func testTypingAgainRestartsThePause() {
        var s = SpecScheduler()
        _ = s.tick(key: "a", words: 2, eligible: true, cached: false, now: at(0))
        XCTAssertEqual(s.tick(key: "ab", words: 2, eligible: true, cached: false, now: at(0.3)), .none)
        XCTAssertEqual(s.tick(key: "ab", words: 2, eligible: true, cached: false, now: at(0.6)), .none, "pause counts from the last edit")
        XCTAssertEqual(s.tick(key: "ab", words: 2, eligible: true, cached: false, now: at(0.71)), .start)
    }

    func testEveryFourNewWordsStartsWithoutAPause() {
        var s = SpecScheduler()
        XCTAssertEqual(s.tick(key: "k1", words: 4, eligible: true, cached: false, now: at(0)), .start, "4 words since nothing was asked")
        s.started(key: "k1", words: 4, now: at(0))
        XCTAssertEqual(s.tick(key: "k2", words: 6, eligible: true, cached: false, now: at(1)), .none, "2 new words, still typing")
        XCTAssertEqual(s.tick(key: "k3", words: 8, eligible: true, cached: false, now: at(2)), .cancelAndStart, "4 new words: stale request replaced")
    }

    func testOneInFlightAndStaleIsCancelled() {
        var s = SpecScheduler()
        _ = s.tick(key: "a", words: 3, eligible: true, cached: false, now: at(0))
        XCTAssertEqual(s.tick(key: "a", words: 3, eligible: true, cached: false, now: at(0.5)), .start)
        s.started(key: "a", words: 3, now: at(0.5))
        XCTAssertEqual(s.tick(key: "a", words: 3, eligible: true, cached: false, now: at(0.7)), .none, "same text in flight: no second request")
        XCTAssertEqual(s.tick(key: "b", words: 3, eligible: true, cached: false, now: at(1.0)), .none, "new text, pause not over")
        XCTAssertEqual(s.tick(key: "b", words: 3, eligible: true, cached: false, now: at(1.5)), .cancelAndStart)
    }

    func testMinIntervalBetweenRequests() {
        var s = SpecScheduler()
        s.started(key: "a", words: 3, now: at(0))
        s.finished(key: "a")

        _ = s.tick(key: "b", words: 3, eligible: true, cached: false, now: at(0.05))
        var p = SpecPolicy(); p.debounceMs = 100; p.minIntervalMs = 400
        var s2 = SpecScheduler(policy: p)
        s2.started(key: "a", words: 3, now: at(0)); s2.finished(key: "a")
        _ = s2.tick(key: "b", words: 3, eligible: true, cached: false, now: at(0.05))
        XCTAssertEqual(s2.tick(key: "b", words: 3, eligible: true, cached: false, now: at(0.3)), .none, "pause over, but under 400 ms since the last start")
        XCTAssertEqual(s2.tick(key: "b", words: 3, eligible: true, cached: false, now: at(0.41)), .start)
    }

    func testCachedTextNeverAsksAgainAndStaleIsCancelled() {
        var s = SpecScheduler()
        XCTAssertEqual(s.tick(key: "a", words: 3, eligible: true, cached: true, now: at(5)), .none)
        s.started(key: "x", words: 3, now: at(5))
        XCTAssertEqual(s.tick(key: "a", words: 3, eligible: true, cached: true, now: at(6)), .cancel, "text is cached, the other request is stale")
    }

    func testIneligibleTextCancelsAndFailedTextBacksOff() {
        var s = SpecScheduler()
        s.started(key: "a", words: 3, now: at(0))
        XCTAssertEqual(s.tick(key: "", words: 0, eligible: false, cached: false, now: at(1)), .cancel)
        s.cancelled()
        s.started(key: "b", words: 3, now: at(2)); s.failed(key: "b", now: at(3))
        XCTAssertEqual(s.tick(key: "b", words: 3, eligible: true, cached: false, now: at(4)), .none, "failed 1 s ago: no hammering a down server")
        XCTAssertEqual(s.tick(key: "b", words: 3, eligible: true, cached: false, now: at(8.5)), .start, "after the 5 s backoff")
    }

    private final class Net: @unchecked Sendable {
        private let l = NSLock(); private var n = 0, cancelled = 0, active = 0, maxActive = 0
        var requests: Int { l.lock(); defer { l.unlock() }; return n }
        var cancels: Int { l.lock(); defer { l.unlock() }; return cancelled }
        var peak: Int { l.lock(); defer { l.unlock() }; return maxActive }
        var delayMs = 120
        private func bump(_ d: Int, cancelled c: Int = 0) { l.lock(); active += d; cancelled += c; l.unlock() }
        func run(_ spans: Provenance, _ onPartial: (@Sendable (String) -> Void)?) async throws -> SpanRewriter.Output {
            l.lock(); n += 1; active += 1; maxActive = max(maxActive, active); l.unlock()
            let done = Flag()

            return try await withTaskCancellationHandler {
                onPartial?("Rew")
                do { try await Task.sleep(nanoseconds: UInt64(delayMs) * 1_000_000) } catch { throw error }
                if done.set() { bump(-1) }
                let text = "Rewritten: " + spans.text
                return SpanRewriter.Output(result: RewriteResult(text: text, latencyMs: delayMs, modelVersion: "fake"), plan: RewritePlan(spans), spans: spans)
            } onCancel: { if done.set() { bump(-1, cancelled: 1) } }
        }
    }
    private final class Flag: @unchecked Sendable {
        private let l = NSLock(); private var v = false
        func set() -> Bool { l.lock(); defer { l.unlock() }; if v { return false }; v = true; return true }
    }
    private func engine(_ net: Net, _ policy: SpecPolicy = SpecPolicy()) -> SpeculativeEngine {
        SpeculativeEngine(policy: policy) { s, p in try await net.run(s, p) }
    }
    private func waitFor(_ cond: @autoclosure () -> Bool, _ s: Double = 3) async {
        let end = Date().addingTimeInterval(s)
        while !cond(), Date() < end { try? await Task.sleep(nanoseconds: 10_000_000) }
    }

    func testEngineStartsInTheBackgroundAndCachesPerText() async throws {
        let net = Net(), e = engine(net)
        e.tick(prov("please fix the build"), eligible: true, now: at(0))
        XCTAssertEqual(net.requests, 0)
        e.tick(prov("please fix the build"), eligible: true, now: at(0.5))
        await waitFor(e.peek(self.prov("please fix the build")) != nil)
        XCTAssertEqual(net.requests, 1)
        XCTAssertEqual(e.peek(prov("please fix the build"))?.result.text, "Rewritten: please fix the build")
        for i in 0..<20 { e.tick(prov("please fix the build"), eligible: true, now: at(1 + Double(i) * 0.15)) }
        let f = try await e.fetch(prov("please fix the build"), onPartial: nil)
        XCTAssertEqual(f.source, .cache)
        XCTAssertEqual(net.requests, 1, "an unchanged text never asks again")
        XCTAssertEqual(e.stats.cacheHits, 1)
    }

    func testTypingKeepsExactlyOneRequestInFlightAndCancelsStale() async throws {
        let net = Net(); net.delayMs = 400
        let e = engine(net)
        var t = 0.0

        var text = ""
        for w in 0..<12 {
            text += (w == 0 ? "" : " ") + "word\(w)"
            for _ in 0..<2 { e.tick(prov(text), eligible: true, now: at(t)); t += 0.15; try await Task.sleep(nanoseconds: 5_000_000) }
        }
        XCTAssertEqual(net.peak, 1, "never two requests at once")
        XCTAssertGreaterThanOrEqual(e.stats.cancels, 1, "stale requests were cancelled")
        XCTAssertLessThanOrEqual(net.requests, 4, "every ~4 words, not every keystroke: \(net.requests)")

        for i in 0..<10 { e.tick(prov(text), eligible: true, now: at(t + 0.15 * Double(i + 1))) }
        await waitFor(e.peek(self.prov(text)) != nil)
        XCTAssertNotNil(e.peek(prov(text)))
        XCTAssertEqual(net.peak, 1)
    }

    func testFetchJoinsTheRequestInFlightAndReplaysPartials() async throws {
        let net = Net(); net.delayMs = 300
        let e = engine(net)
        e.tick(prov("fix the bug now"), eligible: true, now: at(0)); e.tick(prov("fix the bug now"), eligible: true, now: at(0.5))
        try await Task.sleep(nanoseconds: 80_000_000)
        let got = NSLock(); nonisolated(unsafe) var partials: [String] = []
        let f = try await e.fetch(prov("fix the bug now")) { t in got.lock(); partials.append(t); got.unlock() }
        XCTAssertEqual(f.source, .joined)
        XCTAssertEqual(net.requests, 1, "the box joined the speculative request")
        got.lock(); XCTAssertEqual(partials.first, "Rew", "the partial that already arrived is replayed"); got.unlock()
    }

    func testFetchStartsOneRequestWhenNothingRanAndDifferentSpansAreDifferentKeys() async throws {
        let net = Net(), e = engine(net)
        let f = try await e.fetch(prov("some typed text here"), onPartial: nil)
        XCTAssertEqual(f.source, .fresh)
        XCTAssertEqual(net.requests, 1)
        let locked = Provenance([Span(.typed, "some typed "), Span(.pasted, "text here")])
        XCTAssertNotEqual(SpeculativeEngine.key(prov("some typed text here")), SpeculativeEngine.key(locked), "same characters, other provenance")
        XCTAssertEqual(SpeculativeEngine.key(prov("a b")), SpeculativeEngine.key(prov("a b")))
    }

    func testCancelledRequestIsNeverCached() async throws {
        let net = Net(); net.delayMs = 500
        let e = engine(net)
        e.tick(prov("first text typed here"), eligible: true, now: at(0)); e.tick(prov("first text typed here"), eligible: true, now: at(0.5))
        try await Task.sleep(nanoseconds: 50_000_000)
        e.cancelInflight()
        try await Task.sleep(nanoseconds: 700_000_000)
        XCTAssertNil(e.peek(prov("first text typed here")))
        XCTAssertEqual(net.cancels, 1)
    }

    func testRequestsPerMinuteOfTypingStayLow() async throws {
        let net = Net(); net.delayMs = 250
        let e = engine(net)
        var t = 0.0, text = "", words = 0
        while t < 60 {

            for ch in 0..<6 {
                text += ch == 5 ? " " : "x"
                e.tick(prov(text), eligible: text.count >= 6, now: at(t)); t += 0.2
                try await Task.sleep(nanoseconds: 1_000_000)
            }
            words += 1
            if words % 7 == 0 { for _ in 0..<10 { e.tick(prov(text), eligible: true, now: at(t)); t += 0.15; try await Task.sleep(nanoseconds: 1_000_000) } }
        }
        let perMin = Double(net.requests) / t * 60
        print("requests: \(net.requests) in \(Int(t)) s of typing = \(String(format: "%.1f", perMin))/min, cancels \(e.stats.cancels)")
        XCTAssertLessThanOrEqual(perMin, 30)
        XCTAssertEqual(net.peak, 1)
    }

    func testBoxWaitsSevenSecondsFromTheFirstTypedCharacter() {
        var m = ListenMachine()
        XCTAssertEqual(m.snapshot(fieldID: 1, text: "", editableWords: 0, now: at(0), boxDelay: 7), .none)
        XCTAssertEqual(m.snapshot(fieldID: 1, text: "h", editableWords: 1, now: at(1), boxDelay: 7), .none, "first character at t=1")
        XCTAssertEqual(m.typingSince, at(1))
        XCTAssertEqual(m.snapshot(fieldID: 1, text: "hello there my friend", editableWords: 4, now: at(6.9), boxDelay: 7), .none)
        XCTAssertEqual(m.snapshot(fieldID: 1, text: "hello there my friend", editableWords: 4, now: at(7.9), boxDelay: 7), .none, "not 2 s after a pause: 7 s after the START")
        XCTAssertEqual(m.snapshot(fieldID: 1, text: "hello there my friend", editableWords: 4, now: at(8.0), boxDelay: 7), .show(words: 4))
        XCTAssertEqual(m.phase, .listening)
    }

    func testBoxDelayResetsWhenTextReturnsToTheStartAndOnAnotherField() {
        var m = ListenMachine()
        _ = m.snapshot(fieldID: 1, text: "", editableWords: 0, now: at(0), boxDelay: 7)
        _ = m.snapshot(fieldID: 1, text: "abc", editableWords: 1, now: at(1), boxDelay: 7)
        _ = m.snapshot(fieldID: 1, text: "", editableWords: 0, now: at(3), boxDelay: 7)
        XCTAssertNil(m.typingSince)
        _ = m.snapshot(fieldID: 1, text: "new", editableWords: 1, now: at(4), boxDelay: 7)
        XCTAssertEqual(m.snapshot(fieldID: 1, text: "new text", editableWords: 2, now: at(8), boxDelay: 7), .none, "clock restarted at t=4")
        XCTAssertEqual(m.snapshot(fieldID: 1, text: "new text", editableWords: 2, now: at(11), boxDelay: 7), .show(words: 2))
        var m2 = ListenMachine()
        _ = m2.snapshot(fieldID: 1, text: "", editableWords: 0, now: at(0), boxDelay: 7)
        _ = m2.snapshot(fieldID: 1, text: "typing", editableWords: 1, now: at(1), boxDelay: 7)
        XCTAssertEqual(m2.snapshot(fieldID: 2, text: "other", editableWords: 1, now: at(9), boxDelay: 7), .none, "another field: a new first sight, no box")
        XCTAssertNil(m2.typingSince)
    }

    func testBoxDelayZeroKeepsTheOldBehaviourAndPastedTextNeverStartsTheClock() {
        var m = ListenMachine()
        _ = m.snapshot(fieldID: 1, text: "", editableWords: 0)
        XCTAssertEqual(m.snapshot(fieldID: 1, text: "pls fix", editableWords: 2), .show(words: 2))
        var p = ListenMachine()
        _ = p.snapshot(fieldID: 1, text: "", editableWords: 0, now: at(0), boxDelay: 7)
        XCTAssertEqual(p.snapshot(fieldID: 1, text: "pasted only", editableWords: 0, now: at(1), boxDelay: 7), .none)
        XCTAssertNil(p.typingSince)
    }

    func testConfigKeysBoxDelayBothSpellingsAndDefaults() throws {
        XCTAssertEqual(TriggerConfig().boxDelayS, 7)
        XCTAssertTrue(TriggerConfig().speculate)
        let a = try JSONDecoder().decode(TriggerConfig.self, from: Data(#"{"box_delay_s": 5}"#.utf8))
        XCTAssertEqual(a.boxDelayS, 5)
        let b = try JSONDecoder().decode(TriggerConfig.self, from: Data(#"{"boxDelayS": 9, "speculate": false}"#.utf8))
        XCTAssertEqual(b.boxDelayS, 9); XCTAssertFalse(b.speculate)
        XCTAssertEqual(try JSONDecoder().decode(TriggerConfig.self, from: Data("{}".utf8)).boxDelayS, 7)
    }
}
