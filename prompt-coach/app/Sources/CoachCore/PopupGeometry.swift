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
