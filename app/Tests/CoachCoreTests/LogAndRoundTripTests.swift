import XCTest
import AppKit
@testable import CoachCore

final class EventLogTests: XCTestCase {
    func tmp() -> String { NSTemporaryDirectory() + "pc-events-\(UUID().uuidString).jsonl" }

    func testAppendWritesOneValidJSONLinePerEvent() throws {
        let p = tmp(); defer { try? FileManager.default.removeItem(atPath: p) }
        let log = EventLog(path: p)
        try log.append(CoachEvent(source: "typed", app: "com.apple.TextEdit", original: "helo", rewrite: "Hello.",
                                  decision: "approve", finalText: "Hello.", latencyMs: 42, modelVersion: "v1"))
        try log.append(CoachEvent(source: "stt", app: "com.google.Chrome", original: "a \"quoted\"\nline", rewrite: "b",
                                  decision: "deny", finalText: "a \"quoted\"\nline", latencyMs: 7, modelVersion: "v1"))
        let lines = try String(contentsOfFile: p, encoding: .utf8).split(separator: "\n")
        XCTAssertEqual(lines.count, 2)
        for l in lines {
            let o = try JSONSerialization.jsonObject(with: Data(l.utf8)) as! [String: Any]
            for k in ["id", "ts", "source", "app", "original", "rewrite", "decision", "final_text", "latency_ms", "model_version"] {
                XCTAssertNotNil(o[k], "missing \(k)")
            }
        }
        XCTAssertEqual(log.readAll().count, 2)
        let perm = try FileManager.default.attributesOfItem(atPath: p)[.posixPermissions] as! Int
        XCTAssertEqual(perm, 0o600)
    }

    func testStats() {
        let now = Date()
        let y = now.addingTimeInterval(-86400 * 2)
        let ev = [
            CoachEvent(ts: now, source: "typed", app: "a", original: "x", rewrite: "y", decision: "approve", finalText: "y", latencyMs: 1, modelVersion: "v1"),
            CoachEvent(ts: now, source: "typed", app: "a", original: "x", rewrite: "y", decision: "approve", finalText: "y", latencyMs: 1, modelVersion: "v2"),
            CoachEvent(ts: now, source: "typed", app: "a", original: "x", rewrite: "y", decision: "deny", finalText: "x", latencyMs: 1, modelVersion: "v2"),
            CoachEvent(ts: now, source: "typed", app: "a", original: "x", rewrite: "y", decision: "timeout", finalText: "x", latencyMs: 1, modelVersion: "v2"),
            CoachEvent(ts: y, source: "typed", app: "a", original: "x", rewrite: "y", decision: "approve", finalText: "y", latencyMs: 1, modelVersion: "v0"),
        ]
        let s = CoachStats.compute(ev, now: now)
        XCTAssertEqual(s.todayCount, 4)
        XCTAssertEqual(s.approved, 2)
        XCTAssertEqual(s.denied, 1)
        XCTAssertEqual(s.approveRate!, 2.0 / 3.0, accuracy: 1e-9)
        XCTAssertEqual(s.modelVersion, "v2")
        XCTAssertNil(CoachStats.compute([], now: now).approveRate)
    }
}

final class ClipboardGuardTests: XCTestCase {
    func testRestoresAllTypesAndSkipsWhenChangedMeanwhile() {
        let pb = NSPasteboard(name: NSPasteboard.Name("pc-test-\(UUID().uuidString)"))
        defer { pb.releaseGlobally() }
        pb.clearContents()
        let item = NSPasteboardItem()
        item.setString("original text", forType: .string)
        item.setData(Data([1, 2, 3]), forType: NSPasteboard.PasteboardType("com.test.blob"))
        pb.writeObjects([item])

        let g = ClipboardGuard(pasteboard: pb)
        g.snapshot()
        g.setTemporary("rewrite")
        XCTAssertEqual(pb.string(forType: .string), "rewrite")
        XCTAssertTrue(g.restore())
        XCTAssertEqual(pb.string(forType: .string), "original text")
        XCTAssertEqual(pb.data(forType: NSPasteboard.PasteboardType("com.test.blob")), Data([1, 2, 3]))

        g.snapshot()
        g.setTemporary("rewrite2")
        pb.clearContents(); pb.setString("user copied this", forType: .string)
        XCTAssertFalse(g.restore())
        XCTAssertEqual(pb.string(forType: .string), "user copied this")
    }
}

final class MockRoundTripTests: XCTestCase {
    var proc: Process!
    var port = 0

    override func setUpWithError() throws {
        let script = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().appendingPathComponent("tools/mock_server.py").path
        proc = Process()
        proc.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        proc.arguments = [script, "--port", "0"]
        let pipe = Pipe(); proc.standardOutput = pipe
        try proc.run()
        let line = String(data: pipe.fileHandleForReading.availableData, encoding: .utf8) ?? ""
        port = Int(line.split(separator: " ").last.map { $0.trimmingCharacters(in: .whitespacesAndNewlines) } ?? "") ?? 0
        XCTAssertGreaterThan(port, 0, "mock server did not print its port: \(line)")
    }
    override func tearDown() { proc?.terminate() }

    func config() -> CoachConfig {
        var c = CoachConfig(); c.serverURL = "http://127.0.0.1:\(port)/v1"; c.requestTimeoutSec = 1.5; return c
    }

