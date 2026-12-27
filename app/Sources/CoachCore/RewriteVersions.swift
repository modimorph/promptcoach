import Foundation

public struct RewriteVariation: Equatable {

    public var index: Int

    public var previous: [String]

    public var promptVersion: String?
    public var attempt: Int
    public init(index: Int, previous: [String], promptVersion: String? = nil, attempt: Int = 0) {
        self.index = index; self.previous = previous; self.promptVersion = promptVersion; self.attempt = attempt
    }
    static let styles = ["Use a different sentence order and different verbs.", "Start with the goal, then the details.",
                         "Write it as a short direct request with new wording.", "Lead with the problem, then ask for the result in other words."]

    public func temperature(base: Double) -> Double {
        guard index >= 2 else { return base }
        return min(max(base, 0.9) + 0.1 * Double(index - 2) + 0.15 * Double(attempt), 1.3)
    }

    public var seed: Int { 1009 * index + 17 + 7919 * attempt }

    public func promptHint() -> String {
        var s = "\n\nGive a different phrasing from the earlier versions below. This is version \(index). Write a clearly different version: "
            + Self.styles[(index + attempt) % Self.styles.count] + " Keep the meaning and every fact. Do not copy them."
        for (i, p) in previous.enumerated() {
            s += "\nEarlier version \(i + 1): <<<\(String(p.prefix(400)))>>>"
        }
        return s
    }
}

public struct LoggedVersion: Codable, Equatable {
    public var text: String
    public var temperature: Double?
    public var seed: Int?
    public var modelVersion: String?

    public var promptVersion: String?
    enum CodingKeys: String, CodingKey { case text, temperature, seed, modelVersion = "model_version", promptVersion = "prompt_version" }
    public init(text: String, temperature: Double? = nil, seed: Int? = nil, modelVersion: String? = nil, promptVersion: String? = nil) {
        self.text = text; self.temperature = temperature; self.seed = seed; self.modelVersion = modelVersion; self.promptVersion = promptVersion
    }
}

public struct VersionStore: Equatable {
    public private(set) var original = ""
    public private(set) var versions: [RewriteResult] = []
    public private(set) var params: [(temperature: Double?, seed: Int?)] = []

    public private(set) var shown = 0
    public init() {}

    public static func == (a: VersionStore, b: VersionStore) -> Bool {
        a.original == b.original && a.versions == b.versions && a.shown == b.shown
    }

    public var count: Int { versions.count }
    public var current: RewriteResult? { versions.indices.contains(shown) ? versions[shown] : nil }
    public var canFlip: Bool { versions.count > 1 }

    public var label: String? { versions.count > 1 ? "version \(shown + 1)/\(versions.count)" : nil }

    public var shownNumber: Int { versions.isEmpty ? 0 : shown + 1 }

    public mutating func reset(original: String) {
        self.original = original; versions = []; params = []; shown = 0
    }

    public mutating func add(_ r: RewriteResult, temperature: Double? = nil, seed: Int? = nil) {
        versions.append(r); params.append((temperature, seed)); shown = versions.count - 1
    }

    @discardableResult
    public mutating func step(_ d: Int) -> Bool {
        let n = min(max(shown + d, 0), max(versions.count - 1, 0))
        guard n != shown else { return false }
        shown = n; return true
    }

    public var texts: [String] { versions.map(\.text) }

    public var logged: [LoggedVersion] {
        versions.enumerated().map { i, r in
            LoggedVersion(text: r.text, temperature: params[i].temperature, seed: params[i].seed, modelVersion: r.modelVersion, promptVersion: r.promptVersion)
        }
    }
}
