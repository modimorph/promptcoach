import Foundation

public struct RecipeExample: Codable, Equatable, Sendable {
    public var input: String
    public var output: String
    public init(input: String, output: String) { self.input = input; self.output = output }
}

public struct RecipeType: Codable, Equatable, Sendable {
    public var prompt: String?
    public var examples: [RecipeExample]?
    public var temperature: Double?
    public var endpoint: EndpointConfig?
    public init(prompt: String? = nil, examples: [RecipeExample]? = nil, temperature: Double? = nil, endpoint: EndpointConfig? = nil) {
        self.prompt = prompt; self.examples = examples; self.temperature = temperature; self.endpoint = endpoint
    }
}

public struct RecipeTheme: Codable, Equatable, Sendable {
    public var prompt: String
    public var terms: Int?
    public var minScore: Int?
}

public struct Recipe: Codable, Equatable, Sendable {
    public var name: String
    public var prompt: String
    public var sizes: [String: String]?
    public var hints: String?
    public var temperature: Double?
    public var maxTokens: Int?
    public var hintLimit: Int?
    public var glossaryHints: Bool?
    public var types: [String: RecipeType]?
    public var theme: RecipeTheme?
    public var chatApps: [String]?
    public var requestApps: [String]?

    public static var defaultDir: String { NSString("~/cluster/prompt-coach/lab/recipes").expandingTildeInPath }

    public static func load(_ name: String, dir: String) -> Recipe? {
        guard name.range(of: "^[A-Za-z0-9._-]{1,48}$", options: .regularExpression) != nil else { return nil }
        let path = (NSString(string: dir).expandingTildeInPath as NSString).appendingPathComponent("\(name).json")
        guard let d = FileManager.default.contents(atPath: path) else { return nil }
        do { return try JSONDecoder().decode(Recipe.self, from: d) } catch { NSLog("PromptCoach: recipe \(name) unreadable: \(error)"); return nil }
    }

    public static func text(_ ref: String, dir: String) -> String? {
        guard ref.hasSuffix(".txt") else { return ref }
        guard !ref.contains("/"), !ref.hasPrefix(".") else { return nil }
        let p = (NSString(string: dir).expandingTildeInPath as NSString).appendingPathComponent(ref)
        return (try? String(contentsOfFile: p, encoding: .utf8))?.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    public func rule(for type: String) -> RecipeType? { types?[type] }
}

public enum TextType {
    public static let defaultChatApps = ["com.tinyspeck.slackmacgap", "net.whatsapp.WhatsApp", "desktop.WhatsApp", "com.apple.MobileSMS",
                                         "ru.keepcoder.Telegram", "org.telegram.desktop", "com.hnc.Discord", "com.microsoft.teams2",
                                         "com.microsoft.teams", "com.facebook.archon", "org.whispersystems.signal-desktop"]
    public static let defaultRequestApps = ["com.apple.Terminal", "com.googlecode.iterm2", "com.stablyai.orca", "dev.warp.Warp-Stable",
                                            "com.mitchellh.ghostty", "net.kovidgoyal.kitty", "io.alacritty", "com.github.wez.wezterm",
                                            "com.openai.chat", "com.anthropic.claudefordesktop", "com.microsoft.VSCode",
                                            "com.todesktop.230313mzl4w4u92", "com.exafunction.windsurf"]

    public static func classify(_ text: String, app: String, recipe: Recipe?) -> String {
        let chat = recipe?.chatApps ?? defaultChatApps, req = recipe?.requestApps ?? defaultRequestApps
        if !app.isEmpty, chat.contains(app) { return "chat" }
        let byText = classify(text)
        if !app.isEmpty, req.contains(app), byText == "chat" { return "request" }
        return byText
    }

    static let greetings: Set<String> = ["hi", "hey", "hello", "dear", "thanks", "thank", "sorry", "morning", "good", "yo", "salam"]
    static let askMarkers = ["first", "second", "third", "also", "then", "finally", "and please", "plus"]

    public static func classify(_ text: String) -> String {
        let words = text.lowercased().split(whereSeparator: { !($0.isLetter || $0.isNumber || $0 == "'") }).map(String.init)
        guard !words.isEmpty else { return "request" }
        let lines = text.split(separator: "\n").filter { !$0.trimmingCharacters(in: .whitespaces).isEmpty }.count
        let asks = askMarkers.reduce(0) { n, m in n + (m.contains(" ") ? text.lowercased().components(separatedBy: m).count - 1 : words.filter { $0 == m }.count) }
        if words.count >= 45 || asks >= 3 || lines >= 3 { return "long" }
        if greetings.contains(words[0]) { return "chat" }
        return "request"
    }
}

public enum LocalNetwork {
    public static func allowed(_ url: String) -> Bool {
        guard let c = URLComponents(string: url.trimmingCharacters(in: .whitespaces)),
              let scheme = c.scheme?.lowercased(), scheme == "http" || scheme == "https",
              c.user == nil, c.password == nil, let raw = c.host, !raw.isEmpty else { return false }
        return allowedHost(raw)
    }

    public static func allowedHost(_ raw: String) -> Bool {
        let host = raw.lowercased()
        guard host.allSatisfy({ $0.isASCII && ($0.isLetter || $0.isNumber || $0 == "." || $0 == "-") }), !host.hasSuffix(".") else { return false }
        if host == "localhost" { return true }
        let labels = host.split(separator: ".", omittingEmptySubsequences: false)
        if labels.contains(where: \.isEmpty) { return false }
        if host.hasSuffix(".local") || host.hasSuffix(".ts.net") { return labels.count >= (host.hasSuffix(".ts.net") ? 3 : 2) }
        guard labels.count == 4, labels.allSatisfy({ $0.count <= 3 && $0.allSatisfy(\.isNumber) }) else { return false }
        let p = labels.compactMap { Int($0) }
        guard p.count == 4, p.allSatisfy({ (0...255).contains($0) }) else { return false }
        return p[0] == 10 || p[0] == 127 || (p[0] == 192 && p[1] == 168) || (p[0] == 172 && (16...31).contains(p[1])) || (p[0] == 100 && (64...127).contains(p[1]))
    }

    public static func host(_ url: String) -> String { URLComponents(string: url.trimmingCharacters(in: .whitespaces))?.host ?? url }
}

public final class LocalRedirectGuard: NSObject, URLSessionTaskDelegate, @unchecked Sendable {
    public static let shared = LocalRedirectGuard()
    public func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                           newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
        let to = request.url?.absoluteString ?? ""
        if LocalNetwork.allowed(to) { completionHandler(request); return }
        NSLog("PromptCoach: refused redirect to \(LocalNetwork.host(to)): not on the home network")
        completionHandler(nil)
    }
}
