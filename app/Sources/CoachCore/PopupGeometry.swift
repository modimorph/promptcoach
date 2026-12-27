import Foundation
import CoreGraphics

public struct ScreenInfo: Equatable {
    public var frame: CGRect
    public var visibleFrame: CGRect
    public init(frame: CGRect, visibleFrame: CGRect) { self.frame = frame; self.visibleFrame = visibleFrame }
}

public enum PopupGeometry {
    public static let width: CGFloat = 460
    public static let margin: CGFloat = 10

    public static let pillWidth: CGFloat = 430

    public static let topGap: CGFloat = 6
    public static let maxHeight: CGFloat = 340

    public static let chromeHeight: CGFloat = 96

    public static let maxScreenShare: CGFloat = 0.6

    public static func maxTextHeight(screen: ScreenInfo) -> CGFloat {
        max(60, screen.visibleFrame.height * maxScreenShare - chromeHeight)
    }

    public static func screenIndex(anchor: CGRect?, mouse: CGPoint, screens: [ScreenInfo]) -> Int {
        guard !screens.isEmpty else { return 0 }
        if let a = anchor, a.width + a.height > 0 {
            let center = CGPoint(x: a.midX, y: a.midY)
            if let i = screens.firstIndex(where: { $0.frame.contains(center) }) { return i }

            let best = screens.enumerated().max { l, r in area(l.element.frame.intersection(a)) < area(r.element.frame.intersection(a)) }
            if let b = best, area(b.element.frame.intersection(a)) > 0 { return b.offset }
        }
        return screens.firstIndex(where: { $0.frame.contains(mouse) }) ?? 0
    }

    static func area(_ r: CGRect) -> CGFloat { r.isNull ? 0 : r.width * r.height }

    public static func origin(size: CGSize, screen: ScreenInfo) -> CGPoint {
        let vf = screen.visibleFrame
        var x = vf.maxX - size.width - margin
        var y = vf.maxY - size.height - topGap
        x = min(max(x, vf.minX + margin), vf.maxX - size.width)
        y = max(y, vf.minY)
        return CGPoint(x: x, y: y)
    }

    public static func frame(size: CGSize, anchor: CGRect?, mouse: CGPoint, screens: [ScreenInfo]) -> CGRect {
        guard !screens.isEmpty else { return CGRect(origin: .zero, size: size) }
        let s = screens[screenIndex(anchor: anchor, mouse: mouse, screens: screens)]
        return CGRect(origin: origin(size: size, screen: s), size: size)
    }

    public static func textHeight(content: CGFloat, minimum: CGFloat = 44, maximum: CGFloat = maxHeight) -> CGFloat {
        min(max(content, minimum), maximum)
    }

    public static func withinSpec(pauseMs: Int, firstTokenMs: Int, limitMs: Int = 3000) -> Bool { pauseMs + firstTokenMs <= limitMs }
}

public struct FieldAnchor: Equatable {
    public var caret: CGRect?
    public var field: CGRect?
    public init(caret: CGRect? = nil, field: CGRect? = nil) { self.caret = caret; self.field = field }
    public var any: CGRect? { caret ?? field }
}

public enum BoxSide: String, Equatable { case below, above, right, left, corner }

public enum BoxPlacement: String, CaseIterable { case anchored, topRight }

extension PopupGeometry {
    public static let anchorGap: CGFloat = 8
    public static let bigFieldShare: CGFloat = 0.35

    static func usable(_ r: CGRect?) -> CGRect? {
        guard let r, !r.isNull, r.width + r.height > 0 else { return nil }
        return r
    }

    public static func avoidRect(_ a: FieldAnchor, screen: ScreenInfo) -> CGRect? {
        let caret = usable(a.caret), field = usable(a.field)
        if let f = field, f.height <= screen.visibleFrame.height * bigFieldShare {
            return caret.map { f.union($0) } ?? f
        }
        if let c = caret {
            let x0 = field?.minX ?? c.minX, w = field?.width ?? max(c.width, 1)
            return CGRect(x: x0, y: c.minY - 4, width: w, height: c.height + 8)
        }
        return field
    }

