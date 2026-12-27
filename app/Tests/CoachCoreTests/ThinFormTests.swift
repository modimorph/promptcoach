import XCTest
@testable import CoachCore

final class ThinFormTests: XCTestCase {
    func burst(from t0: Double, keys n: Int, gap: Double = 0.15) -> [Double] { (0..<n).map { t0 + Double($0) * gap } }

    func testPausesBelowTwoSecondsNeverExpand() {
        for pause in [0.5, 1.5] {
            var keys: [Double] = [], t = 0.0
            for _ in 0..<6 { keys += burst(from: t, keys: 10); t = keys.last! + pause }
            let r = ThinForm.simulate(keys: keys, end: keys.last! + 0.1, readyAfter: 0.3, expandIdle: 2)
            XCTAssertEqual(r.expands, 0, "pause \(pause)")
            XCTAssertEqual(r.fullWhileTyping, 0, accuracy: 0.001)
        }
    }

    func testPauseOfTwoAndAHalfExpandsOncePerPauseAndCollapsesOnTyping() {
        var keys: [Double] = [], t = 0.0
        for _ in 0..<4 { keys += burst(from: t, keys: 10); t = keys.last! + 2.5 }
        let r = ThinForm.simulate(keys: keys, end: keys.last! + 0.1, readyAfter: 0.3, expandIdle: 2)
        XCTAssertEqual(r.expands, 3)
        XCTAssertEqual(r.changes, 6)
    }

    func testFivSecondPauseThenDoneStaysFull() {
        let keys = burst(from: 0, keys: 20) + burst(from: 8, keys: 20)
        let r = ThinForm.simulate(keys: keys, end: keys.last! + 6, readyAfter: 0.5, expandIdle: 2)
        XCTAssertEqual(r.expands, 2)
        XCTAssertEqual(r.changes, 3)
    }

    func testNotReadyMeansNoExpand() {
        XCTAssertNil(ThinForm.next(thin: true, idle: 5, sinceChange: 5, ready: false, expandIdle: 2))
        XCTAssertEqual(ThinForm.next(thin: true, idle: 2, sinceChange: 5, ready: true, expandIdle: 2), false)
    }

    func testTypingCollapsesOnlyAfterTheDwell() {
        XCTAssertNil(ThinForm.next(thin: false, idle: 0.1, sinceChange: 0.5, ready: true, expandIdle: 2))
        XCTAssertEqual(ThinForm.next(thin: false, idle: 0.1, sinceChange: 0.9, ready: true, expandIdle: 2), true)
        XCTAssertNil(ThinForm.next(thin: false, idle: 1.0, sinceChange: 3, ready: true, expandIdle: 2))
    }

    func testSettingRoundTrip() throws {
        let t = try JSONDecoder().decode(TriggerConfig.self, from: Data(#"{"thinWhileTyping": false, "expandIdleMs": 3000}"#.utf8))
        XCTAssertFalse(t.thinWhileTyping); XCTAssertEqual(t.expandIdleMs, 3000)
        let d = TriggerConfig(); XCTAssertTrue(d.thinWhileTyping); XCTAssertEqual(d.expandIdleMs, 2000)
    }
}
