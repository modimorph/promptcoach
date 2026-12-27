import XCTest
@testable import CoachCore

final class FailoverTests: XCTestCase {
    var proc: Process!
    var port = 0
    static let appDir = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()

    override func setUpWithError() throws {
        proc = Process()
        proc.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        proc.arguments = [Self.appDir.appendingPathComponent("tools/mock_server.py").path, "--port", "0"]
        let pipe = Pipe(); proc.standardOutput = pipe
        try proc.run()
        let line = String(data: pipe.fileHandleForReading.availableData, encoding: .utf8) ?? ""
        port = Int(line.split(separator: " ").last.map { $0.trimmingCharacters(in: .whitespacesAndNewlines) } ?? "") ?? 0
        XCTAssertGreaterThan(port, 0)
    }
    override func tearDown() { proc?.terminate() }

    func config(_ eps: [EndpointConfig]) -> CoachConfig {
        var c = CoachConfig(); c.requestTimeoutSec = 3; c.failoverTimeoutSec = 0.8; c.endpoints = eps; return c
    }
    var mock: EndpointConfig { EndpointConfig(name: "mac", url: "http://127.0.0.1:\(port)/v1") }

    func testDefaultIsPCOnlyUnchanged() {
        let c = CoachConfig()
        XCTAssertEqual(c.resolvedEndpoints, [EndpointConfig(name: "pc", url: "", model: "coach")])
        let f = FailoverRewriter(config: c)
        XCTAssertEqual(f.routes.count, 1)
        XCTAssertEqual(f.routes[0].rewriter.config.requestTimeoutSec, c.requestTimeoutSec)
        XCTAssertNil(f.localServer)
    }

    func testRefusedPCFailsOverAtOnce() async throws {
        let f = FailoverRewriter(config: config([EndpointConfig(name: "pc", url: "http://127.0.0.1:1/v1"), mock]))
        let t0 = Date()
        let r = try await f.rewrite("helo wrold how r u")
        XCTAssertEqual(r.text, "Hello world how are you.")
        XCTAssertEqual(r.endpoint, "mac")
        XCTAssertLessThan(Date().timeIntervalSince(t0), 2)
        XCTAssertTrue(f.health.isDown("pc"))
    }

    func testSilentPCFailsOverWithinItsTimeout() async throws {
        let f = FailoverRewriter(config: config([EndpointConfig(name: "pc", url: "http://10.200.0.2:8085/v1"), mock]))
        let t0 = Date()
        let r = try await f.rewrite("helo wrold how r u")
        let s = Date().timeIntervalSince(t0)
        XCTAssertEqual(r.endpoint, "mac")
        XCTAssertLessThan(s, 3.0, "failover took \(s) s")
    }

    func testDownEndpointIsSkippedUntilCooldownEnds() async throws {
        final class Seen: @unchecked Sendable { var names: [String] = []; let l = NSLock()
            func add(_ n: String) { l.lock(); names.append(n); l.unlock() } }
        let seen = Seen()
        let f = FailoverRewriter(config: config([EndpointConfig(name: "pc", url: "http://127.0.0.1:1/v1"), mock]))
        f.onRoute = { n, _ in seen.add(n) }
        _ = try await f.rewrite("helo one")
        _ = try await f.rewrite("helo two")
        XCTAssertEqual(seen.names, ["pc", "mac", "mac"])
    }

    func testAllDownThrowsAndTextIsNotTouched() async {
        let f = FailoverRewriter(config: config([EndpointConfig(name: "pc", url: "http://127.0.0.1:1/v1"), EndpointConfig(name: "mac", url: "http://127.0.0.1:2/v1")]))
        do { _ = try await f.rewrite("keep my text"); XCTFail("should throw") }
        catch { XCTAssertTrue(FailoverRewriter.failsOver(error)) }
    }

    func testContentErrorsDoNotFailOver() {
        XCTAssertFalse(FailoverRewriter.failsOver(RewriteError.promptEcho))
        XCTAssertFalse(FailoverRewriter.failsOver(RewriteError.lockedChanged))
        XCTAssertFalse(FailoverRewriter.failsOver(CancellationError()))
        XCTAssertFalse(FailoverRewriter.failsOver(RewriteError.http(400)))
        XCTAssertTrue(FailoverRewriter.failsOver(RewriteError.http(503)))
        XCTAssertTrue(FailoverRewriter.failsOver(URLError(.timedOut)))
    }

