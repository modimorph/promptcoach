import XCTest
@testable import CoachCore

final class HistoryTests: XCTestCase {
    func ev(_ id: String, _ ts: String, decision: String = "approve", original: String = "helo wrold", rewrite: String = "Hello world",
            app: String = "com.apple.Terminal", spans: [LoggedSpan]? = nil, versions: [LoggedVersion]? = nil, approved: Int? = nil) -> CoachEvent {
        var e = CoachEvent(id: id, source: "typed", app: app, original: original, rewrite: rewrite, decision: decision,
                           finalText: decision == "approve" ? rewrite : original, latencyMs: 10, modelVersion: "m")
        e.ts = ts; e.spans = spans; e.versions = versions; e.approvedVersion = approved
        return e
    }

    func testNewestFirstOneRowPerIdAndKeep200() {
        let a = ev("a", "2026-11-20T10:00:00.000+03:00"), b = ev("b", "2026-11-20T11:00:00.000+03:00")
        var corr = a; corr.ts = "2026-11-20T10:05:00.000+03:00"; corr.postEdit = " edited"
        let rows = HistoryModel.entries(from: [a, b, corr])
        XCTAssertEqual(rows.map(\.id), ["b", "a"])
        let many = (0..<300).map { ev("e\($0)", String(format: "2026-11-20T%02d:%02d:00.000+03:00", $0 / 60 % 24, $0 % 60)) }
        XCTAssertEqual(HistoryModel.entries(from: many).count, 200)
        XCTAssertEqual(HistoryModel.entries(from: many, limit: 5).count, 5)
    }

    func testOutcomesAndEmptyRowsSkipped() {
        let rows = HistoryModel.entries(from: [ev("a", "2026-11-20T10:00:00.000+03:00"),
                                               ev("d", "2026-11-20T10:01:00.000+03:00", decision: "deny"),
                                               ev("s", "2026-11-20T10:02:00.000+03:00", decision: "stale"),
                                               ev("x", "2026-11-20T10:03:00.000+03:00", decision: "error", rewrite: "")])
        XCTAssertEqual(rows.map(\.outcome.label), ["stale", "denied", "approved"])
        XCTAssertFalse(rows.contains { $0.id == "x" }, "an error with no rewrite has nothing to show")
    }

    func testCleanIsApprovedVersionElseLast() {
        let v = [LoggedVersion(text: "one", temperature: nil, seed: nil, modelVersion: nil, promptVersion: nil),
                 LoggedVersion(text: "two", temperature: nil, seed: nil, modelVersion: nil, promptVersion: nil)]
        XCTAssertEqual(HistoryModel.clean(ev("a", "2026-11-20T10:00:00.000+03:00", rewrite: "one", versions: v, approved: 1)), "one")
        XCTAssertEqual(HistoryModel.clean(ev("a", "2026-11-20T10:00:00.000+03:00", decision: "deny", rewrite: "one", versions: v)), "two")
        XCTAssertEqual(HistoryModel.clean(ev("a", "2026-11-20T10:00:00.000+03:00", decision: "deny", rewrite: "just this")), "just this")
    }

    func testPastedAndOtherContentNeverShownBracketsStay() {
        let original = "fix this SECRET-TOKEN-123 and see [Image #2] ok"
        let spans = [LoggedSpan(kind: "typed", start: 0, end: 9), LoggedSpan(kind: "pasted", start: 9, end: 25),
                     LoggedSpan(kind: "typed", start: 25, end: 30), LoggedSpan(kind: "bracket", start: 30, end: 40),
                     LoggedSpan(kind: "typed", start: 40, end: 43)]
        let e = ev("p", "2026-11-20T10:00:00.000+03:00", original: original,
                   rewrite: "Fix this SECRET-TOKEN-123 and see [Image #2], okay.", spans: spans)
        let c = HistoryModel.clean(e)
        XCTAssertFalse(c.contains("SECRET-TOKEN-123"), c)
        XCTAssertTrue(c.contains(HistoryModel.maskedPaste), c)
        XCTAssertTrue(c.contains("[Image #2]"), "locked bracket text stays inside its brackets")
        let rows = HistoryModel.entries(from: [e])
        XCTAssertFalse(rows[0].firstLine.contains("SECRET"))
        XCTAssertFalse(HistoryModel.cliLines(rows).joined().contains("SECRET"))
        let o = ev("o", "2026-11-20T10:00:00.000+03:00", original: "aa DROPPED bb", rewrite: "Aa DROPPED bb", spans: [LoggedSpan(kind: "other", start: 3, end: 10)])
        XCTAssertFalse(HistoryModel.clean(o).contains("DROPPED"))
    }

