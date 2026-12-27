import Foundation

public enum BracketLock {
    public static func ranges(_ s: String) -> [Range<Int>] {
        let c = Array(s)
        var out: [Range<Int>] = []
        var i = 0
        func add(_ r: Range<Int>) {
            guard !r.isEmpty else { return }
            if let l = out.last, l.upperBound >= r.lowerBound { out[out.count - 1] = l.lowerBound..<max(l.upperBound, r.upperBound) }
            else { out.append(r) }
        }
        while i < c.count {
            if c[i] == "[" {
                var depth = 0, j = i, match: Int?
                while j < c.count {
                    if c[j] == "[" { depth += 1 } else if c[j] == "]" { depth -= 1; if depth == 0 { match = j; break } }
                    j += 1
                }
                if let m = match { add(i..<(m + 1)); i = m + 1; continue }
                var e = i
                while e < c.count, !c[e].isWhitespace { e += 1 }
                add(i..<e); i = e; continue
            }
            if c[i] == "]" {
                var s0 = i
                let floor = out.last?.upperBound ?? 0
                while s0 > floor, !c[s0 - 1].isWhitespace { s0 -= 1 }
                add(s0..<(i + 1))
            }
            i += 1
        }
        return out
    }
}

public extension Provenance {

    func lockingBrackets() -> Provenance {
        let rs = BracketLock.ranges(text)
        guard !rs.isEmpty else { return self }
        var cells: [(Character, SpanKind)] = spans.flatMap { s in s.text.map { ($0, s.kind) } }
        for r in rs { for k in r where k < cells.count && cells[k].1 != .pasted { cells[k].1 = .bracket } }
        return Provenance(cells.map { Span($0.1, String($0.0)) })
    }

    func slice(_ r: Range<Int>) -> Provenance {
        let cells: [(Character, SpanKind)] = spans.flatMap { s in s.text.map { ($0, s.kind) } }
        let lo = max(0, min(r.lowerBound, cells.count)), hi = max(lo, min(r.upperBound, cells.count))
        return Provenance(cells[lo..<hi].map { Span($0.1, String($0.0)) })
    }
}

public enum LockedText {
    public static func ranges(of locked: [String], in text: String) -> [NSRange] {
        let ns = text as NSString
        var out: [NSRange] = []
        for l in Set(locked.map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }) where !l.isEmpty {
            var from = 0
            while from < ns.length {
                let r = ns.range(of: l, range: NSRange(location: from, length: ns.length - from))
                guard r.location != NSNotFound else { break }
                out.append(r); from = NSMaxRange(r)
            }
        }
        return out.sorted { $0.location < $1.location }
    }
}

public struct SelectionConfig: Codable, Equatable {

    public enum Mode: String, Codable { case auto, hotkey, off }
    public var mode: Mode = .auto
    public var holdMs: Int = 1000

    public var autoRewrite = true
    public var minChars = 4
    public var minWords = 2
    public init() {}
    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: K.self)
        mode = try c.decodeIfPresent(Mode.self, forKey: .mode) ?? mode
        holdMs = try c.decodeIfPresent(Int.self, forKey: .holdMs) ?? holdMs
        autoRewrite = try c.decodeIfPresent(Bool.self, forKey: .autoRewrite) ?? autoRewrite
        minChars = try c.decodeIfPresent(Int.self, forKey: .minChars) ?? minChars
        minWords = try c.decodeIfPresent(Int.self, forKey: .minWords) ?? minWords
    }
    enum K: String, CodingKey { case mode, holdMs, autoRewrite, minChars, minWords }

    public func eligible(_ s: String) -> Bool {
        let t = s.trimmingCharacters(in: .whitespacesAndNewlines)
        return t.count >= minChars && t.split(whereSeparator: { $0.isWhitespace }).count >= minWords
    }
}

public struct SelectionGestures: Equatable {
    public private(set) var lastWasSelect = false
    public init() {}

    public static func isSelectKey(_ k: KeyInput) -> Bool {
        let nav: Set<UInt16> = [123, 124, 125, 126, 115, 119, 116, 121]
        if k.shift && nav.contains(k.keyCode) { return true }
        return k.command && !k.control && (k.chars.lowercased() == "a" || k.keyCode == 0)
    }
    public mutating func key(_ k: KeyInput) {
        if Self.isSelectKey(k) { lastWasSelect = true; return }

        if k.command && (k.chars.lowercased() == "c" || k.keyCode == 8) { return }
        lastWasSelect = false
    }

    public mutating func mouseSelect() { lastWasSelect = true }

    public static func mouseIsSelect(distance: Double, clickState: Int, shift: Bool, terminal: Bool) -> Bool {
        if distance > 3 || clickState >= 2 { return true }
        return shift && !terminal
    }

    public mutating func mouseClick() { lastWasSelect = false }
}

public struct SelectionKey: Equatable {
    public var fieldID: Int
    public var location: Int
    public var length: Int
    public var text: String
    public init(fieldID: Int, location: Int, length: Int, text: String) {
        self.fieldID = fieldID; self.location = location; self.length = length; self.text = text
    }
}

