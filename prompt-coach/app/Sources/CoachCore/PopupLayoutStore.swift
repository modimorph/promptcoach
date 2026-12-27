import Foundation

public struct PopupLayoutStore: Equatable {
    public static var defaultPath: String { NSString("~/.config/prompt-coach/popup.json").expandingTildeInPath }
    public let path: String
    public private(set) var collapsed: Bool?

    public init(path: String = PopupLayoutStore.defaultPath) {
        self.path = path
        if let d = try? Data(contentsOf: URL(fileURLWithPath: path)),
           let o = try? JSONSerialization.jsonObject(with: d) as? [String: Any], let c = o["collapsed"] as? Bool { collapsed = c }
    }

    public func initial(startCollapsed: Bool) -> Bool { collapsed ?? startCollapsed }

    public mutating func set(_ value: Bool) {
        collapsed = value
        try? FileManager.default.createDirectory(atPath: (path as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
        if let d = try? JSONSerialization.data(withJSONObject: ["collapsed": value]) { try? d.write(to: URL(fileURLWithPath: path), options: .atomic) }
    }

    public static func pillText(rewriting: Bool, removed: Int, added: Int, identical: Bool, message: String?, listeningWords: Int? = nil) -> String {
        if let message { return "\u{270E} " + message }
        if let n = listeningWords { return "\u{270E} listening\u{2026} \(n) \(n == 1 ? "word" : "words")   esc deny" }
        if rewriting { return "\u{270E} rewriting\u{2026}   esc deny" }
        let body = identical ? "no change" : "\u{2212}\(removed) +\(added) words"
        return "\u{270E} rewrite ready \u{00B7} \(body)   \u{2318}\u{21A9} approve \u{00B7} esc deny"
    }
}
