import XCTest
@testable import CoachCore

final class PromptVersionTests: XCTestCase {

    private var labPrompts: String {
        URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().appendingPathComponent("lab/prompts").path
    }
    private func cfg() -> CoachConfig { var c = CoachConfig(); c.promptDir = labPrompts; return c }

    func testSafetyCopyEqualsTheSharedFile() throws {
        let file = try XCTUnwrap(PromptStore.text("v0", dir: labPrompts))
        XCTAssertEqual(PromptStore.fallbackV0.trimmingCharacters(in: .whitespacesAndNewlines), file)
        XCTAssertEqual(PromptStore.fallbackV9, try XCTUnwrap(PromptStore.text("v9", dir: labPrompts)))
        XCTAssertEqual(try String(contentsOfFile: labPrompts + "/BASE_VERSION", encoding: .utf8).trimmingCharacters(in: .whitespacesAndNewlines), "v0")
    }

    func testDefaultIsC2ForEveryVersion() {
        let c = cfg()
        XCTAssertFalse(c.systemPromptIsCustom)
        XCTAssertEqual((1...3).map { c.promptVersion(forIndex: $0) }, ["c2", "c2", "c2"])
        XCTAssertEqual(c.systemPrompt, PromptStore.text("c2", dir: labPrompts))
    }

    func testOldCycleStillWorksAndVersionsAlternate() {
        var c = cfg(); c.promptCycle = ["v0", "v6"]; c.systemPrompt = PromptStore.text("v0", dir: labPrompts)!
        XCTAssertEqual((1...5).map { c.promptVersion(forIndex: $0) }, ["v0", "v6", "v0", "v6", "v0"])
        XCTAssertEqual(c.resolvedPrompt("v0").text, PromptStore.text("v0", dir: labPrompts))
        XCTAssertEqual(c.resolvedPrompt("v6").text, PromptStore.text("v6", dir: labPrompts))
        XCTAssertNotEqual(c.resolvedPrompt("v6").text, c.resolvedPrompt("v0").text)
        XCTAssertEqual(c.resolvedPrompt("v6").version, "v6")
    }

    func testRequestUsesTheVersionsPromptAndReportsIt() {
        var c = cfg(); c.promptCycle = ["v0", "v6"]; c.systemPrompt = PromptStore.text("v0", dir: labPrompts)!
        let w = OpenAIRewriter(config: c)
        let first = w.body("helo", context: nil, variation: nil)
        let second = w.body("helo", context: nil, variation: RewriteVariation(index: 2, previous: ["Hello."], promptVersion: "v6"))
        let third = w.body("helo", context: nil, variation: RewriteVariation(index: 3, previous: ["Hello.", "Hi."], promptVersion: "v0"))
        func sys(_ b: [String: Any]) -> String { (b["messages"] as! [[String: String]])[0]["content"]! }
        XCTAssertTrue(sys(first).hasPrefix(PromptStore.fallbackV0.prefix(60)))
        XCTAssertTrue(sys(second).contains("B2/C1"))
        XCTAssertFalse(sys(first).contains("B2/C1")); XCTAssertFalse(sys(third).contains("B2/C1"))
        XCTAssertEqual(w.promptUsed(nil).version, "v0"); XCTAssertEqual(w.promptUsed(RewriteVariation(index: 2, previous: [], promptVersion: "v6")).version, "v6")
    }

    func testMissingFileFallsBackAndSaysSo() {
        var c = cfg(); c.promptCycle = ["v9", "v77"]
        XCTAssertEqual(c.resolvedPrompt("v77").version, "v9", "no file: the label must not claim v77")
    }

    func testConfigOverrideTurnsTheComparisonOff() throws {
        let d = try JSONDecoder().decode(CoachConfig.self, from: Data(#"{"systemPrompt":"Be terse."}"#.utf8))
        XCTAssertTrue(d.systemPromptIsCustom)
        XCTAssertEqual((1...3).map { d.promptVersion(forIndex: $0) }, ["custom", "custom", "custom"])
        XCTAssertEqual(d.resolvedPrompt("v6").text, "Be terse.")
        let plain = try JSONDecoder().decode(CoachConfig.self, from: Data("{}".utf8))
        XCTAssertFalse(plain.systemPromptIsCustom); XCTAssertEqual(plain.promptVersion(forIndex: 2), "c2")
    }

    func testPromptVersionIsLoggedPerVersionAndOnTheEvent() throws {
        var s = VersionStore(); s.reset(original: "helo")
        s.add(RewriteResult(text: "Hello.", latencyMs: 1, modelVersion: "m", promptVersion: "v0"))
        s.add(RewriteResult(text: "Hi there.", latencyMs: 1, modelVersion: "m", promptVersion: "v6"), temperature: 0.2, seed: 2035)
        var e = CoachEvent(source: "typed", app: "a.b", original: "helo", rewrite: "Hi there.", decision: "approve", finalText: "Hi there.", latencyMs: 1, modelVersion: "m")
        e.versions = s.logged; e.approvedVersion = s.shownNumber; e.promptVersion = s.current?.promptVersion
        let o = try JSONSerialization.jsonObject(with: JSONEncoder().encode(e)) as! [String: Any]
        XCTAssertEqual(o["prompt_version"] as? String, "v6"); XCTAssertEqual(o["approved_version"] as? Int, 2)
        XCTAssertEqual((o["versions"] as! [[String: Any]]).map { $0["prompt_version"] as? String }, ["v0", "v6"])
        XCTAssertEqual(s.label, "version 2/2", "the UI shows only version n/m")
        XCTAssertFalse((s.label ?? "").contains("v6"))
    }
}
