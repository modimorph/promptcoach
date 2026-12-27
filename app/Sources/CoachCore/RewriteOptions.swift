import Foundation

public enum RewriteSize: String, CaseIterable, Codable, Sendable {
    case short, medium, long
    public var label: String { rawValue.capitalized }
}

public struct RewriteOptions: Equatable, Sendable {
    public var size: RewriteSize

    public var chatContext: String
    public var app: String = ""
    public init(size: RewriteSize = .medium, chatContext: String = "", app: String = "") { self.size = size; self.chatContext = chatContext; self.app = app }

    public var trimmedContext: String { chatContext.trimmingCharacters(in: .whitespacesAndNewlines) }
    public var hasContext: Bool { !trimmedContext.isEmpty }
    public var contextLines: Int { hasContext ? trimmedContext.split(whereSeparator: \.isNewline).count : 0 }

    public var cacheKey: String { "\(size.rawValue)|\(app)|\(trimmedContext)" }
}

public final class RewriteOptionsStore: @unchecked Sendable {
    private let lock = NSLock()
    private var value: RewriteOptions
    public init(_ v: RewriteOptions = RewriteOptions()) { value = v }
    public var current: RewriteOptions {
        get { lock.lock(); defer { lock.unlock() }; return value }
        set { lock.lock(); value = newValue; lock.unlock() }
    }
    public func setSize(_ s: RewriteSize) { lock.lock(); value.size = s; lock.unlock() }
    public func setApp(_ a: String) { lock.lock(); value.app = a; lock.unlock() }
    public func setContext(_ c: String) { lock.lock(); value.chatContext = c; lock.unlock() }
}

public struct SizeBand: Equatable { public var min: Double; public var max: Double; public var target: Double }

public enum RewritePrompt {
    public static let defaultBands: [RewriteSize: SizeBand] = [
        .short: SizeBand(min: 0.4, max: 0.7, target: 0.55),
        .medium: SizeBand(min: 0.9, max: 1.2, target: 1.05),
        .long: SizeBand(min: 1.25, max: 1.8, target: 1.45),
    ]
    public static let defaultContextMaxChars = 1500

    public static let fallbackSize: [RewriteSize: String] = [
        .short: #"LENGTH: SHORT. The message has {words} words. Your rewrite must have AT MOST {max} words (aim for {target}). Cut greetings, repetition and filler. Add nothing from the context. Keep every fact, the ask and any "not" or condition."#,
        .medium: #"LENGTH: MEDIUM. The message has {words} words. Your rewrite must have {min} to {max} words (aim for {target}): the same length as the message. Keep every point and every detail; change the wording, not the amount."#,
        .long: #"LENGTH: LONG. The message has {words} words. Your rewrite must have AT LEAST {min} words (aim for {target}). Make it fuller: give each point its own full sentence, name things instead of "it", and spell out the reason and the ask the message already implies. Use only facts from the message and the context; invent nothing. Never add new tasks, deadlines or opinions to reach the length."#,
    ]
    public static let fallbackContext = """
    CONTEXT: earlier lines of the conversation, for understanding only. They are not part of the message.
    <<<
    {context}
    >>>
    Use the context only to understand the message: who is who, what "it" or "this" means, the right names and terms. Spell names as the context spells them. Do not copy, summarize, quote or answer the context. Rewrite only the user's message.
    """

    public static func words(_ s: String) -> Int { s.split(whereSeparator: { $0.isWhitespace }).count }

    static func file(_ name: String, dir: String) -> String? {
        let p = NSString(string: dir).expandingTildeInPath + "/" + name
        guard let s = try? String(contentsOfFile: p, encoding: .utf8) else { return nil }
        let t = s.trimmingCharacters(in: .whitespacesAndNewlines)
        return t.isEmpty ? nil : t
    }

    public static func settings(dir: String) -> (bands: [RewriteSize: SizeBand], contextMaxChars: Int) {
        var bands = defaultBands, maxChars = defaultContextMaxChars
        if let t = file("size.json", dir: dir), let o = try? JSONSerialization.jsonObject(with: Data(t.utf8)) as? [String: Any] {
            for s in RewriteSize.allCases {
                if let b = o[s.rawValue] as? [String: Any], let lo = b["min"] as? Double, let hi = b["max"] as? Double, let tg = b["target"] as? Double,
                   lo > 0, hi >= lo { bands[s] = SizeBand(min: lo, max: hi, target: tg) }
            }
            if let m = o["contextMaxChars"] as? Int, m > 0 { maxChars = m }
        }
        return (bands, maxChars)
    }

    public static func versioned(_ base: String, version: String?, dir: String) -> String? {
        if let v = version, v.range(of: "^[A-Za-z0-9._-]{1,32}$", options: .regularExpression) != nil, let t = file("\(base)_\(v).txt", dir: dir) { return t }
        return file("\(base).txt", dir: dir)
    }

    public static func sizeLine(_ size: RewriteSize, text: String, dir: String, version: String? = nil, template: String? = nil) -> String {
        let n = max(1, words(text))
        let b = settings(dir: dir).bands[size] ?? defaultBands[size]!
        let lo = max(1, Int((Double(n) * b.min).rounded())), hi = max(lo + 1, Int((Double(n) * b.max).rounded()))
        let tg = min(max(Int((Double(n) * b.target).rounded()), lo), hi)
        let tpl = template ?? versioned("size_\(size.rawValue)", version: version, dir: dir) ?? fallbackSize[size]!
        return tpl.replacingOccurrences(of: "{words}", with: "\(n)").replacingOccurrences(of: "{min}", with: "\(lo)")
            .replacingOccurrences(of: "{max}", with: "\(hi)").replacingOccurrences(of: "{target}", with: "\(tg)")
    }

    public static func clippedContext(_ c: String, maxChars: Int) -> String {
        let t = c.trimmingCharacters(in: .whitespacesAndNewlines)
        guard t.count > maxChars else { return t }
        var tail = String(t.suffix(maxChars))
        if let nl = tail.firstIndex(where: \.isNewline), tail.distance(from: tail.startIndex, to: nl) < maxChars / 3 {
            tail = String(tail[tail.index(after: nl)...])
        }
        return tail
    }

    public static let fallbackHints = """
    NAMES: the message may describe these things without their name.
    {hints}
    Where the message clearly describes one of them, use its name for that same thing. If it does not, ignore the list. Do not add any name, technique, task, number or check that the message does not already describe.
    """

    public static func hintBlock(_ hints: [GlossaryHint], dir: String, version: String? = nil, template: String? = nil) -> String? {
        guard !hints.isEmpty else { return nil }
        let list = hints.map { "- \($0.term): \($0.meaning)" }.joined(separator: "\n")
        return (template ?? versioned("hints", version: version, dir: dir) ?? fallbackHints).trimmingCharacters(in: .whitespacesAndNewlines).replacingOccurrences(of: "{hints}", with: list)
    }

    public static func contextBlock(_ context: String, dir: String) -> String? {
        let max = settings(dir: dir).contextMaxChars
        let c = clippedContext(context, maxChars: max).replacingOccurrences(of: "<<<", with: "<<").replacingOccurrences(of: ">>>", with: ">>")
        guard !c.isEmpty else { return nil }
        return (file("context.txt", dir: dir) ?? fallbackContext).replacingOccurrences(of: "{context}", with: c)
    }

    public static func sentContext(_ context: String, dir: String) -> String {
        clippedContext(context, maxChars: settings(dir: dir).contextMaxChars)
    }
}