    func testRoundTrip() async throws {
        let r = try await OpenAIRewriter(config: config()).rewrite("helo wrold how r u")
        XCTAssertEqual(r.text, "Hello world how are you.")
        XCTAssertEqual(r.modelVersion, "mock-rewriter-v0")
        XCTAssertGreaterThan(r.latencyMs, 0)
    }

    func testArmAndExploreFromHeaderBodyAndFallback() async throws {
        let rw = OpenAIRewriter(config: config())
        let h = try await rw.rewrite("ARMHDR pls check this build")
        XCTAssertEqual(h.arm, "challenger"); XCTAssertEqual(h.explore, true)
        let b = try await rw.rewrite("ARMBODY pls check this build")
        XCTAssertEqual(b.arm, "base"); XCTAssertEqual(b.explore, true)
        let n = try await rw.rewrite("pls check this build")
        XCTAssertNil(n.arm); XCTAssertNil(n.explore)
    }

    func testServerErrorSurfaces() async {
        do { _ = try await OpenAIRewriter(config: config()).rewrite("FAIL500"); XCTFail("should throw") }
        catch { XCTAssertEqual(error as? RewriteError, .http(500)) }
    }

    func testTimeoutSurfaces() async {
        do { _ = try await OpenAIRewriter(config: config()).rewrite("SLEEP please wait"); XCTFail("should throw") }
        catch { XCTAssertTrue(error is URLError) }
    }

    func testServerDownSurfaces() async {
        var c = config(); c.serverURL = "http://127.0.0.1:1/v1"
        do { _ = try await OpenAIRewriter(config: c).rewrite("hello there friend"); XCTFail("should throw") }
        catch { XCTAssertTrue(error is URLError) }
    }

    final class Box: @unchecked Sendable { var parts: [String] = []; let l = NSLock()
        func add(_ s: String) { l.lock(); parts.append(s); l.unlock() } }

    func testStreamingDeliversGrowingPartialsThenFinal() async throws {
        let box = Box()
        let r = try await OpenAIRewriter(config: config()).rewrite("helo wrold how r u", onPartial: { box.add($0) })
        XCTAssertEqual(r.text, "Hello world how are you.")
        XCTAssertEqual(r.modelVersion, "mock-rewriter-v0")
        XCTAssertGreaterThan(box.parts.count, 2, "more than one partial expected")
        XCTAssertEqual(box.parts.first, "Hello")
        XCTAssertFalse(box.parts.contains { $0.contains("<think>") })
        for (a, b) in zip(box.parts, box.parts.dropFirst()) { XCTAssertTrue(b.hasPrefix(a)) }
    }

    func testStreamingFirstTokenBeforeEnd() async throws {

        let box = Box(); let t0 = Date()
        _ = try await OpenAIRewriter(config: config()).rewrite("pls write me a very long list of words here now", onPartial: { _ in
            if box.parts.isEmpty { box.add(String(Date().timeIntervalSince(t0))) } })
        XCTAssertEqual(box.parts.count, 1)
        XCTAssertLessThan(Double(box.parts[0])!, Date().timeIntervalSince(t0))
    }

    func testStreamingServerErrorSurfaces() async {
        do { _ = try await OpenAIRewriter(config: config()).rewrite("FAIL500", onPartial: nil); XCTFail("should throw") }
        catch { XCTAssertEqual(error as? RewriteError, .http(500)) }
    }

    func testStreamingStallTimesOut() async {
        var c = config(); c.requestTimeoutSec = 1.0
        do { _ = try await OpenAIRewriter(config: c).rewrite("STALL please wait here", onPartial: nil); XCTFail("should throw") }
        catch { XCTAssertTrue(error is URLError, "got \(error)") }
    }

    func testNoHeadersTimesOut() async {
        var c = config(); c.requestTimeoutSec = 1.0
        do { _ = try await OpenAIRewriter(config: c).rewrite("HEADERSLEEP now", onPartial: nil); XCTFail("should throw") }
        catch { XCTAssertTrue(error is URLError) }
    }

    func testStreamingServerDownSurfaces() async {
        var c = config(); c.serverURL = "http://127.0.0.1:1/v1"
        do { _ = try await OpenAIRewriter(config: c).rewrite("hello there friend", onPartial: nil); XCTFail("should throw") }
        catch { XCTAssertTrue(error is URLError) }
    }

    func testServerThatIgnoresStreamFlagStillWorks() async throws {
        let r = try await OpenAIRewriter(config: config()).rewrite("NOSTREAM helo wrold", onPartial: nil)
        XCTAssertEqual(r.text, "NOSTREAM hello world.")
    }

    func testSSELineParsing() {
        XCTAssertEqual(OpenAIRewriter.sseData("data: {\"a\":1}"), "{\"a\":1}")
        XCTAssertEqual(OpenAIRewriter.sseData("data:[DONE]"), "[DONE]")
        XCTAssertNil(OpenAIRewriter.sseData(": keep-alive"))
        XCTAssertNil(OpenAIRewriter.sseData("event: ping"))
        XCTAssertNil(OpenAIRewriter.sseData(""))
    }

    func testPartialCleanHidesOpenThink() {
        XCTAssertEqual(OpenAIRewriter.clean("<think>reasoning so far", partial: true), "")
        XCTAssertEqual(OpenAIRewriter.clean("<think>a</think>\nHello wor", partial: true), "Hello wor")
    }
}
