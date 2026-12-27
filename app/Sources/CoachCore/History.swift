import Foundation

public struct HistoryEntry: Equatable, Identifiable {
    public enum Outcome: Equatable { case approved, denied, other(String)
        public var label: String { switch self { case .approved: return "approved"; case .denied: return "denied"; case .other(let s): return s } }
    }
    public var id: String
    public var date: Date
    public var bundleID: String
    public var app: String
    public var clean: String
    public var outcome: Outcome

    public var firstLine: String { HistoryModel.firstLine(clean) }
}

public enum HistoryModel {
    public static let keep = 200
    public static let firstLineMax = 90
    public static let maskedPaste = "[pasted text]"

    public static func entries(from events: [CoachEvent], limit: Int = keep) -> [HistoryEntry] {
        var last: [String: (e: CoachEvent, d: Date)] = [:]
        var order: [String] = []
        for e in events {
            let d = parse(e.ts) ?? .distantPast
            if let old = last[e.id] { if d >= old.d { last[e.id] = (e, d) } } else { last[e.id] = (e, d); order.append(e.id) }
        }
        let rows: [HistoryEntry] = order.compactMap { id in
            guard let (e, d) = last[id] else { return nil }
            let c = clean(e)
            guard !c.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return nil }
            let o: HistoryEntry.Outcome = e.decision == "approve" ? .approved : e.decision == "deny" ? .denied : .other(e.decision)
            return HistoryEntry(id: id, date: d, bundleID: e.app, app: appName(e.app), clean: c, outcome: o)
        }
        return Array(rows.sorted { $0.date > $1.date }.prefix(limit))
    }

    public static func clean(_ e: CoachEvent) -> String {
        var text: String
        if e.decision == "approve" {
            if let v = e.versions, let n = e.approvedVersion, n >= 1, n <= v.count { text = v[n - 1].text }
            else { text = e.finalText.isEmpty ? e.rewrite : e.finalText }
        } else {
            text = e.versions?.last?.text ?? e.rewrite
        }

        let isSelection = (e.trigger ?? "").hasPrefix("selection")
        return mask(text, original: e.original, spans: e.spans, maskOther: !isSelection)
    }

    static func mask(_ text: String, original: String, spans: [LoggedSpan]?, maskOther: Bool = true) -> String {
        guard let spans, !spans.isEmpty else { return text }
        let cp = Array(original.unicodeScalars)
        var out = text
        for s in spans where s.kind == SpanKind.pasted.rawValue || (maskOther && s.kind == SpanKind.other.rawValue) {
            guard s.start >= 0, s.end <= cp.count, s.start < s.end else { continue }
            var v = String.UnicodeScalarView(); v.append(contentsOf: cp[s.start..<s.end])
            let locked = String(v)
            if !locked.isEmpty { out = out.replacingOccurrences(of: locked, with: maskedPaste) }
        }
        return out
    }

    public static func firstLine(_ s: String, max: Int = firstLineMax) -> String {
        let l = s.split(whereSeparator: \.isNewline).map { $0.trimmingCharacters(in: .whitespaces) }.first { !$0.isEmpty } ?? ""
        return l.count > max ? String(l.prefix(max - 1)) + "\u{2026}" : l
    }

    public static func filter(_ rows: [HistoryEntry], query: String) -> [HistoryEntry] {
        let q = query.trimmingCharacters(in: .whitespaces)
        guard !q.isEmpty else { return rows }
        return rows.filter { $0.clean.localizedCaseInsensitiveContains(q) || $0.app.localizedCaseInsensitiveContains(q) }
    }

    static let known = ["com.apple.Terminal": "Terminal", "com.google.Chrome": "Chrome", "com.apple.Safari": "Safari",
                        "com.tinyspeck.slackmacgap": "Slack", "com.apple.mail": "Mail", "com.apple.Notes": "Notes",
                        "com.microsoft.VSCode": "VS Code", "com.stablyai.orca": "Orca", "com.anthropic.claudefordesktop": "Claude"]
    public static func appName(_ bundleID: String) -> String {
        if let n = known[bundleID] { return n }
        guard let last = bundleID.split(separator: ".").last, !last.isEmpty else { return bundleID.isEmpty ? "-" : bundleID }
        return String(last.prefix(1).uppercased() + last.dropFirst())
    }

    static func parse(_ ts: String) -> Date? {
        let f = ISO8601DateFormatter(); f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let d = f.date(from: ts) { return d }
        f.formatOptions = [.withInternetDateTime]; return f.date(from: ts)
    }

    public static func timeText(_ d: Date, now: Date = Date(), calendar: Calendar = .current) -> String {
        let f = DateFormatter(); f.calendar = calendar
        f.dateFormat = calendar.isDate(d, inSameDayAs: now) ? "HH:mm" : "MMM d HH:mm"
        return f.string(from: d)
    }

    public static func cliLines(_ rows: [HistoryEntry], now: Date = Date()) -> [String] {
        rows.map { r in
            "\(timeText(r.date, now: now).padding(toLength: 12, withPad: " ", startingAt: 0))  "
            + "\(r.app.padding(toLength: 12, withPad: " ", startingAt: 0))  "
            + "\(r.outcome.label.padding(toLength: 9, withPad: " ", startingAt: 0))  \(r.firstLine)"
        }
    }

    public static func cli(path: String, count: Int, approvedOnly: Bool, now: Date = Date()) -> [String] {
        var rows = entries(from: EventLog(path: path).readAll())
        if approvedOnly { rows = rows.filter { $0.outcome == .approved } }
        return cliLines(Array(rows.prefix(max(0, count))), now: now)
    }
}

public enum PopupPalette {
    public static let minAlpha = 0.85

    public static func luminance(_ g: Double) -> Double { let c = g <= 0.03928 ? g / 12.92 : pow((g + 0.055) / 1.055, 2.4); return c }
    public static func contrast(textGray: Double, alpha: Double, backgroundGray: Double) -> Double {
        let blended = textGray * alpha + backgroundGray * (1 - alpha)
        let a = luminance(blended), b = luminance(backgroundGray)
        return (max(a, b) + 0.05) / (min(a, b) + 0.05)
    }
}
