import Foundation
import NaturalLanguage

public struct AutoShowPolicy {
    public static let defaultApps: Set<String> = ["com.stablyai.orca", "com.tinyspeck.slackmacgap", "com.apple.Terminal", "com.googlecode.iterm2",
                                                  "dev.warp.Warp-Stable", "com.mitchellh.ghostty", "net.kovidgoyal.kitty", "org.alacritty",
                                                  "com.github.wez.wezterm", "co.zeit.hyper"]
    public var everywhere: Bool
    public var overrides: [String: Bool]

    public init(everywhere: Bool = false, overrides: [String: Bool] = [:]) {
        self.everywhere = everywhere
        self.overrides = overrides
    }

    public func appAllowed(_ bundleID: String, terminal: Bool) -> Bool {
        if everywhere { return true }
        if let o = overrides[bundleID] { return o }
        return terminal || Self.defaultApps.contains(bundleID)
    }

    public func allows(bundleID: String, terminal: Bool, text: String) -> Bool {
        if everywhere { return true }
        return appAllowed(bundleID, terminal: terminal) && Self.isEnglish(text)
    }

    public static func language(_ text: String) -> String {
        let r = NLLanguageRecognizer()
        r.processString(text)
        guard let (lang, p) = r.languageHypotheses(withMaximum: 1).first else { return "und" }
        return p >= 0.5 ? lang.rawValue : "und"
    }

    public static func isEnglish(_ text: String) -> Bool {
        let t = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !t.isEmpty else { return false }
        let r = NLLanguageRecognizer()
        r.processString(t)
        let en = r.languageHypotheses(withMaximum: 5)[.english] ?? 0
        return en >= 0.5
    }
}

public final class AutoShowStore {
    private let defaults: UserDefaults
    public init(defaults: UserDefaults = .standard) { self.defaults = defaults }

    public var policy: AutoShowPolicy {
        AutoShowPolicy(everywhere: defaults.bool(forKey: "autoShowEverywhere"),
                       overrides: (defaults.dictionary(forKey: "autoShowByApp") as? [String: Bool]) ?? [:])
    }

    public func setEverywhere(_ on: Bool) { defaults.set(on, forKey: "autoShowEverywhere") }

    public func set(_ bundleID: String, _ on: Bool) {
        var all = (defaults.dictionary(forKey: "autoShowByApp") as? [String: Bool]) ?? [:]
        all[bundleID] = on
        defaults.set(all, forKey: "autoShowByApp")
    }
}
