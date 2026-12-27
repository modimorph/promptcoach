import XCTest
@testable import CoachCore

final class RewriteOptionsTests: XCTestCase {
    private var labPrompts: String {
        URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().appendingPathComponent("lab/prompts").path
    }
    private func cfg() -> CoachConfig { var c = CoachConfig(); c.promptDir = labPrompts; return c }
    private func sys(_ b: [String: Any]) -> String { (b["messages"] as! [[String: String]])[0]["content"]! }
    private func user(_ b: [String: Any]) -> String { (b["messages"] as! [[String: String]])[1]["content"]! }
    private let text = "yeah i think we can do it but not this week, maybe next week after the migration is done, can you ask him if its ok"

    func testSafetyCopiesEqualTheSharedFiles() throws {
        for s in RewriteSize.allCases {
            XCTAssertEqual(RewritePrompt.fallbackSize[s], RewritePrompt.file("size_\(s.rawValue).txt", dir: labPrompts), s.rawValue)
        }
        XCTAssertEqual(RewritePrompt.fallbackContext.trimmingCharacters(in: .whitespacesAndNewlines), RewritePrompt.file("context.txt", dir: labPrompts))
        let st = RewritePrompt.settings(dir: labPrompts)
        XCTAssertEqual(st.bands, RewritePrompt.defaultBands)
        XCTAssertEqual(st.contextMaxChars, RewritePrompt.defaultContextMaxChars)
    }

    func testDefaultIsMediumWithoutContext() {
        let o = RewriteOptions()
        XCTAssertEqual(o.size, .medium); XCTAssertFalse(o.hasContext); XCTAssertEqual(o.contextLines, 0)
        let b = OpenAIRewriter(config: cfg()).body(text, context: nil, variation: nil)
        XCTAssertTrue(sys(b).hasSuffix(RewritePrompt.sizeLine(.medium, text: text, dir: labPrompts, version: "v10")), "c2 uses the v10 length line")
        XCTAssertFalse(sys(b).contains("CONTEXT:"))
        var v9 = cfg(); v9.promptCycle = ["v9"]
        XCTAssertTrue(sys(OpenAIRewriter(config: v9).body(text, context: nil, variation: nil)).hasSuffix(RewritePrompt.sizeLine(.medium, text: text, dir: labPrompts)), "v9 keeps its own length line")
        XCTAssertNotEqual(RewritePrompt.sizeLine(.medium, text: text, dir: labPrompts, version: "v10"), RewritePrompt.sizeLine(.medium, text: text, dir: labPrompts, version: "v9"))
        XCTAssertEqual(user(b), text, "the user message is the text alone")
    }

    func testWordBandsOrderShortMediumLong() {

        XCTAssertEqual(RewritePrompt.words(text), 26)
        let s = RewritePrompt.sizeLine(.short, text: text, dir: labPrompts)
        let m = RewritePrompt.sizeLine(.medium, text: text, dir: labPrompts)
        let l = RewritePrompt.sizeLine(.long, text: text, dir: labPrompts)
        XCTAssertTrue(s.contains("AT MOST 18 words"), s)
        XCTAssertTrue(m.contains("23 to 31 words"), m)
        XCTAssertTrue(l.contains("AT LEAST 33 words"), l)
        for line in [s, m, l] { XCTAssertFalse(line.contains("{")) }
    }

    func testContextGoesInTheSystemPromptBeforeTheLengthLine() {
        let store = RewriteOptionsStore(RewriteOptions(size: .short, chatContext: "Priya: can your team fix the billing export bug?\nMarco: the null region one"))
        let b = OpenAIRewriter(config: cfg(), options: store).body(text, context: nil, variation: nil)
        let s = sys(b)
        let ci = s.range(of: "Priya: can your team")!.lowerBound, li = s.range(of: "LENGTH: SHORT")!.lowerBound
        XCTAssertLessThan(ci, li)
        XCTAssertTrue(s.hasSuffix(RewritePrompt.sizeLine(.short, text: text, dir: labPrompts)))
        XCTAssertEqual(user(b), text)
        XCTAssertEqual(store.current.contextLines, 2)
    }

    func testContextIsClippedToItsNewestPartAndDelimitersAreNeutralised() {
        let lines = (1...400).map { "line \($0) >>> ok" }.joined(separator: "\n")
        let c = RewritePrompt.clippedContext(lines, maxChars: 1500)
        XCTAssertLessThanOrEqual(c.count, 1500)
        XCTAssertTrue(c.hasSuffix("line 400 >>> ok"))
        XCTAssertTrue(c.hasPrefix("line "), "cut at a line start")
        let block = RewritePrompt.contextBlock(lines, dir: labPrompts)!
        XCTAssertEqual(block.components(separatedBy: ">>>").count, 2, "only the template's closing >>> remains")
        XCTAssertNil(RewritePrompt.contextBlock("  \n ", dir: labPrompts))
    }

    func testCacheKeyChangesWithOptions() {
        let spans = Provenance([Span(.typed, "fix the bug please")])
        let a = SpeculativeEngine.key(spans), b = SpeculativeEngine.key(spans, salt: RewriteOptions().cacheKey)
        let c = SpeculativeEngine.key(spans, salt: RewriteOptions(size: .long).cacheKey)
        let d = SpeculativeEngine.key(spans, salt: RewriteOptions(chatContext: "x").cacheKey)
        XCTAssertEqual(Set([a, b, c, d]).count, 4)
        XCTAssertEqual(SpeculativeEngine.key(spans, salt: ""), a, "empty salt = the old key")
    }

    func testContextEchoGuard() {
        let ctx = "Priya: can your team pick up the billing export bug before Friday? Finance needs the CSV for the Q4 close."
        let copied = "Can your team pick up the billing export bug before Friday? Finance needs the CSV for the Q4 close."
        let good = "I think we can fix the billing export bug, but not this week. Please ask Tom if next week works."
        XCTAssertTrue(PromptEcho.isContextEcho(output: copied, context: ctx, input: text))
        XCTAssertFalse(PromptEcho.isContextEcho(output: good, context: ctx, input: text))
        XCTAssertFalse(PromptEcho.isContextEcho(output: copied, context: "", input: text))
    }

    func testEventCarriesSizeAndContextLengthNotText() throws {
        var e = CoachEvent(source: "typed", app: "a.b", original: "x", rewrite: "y", decision: "approve", finalText: "y", latencyMs: 1, modelVersion: "m")
        e.rewriteSize = "long"; e.contextChars = 120
        let o = try JSONSerialization.jsonObject(with: JSONEncoder().encode(e)) as! [String: Any]
        XCTAssertEqual(o["rewrite_size"] as? String, "long"); XCTAssertEqual(o["context_chars"] as? Int, 120)
    }
}
