import Foundation

public struct PostEditWatcher {
    public static let maxChars = 16000
    public static let graceSec = 0.5
    public enum Outcome: Equatable { case unchanged, edited(String) }

    public let rewrite: String
    public let started: Date
    public let windowSec: Double
    private var last: String?
    private var keyed = false

    public init(rewrite: String, started: Date = Date(), windowSec: Double = 20) {
        self.rewrite = rewrite; self.started = started; self.windowSec = windowSec
    }

    public mutating func key(at: Date = Date()) {
        let dt = at.timeIntervalSince(started)
        if dt >= Self.graceSec && dt < windowSec { keyed = true }
    }

    public mutating func observe(value: String?, at: Date = Date()) -> Outcome? {
        if let v = value, !v.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty { last = v }
        let expired = at.timeIntervalSince(started) >= windowSec
        guard value == nil || expired else { return nil }
        if keyed, let l = last, l != rewrite { return .edited(l) }
        return .unchanged
    }
}
