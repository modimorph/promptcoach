import XCTest
@testable import CoachCore

final class PermissionGuideTests: XCTestCase {
    let t0 = Date(timeIntervalSince1970: 2_000_000)

    func testGrantedNeverHints() {
        XCTAssertEqual(StaleDetector.evaluate(granted: true, paneOpenedAt: t0, now: t0 + 100, lastGrantedCDHash: "aa", currentCDHash: "bb"), .none)
    }
    func testOtherCDHashMeansOldBuild() {
        XCTAssertEqual(StaleDetector.evaluate(granted: false, paneOpenedAt: nil, now: t0, lastGrantedCDHash: "a89e", currentCDHash: "959a"), .oldBuild)
    }
    func testSameCDHashIsNotOldBuild() {
        XCTAssertEqual(StaleDetector.evaluate(granted: false, paneOpenedAt: nil, now: t0, lastGrantedCDHash: "959a", currentCDHash: "959a"), .none)
    }
    func testPaneOpenWaitsThenOffersRecovery() {
        XCTAssertEqual(StaleDetector.evaluate(granted: false, paneOpenedAt: t0, now: t0 + 5, lastGrantedCDHash: nil, currentCDHash: "x"), .waitingForSwitch)
        XCTAssertEqual(StaleDetector.evaluate(granted: false, paneOpenedAt: t0, now: t0 + StaleDetector.stuckAfter, lastGrantedCDHash: nil, currentCDHash: "x"), .stuck)
        XCTAssertNotNil(StaleDetector.message(.oldBuild, .accessibility))
        XCTAssertNil(StaleDetector.message(.none, .accessibility))
    }

    func testGrantStoreRemembersPerPermissionAndClears() throws {
        let dir = NSTemporaryDirectory() + "pc-grants-\(UUID().uuidString)"
        let g = GrantStore(path: dir + "/grants.json")
        g.remember(cdhash: "abc", ax: false, input: false)
        XCTAssertNil(g.load())
        g.remember(cdhash: "abc", ax: true, input: false)
        XCTAssertEqual(g.lastGranted(.accessibility), "abc")
        XCTAssertNil(g.lastGranted(.inputMonitoring))
        g.clear()
        XCTAssertNil(g.load())
        try? FileManager.default.removeItem(atPath: dir)
    }

    func testResetTouchesOnlyOurBundleID() {
        XCTAssertEqual(TCCReset.arguments(.accessibility), ["reset", "Accessibility", "local.promptcoach.app"])
        XCTAssertEqual(TCCReset.arguments(.inputMonitoring), ["reset", "ListenEvent", "local.promptcoach.app"])
        for k in PermissionKind.allCases { XCTAssertEqual(TCCReset.arguments(k).last, TCCReset.bundleID) }
        XCTAssertEqual(TCCReset.tool, "/usr/bin/tccutil")
    }

    func testPaneURLsUseExactAnchors() {
        XCTAssertTrue(PermissionKind.accessibility.paneURLs.allSatisfy { $0.hasSuffix("?Privacy_Accessibility") })
        XCTAssertTrue(PermissionKind.inputMonitoring.paneURLs.allSatisfy { $0.hasSuffix("?Privacy_ListenEvent") })
    }

