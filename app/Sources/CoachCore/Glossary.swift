import Foundation

public struct GlossaryTerm: Codable, Equatable, Sendable {
    public var term: String
    public var meaning: String
    public var triggers: [String]
    public var aliases: [String]?
    public var check: String?
    public var domain: String?
    public var kind: String?
    public init(term: String, meaning: String, triggers: [String], aliases: [String]? = nil, check: String? = nil, domain: String? = nil, kind: String? = nil) {
        self.term = term; self.meaning = meaning; self.triggers = triggers; self.aliases = aliases; self.check = check; self.domain = domain; self.kind = kind
    }
    public var isLever: Bool { kind == "lever" }
}

public struct GlossaryFile: Codable, Equatable, Sendable {
    public var domain: String
    public var terms: [GlossaryTerm]
    public init(domain: String, terms: [GlossaryTerm]) { self.domain = domain; self.terms = terms }
}

public struct GlossaryHint: Equatable, Sendable {
    public var term: String
    public var meaning: String
    public var domain: String
    public var matched: String
    public var score: Int
}

public struct Glossary: Sendable {
    public private(set) var terms: [GlossaryTerm]
    private let compiled: [(index: Int, words: [String])]

    public static var defaultDir: String { NSString("~/cluster/prompt-coach/lab/glossary").expandingTildeInPath }

    public init(terms: [GlossaryTerm]) {
        self.terms = terms
        var c: [(Int, [String])] = []
        for (i, t) in terms.enumerated() {
            for trig in t.triggers {
                let w = Glossary.words(trig)
                if !w.isEmpty { c.append((i, w)) }
            }
        }
        compiled = c
    }

    public init(files: [GlossaryFile]) {
        self.init(terms: files.flatMap { f in f.terms.map { var t = $0; t.domain = t.domain ?? f.domain; return t } })
    }

    public static func load(dir: String = defaultDir) -> Glossary {
        let fm = FileManager.default
        let path = NSString(string: dir).expandingTildeInPath
        guard let names = try? fm.contentsOfDirectory(atPath: path) else { return Glossary(terms: []) }
        var files: [GlossaryFile] = []
        for n in names.sorted() where n.hasSuffix(".json") {
            guard let d = fm.contents(atPath: (path as NSString).appendingPathComponent(n)),
                  let f = try? JSONDecoder().decode(GlossaryFile.self, from: d) else { continue }
            files.append(f)
        }
        return Glossary(files: files)
    }

    static func words(_ s: String) -> [String] {
        s.lowercased().split(whereSeparator: { !($0.isLetter || $0.isNumber || $0 == "'") }).map(String.init)
    }

    static func contains(_ hay: [String], _ needle: [String]) -> Bool {
        guard !needle.isEmpty, hay.count >= needle.count else { return false }
        for i in 0...(hay.count - needle.count) where hay[i] == needle[0] {
            if Array(hay[i..<(i + needle.count)]) == needle { return true }
        }
        return false
    }

    public func alreadyNamed(_ t: GlossaryTerm, in w: [String], _ idx: [String: [Int]]) -> Bool {
        ([t.term] + (t.aliases ?? [])).contains { Glossary.contains(w, idx, Glossary.words($0)) }
    }

    public static let maxChars = 20_000
    public static let perDomain = 2

    static func index(_ w: [String]) -> [String: [Int]] {
        var d: [String: [Int]] = [:]
        for (i, x) in w.enumerated() { d[x, default: []].append(i) }
        return d
    }

    static func contains(_ hay: [String], _ idx: [String: [Int]], _ needle: [String]) -> Bool {
        guard let first = needle.first, let pos = idx[first] else { return false }
        if needle.count == 1 { return true }
        for i in pos where i + needle.count <= hay.count {
            var ok = true
            for k in 1..<needle.count where hay[i + k] != needle[k] { ok = false; break }
            if ok { return true }
        }
        return false
    }

    public static let minHintScore = 4

    public func hints(for text: String, limit: Int = 2) -> [GlossaryHint] {
        let w = Glossary.words(String(text.prefix(Glossary.maxChars)))
        guard !w.isEmpty else { return [] }
        let idx = Glossary.index(w)
        var best: [Int: (score: Int, matched: String)] = [:]
        for (i, trig) in compiled where !terms[i].isLever && Glossary.contains(w, idx, trig) {
            let s = trig.count * trig.count
            let cur = best[i]
            best[i] = (score: (cur?.score ?? 0) + s, matched: cur.map { $0.matched.count >= trig.joined(separator: " ").count ? $0.matched : trig.joined(separator: " ") } ?? trig.joined(separator: " "))
        }
        let ranked = best.filter { $0.value.score >= Glossary.minHintScore && !alreadyNamed(terms[$0.key], in: w, idx) }
            .sorted { $0.value.score != $1.value.score ? $0.value.score > $1.value.score : $0.key < $1.key }
        var perDomain: [String: Int] = [:]
        var first: [(key: Int, value: (score: Int, matched: String))] = [], rest = first
        for r in ranked {
            let d = terms[r.key].domain ?? ""
            if perDomain[d, default: 0] < Glossary.perDomain { first.append(r); perDomain[d, default: 0] += 1 } else { rest.append(r) }
        }
        let picked = (first + rest).prefix(limit)
        return picked.map { i, v in
            let t = terms[i]
            return GlossaryHint(term: t.term, meaning: t.meaning, domain: t.domain ?? "", matched: v.matched, score: v.score)
        }
    }

    public func theme(for text: String, terms limit: Int = 3, minScore: Int = 4) -> (domain: String, terms: [GlossaryHint])? {
        let all = hints(for: text, limit: 50)
        var score: [String: Int] = [:]
        for h in all where !h.domain.isEmpty { score[h.domain, default: 0] += h.score }
        guard let best = score.max(by: { $0.value != $1.value ? $0.value < $1.value : $0.key > $1.key }), best.value >= minScore else { return nil }
        return (best.key, Array(all.filter { $0.domain == best.key }.prefix(limit)))
    }

    public func addedTerms(original: String, rewrite: String, picked: [String] = []) -> [String] {
        let o = Glossary.words(String(original.prefix(Glossary.maxChars))), r = Glossary.words(String(rewrite.prefix(Glossary.maxChars)))
        let oi = Glossary.index(o), ri = Glossary.index(r)
        let p = Set(picked.map { $0.lowercased() })
        return terms.filter { t in
            !p.contains(t.term.lowercased()) && Glossary.contains(r, ri, Glossary.words(t.term)) && !Glossary.contains(o, oi, Glossary.words(t.term))
        }.map(\.term)
    }
}
