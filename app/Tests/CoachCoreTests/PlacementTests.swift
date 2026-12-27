import XCTest
import CoreGraphics
@testable import CoachCore

final class PlacementTests: XCTestCase {
    let screen = ScreenInfo(frame: CGRect(x: 0, y: 0, width: 1512, height: 982), visibleFrame: CGRect(x: 0, y: 0, width: 1512, height: 949))

    struct Scene { let name: String; let window: CGRect; let anchor: FieldAnchor }

    var scenes: [Scene] {
        let full = screen.visibleFrame
        return [
            Scene(name: "terminal, Claude Code input at the bottom", window: full,
                  anchor: FieldAnchor(caret: CGRect(x: 40, y: 30, width: 2, height: 16), field: CGRect(x: 0, y: 0, width: 1512, height: 925))),
            Scene(name: "browser chat field", window: full,
                  anchor: FieldAnchor(caret: CGRect(x: 380, y: 80, width: 2, height: 18), field: CGRect(x: 356, y: 60, width: 800, height: 56))),
            Scene(name: "Slack composer", window: full,
                  anchor: FieldAnchor(caret: CGRect(x: 320, y: 70, width: 2, height: 18), field: CGRect(x: 300, y: 40, width: 1180, height: 80))),
            Scene(name: "notes editor, caret mid page", window: CGRect(x: 200, y: 100, width: 1100, height: 800),
                  anchor: FieldAnchor(caret: CGRect(x: 500, y: 500, width: 2, height: 16), field: CGRect(x: 420, y: 100, width: 880, height: 770))),
            Scene(name: "browser field at the top right", window: full,
                  anchor: FieldAnchor(caret: CGRect(x: 1100, y: 880, width: 2, height: 18), field: CGRect(x: 1000, y: 860, width: 500, height: 40))),
        ]
    }

    func caretBox(_ a: FieldAnchor) -> CGRect? { PopupGeometry.avoidRect(a, screen: screen) }

    func testAnchoredNeverCoversCaretOrSmallFieldAndStaysOnScreen() {
        for sc in scenes {
            for h: CGFloat in [140, 420] {
                let size = CGSize(width: 460, height: h)
                let p = PopupGeometry.placedFrame(size: size, placement: .anchored, anchor: sc.anchor, mouse: .zero, screens: [screen])
                XCTAssertTrue(screen.visibleFrame.insetBy(dx: -0.5, dy: -0.5).contains(p.frame), sc.name)
                XCTAssertEqual(PopupGeometry.covered(p.frame, caretBox(sc.anchor)), 0, "\(sc.name) h=\(h)")
                if let f = sc.anchor.field, f.height <= screen.visibleFrame.height * PopupGeometry.bigFieldShare {
                    XCTAssertEqual(PopupGeometry.covered(p.frame, f), 0, "\(sc.name) field")
                }
            }
        }
    }

    func testTerminalInputAtBottomGoesAbove() {
        let p = PopupGeometry.anchoredFrame(size: CGSize(width: 460, height: 200), anchor: scenes[0].anchor, screen: screen)
        XCTAssertEqual(p.side, .above)
    }

    func testNoJumpWhileGrowing() {
        for sc in scenes {
            let a = PopupGeometry.placedFrame(size: CGSize(width: 460, height: 120), placement: .anchored, anchor: sc.anchor, mouse: .zero, screens: [screen])
            let b = PopupGeometry.placedFrame(size: CGSize(width: 460, height: 300), placement: .anchored, anchor: sc.anchor, mouse: .zero, screens: [screen], keep: a.side)
            XCTAssertEqual(a.side, b.side, sc.name)
            switch a.side {
            case .below, .corner: XCTAssertEqual(a.frame.maxY, b.frame.maxY, accuracy: 0.5, sc.name)
            case .above: XCTAssertEqual(a.frame.minY, b.frame.minY, accuracy: 0.5, sc.name)
            default: break
            }
        }
    }

    func testTopRightSettingKeepsOldPlace() {
        let size = CGSize(width: 460, height: 200)
        let p = PopupGeometry.placedFrame(size: size, placement: .topRight, anchor: scenes[1].anchor, mouse: .zero, screens: [screen])
        XCTAssertEqual(p.frame.origin, PopupGeometry.origin(size: size, screen: screen))
    }

    func testNoAnchorFallsBackToCorner() {
        let p = PopupGeometry.placedFrame(size: CGSize(width: 460, height: 200), placement: .anchored, anchor: nil, mouse: .zero, screens: [screen])
        XCTAssertEqual(p.side, .corner)
    }

    func testSecondDisplayStaysOnItsScreen() {
        let right = ScreenInfo(frame: CGRect(x: 1512, y: 0, width: 1920, height: 1080), visibleFrame: CGRect(x: 1512, y: 0, width: 1920, height: 1055))
        let a = FieldAnchor(caret: CGRect(x: 3300, y: 30, width: 2, height: 16), field: CGRect(x: 3000, y: 20, width: 420, height: 40))
        let p = PopupGeometry.placedFrame(size: CGSize(width: 460, height: 300), placement: .anchored, anchor: a, mouse: .zero, screens: [screen, right])
        XCTAssertTrue(right.visibleFrame.contains(p.frame))
        XCTAssertEqual(PopupGeometry.covered(p.frame, a.field), 0)
    }

    func testCoverageTable() {
        var lines = ["scene | mode | side | field covered | window covered | caret covered"]
        for sc in scenes {
            for mode in BoxPlacement.allCases {
                let p = PopupGeometry.placedFrame(size: CGSize(width: 460, height: 220), placement: mode, anchor: sc.anchor, mouse: .zero, screens: [screen])
                let fc = PopupGeometry.covered(p.frame, sc.anchor.field), wc = PopupGeometry.covered(p.frame, sc.window)
                let cc = PopupGeometry.covered(p.frame, caretBox(sc.anchor))
                lines.append(String(format: "%@ | %@ | %@ | %.0f%% | %.0f%% | %.0f%%", sc.name, mode.rawValue, p.side.rawValue, fc * 100, wc * 100, cc * 100))
            }
        }
        print("PLACEMENT TABLE\n" + lines.joined(separator: "\n"))
    }
}