    func testPointsAtTheSwitchOnOurRowNotAnotherRow() {
        let nodes = [
            AXNode(role: "AXStaticText", text: "Orca Computer Use", frame: CGRect(x: 300, y: 200, width: 120, height: 18), row: 0),
            AXNode(role: "AXCheckBox", text: "", frame: CGRect(x: 700, y: 198, width: 38, height: 22), row: 0),
            AXNode(role: "AXStaticText", text: "PromptCoach", frame: CGRect(x: 300, y: 240, width: 90, height: 18), row: 2),
            AXNode(role: "AXCheckBox", text: "", frame: CGRect(x: 700, y: 238, width: 38, height: 22), row: 2),
        ]
        let t = GuideGeometry.rowTarget(in: nodes)
        XCTAssertEqual(t?.kind, .rowSwitch)
        XCTAssertEqual(t?.rect, CGRect(x: 700, y: 238, width: 38, height: 22))
        XCTAssertEqual(t?.labelIndex, 2)
    }
    func testSameRowWinsOverCloserGeometry() {

        let nodes = [
            AXNode(role: "AXStaticText", text: "PromptCoach", frame: CGRect(x: 300, y: 240, width: 90, height: 18), row: 5),
            AXNode(role: "AXCheckBox", text: "", frame: CGRect(x: 700, y: 241, width: 38, height: 22), row: 9),
            AXNode(role: "AXCheckBox", text: "", frame: CGRect(x: 700, y: 236, width: 38, height: 22), row: 5),
        ]
        XCTAssertEqual(GuideGeometry.rowTarget(in: nodes)?.rect.minY, 236)
    }
    func testExactTitleOnlyNoPartialOrPositionMatch() {
        let nodes = [AXNode(role: "AXStaticText", text: "PromptCoach Helper", frame: CGRect(x: 1, y: 2, width: 3, height: 4)),
                     AXNode(role: "AXStaticText", text: "promptcoach", frame: CGRect(x: 1, y: 9, width: 3, height: 4)),
                     AXNode(role: "AXCheckBox", text: "", frame: CGRect(x: 50, y: 2, width: 3, height: 4))]
        XCTAssertNil(GuideGeometry.rowTarget(in: nodes))
    }
    func testLabelOnlyGivesRow() {
        let t = GuideGeometry.rowTarget(in: [AXNode(role: "AXStaticText", text: "Prompt Coach", frame: CGRect(x: 1, y: 2, width: 3, height: 4))])
        XCTAssertEqual(t?.kind, .row)
    }
    func testNotInListGivesNilAndPlusButtonIsFound() {
        let nodes = [AXNode(role: "AXStaticText", text: "Rectangle", frame: CGRect(x: 1, y: 2, width: 3, height: 4)),
                     AXNode(role: "AXButton", text: "Add", frame: CGRect(x: 310, y: 600, width: 22, height: 22))]
        XCTAssertNil(GuideGeometry.rowTarget(in: nodes))
        XCTAssertEqual(GuideGeometry.addButton(in: nodes), GuideTarget(kind: .addButton, rect: CGRect(x: 310, y: 600, width: 22, height: 22)))
    }
    func testTopLeftToAppKit() {
        XCTAssertEqual(GuideGeometry.toAppKit(CGRect(x: 10, y: 100, width: 50, height: 20), primaryHeight: 1000),
                       CGRect(x: 10, y: 880, width: 50, height: 20))
    }
    func testCardGoesBesideTheWindowFirst() {
        let screen = CGRect(x: 0, y: 0, width: 1800, height: 1000)
        let p = CGSize(width: 440, height: 150)
        let w = CGRect(x: 300, y: 100, width: 700, height: 800)
        let f = GuideGeometry.panelFrame(window: w, panel: p, screen: screen)
        XCTAssertGreaterThanOrEqual(f.minX, w.maxX)
        XCTAssertFalse(f.intersects(w))
        let left = GuideGeometry.panelFrame(window: CGRect(x: 900, y: 100, width: 880, height: 800), panel: p, screen: screen)
        XCTAssertLessThanOrEqual(left.maxX, 900)
    }
    func testCardNeverCoversTheTargetEvenInsideTheWindow() {
        let screen = CGRect(x: 0, y: 0, width: 1500, height: 900)
        let p = CGSize(width: 440, height: 150)
        let w = CGRect(x: 0, y: 0, width: 1500, height: 900)
        let lowRow = CGRect(x: 900, y: 40, width: 300, height: 40)
        let f = GuideGeometry.panelFrame(window: w, panel: p, screen: screen, avoid: lowRow)
        XCTAssertFalse(f.intersects(lowRow))
        XCTAssertGreaterThan(f.minY, lowRow.maxY)
        let highRow = CGRect(x: 900, y: 780, width: 300, height: 40)
        XCTAssertFalse(GuideGeometry.panelFrame(window: w, panel: p, screen: screen, avoid: highRow).intersects(highRow))
    }