public struct SelectionHold: Equatable {
    public var holdMs: Int
    private var key: SelectionKey?
    private var since = Date.distantPast
    private var fired = false
    public init(holdMs: Int) { self.holdMs = holdMs }

    public mutating func observe(_ k: SelectionKey?, at now: Date) -> Bool {
        guard let k else { key = nil; fired = false; return false }
        if k != key { key = k; since = now; fired = false; return false }
        guard !fired, now.timeIntervalSince(since) * 1000 >= Double(holdMs) else { return false }
        fired = true
        return true
    }
    public var pending: Bool { key != nil && !fired }
    public var current: SelectionKey? { key }
}

public enum ClaudeCodeTokens {
    static let regex = try! NSRegularExpression(pattern: #"\[(?:Image #\d+|Pasted text #\d+[^\[\]]*|\.\.\.Truncated text #\d+[^\[\]]*)\]"#)

    public static func ranges(in s: String) -> [Range<Int>] {
        let ns = s as NSString
        return regex.matches(in: s, range: NSRange(location: 0, length: ns.length)).map { m in
            let lo = ns.substring(to: m.range.location).count
            return lo..<(lo + ns.substring(with: m.range).count)
        }
    }
    public static func intersects(_ s: String, _ r: Range<Int>) -> Bool { ranges(in: s).contains { $0.overlaps(r) } }
}

public enum TerminalSelectionMatch {
    public static func locate(_ selected: String, in segment: String) -> Range<Int>? {
        if let r = unique(tokens(selected), in: Array(segment)) { return r }
        let stripped = selected.split(separator: "\n", omittingEmptySubsequences: false).enumerated().map { i, l -> String in
            var s = l.trimmingCharacters(in: .whitespaces)
            s = s.trimmingCharacters(in: CharacterSet(charactersIn: "│┃|"))
            if i == 0 { for p in ["❯ ", "> "] where s.hasPrefix(p) { s = String(s.dropFirst(p.count)) } }
            return s
        }.joined(separator: "\n")
        return stripped == selected ? nil : unique(tokens(stripped), in: Array(segment))
    }

    static func tokens(_ s: String) -> [[Character]] { s.split(whereSeparator: { $0.isWhitespace }).map(Array.init) }

    static func unique(_ toks: [[Character]], in seg: [Character]) -> Range<Int>? {
        guard let first = toks.first, !first.isEmpty else { return nil }
        var found: Range<Int>?
        var start = 0
        while start + first.count <= seg.count {
            if let end = match(toks, seg, at: start) {
                if found != nil { return nil }
                found = start..<end
            }
            start += 1
        }
        return found
    }

    static func match(_ toks: [[Character]], _ seg: [Character], at start: Int) -> Int? {
        var p = start
        for (n, t) in toks.enumerated() {
            if n > 0 { while p < seg.count, seg[p].isWhitespace { p += 1 } }
            guard p + t.count <= seg.count, Array(seg[p..<(p + t.count)]) == t else { return nil }
            p += t.count
        }
        return p
    }
}

public struct TerminalSelectionPlan: Equatable {
    public var lefts = 0
    public var rights = 0
    public var backspaces: Int
    public var text: String

    public init?(buffer b: KeyLineBuffer, range: Range<Int>, rewrite: String) {
        guard !range.isEmpty, range.upperBound <= b.prov.count else { return nil }
        let lo = min(range.lowerBound, b.cursor), hi = max(range.upperBound, b.cursor)
        guard !b.blocks.contains(where: { $0.start < hi && $0.end > lo }) else { return nil }
        guard !ClaudeCodeTokens.intersects(b.text, lo..<max(hi, lo + 1)) else { return nil }
        if b.cursor >= range.upperBound { lefts = b.cursor - range.upperBound } else { rights = range.upperBound - b.cursor }
        backspaces = range.count
        let sel = String(Array(b.text)[range])
        let origLines = sel.filter { $0 == "\n" }.count
        let newLines = rewrite.filter { $0 == "\n" }.count
        text = (origLines == 0 || newLines > origLines) ? rewrite.replacingOccurrences(of: "\n", with: " ") : rewrite
    }
}

public enum TerminalSelectionGeometry {
    public static func nearCaret(down: CGPoint, up: CGPoint, caret: CGRect, segment: String, cursor: Int,
                                 columns: Int = 40, slack: Int = 1) -> Bool {
        let h = caret.height
        guard h >= 6, h <= 80 else { return true }
        let chars = Array(segment)
        let before = String(chars[..<min(cursor, chars.count)]), after = String(chars[min(cursor, chars.count)...])
        func rows(_ s: String) -> Int {
            s.split(separator: "\n", omittingEmptySubsequences: false).reduce(0) { $0 + max(1, ($1.count + columns - 1) / columns) } - 1
        }
        let top = caret.minY - CGFloat(rows(before) + slack) * h
        let bottom = caret.maxY + CGFloat(rows(after) + slack) * h
        return [down, up].allSatisfy { $0.y >= top && $0.y <= bottom }
    }
}

public struct SelectionRequest: Equatable {

    public var snapshot: FieldSnapshot

    public var field: FieldSnapshot

    public var context: RewriteContext

