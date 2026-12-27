import XCTest
@testable import CoachCore

final class AppStateTests: XCTestCase {
    func tmp(_ n: String) -> String { NSTemporaryDirectory() + "pc-\(UUID().uuidString)-\(n)" }

    func testExcludeToggleAndPersist() {
        let p = tmp("ex.json")
        let base = ["com.apple.Terminal"]
        var s = ExcludeStore(path: p)
        XCTAssertTrue(s.isExcluded("com.apple.Terminal", base: base))
        XCTAssertFalse(s.isExcluded("com.foo.App", base: base))
        XCTAssertTrue(s.toggle("com.foo.App", base: base))
        XCTAssertTrue(ExcludeStore(path: p).isExcluded("com.foo.App", base: base))
        XCTAssertFalse(s.toggle("com.foo.App", base: base))
        XCTAssertFalse(ExcludeStore(path: p).isExcluded("com.foo.App", base: base))
        XCTAssertTrue(s.toggle("com.apple.Terminal", base: base))
        XCTAssertTrue(s.added.isEmpty)
    }

    func testDefaultsExcludePasswordManagersOnly() {
        let d = CoachConfig().denyBundleIDs
        XCTAssertFalse(d.contains("com.apple.Terminal"))
        XCTAssertFalse(d.contains("com.mitchellh.ghostty"))
        XCTAssertFalse(d.contains("com.googlecode.iterm2"))
        XCTAssertTrue(d.contains("com.1password.1password"))
        XCTAssertTrue(d.contains("com.bitwarden.desktop"))
    }

    func testPause() {
        var p = PauseState(); let t = Date(timeIntervalSince1970: 1000)
        XCTAssertFalse(p.isPaused(at: t))
        p.pause(at: t)
        XCTAssertTrue(p.isPaused(at: t.addingTimeInterval(3599)))
        XCTAssertFalse(p.isPaused(at: t.addingTimeInterval(3600)))
        XCTAssertEqual(p.remainingMin(at: t.addingTimeInterval(60)), 59)
        p.resume(); XCTAssertFalse(p.isPaused(at: t))
    }

    func testServerStatusText() {
        var s = ServerStatus()
        XCTAssertEqual(s.reachText, "Server: not checked"); XCTAssertEqual(s.latencyText, "Last rewrite: -")
        s.reachable = true; s.lastLatencyMs = 420
        XCTAssertEqual(s.reachText, "Server: reachable"); XCTAssertEqual(s.latencyText, "Last rewrite: 420 ms")
        s.reachable = false; XCTAssertEqual(s.reachText, "Server: offline (no popups, text still logged)")
    }

    func testOnboardingOnce() {
        let m = tmp("onb")
        XCTAssertTrue(Onboarding.needed(axGranted: false, inputGranted: true, markerPath: m))
        XCTAssertTrue(Onboarding.needed(axGranted: true, inputGranted: true, markerPath: m))
        Onboarding.markDone(markerPath: m)
        XCTAssertFalse(Onboarding.needed(axGranted: true, inputGranted: true, markerPath: m))
        XCTAssertTrue(Onboarding.needed(axGranted: false, inputGranted: true, markerPath: m))
    }
}
