import Foundation

public enum SpanKind: String, Codable, CaseIterable {

    case typed, stt, pasted, other, bracket

    public var editable: Bool { self == .typed || self == .stt }
}

public struct Span: Equatable, Codable {
    public var kind: SpanKind
    public var text: String
    public init(_ kind: SpanKind, _ text: String) { self.kind = kind; self.text = text }
}

public struct Provenance: Equatable {
    public private(set) var spans: [Span] = []
    public init(_ spans: [Span] = []) { self.spans = []; for s in spans { append(s) } }
    public init(locked text: String) { self.init(text.isEmpty ? [] : [Span(.other, text)]) }

    public var text: String { spans.map(\.text).joined() }
    public var count: Int { spans.reduce(0) { $0 + $1.text.count } }
    public var hasLocked: Bool { spans.contains { !$0.kind.editable } }
    public var hasSTT: Bool { spans.contains { $0.kind == .stt } }

    public var editableText: String { spans.filter(\.kind.editable).map(\.text).joined() }

    public mutating func replace(_ range: Range<Int>, with inserted: String, kind: SpanKind) {
        var cells: [(Character, SpanKind)] = spans.flatMap { s in s.text.map { ($0, s.kind) } }
        let lo = max(0, min(range.lowerBound, cells.count)), hi = max(lo, min(range.upperBound, cells.count))
        cells.replaceSubrange(lo..<hi, with: inserted.map { ($0, kind) })
        var out = Provenance()
        for (c, k) in cells { out.append(Span(k, String(c))) }
        self = out
    }

    private mutating func append(_ s: Span) {
        guard !s.text.isEmpty else { return }
        if let last = spans.last, last.kind == s.kind { spans[spans.count - 1].text += s.text } else { spans.append(s) }
    }

    public var logSpans: [LoggedSpan] {
        var out: [LoggedSpan] = []
        var pos = 0
        for s in spans {
            let n = s.text.unicodeScalars.count
            out.append(LoggedSpan(kind: s.kind.rawValue, start: pos, end: pos + n))
            pos += n
        }
        return out
    }
}

public struct LoggedSpan: Equatable, Codable {
    public var kind: String
    public var start: Int
    public var end: Int
    public init(kind: String, start: Int, end: Int) { self.kind = kind; self.start = start; self.end = end }
}

public struct RewriteSegment: Equatable {
    public var kind: SpanKind
    public var text: String
    public var editable: Bool

    public var rewrite: String?
    public init(kind: SpanKind, text: String, editable: Bool, rewrite: String? = nil) {
        self.kind = kind; self.text = text; self.editable = editable; self.rewrite = rewrite
    }
}

public struct RewritePlan: Equatable {
    public private(set) var segments: [RewriteSegment]

    public static let minSegmentWords = 2

    public init(_ p: Provenance, editable: (SpanKind) -> Bool = { $0.editable }) {
        var segs: [RewriteSegment] = []
        for s in p.spans {
            let ed = editable(s.kind)
            if ed, let last = segs.last, last.editable {
                segs[segs.count - 1].text += s.text
                if s.kind == .stt { segs[segs.count - 1].kind = .stt }
            } else {
                segs.append(RewriteSegment(kind: s.kind, text: s.text, editable: ed))
            }
        }
        segments = segs
    }

    public var original: String { segments.map(\.text).joined() }
    public var hasLocked: Bool { segments.contains { !$0.editable } }

    public var targets: [Int] {
        segments.indices.filter { i in
            let s = segments[i]
            guard s.editable else { return false }
            let core = s.text.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !core.isEmpty else { return false }
            if !hasLocked { return true }
            return core.split(whereSeparator: { $0.isWhitespace }).count >= Self.minSegmentWords
        }
    }

    public func core(_ i: Int) -> String { segments[i].text.trimmingCharacters(in: .whitespacesAndNewlines) }

