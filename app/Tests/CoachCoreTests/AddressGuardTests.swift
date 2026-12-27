import XCTest
@testable import CoachCore

final class AddressGuardTests: XCTestCase {
    func testOnlyHomeAddressesPass() {
        for ok in ["http://100.100.0.10:8085/v1", "http://127.0.0.1:8091/v1", "http://10.0.0.1/v1", "http://192.168.200.3:8080/v1",
                   "http://172.20.0.2/v1", "http://172.20.0.3/v1", "http://localhost:8085/v1", "http://pc.local:8085/v1",
                   "https://pc.tail1234.ts.net/v1", "http://100.100.1.2/v1"] {
            XCTAssertTrue(LocalNetwork.allowed(ok), ok)
        }
        for bad in ["http://10.0.0.1.evil.com/v1", "https://api.openai.com/v1", "http://evil.com/10.0.0.1", "http://8.8.8.8/v1",
                    "http://203.0.113.2/v1", "http://203.0.113.3/v1", "http://10.0.0/v1", "http://10.0.0.1.2/v1", "http://10.200.0.3x/v1",
                    "http://10.0.0.256/v1", "http://user@10.0.0.1/v1", "ftp://10.0.0.1/v1", "http://localhost.evil.com/v1",
                    "http://local/v1", "http://.local/v1", "http://ts.net/v1", "http://evil.com#.local", "http://0x7f.0.0.1/v1",
                    "http://[::1]:8085/v1", "", "not a url", "http://10.0.0.1./v1", "http://203.0.113.4.local.evil.com/v1"] {
            XCTAssertFalse(LocalNetwork.allowed(bad), bad)
        }
    }

    func testCloudAddressInConfigIsRefusedEverywhere() throws {
        let server = try JSONDecoder().decode(CoachConfig.self, from: Data(#"{"serverURL":"https://api.openai.com/v1"}"#.utf8))
        XCTAssertEqual(server.refusedAddresses, ["api.openai.com"])
        let eps = try JSONDecoder().decode(CoachConfig.self, from: Data(#"{"endpoints":[{"name":"cloud","url":"http://10.0.0.1.evil.com/v1"},{"name":"pc","url":"http://100.100.0.10:8085/v1"}]}"#.utf8))
        XCTAssertEqual(eps.refusedAddresses, ["10.0.0.1.evil.com"])
        XCTAssertEqual(CoachConfig().refusedAddresses, [""])
        var set = CoachConfig(); set.serverURL = "http://gpu-pc.local:8085/v1"
        XCTAssertTrue(set.refusedAddresses.isEmpty)
        XCTAssertTrue(BoxIssue.notLocal("").text.hasPrefix("Server not configured"))
    }

    func testFailoverSaysRefusedInsteadOfUsingAnotherRoute() async throws {
        let cfg = try JSONDecoder().decode(CoachConfig.self, from: Data(#"{"endpoints":[{"name":"cloud","url":"https://api.example.com/v1"},{"name":"pc","url":"http://127.0.0.1:9/v1"}]}"#.utf8))
        let fr = FailoverRewriter(config: cfg)
        XCTAssertEqual(fr.refused, ["api.example.com"])
        do { _ = try await fr.rewrite("pls fix the login bug", onPartial: nil); XCTFail("no error") }
        catch { XCTAssertEqual(error as? RewriteError, .notLocal("api.example.com")) }
        XCTAssertNil(fr.lastEndpoint)
    }

    func testDirectRewriterRefusesCloudURL() async throws {
        var cfg = CoachConfig(); cfg.serverURL = "https://api.example.com/v1"
        do { _ = try await OpenAIRewriter(config: cfg).rewrite("pls fix it", onPartial: nil); XCTFail("no error") }
        catch { XCTAssertEqual(error as? RewriteError, .notLocal("api.example.com")) }
        XCTAssertFalse(FailoverRewriter.failsOver(RewriteError.notLocal("x")))
    }
}
