import XCTest
@testable import CoachCore

final class TriggerTests: XCTestCase {
    let t0 = Date(timeIntervalSince1970: 1_800_000_000)
    let cap = Capture(text: "helo wrold how r u", source: "typed")

    func cfg(_ mode: TriggerConfig.Mode, pause: Int = 900) -> TriggerConfig {
        var c = TriggerConfig(); c.mode = mode; c.pauseMs = pause; return c
    }

    func testPauseFiresAfterIdleOnly() {
        let e = TriggerEngine(config: cfg(.pause))
        XCTAssertNil(e.poll(cap, at: t0))
        XCTAssertNil(e.poll(cap, at: t0.addingTimeInterval(0.5)))
        XCTAssertEqual(e.poll(cap, at: t0.addingTimeInterval(0.95))?.reason, .pause)
    }

    func testTypingResetsTheTimer() {
        let e = TriggerEngine(config: cfg(.pause))
        _ = e.poll(cap, at: t0)
        let more = Capture(text: cap.text + " x", source: "typed")
        XCTAssertNil(e.poll(more, at: t0.addingTimeInterval(0.8)))
        XCTAssertNil(e.poll(more, at: t0.addingTimeInterval(1.5)))
        XCTAssertNotNil(e.poll(more, at: t0.addingTimeInterval(1.75)))
    }

    func testNoRefireForSameTextAndRefireAfterEdit() {
        let e = TriggerEngine(config: cfg(.pause, pause: 100))
        _ = e.poll(cap, at: t0)
        XCTAssertNotNil(e.poll(cap, at: t0.addingTimeInterval(0.2)))
        XCTAssertNil(e.poll(cap, at: t0.addingTimeInterval(5)))
        let edited = Capture(text: cap.text + " now", source: "typed")
        _ = e.poll(edited, at: t0.addingTimeInterval(6))
        XCTAssertNotNil(e.poll(edited, at: t0.addingTimeInterval(6.2)))
    }

    func testNilCaptureNeverFires() {
        let e = TriggerEngine(config: cfg(.pause, pause: 0))
        XCTAssertNil(e.poll(nil, at: t0))
        XCTAssertNil(e.poll(nil, at: t0.addingTimeInterval(10)))
    }

    func testTooShortNeverFires() {
        let e = TriggerEngine(config: cfg(.pause, pause: 0))
        let short = Capture(text: "hi there", source: "typed")
        _ = e.poll(short, at: t0)
        XCTAssertNil(e.poll(short, at: t0.addingTimeInterval(5)))
    }

    func testHotkeyModeIgnoresPauseAndFiresOnKey() {
        let e = TriggerEngine(config: cfg(.hotkey))
        _ = e.poll(cap, at: t0)
        XCTAssertNil(e.poll(cap, at: t0.addingTimeInterval(10)), "hotkey mode: no pause fire")
        XCTAssertEqual(e.hotkey(cap, at: t0.addingTimeInterval(10))?.reason, .hotkey)
        XCTAssertNil(e.hotkey(nil, at: t0), "pasted/tainted field: hotkey does nothing")
    }

    func testPauseModeIgnoresHotkey() {
        XCTAssertNil(TriggerEngine(config: cfg(.pause)).hotkey(cap, at: t0))
    }

    func testBothMode() {
        let e = TriggerEngine(config: cfg(.both))
        XCTAssertNotNil(e.hotkey(cap, at: t0))
    }

    func testConfigDecodesPartialJSON() throws {
        let c = try JSONDecoder().decode(CoachConfig.self, from: Data(#"{"trigger":{"mode":"hotkey","pauseMs":500},"model":"x"}"#.utf8))
        XCTAssertEqual(c.trigger.mode, .hotkey)
        XCTAssertEqual(c.trigger.pauseMs, 500)
        XCTAssertEqual(c.trigger.minWords, 3)
        XCTAssertEqual(c.model, "x")
    }
}
