import Foundation

public enum DiffKind: String, Equatable { case same, removed, added }

public struct DiffSegment: Equatable {
    public var text: String
    public var kind: DiffKind

    public var changed: Bool
    public init(_ text: String, _ kind: DiffKind, changed: Bool = false) { self.text = text; self.kind = kind; self.changed = changed }
}

public enum DiffStyle: String, Equatable { case plain, deleted, deletedChanged, inserted, insertedChanged }

public struct DiffRun: Equatable {
    public var text: String
    public var style: DiffStyle
}

public struct DiffStats: Equatable {
    public var removedWords = 0
    public var addedWords = 0
    public var changedWords = 0
    public var isIdentical: Bool { removedWords == 0 && addedWords == 0 }
}

public enum DiffModel {

    struct Token: Equatable, Hashable {
        let core: String
        let text: String
        static func == (a: Token, b: Token) -> Bool { a.core == b.core }
        func hash(into h: inout Hasher) { h.combine(core) }
    }

    static func tokens(_ s: String) -> [Token] {
        var out: [Token] = []
        var core = "", ws = ""
        func flush() { if !core.isEmpty || !ws.isEmpty { out.append(Token(core: core, text: core + ws)) }; core = ""; ws = "" }
        for ch in s {
            if ch.isWhitespace { ws.append(ch) }
            else { if !ws.isEmpty { flush() }; core.append(ch) }
        }
        flush()
        return out
    }

    public static func segments(original: String, rewrite: String) -> [DiffSegment] {
        let a = tokens(original), b = tokens(rewrite)
        let diff = b.difference(from: a)
        var removed = Set<Int>(), inserted = Set<Int>()
        for c in diff {
            switch c {
            case .remove(let off, _, _): removed.insert(off)
            case .insert(let off, _, _): inserted.insert(off)
            }
        }

        var raw: [DiffSegment] = []
        var i = 0, j = 0
        while i < a.count || j < b.count {
            if i < a.count, removed.contains(i) { raw.append(DiffSegment(a[i].text, .removed)); i += 1 }
            else if j < b.count, inserted.contains(j) { raw.append(DiffSegment(b[j].text, .added)); j += 1 }
            else if i < a.count, j < b.count { raw.append(DiffSegment(b[j].text, .same)); i += 1; j += 1 }
            else { break }
        }

        var ordered: [DiffSegment] = []
        var k = 0
        while k < raw.count {
            if raw[k].kind == .same { ordered.append(raw[k]); k += 1; continue }
            var rem: [DiffSegment] = [], add: [DiffSegment] = []
            while k < raw.count, raw[k].kind != .same {
                if raw[k].kind == .removed { rem.append(raw[k]) } else { add.append(raw[k]) }
                k += 1
            }
            let changed = !rem.isEmpty && !add.isEmpty
            ordered += rem.map { DiffSegment($0.text, .removed, changed: changed) }
            ordered += add.map { DiffSegment($0.text, .added, changed: changed) }
        }

        var merged: [DiffSegment] = []
        for s in ordered {
            if let l = merged.last, l.kind == s.kind, l.changed == s.changed { merged[merged.count - 1].text += s.text }
            else { merged.append(s) }
        }
        return merged
    }

    public static func runs(original: String, rewrite: String) -> [DiffRun] {
        segments(original: original, rewrite: rewrite).map { s in
            switch s.kind {
            case .same: return DiffRun(text: s.text, style: .plain)
            case .removed: return DiffRun(text: s.text, style: s.changed ? .deletedChanged : .deleted)
            case .added: return DiffRun(text: s.text, style: s.changed ? .insertedChanged : .inserted)
            }
        }
    }

    public static func stats(_ segs: [DiffSegment]) -> DiffStats {
        var st = DiffStats()
        func n(_ s: String) -> Int { s.split(whereSeparator: { $0.isWhitespace }).count }
        for s in segs {
            switch s.kind {
            case .same: break
            case .removed: st.removedWords += n(s.text)
            case .added: st.addedWords += n(s.text); if s.changed { st.changedWords += n(s.text) }
            }
        }
        return st
    }

    public static func newSide(_ segs: [DiffSegment]) -> String { segs.filter { $0.kind != .removed }.map(\.text).joined() }
    public static func oldSide(_ segs: [DiffSegment]) -> String { segs.filter { $0.kind != .added }.map(\.text).joined() }
}