    public static let textInset: CGFloat = 16

    public static func candidate(_ side: BoxSide, size: CGSize, avoid a: CGRect, screen: ScreenInfo, alignX: CGFloat? = nil) -> CGRect {
        let vf = screen.visibleFrame
        func cx(_ x: CGFloat) -> CGFloat { min(max(x, vf.minX + margin), vf.maxX - size.width - margin) }
        func cy(_ y: CGFloat) -> CGFloat { min(max(y, vf.minY + margin), vf.maxY - size.height - margin) }
        switch side {
        case .below: return CGRect(x: cx(alignX ?? a.minX), y: a.minY - anchorGap - size.height, width: size.width, height: size.height)
        case .above: return CGRect(x: cx(alignX ?? a.minX), y: a.maxY + anchorGap, width: size.width, height: size.height)
        case .right: return CGRect(x: a.maxX + anchorGap, y: cy(a.maxY - size.height), width: size.width, height: size.height)
        case .left: return CGRect(x: a.minX - anchorGap - size.width, y: cy(a.maxY - size.height), width: size.width, height: size.height)
        case .corner: return CGRect(origin: origin(size: size, screen: screen), size: size)
        }
    }

    public static func fits(_ r: CGRect, avoid: CGRect, screen: ScreenInfo) -> Bool {
        screen.visibleFrame.insetBy(dx: -0.5, dy: -0.5).contains(r) && !r.intersects(avoid)
    }

    public static func anchoredFrame(size: CGSize, anchor: FieldAnchor, screen: ScreenInfo, keep: BoxSide? = nil) -> (frame: CGRect, side: BoxSide) {
        guard let a = avoidRect(anchor, screen: screen) else { return (candidate(.corner, size: size, avoid: .null, screen: screen), .corner) }
        let order: [BoxSide] = [.below, .above, .right, .left]
        let alignX = usable(anchor.caret).map { $0.minX - textInset }
        for side in (keep.map { [$0] } ?? []) + order where side != .corner {
            let r = candidate(side, size: size, avoid: a, screen: screen, alignX: alignX)
            if fits(r, avoid: a, screen: screen) { return (r, side) }
        }
        let corner = candidate(.corner, size: size, avoid: a, screen: screen)
        if !corner.intersects(a) { return (corner, .corner) }
        let best = order.map { ($0, candidate($0, size: size, avoid: a, screen: screen)) }
            .map { side, r -> (BoxSide, CGRect) in (side, r.intersection(screen.visibleFrame).width < size.width ? clampInto(r, screen) : r) }
            .min { area($0.1.intersection(a)) < area($1.1.intersection(a)) }!
        return (clampInto(best.1, screen), best.0)
    }

    static func clampInto(_ r: CGRect, _ s: ScreenInfo) -> CGRect {
        let vf = s.visibleFrame
        let x = min(max(r.minX, vf.minX), vf.maxX - r.width), y = min(max(r.minY, vf.minY), vf.maxY - r.height)
        return CGRect(x: x, y: y, width: r.width, height: r.height)
    }

    public static func covered(_ box: CGRect, _ target: CGRect?) -> Double {
        guard let t = usable(target), area(t) > 0 else { return 0 }
        return Double(area(box.intersection(t)) / area(t))
    }

    public static func placedFrame(size: CGSize, placement: BoxPlacement, anchor: FieldAnchor?, mouse: CGPoint, screens: [ScreenInfo], keep: BoxSide? = nil) -> (frame: CGRect, side: BoxSide) {
        guard !screens.isEmpty else { return (CGRect(origin: .zero, size: size), .corner) }
        let s = screens[screenIndex(anchor: anchor?.any, mouse: mouse, screens: screens)]
        guard placement == .anchored, let anchor else { return (CGRect(origin: origin(size: size, screen: s), size: size), .corner) }
        return anchoredFrame(size: size, anchor: anchor, screen: s, keep: keep)
    }
}
