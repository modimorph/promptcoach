import XCTest
@testable import CoachCore

final class RequestParityTests: XCTestCase {
    func testAppRouteBuildsTheSameBodyAsTheRequestBodyFlag() throws {
        let cfg = CoachConfig()
        let app = FailoverRewriter(config: cfg).routes[0].rewriter
        let flag = OpenAIRewriter(config: cfg, glossary: cfg.glossaryHints || cfg.loadedRecipe?.theme != nil ? Glossary.load(dir: cfg.glossaryDir) : nil)
        for t in ["pls look why the save icon fail", "the laptop runs hot, can we handle the merge queue one item at a time with a check",
                  "first fix the save.\nsecond add csv export.\nthird check the slow login."] {
            let a = app.body(t, context: nil, variation: nil, options: RewriteOptions(size: .medium, chatContext: ""))
            let b = flag.body(t, context: nil, variation: nil, options: RewriteOptions(size: .medium, chatContext: ""))
            let ja = try JSONSerialization.data(withJSONObject: a, options: [.sortedKeys])
            let jb = try JSONSerialization.data(withJSONObject: b, options: [.sortedKeys])
            XCTAssertEqual(ja, jb)
        }
        XCTAssertEqual(app.promptUsed(nil).version, "c2")
    }
}
