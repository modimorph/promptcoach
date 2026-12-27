import Foundation

public struct EditorReadRetry: Equatable {
    public var maxTries = 4
    public var backoffMs = [1500, 3000, 6000]
    private var seq: Int?
    private var tries = 0
    private var lastTry = Date.distantPast
    private var done = false
    public init() {}

    public func due(seq s: Int, boxOpen: Bool, idleMs: Int, lastInput: Date, now: Date) -> Bool {
        guard now.timeIntervalSince(lastInput) * 1000 >= Double(idleMs) else { return false }
        guard seq == s else { return true }
        if done { return false }
        let cap = boxOpen ? maxTries : 1
        guard tries < cap else { return false }
        let wait = backoffMs[min(max(tries - 1, 0), backoffMs.count - 1)]
        return now.timeIntervalSince(lastTry) * 1000 >= Double(wait)
    }

    public mutating func tried(seq s: Int, now: Date) {
        if seq != s { seq = s; tries = 0; done = false }
        tries += 1; lastTry = now
    }

    public func firstReadPending(seq s: Int) -> Bool {
        guard seq == s else { return true }
        return !done && tries == 0
    }

    public mutating func succeeded(seq s: Int) { if seq == s { done = true } }
    public var triesForCurrent: Int { tries }
}