    func testCooldownGrowsAndResets() {
        let h = EndpointHealth(baseCooldown: 10, maxCooldown: 25)
        let t = Date()
        h.fail("pc", now: t)
        XCTAssertTrue(h.isDown("pc", now: t.addingTimeInterval(9)))
        XCTAssertFalse(h.isDown("pc", now: t.addingTimeInterval(11)))
        h.fail("pc", now: t); h.fail("pc", now: t)
        XCTAssertTrue(h.isDown("pc", now: t.addingTimeInterval(24)))
        XCTAssertFalse(h.isDown("pc", now: t.addingTimeInterval(26)))
        h.ok("pc")
        XCTAssertFalse(h.isDown("pc", now: t))
    }

    func testLocalFallbackIsOneSwitchAndOffByDefault() throws {
        XCTAssertFalse(CoachConfig().localFallback)
        XCTAssertNil(CoachConfig().resolvedLocalServer)
        let c = try JSONDecoder().decode(CoachConfig.self, from: Data(#"{"localFallback": true}"#.utf8))
        XCTAssertEqual(c.resolvedEndpoints.map(\.name), ["pc", "mac"])
        XCTAssertEqual(c.resolvedEndpoints[1].url, "http://127.0.0.1:8091/v1")
        let ls = try XCTUnwrap(c.resolvedLocalServer)
        let args = try ls.launchArguments()
        XCTAssertEqual(args[args.firstIndex(of: "--host")! + 1], "127.0.0.1")
        XCTAssertEqual(args[args.firstIndex(of: "--port")! + 1], "8091")
        XCTAssertEqual(args[args.firstIndex(of: "--sleep-idle-seconds")! + 1], "900")
        XCTAssertTrue(ls.lowPriority)
        let f = FailoverRewriter(config: c)
        XCTAssertEqual(f.localServer?.endpointName, "mac")
        XCTAssertEqual(f.localServer?.healthURL?.absoluteString, "http://127.0.0.1:8091/health")
        XCTAssertEqual(f.routes[0].rewriter.config.requestTimeoutSec, c.failoverTimeoutSec)
        XCTAssertEqual(f.routes[1].rewriter.config.requestTimeoutSec, c.requestTimeoutSec)
    }

    func testConfigFileWithEndpointsDecodes() throws {
        let json = """
        {"endpoints":[{"name":"mac","url":"http://127.0.0.1:8091/v1","model":"tiny","timeoutSec":1.5},{"name":"pc","url":"http://100.100.0.10:8085/v1"}],
         "localServer":{"endpoint":"mac","executable":"/opt/homebrew/bin/llama-server","arguments":["-m","~/models/x.gguf","--port","8091"]},
         "glossaryDir":"/tmp/g","glossaryHints":false}
        """
        let c = try JSONDecoder().decode(CoachConfig.self, from: Data(json.utf8))
        XCTAssertEqual(c.resolvedEndpoints.map(\.name), ["mac", "pc"])
        XCTAssertEqual(c.localServer?.endpoint, "mac")
        XCTAssertEqual(c.glossaryDir, "/tmp/g")
        XCTAssertFalse(c.glossaryHints)
        let f = FailoverRewriter(config: c)
        XCTAssertEqual(f.routes[0].rewriter.config.model, "tiny")
        XCTAssertEqual(f.routes[0].rewriter.config.requestTimeoutSec, 1.5)
        XCTAssertEqual(f.routes[1].rewriter.config.model, "coach")
        XCTAssertEqual(f.localServer?.endpointName, "mac")
    }
}

final class LocalServerTests: XCTestCase {
    static let fake = """
    import sys, json
    from http.server import BaseHTTPRequestHandler, HTTPServer
    a = sys.argv
    port = int(a[a.index("--port") + 1]); host = a[a.index("--host") + 1]
    class H(BaseHTTPRequestHandler):
        def log_message(self, *x): pass
        def do_GET(self):
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
            self.wfile.write(json.dumps({"data": [{"id": "fake"}]}).encode())
    HTTPServer((host, port), H).serve_forever()
    """

    func freePort() -> Int {
        let s = socket(AF_INET, SOCK_STREAM, 0); defer { close(s) }
        var a = sockaddr_in(); a.sin_family = sa_family_t(AF_INET); a.sin_port = 0; a.sin_addr.s_addr = inet_addr("127.0.0.1")
        var len = socklen_t(MemoryLayout<sockaddr_in>.size)
        _ = withUnsafePointer(to: &a) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { Darwin.bind(s, $0, len) } }
        _ = withUnsafeMutablePointer(to: &a) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { getsockname(s, $0, &len) } }
        return Int(UInt16(bigEndian: a.sin_port))
    }

