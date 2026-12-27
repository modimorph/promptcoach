import XCTest
@testable import CoachCore

final class TypeRouteTests: XCTestCase {
    var proc: Process!
    var port = 0
    var dir = ""

    override func setUpWithError() throws {
        proc = Process()
        proc.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        proc.arguments = [FailoverTests.appDir.appendingPathComponent("tools/mock_server.py").path, "--port", "0"]
        let pipe = Pipe(); proc.standardOutput = pipe
        try proc.run()
        let line = String(data: pipe.fileHandleForReading.availableData, encoding: .utf8) ?? ""
        port = Int(line.split(separator: " ").last.map { $0.trimmingCharacters(in: .whitespacesAndNewlines) } ?? "") ?? 0
        dir = NSTemporaryDirectory() + "typeroute-\(UUID().uuidString)"
        try FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        try "BASE".write(toFile: dir + "/rewrite_tr.txt", atomically: true, encoding: .utf8)
    }
    override func tearDown() { proc?.terminate(); try? FileManager.default.removeItem(atPath: dir) }

    func config(longURL: String, main: String, timeout: Double = 0.8) throws -> CoachConfig {
        let recipe = #"{"name": "tr", "prompt": "rewrite_tr.txt", "types": {"long": {"endpoint": {"name": "big", "url": "\#(longURL)", "model": "big", "timeoutSec": \#(timeout)}}}}"#
        try recipe.write(toFile: dir + "/tr.json", atomically: true, encoding: .utf8)
        var c = try JSONDecoder().decode(CoachConfig.self, from: Data(#"{"recipe": "tr", "recipeDir": "\#(dir)", "promptDir": "\#(dir)", "glossaryHints": false}"#.utf8))
        c.requestTimeoutSec = 3; c.failoverTimeoutSec = 0.8
        c.endpoints = [EndpointConfig(name: "pc", url: main)]
        return c
    }

    let long = "first fix the save. second add the export. also check the slow login page please"

    func testLongTextGoesToItsOwnEndpointFirst() async throws {
        let f = FailoverRewriter(config: try config(longURL: "http://127.0.0.1:\(port)/v1", main: "http://127.0.0.1:1/v1"))
        XCTAssertEqual(f.typeRoutes["long"]?.rewriter.config.model, "big")
        let r = try await f.rewrite(long)
        XCTAssertEqual(r.endpoint, "big")
    }

    func testSilentBigModelFallsBackToTheUsualEndpointInTime() async throws {
        let f = FailoverRewriter(config: try config(longURL: "http://10.200.0.2:8086/v1", main: "http://127.0.0.1:\(port)/v1"))
        let t0 = Date()
        let r = try await f.rewrite(long)
        XCTAssertEqual(r.endpoint, "pc")
        XCTAssertLessThan(Date().timeIntervalSince(t0), 3)
    }

    func testShortTextIgnoresTheTypeEndpoint() async throws {
        let f = FailoverRewriter(config: try config(longURL: "http://127.0.0.1:1/v1", main: "http://127.0.0.1:\(port)/v1"))
        let r = try await f.rewrite("helo wrold how r u")
        XCTAssertEqual(r.endpoint, "pc")
    }

    func testCloudEndpointIsRefused() throws {
        let f = FailoverRewriter(config: try config(longURL: "https://api.example.com/v1", main: "http://127.0.0.1:\(port)/v1"))
        XCTAssertEqual(f.refused, ["api.example.com"])
        XCTAssertTrue(LocalNetwork.allowed("http://100.100.0.10:8086/v1"))
        XCTAssertTrue(LocalNetwork.allowed("http://127.0.0.1:8085/v1"))
        XCTAssertFalse(LocalNetwork.allowed("https://8.8.8.8/v1"))
        XCTAssertFalse(LocalNetwork.allowed("https://api.openai.com/v1"))
    }

    func testShippedRecipesRouteNothing() {
        XCTAssertTrue(FailoverRewriter(config: CoachConfig()).typeRoutes.isEmpty)
    }
}
