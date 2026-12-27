import XCTest
@testable import CoachCore

final class AudioStoreTests: XCTestCase {
    var dir: String!
    override func setUp() { dir = NSTemporaryDirectory() + "audiotest-" + UUID().uuidString; try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true) }
    override func tearDown() { try? FileManager.default.removeItem(atPath: dir) }

    func makeWav(_ name: String, _ text: String) throws -> String {
        let aiff = dir + "/\(name).aiff", wav = dir + "/\(name).wav"
        XCTAssertTrue(AudioStore.run("/usr/bin/say", ["-o", aiff, text], timeout: 20))
        XCTAssertTrue(AudioStore.run(AudioStore.findFFmpeg()!, ["-loglevel", "error", "-y", "-i", aiff, "-ar", "16000", "-ac", "1", wav], timeout: 20))
        return wav
    }

    func testStageClaimEncodesOpus() throws {
        let src = try makeWav("one", "check why the build fails")
        let store = AudioStore(root: dir + "/audio", sourceWav: src)
        XCTAssertTrue(store.stage(raw: " check why the build fails \n"))
        let c = try XCTUnwrap(store.claim(eventID: "evt12345"))
        XCTAssertEqual(c.raw, "check why the build fails")
        XCTAssertTrue(c.ref.hasPrefix("audio/") && c.ref.hasSuffix("/evt12345.opus"))
        let path = dir + "/" + c.ref
        let size = try FileManager.default.attributesOfItem(atPath: path)[.size] as! Int
        XCTAssertGreaterThan(size, 100)
        XCTAssertLessThan(size, 20_000)
        XCTAssertNil(store.claim(eventID: "evt99999"), "clips are consumed")
        let left = (try? FileManager.default.contentsOfDirectory(atPath: dir + "/audio/.staging")) ?? []
        XCTAssertTrue(left.isEmpty, "staging wav removed")
    }

    func testTwoDictationsJoinIntoOneFile() throws {
        let a = try makeWav("a", "first part"), b = try makeWav("b", "second part")
        let live = dir + "/last.wav"
        let store = AudioStore(root: dir + "/audio", sourceWav: live)
        try FileManager.default.copyItem(atPath: a, toPath: live)
        XCTAssertTrue(store.stage(raw: "first part"))
        try FileManager.default.removeItem(atPath: live)
        try FileManager.default.copyItem(atPath: b, toPath: live)
        XCTAssertTrue(store.stage(raw: "second part"))
        let c = try XCTUnwrap(store.claim(eventID: "evt22222"))
        XCTAssertEqual(c.raw, "first part\nsecond part")
    }

    func testStaleOrRepeatedSourceIsNotStaged() throws {
        let src = try makeWav("s", "hello there")
        let store = AudioStore(root: dir + "/audio", sourceWav: src)
        XCTAssertFalse(store.stage(raw: "x", at: Date().addingTimeInterval(600)), "last.wav older than 120 s")
        XCTAssertTrue(store.stage(raw: "x"))
        XCTAssertFalse(store.stage(raw: "x"), "same file twice")
        let none = AudioStore(root: dir + "/audio2", sourceWav: dir + "/missing.wav")
        XCTAssertFalse(none.stage(raw: "x"))
        XCTAssertNil(none.claim(eventID: "evt33333"))
    }

    func testOldStagedClipsExpire() throws {
        let src = try makeWav("e", "old clip")
        let store = AudioStore(root: dir + "/audio", sourceWav: src)
        XCTAssertTrue(store.stage(raw: "old"))
        XCTAssertNil(store.claim(eventID: "evt44444", at: Date().addingTimeInterval(3600)))
    }

    func testEventFieldsRoundTrip() throws {
        var e = CoachEvent(source: "stt", app: "a", original: "o", rewrite: "r", decision: "approve", finalText: "r", latencyMs: 1, modelVersion: "m")
        e.sttRaw = "raw text"; e.sttAudioRef = "audio/2026-11-20/x.opus"
        let d = try JSONEncoder().encode(e)
        let s = String(data: d, encoding: .utf8)!
        XCTAssertTrue(s.contains("\"stt_raw\"") && s.contains("\"stt_audio_ref\""))
        XCTAssertEqual(try JSONDecoder().decode(CoachEvent.self, from: d), e)
    }

    func ledgerLines(_ store: AudioStore) throws -> [[String: Any]] {
        let t = try String(contentsOfFile: store.ledgerPath, encoding: .utf8)
        return t.split(separator: "\n").map { try! JSONSerialization.jsonObject(with: Data($0.utf8)) as! [String: Any] }
    }

    func testLedgerStageThenClaim() throws {
        let src = try makeWav("l", "open the dashboard")
        let store = AudioStore(root: dir + "/audio", sourceWav: src)
        XCTAssertTrue(store.stage(raw: "open the dashboard"))
        let c = try XCTUnwrap(store.claim(eventID: "evt55555"))
        let lines = try ledgerLines(store)
        XCTAssertEqual(lines.map { $0["kind"] as! String }, ["stage", "claim"])
        let utt = lines[0]["utt"] as! String
        XCTAssertEqual(lines[1]["utts"] as! [String], [utt])
        XCTAssertEqual(lines[1]["event"] as! String, "evt55555")
        XCTAssertEqual(lines[1]["ref"] as! String, c.ref)
        XCTAssertNil(lines[0]["raw"], "claimed raw text lives in the event, not the ledger")
        let perms = try FileManager.default.attributesOfItem(atPath: store.ledgerPath)[.posixPermissions] as! Int
        XCTAssertEqual(perms, 0o600)
    }

    func testUnclaimedClipIsKeptAsOrphan() throws {
        let src = try makeWav("o", "nobody claims me")
        let store = AudioStore(root: dir + "/audio", sourceWav: src)
        XCTAssertTrue(store.stage(raw: "nobody claims me"))
        store.flushOrphans()
        let lines = try ledgerLines(store)
        XCTAssertEqual(lines.map { $0["kind"] as! String }, ["stage", "orphan"])
        XCTAssertEqual(lines[1]["utt"] as! String, lines[0]["utt"] as! String)
        XCTAssertEqual(lines[1]["raw"] as! String, "nobody claims me")
        let ref = try XCTUnwrap(lines[1]["ref"] as? String)
        XCTAssertTrue(FileManager.default.fileExists(atPath: dir + "/" + ref))
        XCTAssertNil(store.claim(eventID: "evt66666"), "an orphan is not claimed later")
        let left = (try? FileManager.default.contentsOfDirectory(atPath: dir + "/audio/.staging")) ?? []
        XCTAssertTrue(left.isEmpty)
    }

    func testLeftoverStagingIsRecovered() throws {
        let src = try makeWav("r", "left behind")
        let store = AudioStore(root: dir + "/audio", sourceWav: src)
        try FileManager.default.createDirectory(atPath: dir + "/audio/.staging", withIntermediateDirectories: true)
        try FileManager.default.copyItem(atPath: src, toPath: dir + "/audio/.staging/OLD.wav")
        XCTAssertEqual(store.recoverStaging(), 1)
        let lines = try ledgerLines(store)
        XCTAssertEqual(lines.count, 1)
        XCTAssertEqual(lines[0]["kind"] as! String, "orphan")
        XCTAssertEqual(lines[0]["recovered"] as! Bool, true)
        XCTAssertTrue(FileManager.default.fileExists(atPath: dir + "/" + (lines[0]["ref"] as! String)))
        XCTAssertEqual(store.recoverStaging(), 0)
    }
}