    public func context(_ i: Int, outer: RewriteContext? = nil, limit: Int = 400) -> RewriteContext {
        let before = (outer?.before ?? "") + segments[..<i].map(\.text).joined()
        let after = segments[(i + 1)...].map(\.text).joined() + (outer?.after ?? "")
        return RewriteContext(before: String(before.suffix(limit)), after: String(after.prefix(limit)))
    }

    public var lockedTexts: [String] { segments.filter { !$0.editable }.map(\.text) }

    @discardableResult
    public mutating func setRewrite(_ i: Int, _ text: String) -> Bool {
        let orig = segments[i].text
        for s in segments where !s.editable {
            let t = s.text.trimmingCharacters(in: .whitespacesAndNewlines)
            if t.count >= 12, text.contains(t), !orig.contains(t) { return false }
        }
        segments[i].rewrite = text
        return true
    }

    public func spliced(partial: (index: Int, text: String)? = nil) -> String {
        segments.indices.map { i -> String in
            let s = segments[i]
            let r: String?
            if let p = partial, p.index == i { r = p.text } else { r = s.rewrite }
            guard s.editable, let new = r else { return s.text }
            let lead = String(s.text.prefix(while: { $0.isWhitespace }))
            let trail = String(s.text.reversed().prefix(while: { $0.isWhitespace }).reversed())
            return lead + new + trail
        }.joined()
    }

    public func lockedIntact(in result: String) -> Bool {
        var pos = result.startIndex
        for i in segments.indices {
            let s = segments[i]
            let piece: String
            if s.editable, let r = s.rewrite {
                let lead = String(s.text.prefix(while: { $0.isWhitespace }))
                let trail = String(s.text.reversed().prefix(while: { $0.isWhitespace }).reversed())
                piece = lead + r + trail
            } else { piece = s.text }
            guard result[pos...].hasPrefix(piece) else { return false }
            pos = result.index(pos, offsetBy: piece.count)
        }
        return pos == result.endIndex
    }

    public var loggedSegments: [LoggedSegment] {
        segments.indices.compactMap { i in
            let s = segments[i]
            guard s.editable, let r = s.rewrite else { return nil }
            return LoggedSegment(kind: s.kind.rawValue, original: core(i), rewrite: r)
        }
    }
}

public struct LoggedSegment: Equatable, Codable {
    public var kind: String
    public var original: String
    public var rewrite: String
    public init(kind: String, original: String, rewrite: String) { self.kind = kind; self.original = original; self.rewrite = rewrite }
}

public struct RewriteContext: Equatable {
    public var before: String
    public var after: String
    public init(before: String, after: String) { self.before = before; self.after = after }
}

public struct KeyLineBuffer: Equatable {

    public struct CollapsedBlock: Equatable {
        public var start: Int
        public var count: Int
        public var end: Int { start + count }
    }
    public private(set) var prov = Provenance()
    public private(set) var cursor = 0
    public private(set) var blocks: [CollapsedBlock] = []

    public private(set) var atLineStart = false

    public private(set) var generation = 0
    private var lastEsc = Date.distantPast

    public static let collapseChars = 800
    public static let collapseNewlines = 3
    public static func collapses(_ s: String) -> Bool {
        s.count > collapseChars || s.filter { $0 == "\n" }.count >= collapseNewlines
    }

    public var displayCount: Int { prov.count - blocks.reduce(0) { $0 + $1.count } + blocks.count }

    public init() {}

    public var text: String { prov.text }

    public enum Key: Equatable {
        case insert(String, SpanKind)
        case newline
        case enter
        case backspace, forwardDelete, left, right
        case clearLine
        case interrupt
        case escape
        case harmless
        case unknown
    }