    func testFlowMovesFromAccessibilityToInputThenFinishes() {
        var f = GuideFlow()
        f.start(.accessibility)
        XCTAssertEqual(f.update(ax: false, input: false), [])
        XCTAssertEqual(f.update(ax: true, input: false), [.next(.inputMonitoring)])
        XCTAssertEqual(f.step, .inputMonitoring)
        XCTAssertEqual(f.update(ax: true, input: false), [])
        XCTAssertEqual(f.update(ax: true, input: true), [.finished])
        XCTAssertNil(f.step)
        XCTAssertEqual(f.update(ax: true, input: true), [])
    }
    func testFlowSkipsInputWhenAlreadyGranted() {
        var f = GuideFlow()
        f.start(.accessibility)
        XCTAssertEqual(f.update(ax: true, input: true), [.finished])
    }

    func testStaleInProcessAnswerRelaunchesOnce() {
        var m = OnboardingMachine(inputGrantedAtLaunch: false)
        let stale = OnboardingInputs(ax: false, input: false, axFresh: true, inputFresh: false)
        XCTAssertEqual(m.update(stale, now: t0), [])
        XCTAssertEqual(m.status(.accessibility), .waiting(OnboardingMachine.staleText))
        XCTAssertEqual(m.update(stale, now: t0 + 1), [])
        XCTAssertEqual(m.update(stale, now: t0 + 2.1), [.relaunch])
        XCTAssertEqual(m.update(stale, now: t0 + 3), [])
    }
    func testFreshAgreeingIsNotStale() {
        var m = OnboardingMachine(inputGrantedAtLaunch: true)
        for i in 0..<5 { XCTAssertEqual(m.update(OnboardingInputs(ax: false, input: true, axFresh: false, inputFresh: true), now: t0 + Double(i)), []) }
        XCTAssertEqual(m.status(.accessibility), .todo)
    }

    func testResumeMarkerIsConsumedOnce() {
        let p = NSTemporaryDirectory() + "pc-resume-\(UUID().uuidString)"
        XCTAssertNil(Onboarding.consumeResume(path: p))
        Onboarding.markResume(path: p)
        XCTAssertEqual(Onboarding.consumeResume(path: p), "")
        XCTAssertNil(Onboarding.consumeResume(path: p))
        Onboarding.markResume(guide: "accessibility", path: p)
        XCTAssertEqual(Onboarding.consumeResume(path: p).flatMap(PermissionKind.init(rawValue:)), .accessibility)
    }
}

final class TryItNoFixtureTests: XCTestCase {
    static var appRoot: URL { URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent() }
    static var fixtures: [String] {
        let s = (try? String(contentsOf: appRoot.appendingPathComponent("tools/release_fixtures.txt"), encoding: .utf8)) ?? ""
        return s.split(separator: "\n").map(String.init).filter { !$0.isEmpty }
    }

    func testOfflineGivesTheMessageNeverText() {
        XCTAssertEqual(TryIt.before(server: false), .message("Rewrite server offline \u{2014} start the PC"))
        XCTAssertNil(TryIt.before(server: true))
        XCTAssertNil(TryIt.before(server: nil))
        XCTAssertEqual(TryIt.after(.failure(URLError(.cannotConnectToHost))), .message(TryIt.offlineMessage))
        XCTAssertEqual(TryIt.after(.failure(URLError(.timedOut))), .message(TryIt.offlineMessage))
        XCTAssertEqual(TryIt.after(.failure(RewriteError.http(500))), .message("Rewrite server error (HTTP 500)."))
        XCTAssertEqual(TryIt.after(.success("  ")), .message("The server sent an empty rewrite."))
        XCTAssertEqual(TryIt.after(.success("hey, how are you doing?")), .rewrite("hey, how are you doing?"))
    }