    public var copyOnly: Bool

    public var copyReason: String?

    public var trigger: String

    public var generation: Int?

    public var fieldValue: String

    public var wholeInput = false
    public init(snapshot: FieldSnapshot, field: FieldSnapshot, context: RewriteContext, copyOnly: Bool = false,
                copyReason: String? = nil, trigger: String, generation: Int? = nil, fieldValue: String? = nil) {
        self.snapshot = snapshot; self.field = field; self.context = context; self.copyOnly = copyOnly
        self.copyReason = copyReason; self.trigger = trigger; self.generation = generation; self.fieldValue = fieldValue ?? field.text
    }

    public func stillValid(fieldText: String?) -> Bool { fieldText == fieldValue }

    public func replacingSelection(with rewrite: String) -> String? {
        let chars = Array(fieldValue)
        let lo = snapshot.range.location, n = snapshot.range.length
        guard lo != NSNotFound, lo >= 0, n > 0, lo + n <= chars.count else { return nil }
        return String(chars[..<lo]) + rewrite + String(chars[(lo + n)...])
    }

    public static func terminalWhole(field: FieldSnapshot, whole: Provenance, selected: String, trigger: String) -> SelectionRequest? {
        guard let r = TerminalSelectionMatch.locate(selected, in: whole.text), !r.isEmpty else { return nil }
        let chars = Array(whole.text)
        let sel = String(chars[r])
        let spans = whole.slice(r)

        guard spans.spans.contains(where: { ($0.kind.editable || $0.kind == .other) && !$0.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty })
        else { return nil }
        var f = field
        f.text = whole.text; f.spans = whole; f.whole = true
        f.range = NSRange(location: 0, length: (whole.text as NSString).length)
        let snap = FieldSnapshot(fieldID: f.fieldID, bundleID: f.bundleID, role: f.role, text: sel,
                                 range: NSRange(location: r.lowerBound, length: r.count), source: spans.hasSTT ? "stt" : "typed",
                                 capturable: true, spans: spans, keystroke: true)
        let ctx = RewriteContext(before: String(String(chars[..<r.lowerBound]).suffix(400)), after: String(String(chars[r.upperBound...]).prefix(400)))
        var req = SelectionRequest(snapshot: snap, field: f, context: ctx, trigger: trigger, fieldValue: whole.text)
        req.wholeInput = true
        return req
    }

    public static func ax(field: FieldSnapshot, value: String, range: NSRange, prov: Provenance, trigger: String) -> SelectionRequest? {
        let ns = value as NSString
        guard range.length > 0, NSMaxRange(range) <= ns.length else { return nil }
        let sel = ns.substring(with: range)
        let startChars = ns.substring(to: range.location).count

        var full: Provenance?
        if prov.text == value { full = prov }
        else if value.hasPrefix(prov.text) { full = Provenance(prov.spans + [Span(.other, String(value.dropFirst(prov.text.count)))]) }
        let spans = full?.slice(startChars..<(startChars + sel.count)) ?? Provenance([Span(.typed, sel)])
        let before = String(ns.substring(to: range.location).suffix(400))
        let after = String(ns.substring(from: NSMaxRange(range)).prefix(400))
        let snap = FieldSnapshot(fieldID: field.fieldID, bundleID: field.bundleID, role: field.role, text: sel, range: range,
                                 source: spans.hasSTT ? "stt" : "typed", capturable: true, spans: spans, keystroke: false)
        return SelectionRequest(snapshot: snap, field: field, context: RewriteContext(before: before, after: after), trigger: trigger, fieldValue: value)
    }

    public static func terminal(field: FieldSnapshot, buffer b: KeyLineBuffer, selected: String, range: Range<Int>?,
                                copyReason: String?, trigger: String) -> SelectionRequest {
        let chars = Array(b.text)
        if let r = range, copyReason == nil {
            let sel = String(chars[r])
            let spans = b.prov.slice(r)
            let snap = FieldSnapshot(fieldID: field.fieldID, bundleID: field.bundleID, role: field.role, text: sel,
                                     range: NSRange(location: r.lowerBound, length: r.count), source: spans.hasSTT ? "stt" : "typed",
                                     capturable: true, spans: spans, keystroke: true)
            let ctx = RewriteContext(before: String(String(chars[..<r.lowerBound]).suffix(400)), after: String(String(chars[r.upperBound...]).prefix(400)))
            return SelectionRequest(snapshot: snap, field: field, context: ctx, trigger: trigger, generation: b.generation, fieldValue: b.text)
        }
        let t = selected.trimmingCharacters(in: .whitespacesAndNewlines)
        let snap = FieldSnapshot(fieldID: field.fieldID, bundleID: field.bundleID, role: field.role, text: t,
                                 range: NSRange(location: NSNotFound, length: 0), source: "typed", capturable: true,
                                 spans: Provenance([Span(.typed, t)]), keystroke: true)
        return SelectionRequest(snapshot: snap, field: field, context: RewriteContext(before: "", after: ""), copyOnly: true,
                                copyReason: copyReason ?? "not found in the input", trigger: trigger, generation: b.generation, fieldValue: b.text)
    }
}
