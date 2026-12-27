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

    static func plain(_ s: String, dim: Bool = false) -> NSAttributedString {
        var a = attributes(for: .plain)
        if dim { a[.foregroundColor] = NSColor.labelColor.withAlphaComponent(PopupPalette.minAlpha) }
        return NSAttributedString(string: s, attributes: a)
    }
}