    func testNoFixtureTextInReleaseSources() throws {
        let fx = Self.fixtures
        XCTAssertGreaterThanOrEqual(fx.count, 2, "fixture list missing")
        let srcDir = Self.appRoot.appendingPathComponent("Sources")
        let files = FileManager.default.enumerator(at: srcDir, includingPropertiesForKeys: nil)!
            .compactMap { $0 as? URL }.filter { $0.pathExtension == "swift" && !$0.path.contains("/coachdemo/") }
        XCTAssertGreaterThan(files.count, 10)
        for f in files {
            let release = Self.stripDebug(try String(contentsOf: f, encoding: .utf8))
            for s in fx { XCTAssertFalse(release.contains(s), "fixture text \"\(s)\" in release code of \(f.lastPathComponent)") }
        }
    }

    func testStripDebugRemovesOnlyDebugBlocks() {
        let src = "a\n#if DEBUG\nmock-rewriter\n#if X\ny\n#endif\n#else\nb\n#endif\nc"
        XCTAssertEqual(Self.stripDebug(src), "a\nb\nc")
    }

    func testBuildScriptRunsTheBinaryGuard() throws {
        let b = try String(contentsOf: Self.appRoot.appendingPathComponent("build_app.sh"), encoding: .utf8)
        XCTAssertTrue(b.contains("tools/release_guard.sh"), "build_app.sh must run the release guard")
    }

    static func stripDebug(_ s: String) -> String {
        var out: [Substring] = []
        var stack: [Bool] = []
        for line in s.split(separator: "\n", omittingEmptySubsequences: false) {
            let t = line.trimmingCharacters(in: .whitespaces)
            if t.hasPrefix("#if") { stack.append(t == "#if DEBUG"); continue }
            if t.hasPrefix("#else"), !stack.isEmpty { if stack.last! { stack[stack.count - 1] = false }; continue }
            if t.hasPrefix("#endif"), !stack.isEmpty { stack.removeLast(); continue }
            if stack.contains(true) { continue }
            out.append(line)
        }
        return out.joined(separator: "\n")
    }
}

final class GuideVisibilityTests: XCTestCase {
    func f(granted: Bool = false, win: Bool = true, front: Bool = true, stable: Bool = true, scan: Bool = true, target: Bool = true) -> GuideVisibility.Facts {
        .init(granted: granted, settingsWindow: win, settingsFront: front, frameStable: stable, scanMatchesFrame: scan, hasTarget: target)
    }
    func testGrantHidesEverythingAndFinishes() {
        XCTAssertEqual(GuideVisibility.decide(f(granted: true)), .init(card: false, pointer: false, finished: true))
    }
    func testOtherAppInFrontHidesEverything() {
        XCTAssertEqual(GuideVisibility.decide(f(front: false)), .init(card: false, pointer: false, finished: false))
    }
    func testMinimisedOrClosedHidesEverything() {
        XCTAssertEqual(GuideVisibility.decide(f(win: false)), .init(card: false, pointer: false, finished: false))
    }
    func testMovingWindowOrOldScanHidesThePointerOnly() {
        XCTAssertEqual(GuideVisibility.decide(f(stable: false)), .init(card: true, pointer: false, finished: false))
        XCTAssertEqual(GuideVisibility.decide(f(scan: false)), .init(card: true, pointer: false, finished: false))
    }
    func testNoTargetShowsCardOnly() {
        XCTAssertEqual(GuideVisibility.decide(f(target: false)), .init(card: true, pointer: false, finished: false))
    }
    func testAllGoodShowsBoth() {
        XCTAssertEqual(GuideVisibility.decide(f()), .init(card: true, pointer: true, finished: false))
    }
}
