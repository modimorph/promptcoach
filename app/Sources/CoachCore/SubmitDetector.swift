import Foundation

public struct SubmitDetector: Equatable {
    public static let returnKey: UInt16 = 36
    public static let keypadEnter: UInt16 = 76

    public static let settleSec: Double = 0.4
    private var lastWasBackslash = false
    public init() {}

    public enum Verdict: Equatable { case submit, keepOpen }

    public mutating func key(_ k: KeyInput, targetFocused: Bool, frontIsOwnApp: Bool) -> Bool {
        let wasBackslash = lastWasBackslash
        lastWasBackslash = k.chars == "\\" && !k.command && !k.control
        guard k.keyCode == Self.returnKey || k.keyCode == Self.keypadEnter else { return false }
        lastWasBackslash = false
        guard !k.shift, !k.option, !k.control, !k.command else { return false }
        guard targetFocused, !frontIsOwnApp, !wasBackslash else { return false }
        return true
    }

    public static func verdict(original: String, field: String?, keystrokeField: Bool) -> Verdict {
        if keystrokeField { return .submit }
        guard let field else { return .keepOpen }
        let empty = field.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
        let hadText = !original.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
        return empty && hadText ? .submit : .keepOpen
    }
}
