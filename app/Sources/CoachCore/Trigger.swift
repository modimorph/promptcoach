import Foundation

public enum TriggerReason: String { case pause, hotkey }
public struct TriggerFire: Equatable {
    public var capture: Capture; public var reason: TriggerReason
    public init(capture: Capture, reason: TriggerReason) { self.capture = capture; self.reason = reason }
}

public final class TriggerEngine {
    public var config: TriggerConfig
    private var lastChange = Date.distantPast
    private var lastText = ""
    private var firedFor: String?

    public init(config: TriggerConfig) { self.config = config }

    public func observe(_ capture: Capture?, at now: Date) {
        let t = capture?.text ?? ""

        if t != lastText { lastText = t; lastChange = min(capture?.quietSince ?? now, now); firedFor = nil }
    }

    public func eligible(_ c: Capture) -> Bool {
        let t = c.editableText.trimmingCharacters(in: .whitespacesAndNewlines)
        let words = t.split(whereSeparator: { $0.isWhitespace }).count
        return t.count >= config.minChars && words >= config.minWords
    }

    public func poll(_ capture: Capture?, at now: Date) -> TriggerFire? {
        observe(capture, at: now)
        guard config.mode != .hotkey, let c = capture, eligible(c), firedFor != c.text else { return nil }
        guard now.timeIntervalSince(lastChange) * 1000 >= Double(config.pauseMs) else { return nil }
        firedFor = c.text
        return TriggerFire(capture: c, reason: .pause)
    }

    public func hotkey(_ capture: Capture?, at now: Date) -> TriggerFire? {
        guard config.mode != .pause, let c = capture, eligible(c) else { return nil }
        firedFor = c.text
        return TriggerFire(capture: c, reason: .hotkey)
    }

    public func reload(_ capture: Capture?, at now: Date) -> TriggerFire? {
        guard let c = capture, eligible(c) else { return nil }
        firedFor = c.text
        return TriggerFire(capture: c, reason: .hotkey)
    }
}
