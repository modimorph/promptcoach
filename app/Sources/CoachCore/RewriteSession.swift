import Foundation

public struct RewriteSession: Equatable {
    public enum Reaction: Equatable {
        case none
        case cancel(keepBox: Bool)
    }
    public private(set) var generation = 0
    public private(set) var text = ""
    public private(set) var running = false
    public private(set) var boxVisible = false
    public init() {}

    @discardableResult
    public mutating func begin(text: String) -> Int {
        generation += 1; running = true; self.text = text
        return generation
    }

    public func accepts(_ gen: Int) -> Bool { gen == generation && running }

    @discardableResult
    public mutating func finish(_ gen: Int) -> Bool {
        guard accepts(gen) else { return false }
        running = false
        return true
    }

    public mutating func boxShown() { boxVisible = true }
    public mutating func boxClosed() { boxVisible = false; running = false; generation += 1 }

    public mutating func textChanged(_ current: String) -> Reaction {
        guard running || boxVisible, current != text else { return .none }
        generation += 1; running = false; text = current
        return .cancel(keepBox: boxVisible)
    }
}
