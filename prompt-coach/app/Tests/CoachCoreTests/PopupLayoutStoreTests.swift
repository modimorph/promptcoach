import XCTest
@testable import CoachCore

final class PopupLayoutStoreTests: XCTestCase {
    func tmp() -> String { NSTemporaryDirectory() + "pc-layout-\(UUID().uuidString)/popup.json" }

    func testFirstRunUsesConfigDefault() {
        let s = PopupLayoutStore(path: tmp())
        XCTAssertNil(s.collapsed)
        XCTAssertFalse(s.initial(startCollapsed: false))
        XCTAssertTrue(s.initial(startCollapsed: true))
        XCTAssertFalse(CoachConfig().startCollapsed)
    }

    func testLastChoiceWinsOverConfigAndSurvivesRestart() {
        let p = tmp()
        var s = PopupLayoutStore(path: p)
        s.set(true)
        XCTAssertTrue(PopupLayoutStore(path: p).initial(startCollapsed: false))
        var s2 = PopupLayoutStore(path: p)
        s2.set(false)
        XCTAssertFalse(PopupLayoutStore(path: p).initial(startCollapsed: true))
    }

    func testCorruptFileFallsBackToConfig() throws {
        let p = tmp()
        try FileManager.default.createDirectory(atPath: (p as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
        try Data("not json".utf8).write(to: URL(fileURLWithPath: p))
        XCTAssertTrue(PopupLayoutStore(path: p).initial(startCollapsed: true))
    }

    func testConfigKeyDecodes() throws {
        let c = try JSONDecoder().decode(CoachConfig.self, from: Data(#"{"startCollapsed":true}"#.utf8))
        XCTAssertTrue(c.startCollapsed)
    }

    func testPillTextIsOneLineWithShortcutsAndCounts() {
        let t = PopupLayoutStore.pillText(rewriting: false, removed: 22, added: 24, identical: false, message: nil)
        XCTAssertTrue(t.contains("rewrite ready")); XCTAssertTrue(t.contains("\u{2212}22 +24 words"))
        XCTAssertTrue(t.contains("\u{2318}\u{21A9}")); XCTAssertTrue(t.contains("esc"))
        XCTAssertFalse(t.contains("\n"))
        XCTAssertTrue(PopupLayoutStore.pillText(rewriting: true, removed: 0, added: 0, identical: false, message: nil).contains("rewriting"))
        XCTAssertTrue(PopupLayoutStore.pillText(rewriting: false, removed: 0, added: 0, identical: true, message: nil).contains("no change"))
        XCTAssertTrue(PopupLayoutStore.pillText(rewriting: false, removed: 1, added: 1, identical: false, message: "Text changed").hasSuffix("Text changed"))
    }

    func testPillIsTopRightAndSmall() {
        let a = ScreenInfo(frame: CGRect(x: 0, y: 0, width: 1512, height: 982), visibleFrame: CGRect(x: 0, y: 0, width: 1512, height: 944))
        let f = PopupGeometry.frame(size: CGSize(width: PopupGeometry.pillWidth, height: 29), anchor: nil, mouse: .zero, screens: [a])
        XCTAssertEqual(f.maxX, 1512 - PopupGeometry.margin)
        XCTAssertEqual(f.maxY, 944 - PopupGeometry.topGap)
        XCTAssertLessThan(PopupGeometry.pillWidth, PopupGeometry.width)
    }
}
