import XCTest
@testable import CoachCore

final class GlossaryHintTests: XCTestCase {
    static let repoGlossary = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
        .deletingLastPathComponent().deletingLastPathComponent().appendingPathComponent("lab/glossary").path

    lazy var glossary = Glossary.load(dir: Self.repoGlossary)

    func testSeedGlossaryLoads() {
        XCTAssertGreaterThanOrEqual(glossary.terms.count, 171)
        for t in glossary.terms {
            XCTAssertFalse(t.meaning.isEmpty, t.term)
            XCTAssertFalse(t.triggers.isEmpty, t.term)
        }
        XCTAssertTrue(glossary.terms.contains { $0.term == "profiling" && $0.isLever })
    }

    func testDescribedThingGetsItsName() {
        XCTAssertEqual(glossary.hints(for: "is there a way to make sure an order is never processed twice when the client retries").first?.term, "idempotency key")
        XCTAssertEqual(glossary.hints(for: "the title row stays at the top of the table while the list scrolls").first?.term, "sticky header (position: sticky)")
    }

    func testLeversAreNeverHints() {
        let names = glossary.hints(for: "make this process faster, the nightly ingest is too slow, fix the bug").map(\.term)
        for lever in ["profiling", "caching", "batching", "root cause", "regression test"] { XCTAssertFalse(names.contains(lever), "\(names)") }
    }

    func testPlainTextGetsNoHints() {
        XCTAssertTrue(glossary.hints(for: "thanks for the update, see you tomorrow").isEmpty)
        XCTAssertTrue(glossary.hints(for: "").isEmpty)
    }

    func testNamedAlreadyIsNotHinted() {
        XCTAssertTrue(glossary.hints(for: "add an idempotency key so an order is never processed twice").isEmpty)
    }

    func testLongTextIsFastAndBounded() {
        let long = String(repeating: "an order is processed twice and the title row scrolls away ", count: 3000)
        let t0 = Date()
        let h = glossary.hints(for: long)
        XCTAssertLessThanOrEqual(h.count, 2)
        XCTAssertLessThan(Date().timeIntervalSince(t0) * 1000, 500)
        let t1 = Date()
        for _ in 0..<200 { _ = glossary.hints(for: "is there a way to make sure an order is never processed twice when the client retries") }
        XCTAssertLessThan(Date().timeIntervalSince(t1) * 1000 / 200, 5)
    }

    func testHintGoesIntoThePromptBeforeTheSizeLineAndOnlyThen() {
        var c = CoachConfig(); c.glossaryDir = Self.repoGlossary
        let rw = OpenAIRewriter(config: c)
        let sys = { (t: String) -> String in ((rw.body(t, context: nil, variation: nil)["messages"] as! [[String: String]])[0])["content"]! }
        let named = sys("is there a way to make sure an order is never processed twice when the client retries")
        XCTAssertTrue(named.contains("- idempotency key:"))
        let a = named.range(of: "NAMES:")!.lowerBound, b = named.range(of: "\n\n", options: .backwards)!.lowerBound
        XCTAssertLessThan(a, b)
        XCTAssertFalse(sys("thanks for the update, see you tomorrow").contains("NAMES:"))
        c.glossaryHints = false
        XCTAssertFalse(((OpenAIRewriter(config: c).body("an order is processed twice", context: nil, variation: nil)["messages"] as! [[String: String]])[0])["content"]!.contains("NAMES:"))
    }

    func testEditableFileIsPickedUpFromAnyDir() throws {
        let dir = NSTemporaryDirectory() + "gl-\(UUID().uuidString)"
        try FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(atPath: dir) }
        let f = GlossaryFile(domain: "Test", terms: [GlossaryTerm(term: "debounce", meaning: "wait for quiet before acting", triggers: ["fires too often"])])
        try JSONEncoder().encode(f).write(to: URL(fileURLWithPath: dir + "/test.json"))
        try Data("not json".utf8).write(to: URL(fileURLWithPath: dir + "/broken.json"))
        XCTAssertEqual(Glossary.load(dir: dir).hints(for: "the save fires too often").map(\.term), ["debounce"])
        XCTAssertTrue(Glossary.load(dir: dir + "/missing").terms.isEmpty)
    }

    func testWriteVerifyToleratesSmartQuotesAndTrailingSpace() {
        XCTAssertTrue(WriteVerify.sameText("Don\u{2019}t stop. \n", "Don't stop."))
        XCTAssertTrue(WriteVerify.sameText("a \u{201C}b\u{201D}\r\nc", "a \"b\"\nc"))
        XCTAssertFalse(WriteVerify.sameText("Don't stop.", "Do stop."))
    }
}