    func testHostIsForcedToLocalhost() throws {
        var c = LocalServerConfig()
        c.arguments = ["-m", "x.gguf", "--port", "8091"]
        XCTAssertEqual(try c.launchArguments().suffix(2), ["--host", "127.0.0.1"])
        c.arguments = ["--host", "0.0.0.0"]
        XCTAssertThrowsError(try c.launchArguments())
        c.arguments = ["--host=192.168.200.2"]
        XCTAssertThrowsError(try c.launchArguments())
        c.arguments = ["--host", "127.0.0.1"]
        XCTAssertEqual(try c.launchArguments(), ["--host", "127.0.0.1"])
    }

    func testMissingExecutableIsReportedNotCrashed() {
        var c = LocalServerConfig(); c.executable = "/nonexistent/llama-server"
        let m = LocalServerManager(config: c, endpointURL: "http://127.0.0.1:1/v1")
        XCTAssertFalse(m.start())
        XCTAssertNotNil(m.lastError)
    }

    func testStartsOnDemandAtLowPriorityAndStops() async throws {
        let dir = NSTemporaryDirectory() + "ls-\(UUID().uuidString)"
        try FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(atPath: dir) }
        let script = dir + "/fake.py"
        try Self.fake.write(toFile: script, atomically: true, encoding: .utf8)
        let port = freePort()
        var c = LocalServerConfig()
        c.executable = "/usr/bin/python3"
        c.arguments = [script, "--port", String(port)]
        c.pidFile = dir + "/pid"; c.logFile = dir + "/server.log"; c.startTimeoutSec = 10
        let m = LocalServerManager(config: c, endpointURL: "http://127.0.0.1:\(port)/v1")
        let up = await m.prepare(wait: true)
        XCTAssertTrue(up)
        let pid = try XCTUnwrap(m.pid)
        XCTAssertEqual(try String(contentsOfFile: c.pidFile, encoding: .utf8), String(pid))
        let ps = Process(); ps.launchPath = "/bin/ps"; ps.arguments = ["-p", String(pid), "-o", "command="]
        let pipe = Pipe(); ps.standardOutput = pipe; try ps.run(); ps.waitUntilExit()
        let cmd = String(data: pipe.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
        XCTAssertTrue(cmd.contains("fake.py") && cmd.contains("127.0.0.1"), cmd)
        m.stop()
        XCTAssertFalse(m.isRunning)
        XCTAssertFalse(FileManager.default.fileExists(atPath: c.pidFile))
        let still = await m.probe()
        XCTAssertFalse(still)
    }

    func testFailoverStartsLocalServerButDoesNotWaitWhenAnotherEndpointRemains() async throws {
        var c = CoachConfig()
        c.endpoints = [EndpointConfig(name: "mac", url: "http://127.0.0.1:1/v1"), EndpointConfig(name: "pc", url: "http://127.0.0.1:2/v1")]
        var ls = LocalServerConfig(); ls.executable = "/nonexistent/llama-server"; c.localServer = ls
        let f = FailoverRewriter(config: c)
        let t0 = Date()
        do { _ = try await f.rewrite("keep my text") ; XCTFail("should throw") } catch {}
        XCTAssertLessThan(Date().timeIntervalSince(t0), 3)
        XCTAssertNotNil(f.localServer?.lastError)
    }
}
