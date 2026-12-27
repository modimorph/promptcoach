import Foundation

public struct StaleRecovery: Equatable {
    private var key: String?
    private var since = Date.distantPast
    private var blocked: String?
    public init() {}

    public static func recoverable(_ i: BoxIssue?) -> Bool { i == .fieldChanged || i == .tooShort || i == .caretMoved }

    public mutating func poll(issue: BoxIssue?, capturable: Bool, text: String, eligible: Bool, inflight: Bool,
                              now: Date, pauseMs: Int) -> Bool {
        if let b = blocked, b != text { blocked = nil }
        guard StaleRecovery.recoverable(issue), capturable, !inflight else { key = nil; return false }
        let k = "\(issue!)\u{1}\(text)"
        if key != k { key = k; since = now; return false }
        guard eligible, blocked != text, now.timeIntervalSince(since) * 1000 >= Double(pauseMs) else { return false }
        key = nil
        return true
    }

    public mutating func block(_ text: String) { blocked = text }

    public mutating func reset() { key = nil; blocked = nil }
}
