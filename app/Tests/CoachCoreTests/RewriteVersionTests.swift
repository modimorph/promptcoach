import XCTest
@testable import CoachCore

final class RewriteVersionTests: XCTestCase {
    private func r(_ t: String) -> RewriteResult { RewriteResult(text: t, latencyMs: 10, modelVersion: "m") }

    func testStoreLabelAndFlip() {
        var s = VersionStore(); s.reset(original: "helo")
        XCTAssertNil(s.label); XCTAssertEqual(s.shownNumber, 0)
        s.add(r("Hello.")); XCTAssertNil(s.label, "one version: no label")
        s.add(r("Hi there.")); XCTAssertEqual(s.label, "version 2/2")
        s.add(r("Greetings.")); XCTAssertEqual(s.label, "version 3/3")
        XCTAssertTrue(s.step(-1)); XCTAssertEqual(s.label, "version 2/3"); XCTAssertEqual(s.current?.text, "Hi there.")
        XCTAssertTrue(s.step(-1)); XCTAssertFalse(s.step(-1), "clamped at 1"); XCTAssertEqual(s.shownNumber, 1)
        XCTAssertTrue(s.step(1)); XCTAssertTrue(s.step(1)); XCTAssertFalse(s.step(1), "clamped at the last"); XCTAssertEqual(s.shownNumber, 3)
    }

    func testNewOriginalStartsOver() {
        var s = VersionStore(); s.reset(original: "a"); s.add(r("A.")); s.add(r("B."))
        s.reset(original: "a b")
        XCTAssertEqual(s.count, 0); XCTAssertNil(s.current); XCTAssertEqual(s.original, "a b")
    }

    func testNewVersionBecomesTheShownOne() {
        var s = VersionStore(); s.reset(original: "x"); s.add(r("one")); s.add(r("two")); _ = s.step(-1)
        s.add(r("three"))
        XCTAssertEqual(s.current?.text, "three"); XCTAssertEqual(s.shownNumber, 3)
    }

    func testVariationTemperatureIsEqualWithinARound() {
        let v2 = RewriteVariation(index: 2, previous: ["a"]), v3 = RewriteVariation(index: 3, previous: ["a", "b"])

        XCTAssertEqual(v2.temperature(base: 0.2), 0.9, accuracy: 1e-9, "version 2 jumps to 0.9: the small model repeats itself below that")
        XCTAssertEqual(v3.temperature(base: 0.2), 1.0, accuracy: 1e-9)
        XCTAssertEqual(RewriteVariation(index: 4, previous: []).temperature(base: 0.2), 1.1, accuracy: 1e-9)
        XCTAssertEqual(RewriteVariation(index: 2, previous: [], attempt: 1).temperature(base: 0.2), 1.05, accuracy: 1e-9)
        XCTAssertNotEqual(RewriteVariation(index: 2, previous: [], attempt: 1).seed, v2.seed)
        XCTAssertEqual(RewriteVariation(index: 99, previous: []).temperature(base: 0.2), 1.3, accuracy: 1e-9, "capped")
        XCTAssertNotEqual(v2.seed, v3.seed)
        XCTAssertTrue(v2.promptHint().contains("different phrasing"))
        XCTAssertTrue(v3.promptHint().contains("Earlier version 2"))
    }

    func testRequestBodyFirstVersusNewVersion() {
        var c = CoachConfig(); c.temperature = 0.2
        let w = OpenAIRewriter(config: c)
        let first = w.body("helo", context: nil, variation: nil)
        XCTAssertEqual(first["temperature"] as? Double, 0.2); XCTAssertNil(first["seed"])
        let msgs1 = first["messages"] as! [[String: String]]
        XCTAssertFalse(msgs1[0]["content"]!.contains("different phrasing"))
        let again = w.body("helo", context: nil, variation: RewriteVariation(index: 2, previous: ["Hello."]))
        XCTAssertEqual(again["temperature"] as? Double ?? 0, 0.9, accuracy: 1e-9)
        XCTAssertNotNil(again["seed"])
        let sys = (again["messages"] as! [[String: String]])[0]["content"]!
        XCTAssertTrue(sys.contains("different phrasing")); XCTAssertTrue(sys.contains("Hello."))
        XCTAssertEqual((again["messages"] as! [[String: String]])[1]["content"], "helo", "the user text is unchanged")
    }

    func testLogLinesCarryAllVersionsAndTheApprovedOne() throws {
        var s = VersionStore(); s.reset(original: "helo"); s.add(r("Hello.")); s.add(r("Hi."), temperature: 0.2, seed: 3043)
        var e = CoachEvent(source: "typed", app: "a.b", original: "helo", rewrite: "Hello.", decision: "approve", finalText: "Hello.", latencyMs: 1, modelVersion: "m")
        _ = s.step(-1)
        e.versions = s.logged; e.approvedVersion = s.shownNumber
        let data = try JSONEncoder().encode(e)
        let o = try JSONSerialization.jsonObject(with: data) as! [String: Any]
        XCTAssertEqual(o["approved_version"] as? Int, 1)
        let vs = o["versions"] as! [[String: Any]]
        XCTAssertEqual(vs.map { $0["text"] as? String }, ["Hello.", "Hi."])
        XCTAssertEqual(vs[1]["seed"] as? Int, 3043); XCTAssertEqual(vs[1]["temperature"] as? Double, 0.2)
        XCTAssertEqual(try JSONDecoder().decode(CoachEvent.self, from: data), e)

        let chosen = s.logged[e.approvedVersion! - 1].text
        let rejected = s.logged.enumerated().filter { $0.offset != e.approvedVersion! - 1 }.map(\.element.text)
        XCTAssertEqual(chosen, "Hello."); XCTAssertEqual(rejected, ["Hi."])
    }

    func testOldLinesStillDecode() throws {
        let line = #"{"id":"abcdefgh1","ts":"2026-11-20T10:00:00.000+03:00","source":"typed","app":"a","original":"x","rewrite":"y","decision":"deny","final_text":"x","latency_ms":1,"model_version":"m"}"#
        let e = try JSONDecoder().decode(CoachEvent.self, from: Data(line.utf8))
        XCTAssertNil(e.versions); XCTAssertNil(e.approvedVersion)
    }
}
