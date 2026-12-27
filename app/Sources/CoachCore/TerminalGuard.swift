import Foundation

public enum ClaudeEditorFile {

    public static let replyMarker = "# \u{2500}\u{2500}\u{2500} Write your reply below this line " + String(repeating: "\u{2500}", count: 26)
    public static let headerStart = "# \u{2500}\u{2500}\u{2500} Claude's last response"

    public enum Parsed: Equatable {
        case prompt(String)
        case unsafe(String)
    }

    static func hasHeaderPhrase(_ s: String) -> Bool {
        let l = s.lowercased().replacingOccurrences(of: "\u{2019}", with: "'")
        return l.contains("claude's last response") || l.contains("(for reference; removed on save)") || l.contains("write your reply below this line")
    }

    public static func parse(_ file: String) -> Parsed {

        guard let r = file.range(of: replyMarker) else {

            let lines = file.components(separatedBy: "\n")
            var i = 0
            while i < lines.count && lines[i].hasPrefix("#") { i += 1 }
            if i > 0 && hasHeaderPhrase(lines[0..<i].joined(separator: "\n")) {
                var rest = Array(lines[i...])
                if rest.first?.trimmingCharacters(in: .whitespaces).isEmpty == true { rest.removeFirst() }
                let p = rest.joined(separator: "\n")
                return hasHeaderPhrase(p) ? .unsafe("editor header left after strip") : .prompt(p)
            }
            return hasHeaderPhrase(file) ? .unsafe("editor header without reply marker") : .prompt(file)
        }
        let rest = String(file[r.upperBound...])
        return .prompt(rest.replacingOccurrences(of: #"\A\r?\n\r?\n?"#, with: "", options: .regularExpression))
    }
}

public enum TerminalInputGuard {
    public struct Verdict: Equatable {
        public var ok: Bool
        public var reason: String
        public init(ok: Bool, reason: String) { self.ok = ok; self.reason = reason }
        public static let pass = Verdict(ok: true, reason: "")
    }

    public static let markers = ["\u{23FA}", "\u{23BF}", "\u{273B}", "\u{23F5}\u{23F5}", "bypass permissions", "shift+tab to cycle",
                                 "\u{203B} recap:", "Claude's last response", "Write your reply below this line",
                                 "esc to interrupt", "? for shortcuts", "accept edits on"]

    static let patterns: [NSRegularExpression] = [
        #"effort:(low|medium|high|xhigh|max)\b"#,
        #"\[[#=\-█░ ]{6,}\]\s*\d{1,3}%"#,
        #"(?m)^\s*❯\s"#,
        #"(?m)^[\s#]*[─-╿]{12,}"#,
    ].map { try! NSRegularExpression(pattern: $0) }

    public static func check(_ prov: Provenance, observed: Int?) -> Verdict {
        let own = prov.spans.filter { $0.kind != .pasted }.map(\.text).joined()
        if let m = markers.first(where: { own.contains($0) }) { return Verdict(ok: false, reason: "ui marker \(m.unicodeScalars.first.map { String(format: "U+%04X", $0.value) } ?? "?")") }
        if ClaudeEditorFile.hasHeaderPhrase(own) { return Verdict(ok: false, reason: "editor header phrase") }
        let lead = own.components(separatedBy: "\n").prefix(3)
        if lead.count == 3 && lead.allSatisfy({ $0.hasPrefix("#") }) { return Verdict(ok: false, reason: "3+ leading # lines") }
        let ns = own as NSString
        for (i, p) in patterns.enumerated() where p.firstMatch(in: own, range: NSRange(location: 0, length: ns.length)) != nil {
            return Verdict(ok: false, reason: "ui pattern \(i)")
        }
        if let n = observed, own.count > n * 2 + 80 {
            return Verdict(ok: false, reason: "len \(own.count) > seen \(n)")
        }
        return .pass
    }

    public static func checkWrite(target: Provenance, rewrite: String) -> Verdict {
        let t = check(target, observed: nil)
        guard t.ok else { return t }
        var own = rewrite
        for p in target.spans where p.kind == .pasted && !p.text.isEmpty {
            if let r = own.range(of: p.text) { own.removeSubrange(r) }
        }
        let w = check(text: own, observed: nil)
        return w.ok ? .pass : Verdict(ok: false, reason: "rewrite: " + w.reason)
    }

    public static func check(text: String, observed: Int?) -> Verdict {
        check(Provenance([Span(.typed, text)]), observed: observed)
    }
}
