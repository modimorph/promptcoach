import Foundation

public enum ThinForm {
    public static let dwell = 0.8
    public static let typingWindow = 0.35

    public static func next(thin: Bool, idle: TimeInterval, sinceChange: TimeInterval, ready: Bool, expandIdle: TimeInterval) -> Bool? {
        if thin, ready, idle >= expandIdle { return false }
        if !thin, idle < typingWindow, sinceChange >= dwell { return true }
        return nil
    }

    public static func simulate(keys: [TimeInterval], end: TimeInterval, readyAfter: TimeInterval, expandIdle: TimeInterval, step: TimeInterval = 0.2)
        -> (fullWhileTyping: TimeInterval, expands: Int, changes: Int) {
        var thin = true, lastChange = 0.0, full = 0.0, expands = 0, changes = 0
        var t = 0.0, k = 0, last = keys.first ?? 0
        while t <= end {
            while k < keys.count, keys[k] <= t { last = keys[k]; k += 1 }
            let ready = t - last >= readyAfter
            if let n = next(thin: thin, idle: t - last, sinceChange: t - lastChange, ready: ready, expandIdle: expandIdle) {
                thin = n; lastChange = t; changes += 1; if !n { expands += 1 }
            }
            if !thin, k < keys.count, keys[k] - t < step { full += step }
            t += step
        }
        return (full, expands, changes)
    }
}
