import XCTest
@testable import CoachCore

final class MaxTokensTests: XCTestCase {
    func testShortTextGetsFloor() {
        XCTAssertEqual(OpenAIRewriter.maxTokens(for: "fix the login", cap: 2048), 256)
    }

    func testLongTextScalesAndStaysUnderCap() {
        let t = String(repeating: "a", count: 1300)
        XCTAssertEqual(OpenAIRewriter.maxTokens(for: t, cap: 2048), 778)
        XCTAssertEqual(OpenAIRewriter.maxTokens(for: String(repeating: "a", count: 6000), cap: 2048), 2048)
    }

    func testBodyCarriesTheCap() {
        let r = OpenAIRewriter(config: CoachConfig())
        let b = r.body(String(repeating: "word ", count: 200), context: nil, variation: nil)
        XCTAssertEqual(b["max_tokens"] as? Int, 628)
    }
}
