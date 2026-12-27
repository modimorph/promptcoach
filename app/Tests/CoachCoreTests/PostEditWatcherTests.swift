import XCTest
@testable import CoachCore

final class PostEditWatcherTests: XCTestCase {
    let t0 = Date(timeIntervalSince1970: 1_000_000)
    func make() -> PostEditWatcher { PostEditWatcher(rewrite: "Hello world.", started: t0, windowSec: 20) }

    func testKeyboardEditIsReportedAtWindowEnd() {
        var w = make()
        XCTAssertNil(w.observe(value: "Hello world.", at: t0.addingTimeInterval(1)))
        w.key(at: t0.addingTimeInterval(2))
        XCTAssertNil(w.observe(value: "Hello, world.", at: t0.addingTimeInterval(3)))
        XCTAssertEqual(w.observe(value: "Hello, world.", at: t0.addingTimeInterval(20.1)), .edited("Hello, world."))
    }
    func testFocusLeaveEndsEarlyWithLastText() {
        var w = make()
        w.key(at: t0.addingTimeInterval(1)); _ = w.observe(value: "Hello there.", at: t0.addingTimeInterval(2))
        XCTAssertEqual(w.observe(value: nil, at: t0.addingTimeInterval(3)), .edited("Hello there."))
    }
    func testNoKeyMeansNoPostEdit() {
        var w = make()
        _ = w.observe(value: "Something else", at: t0.addingTimeInterval(2))
        XCTAssertEqual(w.observe(value: nil, at: t0.addingTimeInterval(3)), .unchanged)
    }
    func testClearedFieldDoesNotCount() {
        var w = make()
        w.key(at: t0.addingTimeInterval(1))
        _ = w.observe(value: "Hello world.", at: t0.addingTimeInterval(2))
        _ = w.observe(value: "", at: t0.addingTimeInterval(3))
        XCTAssertEqual(w.observe(value: nil, at: t0.addingTimeInterval(4)), .unchanged)
    }
    func testKeyThenSameTextIsUnchanged() {
        var w = make()
        w.key(at: t0.addingTimeInterval(1)); _ = w.observe(value: "Hello world.", at: t0.addingTimeInterval(2))
        XCTAssertEqual(w.observe(value: "Hello world.", at: t0.addingTimeInterval(21)), .unchanged)
    }
    func testEventRoundTripKeepsNewFields() throws {
        let e = CoachEvent(source: "typed", app: "a", original: "o", rewrite: "r", decision: "approve", finalText: "r",
                           latencyMs: 5, modelVersion: "m", timeToActionMs: 1234, arm: "champion", explore: false)
        let c = e.withPostEdit("r2", at: Date())
        let d = try JSONEncoder().encode(c)
        let s = String(data: d, encoding: .utf8)!
        for k in ["time_to_action_ms", "post_edit", "\"arm\"", "\"explore\":false"] { XCTAssertTrue(s.contains(k), k) }
        XCTAssertEqual(c.id, e.id)
        XCTAssertFalse(String(data: try JSONEncoder().encode(e), encoding: .utf8)!.contains("post_edit"))
    }
}
