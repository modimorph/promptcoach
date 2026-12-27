import Foundation

public struct ListenMachine: Equatable {
    public enum Phase: Equatable { case idle, listening, rewriting, ready }
    public enum Action: Equatable {
        case none
        case show(words: Int)
        case listening(words: Int)
        case cancelRequest(words: Int)
    }
    public private(set) var phase = Phase.idle
    public private(set) var words = 0
    private var baselineField: Int?
    private var baselineText: String?
    private var quiet: Set<String> = []
    public init() {}

    public static func words(_ s: String) -> Int { s.split(whereSeparator: { $0.isWhitespace }).count }

    public private(set) var typingSince: Date?

    public private(set) var lastChange: Date?
    private var lastText: String?

    public mutating func snapshot(fieldID: Int, text: String, editableWords: Int, now: Date = Date(), boxDelay: TimeInterval = 0,
                                  earlyAfter: TimeInterval? = nil) -> Action {
        guard phase == .idle else { return .none }
        if baselineField != fieldID { baselineField = fieldID; baselineText = text; quiet = []; typingSince = nil; lastText = text; return .none }
        if text != lastText { lastText = text; lastChange = now }
        if text == baselineText { typingSince = nil; return .none }
        if quiet.contains(text) { baselineText = text; typingSince = nil; return .none }
        guard editableWords > 0 else { typingSince = nil; return .none }
        if typingSince == nil { typingSince = now }
        let early = earlyAfter.map { now.timeIntervalSince(lastChange ?? now) >= $0 } ?? false
        guard early || now.timeIntervalSince(typingSince!) >= boxDelay else { return .none }
        baselineText = text; typingSince = nil
        phase = .listening; words = editableWords; quiet = []
        return .show(words: editableWords)
    }

    public mutating func textChanged(editableWords: Int) -> Action {
        guard phase != .idle else { return .none }
        let wasRunning = phase == .rewriting
        phase = .listening; words = editableWords
        return wasRunning ? .cancelRequest(words: editableWords) : .listening(words: editableWords)
    }

    public mutating func rewriteStarted() { phase = .rewriting }

    public mutating func rewriteReady() { if phase == .rewriting { phase = .ready } }

    public mutating func closed(quietTexts: [String]) {
        phase = .idle; words = 0; baselineText = nil; typingSince = nil; quiet = Set(quietTexts)
    }
}
