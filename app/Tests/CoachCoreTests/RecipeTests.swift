import XCTest
@testable import CoachCore

final class RecipeTests: XCTestCase {
    var dir = ""

    override func setUpWithError() throws {
        dir = NSTemporaryDirectory() + "recipe-\(UUID().uuidString)"
        try FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        try "BASE PROMPT".write(toFile: dir + "/rewrite_rx.txt", atomically: true, encoding: .utf8)
        try "CHAT PROMPT".write(toFile: dir + "/chat_rx.txt", atomically: true, encoding: .utf8)
        try "SIZE {words} words, {min}-{max}".write(toFile: dir + "/size_medium_rx.txt", atomically: true, encoding: .utf8)
        try "OLD BASE".write(toFile: dir + "/rewrite_old.txt", atomically: true, encoding: .utf8)
        let recipe = #"""
        {"name": "rx", "prompt": "rewrite_rx.txt", "sizes": {"medium": "size_medium_rx.txt"}, "temperature": 0.3, "hintLimit": 1,
         "types": {"chat": {"prompt": "chat_rx.txt", "examples": [{"input": "hey can u send it", "output": "Hey, can you send it?"}], "temperature": 0.25},
                   "long": {"prompt": "LONG INLINE PROMPT"}},
         "theme": {"prompt": "THEME {theme}: use {terms} where it fits.", "terms": 2, "minScore": 1}}
        """#
        try recipe.write(toFile: dir + "/rx.json", atomically: true, encoding: .utf8)
    }

    override func tearDownWithError() throws { try? FileManager.default.removeItem(atPath: dir) }

    func cfg(_ json: String) throws -> CoachConfig {
        try JSONDecoder().decode(CoachConfig.self, from: Data(json.replacingOccurrences(of: "DIR", with: dir).utf8))
    }

    func glossary() -> Glossary {
        Glossary(files: [GlossaryFile(domain: "agents", terms: [
            GlossaryTerm(term: "concurrency cap", meaning: "run at most N jobs", triggers: ["five agents", "one by one"], domain: "agents"),
            GlossaryTerm(term: "permission mode", meaning: "pre-approve safe calls", triggers: ["approval needed"], domain: "agents")])])
    }

    func testRecipeSetsPromptLabelAndSettings() throws {
        let c = try cfg(#"{"recipe": "rx", "recipeDir": "DIR", "promptDir": "DIR"}"#)
        XCTAssertEqual(c.loadedRecipe?.name, "rx")
        XCTAssertEqual(c.promptVersion(forIndex: 1), "rx")
        XCTAssertEqual(c.systemPrompt, "BASE PROMPT")
        XCTAssertEqual(c.temperature, 0.3)
        XCTAssertEqual(c.hintLimit, 1)
    }

    func testExplicitConfigKeysWinOverTheRecipe() throws {
        let c = try cfg(#"{"recipe": "rx", "recipeDir": "DIR", "promptDir": "DIR", "temperature": 0.5}"#)
        XCTAssertEqual(c.temperature, 0.5)
    }

    func testPromptCycleAloneStillSwitchesTheOldWay() throws {
        let c = try cfg(#"{"promptCycle": ["old"], "recipeDir": "DIR", "promptDir": "DIR"}"#)
        XCTAssertNil(c.loadedRecipe)
        XCTAssertEqual(c.promptVersion(forIndex: 1), "old")
        XCTAssertEqual(c.systemPrompt, "OLD BASE")
    }

    func testMissingRecipeFallsBackToThePromptCycle() throws {
        let c = try cfg(#"{"recipe": "nope", "recipeDir": "DIR", "promptDir": "DIR", "promptCycle": ["old"]}"#)
        XCTAssertNil(c.loadedRecipe)
        XCTAssertEqual(c.systemPrompt, "OLD BASE")
    }

    func testCustomSystemPromptIgnoresTheRecipe() throws {
        let c = try cfg(#"{"recipe": "rx", "recipeDir": "DIR", "promptDir": "DIR", "systemPrompt": "Be terse."}"#)
        XCTAssertNil(c.loadedRecipe)
        XCTAssertEqual(c.promptVersion(forIndex: 1), "custom")
    }

    func testTextTypes() {
        XCTAssertEqual(TextType.classify("hey Sam, can we move the call?"), "chat")
        XCTAssertEqual(TextType.classify("check why the login breaks"), "request")
        XCTAssertEqual(TextType.classify("first fix the save. second add export. also check login."), "long")
        XCTAssertEqual(TextType.classify("a\nb\nc"), "long")
        XCTAssertEqual(TextType.classify(""), "request")
    }

    func testTypePromptExamplesThemeAndSizeOrder() throws {
        let c = try cfg(#"{"recipe": "rx", "recipeDir": "DIR", "promptDir": "DIR", "glossaryHints": false}"#)
        let rw = OpenAIRewriter(config: c, glossary: glossary())
        let b = rw.body("hey Sam, the laptop stalls with five agents, approval needed for each", context: nil, variation: nil,
                        options: RewriteOptions(size: .medium, chatContext: ""))
        let m = try XCTUnwrap(b["messages"] as? [[String: String]])
        XCTAssertEqual(m.map { $0["role"]! }, ["system", "user", "assistant", "user"])
        XCTAssertEqual(m[1]["content"], "hey can u send it")
        let sys = m[0]["content"]!
        XCTAssertTrue(sys.hasPrefix("CHAT PROMPT"))
        XCTAssertTrue(sys.contains("THEME agents: use concurrency cap, permission mode where it fits."))
        XCTAssertTrue(sys.hasSuffix("SIZE 12 words, 12-13") || sys.range(of: "SIZE 12 words, \\d+-\\d+$", options: .regularExpression) != nil)
        XCTAssertLessThan(sys.range(of: "THEME")!.lowerBound, sys.range(of: "SIZE")!.lowerBound)
        XCTAssertEqual(b["temperature"] as? Double, 0.25)
    }

    func testRequestTypeUsesTheBasePromptAndNoExamples() throws {
        let c = try cfg(#"{"recipe": "rx", "recipeDir": "DIR", "promptDir": "DIR", "glossaryHints": false}"#)
        let rw = OpenAIRewriter(config: c, glossary: nil)
        let b = rw.body("check why the login breaks", context: nil, variation: nil, options: RewriteOptions(size: .medium, chatContext: ""))
        let m = try XCTUnwrap(b["messages"] as? [[String: String]])
        XCTAssertEqual(m.count, 2)
        XCTAssertTrue(m[0]["content"]!.hasPrefix("BASE PROMPT"))
        XCTAssertFalse(m[0]["content"]!.contains("THEME"))
        XCTAssertEqual(b["temperature"] as? Double, 0.3)
        let long = rw.body("first fix the save. second add export. also check login.", context: nil, variation: nil, options: RewriteOptions(size: .medium, chatContext: ""))
        XCTAssertTrue(((long["messages"] as? [[String: String]])?[0]["content"] ?? "").hasPrefix("LONG INLINE PROMPT"))
    }

    func testShippedV10RecipeMatchesThePromptCyclePath() throws {
        let lab = NSString("~/cluster/prompt-coach/lab").expandingTildeInPath
        let withRecipe = try cfg(#"{"recipe": "v10", "recipeDir": "\#(lab)/recipes"}"#)
        let without = try cfg(#"{"promptCycle": ["v10"]}"#)
        XCTAssertEqual(withRecipe.loadedRecipe?.name, "v10")
        XCTAssertEqual(withRecipe.loadedRecipe?.hints, "hints.txt")
        XCTAssertNil(without.loadedRecipe)
        let hintsHead = try XCTUnwrap(String(contentsOfFile: lab + "/prompts/hints.txt", encoding: .utf8).trimmingCharacters(in: .whitespacesAndNewlines).split(separator: "\n").last.map(String.init))
        let glossed = OpenAIRewriter(config: withRecipe, glossary: Glossary.load()).body("an order is processed twice when i start five workers, can we handle the queue one item at a time",
                                                                                          context: nil, variation: nil, options: RewriteOptions(size: .medium, chatContext: ""))
        let sys = try XCTUnwrap((glossed["messages"] as? [[String: String]])?.first?["content"])
        XCTAssertTrue(sys.contains(hintsHead), "default hints text expected")
        XCTAssertFalse(FileManager.default.fileExists(atPath: lab + "/prompts/hints_v10.txt"))
        let g = Glossary.load()
        for t in ["pls look why the save icon fail", "the laptop runs hot, can we handle the merge queue one item at a time with a check",
                  "hey Sam, sorry i was late", "first fix the save.\nsecond add csv export.\nthird check the slow login."] {
            for size in [RewriteSize.short, .medium, .long] {
                let o = RewriteOptions(size: size, chatContext: "")
                let a = try JSONSerialization.data(withJSONObject: OpenAIRewriter(config: withRecipe, glossary: g).body(t, context: nil, variation: nil, options: o), options: [.sortedKeys])
                let b = try JSONSerialization.data(withJSONObject: OpenAIRewriter(config: without, glossary: g).body(t, context: nil, variation: nil, options: o), options: [.sortedKeys])
                XCTAssertEqual(a, b, "\(size) \(t)")
            }
        }
    }

    func testAppDecidesTheTypeFirst() throws {
        XCTAssertEqual(TextType.classify("check why the login breaks", app: "com.tinyspeck.slackmacgap", recipe: nil), "chat")
        XCTAssertEqual(TextType.classify("first fix it. second test it. also ship it.", app: "net.whatsapp.WhatsApp", recipe: nil), "chat")
        XCTAssertEqual(TextType.classify("hey, check why the login breaks", app: "com.stablyai.orca", recipe: nil), "request")
        XCTAssertEqual(TextType.classify("first fix it. second test it. also ship it.", app: "com.apple.Terminal", recipe: nil), "long")
        XCTAssertEqual(TextType.classify("hey Sam, can we move the call?", app: "com.apple.TextEdit", recipe: nil), "chat")
        XCTAssertEqual(TextType.classify("check why the login breaks", app: "", recipe: nil), "request")
        var r = try XCTUnwrap(Recipe.load("rx", dir: dir)); r.chatApps = ["my.chat.app"]
        XCTAssertEqual(TextType.classify("check why the login breaks", app: "my.chat.app", recipe: r), "chat")
        XCTAssertEqual(TextType.classify("check why the login breaks", app: "com.tinyspeck.slackmacgap", recipe: r), "request")
    }

    func testChatAppPicksTheChatRule() throws {
        let c = try cfg(#"{"recipe": "rx", "recipeDir": "DIR", "promptDir": "DIR", "glossaryHints": false}"#)
        let rw = OpenAIRewriter(config: c, glossary: nil)
        let b = rw.body("check why the login breaks", context: nil, variation: nil, options: RewriteOptions(size: .medium, chatContext: "", app: "com.tinyspeck.slackmacgap"))
        XCTAssertTrue(((b["messages"] as? [[String: String]])?[0]["content"] ?? "").hasPrefix("CHAT PROMPT"))
    }

    func testV10WithoutTypesIgnoresTheApp() throws {
        let lab = NSString("~/cluster/prompt-coach/lab").expandingTildeInPath
        let c = try cfg(#"{"recipe": "v10", "recipeDir": "\#(lab)/recipes"}"#)
        XCTAssertNil(c.loadedRecipe?.types)
        let rw = OpenAIRewriter(config: c, glossary: Glossary.load())
        for app in ["com.tinyspeck.slackmacgap", "com.stablyai.orca", "com.apple.TextEdit"] {
            let a = try JSONSerialization.data(withJSONObject: rw.body("hey Sam, sorry i was late", context: nil, variation: nil, options: RewriteOptions(size: .medium, chatContext: "", app: app)), options: [.sortedKeys])
            let b = try JSONSerialization.data(withJSONObject: rw.body("hey Sam, sorry i was late", context: nil, variation: nil, options: RewriteOptions(size: .medium, chatContext: "")), options: [.sortedKeys])
            XCTAssertEqual(a, b, app)
        }
    }
}
