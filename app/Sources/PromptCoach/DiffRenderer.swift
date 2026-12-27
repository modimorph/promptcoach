import AppKit
import CoachCore

enum DiffRenderer {
    static let font = NSFont.systemFont(ofSize: 13.5)

    static let paragraph: NSParagraphStyle = {
        let p = NSMutableParagraphStyle()
        p.lineSpacing = 5
        p.lineBreakMode = .byWordWrapping
        return p
    }()

    static func attributes(for style: DiffStyle) -> [NSAttributedString.Key: Any] {
        var a: [NSAttributedString.Key: Any] = [.font: font, .foregroundColor: NSColor.labelColor, .paragraphStyle: paragraph]
        let red = NSColor.systemRed, green = NSColor.systemGreen
        switch style {
        case .plain: break
        case .deleted, .deletedChanged:
            a[.foregroundColor] = red.blended(withFraction: 0.35, of: .labelColor) ?? red
            a[.strikethroughStyle] = NSUnderlineStyle.single.rawValue
            a[.strikethroughColor] = red.withAlphaComponent(0.7)
            a[.backgroundColor] = red.withAlphaComponent(style == .deletedChanged ? 0.16 : 0.09)
        case .inserted, .insertedChanged:
            a[.foregroundColor] = green.blended(withFraction: 0.45, of: .labelColor) ?? green
            a[.backgroundColor] = green.withAlphaComponent(style == .insertedChanged ? 0.20 : 0.11)
            a[.underlineStyle] = NSUnderlineStyle.single.rawValue
            a[.underlineColor] = green.withAlphaComponent(0.8)
        }
        return a
    }

    static func attributed(original: String, rewrite: String) -> NSAttributedString {
        let out = NSMutableAttributedString()
        for r in DiffModel.runs(original: original, rewrite: rewrite) {
            out.append(NSAttributedString(string: r.text, attributes: attributes(for: r.style)))
        }
        return out
    }

    static func markLocked(_ s: NSMutableAttributedString, _ locked: [String]) {
        for r in LockedText.ranges(of: locked, in: s.string) {
            s.addAttributes([.backgroundColor: NSColor.systemGray.withAlphaComponent(0.18),
                             .foregroundColor: NSColor.labelColor.withAlphaComponent(PopupPalette.minAlpha),
                             .underlineStyle: NSUnderlineStyle.single.rawValue | NSUnderlineStyle.patternDot.rawValue,
                             .underlineColor: NSColor.tertiaryLabelColor,
                             .toolTip: "locked: stays exactly as it is"], range: r)
        }
    }

    static let heroFont = NSFont.systemFont(ofSize: 15)

    static let heroParagraph: NSParagraphStyle = {
        let p = NSMutableParagraphStyle()
        p.lineSpacing = 4
        p.lineBreakMode = .byWordWrapping
        return p
    }()

    static func wordKey(_ w: Substring) -> String { String(w.lowercased().unicodeScalars.filter { CharacterSet.alphanumerics.contains($0) }) }

    static func marked(original: String, rewrite: String) -> NSAttributedString {
        let out = NSMutableAttributedString()
        let base: [NSAttributedString.Key: Any] = [.font: heroFont, .foregroundColor: NSColor.labelColor, .paragraphStyle: heroParagraph]
        var mark = base
        mark[.underlineStyle] = NSUnderlineStyle.single.rawValue
        mark[.underlineColor] = NSColor.controlAccentColor.withAlphaComponent(0.6)
        let runs = DiffModel.runs(original: original, rewrite: rewrite)
        func deletedKeys(_ j: Int) -> Set<String> {
            guard runs.indices.contains(j), runs[j].style == .deleted || runs[j].style == .deletedChanged else { return [] }
            return Set(runs[j].text.split(whereSeparator: { $0.isWhitespace }).map(wordKey))
        }
        for (n, r) in runs.enumerated() {
            let known = deletedKeys(n - 1).union(deletedKeys(n + 1))
            switch r.style {
            case .deleted, .deletedChanged: continue
            case .plain: out.append(NSAttributedString(string: r.text, attributes: base))
            case .inserted, .insertedChanged:
                var i = r.text.startIndex
                while i < r.text.endIndex {
                    let ws = r.text[i...].prefix(while: { $0.isWhitespace })
                    if !ws.isEmpty { out.append(NSAttributedString(string: String(ws), attributes: base)); i = ws.endIndex; continue }
                    let word = r.text[i...].prefix(while: { !$0.isWhitespace })
                    let key = wordKey(word)
                    if key.isEmpty || known.contains(key) { out.append(NSAttributedString(string: String(word), attributes: base)) }
                    else {
                        let core = word.drop(while: { !$0.isLetter && !$0.isNumber })
                        let lead = word[word.startIndex..<core.startIndex]
                        var tailStart = core.endIndex
                        while tailStart > core.startIndex, let p = core.index(tailStart, offsetBy: -1, limitedBy: core.startIndex), !core[p].isLetter && !core[p].isNumber { tailStart = p }
                        out.append(NSAttributedString(string: String(lead), attributes: base))
                        out.append(NSAttributedString(string: String(core[core.startIndex..<tailStart]), attributes: mark))
                        out.append(NSAttributedString(string: String(core[tailStart...]), attributes: base))
                    }
                    i = word.endIndex
                }
            }
        }
        return out
    }

    static func plain(_ s: String, dim: Bool = false) -> NSAttributedString {
        var a: [NSAttributedString.Key: Any] = [.font: heroFont, .foregroundColor: NSColor.labelColor, .paragraphStyle: heroParagraph]
        if dim { a[.foregroundColor] = NSColor.labelColor.withAlphaComponent(PopupPalette.minAlpha) }
        return NSAttributedString(string: s, attributes: a)
    }
}