    func testSelectionRewritesUnknownSourceTextSoItIsNotMasked() {
        var e = ev("s", "2026-11-20T10:00:00.000+03:00", original: "keep this words", rewrite: "Keep this words.", spans: [LoggedSpan(kind: "other", start: 0, end: 15)])
        e.trigger = "selection"
        XCTAssertEqual(HistoryModel.clean(e), "Keep this words.")
        e.trigger = "pause"
        XCTAssertEqual(HistoryModel.clean(e), "Keep this words.", "different text from the locked original: nothing to mask either way")
        e.rewrite = "keep this words"; e.finalText = "keep this words"
        XCTAssertEqual(HistoryModel.clean(e), HistoryModel.maskedPaste, "a whole-field rewrite keeps `other` text locked: masked")
        e.trigger = "selection"
        XCTAssertEqual(HistoryModel.clean(e), "keep this words")
    }

    func testBadSpanOffsetsDoNotCrash() {
        let e = ev("b", "2026-11-20T10:00:00.000+03:00", original: "abc", rewrite: "Abc", spans: [LoggedSpan(kind: "pasted", start: 2, end: 99), LoggedSpan(kind: "pasted", start: 5, end: 1)])
        XCTAssertEqual(HistoryModel.clean(e), "Abc")
    }

    func testFirstLineAndSearch() {
        XCTAssertEqual(HistoryModel.firstLine("\n  \nSecond real line\nthird"), "Second real line")
        XCTAssertEqual(HistoryModel.firstLine(String(repeating: "x", count: 200)).count, HistoryModel.firstLineMax)
        let rows = HistoryModel.entries(from: [ev("a", "2026-11-20T10:00:00.000+03:00", rewrite: "Hello world"),
                                               ev("b", "2026-11-20T10:01:00.000+03:00", rewrite: "Ship the build", app: "com.tinyspeck.slackmacgap")])
        XCTAssertEqual(HistoryModel.filter(rows, query: "SHIP").map(\.id), ["b"])
        XCTAssertEqual(HistoryModel.filter(rows, query: "slack").map(\.id), ["b"])
        XCTAssertEqual(HistoryModel.filter(rows, query: " ").count, 2)
        XCTAssertEqual(HistoryModel.filter(rows, query: "zzz").count, 0)
    }

    func testCLIReadsTheEventLogOnly() throws {
        let path = NSTemporaryDirectory() + "hist-\(getpid()).jsonl"
        try? FileManager.default.removeItem(atPath: path)
        let log = EventLog(path: path)
        try log.append(ev("a", "2026-11-20T10:00:00.000+03:00", rewrite: "Approved text"))
        try log.append(ev("b", "2026-11-20T11:00:00.000+03:00", decision: "deny", rewrite: "Denied text"))
        try log.append(ev("c", "2026-11-20T12:00:00.000+03:00", rewrite: "Newest approved\nsecond line"))
        let all = HistoryModel.cli(path: path, count: 20, approvedOnly: false)
        XCTAssertEqual(all.count, 3)
        XCTAssertTrue(all[0].contains("Newest approved") && !all[0].contains("second line") && all[0].contains("approved") && all[0].contains("Terminal"))
        XCTAssertTrue(all[1].contains("denied"))
        XCTAssertEqual(HistoryModel.cli(path: path, count: 20, approvedOnly: true).count, 2)
        XCTAssertEqual(HistoryModel.cli(path: path, count: 1, approvedOnly: false).count, 1)
        XCTAssertEqual(HistoryModel.cli(path: path + ".none", count: 5, approvedOnly: false), [])
        try? FileManager.default.removeItem(atPath: path)
    }
}