    public static func classify(_ k: KeyInput, pasteText: String?, pasteKind: SpanKind = .pasted) -> Key {
        if k.isPaste { return pasteText.map { .insert($0, pasteKind) } ?? .unknown }
        if k.command {
            let c = k.chars.lowercased()
            return (c == "c" || c == "a" || k.keyCode == 8 || k.keyCode == 0) ? .harmless : .unknown
        }
        switch k.keyCode {
        case 36, 76: return (k.shift || k.option) ? .newline : (k.control ? .unknown : .enter)
        case 51: return (k.option || k.control) ? .unknown : .backspace
        case 117: return k.option ? .unknown : .forwardDelete
        case 123: return (k.option || k.control || k.shift) ? .unknown : .left
        case 124: return (k.option || k.control || k.shift) ? .unknown : .right
        case 53: return .escape
        case 125, 126, 48, 115, 119, 116, 121: return .unknown
        default: break
        }
        if k.control {
            switch k.keyCode {
            case 32: return .clearLine
            case 8: return .interrupt
            default: return .unknown
            }
        }
        if k.option && !k.insertsText { return .unknown }
        return k.insertsText ? .insert(k.chars, .typed) : .harmless
    }

    public mutating func apply(_ key: Key, at now: Date = Date()) {
        switch key {
        case .harmless: return
        case .enter where cursor > 0 && blockEnding(at: cursor) == nil && Array(prov.text)[cursor - 1] == "\\":

            prov.replace((cursor - 1)..<cursor, with: "\n", kind: .typed); generation += 1
        case .enter: restart(lineStart: true, reason: "enter")
        case .interrupt: restart(lineStart: true, reason: "ctrl-c")
        case .clearLine: restart(reason: "ctrl-u")
        case .unknown: restart(reason: "unknown-key")
        case .escape:
            if now.timeIntervalSince(lastEsc) < 0.8 { restart(reason: "esc-esc") }
            lastEsc = now
        case .insert(let s, let kind):
            if kind == .pasted || kind == .other { restart(reason: kind == .pasted ? "paste" : "other-insert"); return }
            insert(s, kind: kind, collapsed: kind == .stt && Self.collapses(s))
        case .newline:
            insert("\n", kind: .typed, collapsed: false)
        case .backspace where cursor > 0 && endsWithToken(cursor), .left where cursor > 0 && endsWithToken(cursor),
             .right where startsWithToken(cursor), .forwardDelete where startsWithToken(cursor):
            restart(reason: "token")
        case .backspace:
            guard cursor > 0 else { return }
            if let i = blockEnding(at: cursor) { remove(blocks[i].start..<blocks[i].end) }
            else { remove((cursor - 1)..<cursor) }
        case .forwardDelete:
            guard cursor < prov.count else { return }
            if let i = blocks.firstIndex(where: { $0.start == cursor }) { remove(blocks[i].start..<blocks[i].end) }
            else { remove(cursor..<(cursor + 1)) }
        case .left:

            if cursor == 0 || blockEnding(at: cursor) != nil { restart(reason: "left-out") } else { cursor -= 1; generation += 1 }
        case .right:
            if cursor >= prov.count || blocks.contains(where: { $0.start == cursor }) { restart(reason: "right-out") } else { cursor += 1; generation += 1 }
        }
    }

    public mutating func restart(reason: String = "external") { restart(lineStart: false, reason: reason) }

    public private(set) var lastRestart = "init"

    public private(set) var lostSinceEnter = 0

    private mutating func restart(lineStart: Bool, reason: String) {
        if lineStart { lostSinceEnter = 0 } else if !prov.text.isEmpty || !atLineStart { lostSinceEnter += 1 }
        prov = Provenance(); cursor = 0; blocks = []; atLineStart = lineStart; generation += 1; lastRestart = reason
    }

    public mutating func setWhole(_ whole: Provenance) {
        prov = whole; cursor = whole.count; blocks = []; atLineStart = true; generation += 1; lostSinceEnter = 0; lastRestart = "editor-write"
    }

