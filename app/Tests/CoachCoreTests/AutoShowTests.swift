import XCTest
@testable import CoachCore

final class AutoShowTests: XCTestCase {
    let en = "please find out why the save button fails when I press it two times and explain the fix"
    let tr = "lütfen giriş butonunun neden iki kez tıklayınca bozulduğunu kontrol et ve bana düzeltmeyi söyle"

    func testTerminalsAndSlackOnByDefault() {
        let p = AutoShowPolicy()
        XCTAssertTrue(p.allows(bundleID: "com.stablyai.orca", terminal: false, text: en))
        XCTAssertTrue(p.allows(bundleID: "com.tinyspeck.slackmacgap", terminal: false, text: en))
        XCTAssertTrue(p.allows(bundleID: "some.xterm.app", terminal: true, text: en))
    }

    func testChromeAndWhatsAppNeedHotkey() {
        let p = AutoShowPolicy()
        XCTAssertFalse(p.allows(bundleID: "com.google.Chrome", terminal: false, text: en))
        XCTAssertFalse(p.allows(bundleID: "net.whatsapp.WhatsApp", terminal: false, text: en))
    }

    func testNonEnglishNeedsHotkey() {
        XCTAssertFalse(AutoShowPolicy().allows(bundleID: "com.stablyai.orca", terminal: true, text: tr))
        XCTAssertEqual(AutoShowPolicy.language(tr), "tr")
    }

    func testPerAppSwitchAndEverywhere() {
        let on = AutoShowPolicy(overrides: ["com.google.Chrome": true, "com.tinyspeck.slackmacgap": false])
        XCTAssertTrue(on.allows(bundleID: "com.google.Chrome", terminal: false, text: en))
        XCTAssertFalse(on.allows(bundleID: "com.tinyspeck.slackmacgap", terminal: false, text: en))
        XCTAssertFalse(on.allows(bundleID: "com.google.Chrome", terminal: false, text: tr))
        XCTAssertTrue(AutoShowPolicy(everywhere: true).allows(bundleID: "net.whatsapp.WhatsApp", terminal: false, text: tr))
    }

    func testStoreRoundTrip() {
        let d = UserDefaults(suiteName: "autoshow-test-\(UUID().uuidString)")!
        let s = AutoShowStore(defaults: d)
        XCTAssertFalse(s.policy.everywhere)
        s.set("com.google.Chrome", true); s.setEverywhere(true)
        XCTAssertEqual(s.policy.overrides["com.google.Chrome"], true)
        XCTAssertTrue(s.policy.everywhere)
    }
}