    @discardableResult
    public mutating func resync(whole: Provenance) -> Bool {
        let full = Array(whole.text), seg = Array(prov.text)
        if atLineStart { return full == seg }
        guard !seg.isEmpty, seg.count <= full.count else { return false }
        var hits: [Int] = []
        var i = 0
        while i + seg.count <= full.count && hits.count < 2 {
            if Array(full[i..<(i + seg.count)]) == seg { hits.append(i) }
            i += 1
        }
        guard hits.count == 1, let at = hits.first else { return false }
        var merged = whole
        merged.replace(at..<(at + seg.count), with: "", kind: .typed)

        var pos = at
        for s in prov.spans { merged.replace(pos..<pos, with: s.text, kind: s.kind); pos += s.text.count }
        prov = merged
        blocks = blocks.map { CollapsedBlock(start: $0.start + at, count: $0.count) }
        cursor += at; atLineStart = true; generation += 1; lostSinceEnter = 0; lastRestart = "editor-resync"
        return true
    }

    private func blockEnding(at c: Int) -> Int? { blocks.firstIndex { $0.end == c } }
    private func endsWithToken(_ c: Int) -> Bool { ClaudeCodeTokens.ranges(in: prov.text).contains { $0.upperBound == c } }
    private func startsWithToken(_ c: Int) -> Bool { ClaudeCodeTokens.ranges(in: prov.text).contains { $0.lowerBound == c } }

    private mutating func insert(_ s: String, kind: SpanKind, collapsed: Bool) {
        let n = s.count
        guard n > 0 else { return }
        for i in blocks.indices where blocks[i].start >= cursor { blocks[i].start += n }
        prov.replace(cursor..<cursor, with: s, kind: kind)
        if collapsed { blocks.append(CollapsedBlock(start: cursor, count: n)); blocks.sort { $0.start < $1.start } }
        cursor += n; generation += 1
    }

    private mutating func remove(_ r: Range<Int>) {
        prov.replace(r, with: "", kind: .typed)
        blocks.removeAll { $0.start >= r.lowerBound && $0.end <= r.upperBound }
        for i in blocks.indices where blocks[i].start >= r.upperBound { blocks[i].start -= r.count }
        if cursor >= r.upperBound { cursor -= r.count } else if cursor > r.lowerBound { cursor = r.lowerBound }
        generation += 1
    }
}

public struct TerminalReplacePlan: Equatable {
    public var rightPresses: Int
    public var backspaces: Int
    public var text: String

    public var safe: Bool
    public init(buffer: KeyLineBuffer, rewrite: String) {
        safe = buffer.atLineStart || ClaudeCodeTokens.ranges(in: buffer.text).isEmpty
        let after = buffer.blocks.filter { $0.start >= buffer.cursor }.reduce(0) { $0 + $1.count - 1 }
        rightPresses = buffer.prov.count - buffer.cursor - after
        backspaces = (buffer.atLineStart || buffer.blocks.isEmpty) ? buffer.prov.count : buffer.displayCount
        let origLines = buffer.text.filter { $0 == "\n" }.count
        let newLines = rewrite.filter { $0 == "\n" }.count
        text = (origLines == 0 || newLines > origLines) ? rewrite.replacingOccurrences(of: "\n", with: " ") : rewrite
    }
}

public enum ClaudeCodeLines {
    public static func ctrlJSafe(_ rewrite: String, atLineStart: Bool) -> Bool {
        let first = rewrite.drop(while: { $0 == " " }).first
        if first == "/" || first == "!" || first == "#" { return false }
        return rewrite.split(separator: "\n", omittingEmptySubsequences: false).count <= 200
    }

    public static func text(rewrite: String, original: String, keepLines: Bool) -> String {
        if keepLines { return rewrite }
        let o = original.filter { $0 == "\n" }.count, n = rewrite.filter { $0 == "\n" }.count
        return (o == 0 || n > o) ? rewrite.replacingOccurrences(of: "\n", with: " ") : rewrite
    }
}
