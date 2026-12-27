import XCTest
@testable import CoachCore

final class OnboardingMachineTests: XCTestCase {
    let t0 = Date(timeIntervalSince1970: 1_000_000)

    func testFreshStartHighlightsAccessibility() {
        var m = OnboardingMachine(inputGrantedAtLaunch: false)
        m.update(OnboardingInputs(), now: t0)
        XCTAssertEqual(m.current, .accessibility)
        XCTAssertEqual(m.status(.accessibility), .todo)
        XCTAssertEqual(m.status(.server), .todo)
        XCTAssertFalse(m.canFinish)
    }

    func testTickTurnsGreenTheMomentGranted() {
        var m = OnboardingMachine(inputGrantedAtLaunch: false)
        m.update(OnboardingInputs(), now: t0)
        m.update(OnboardingInputs(ax: true), now: t0 + 1)
        XCTAssertEqual(m.status(.accessibility), .done)
        XCTAssertEqual(m.current, .inputMonitoring)
    }

    func testInputGrantedAtRuntimeRelaunchesAfterDelayOnce() {
        var m = OnboardingMachine(inputGrantedAtLaunch: false)
        m.update(OnboardingInputs(ax: true), now: t0)
        XCTAssertEqual(m.update(OnboardingInputs(ax: true, input: true), now: t0 + 1), [])
        XCTAssertTrue(m.needsRelaunch)
        XCTAssertEqual(m.status(.inputMonitoring), .waiting("Relaunching..."))
        XCTAssertFalse(m.canFinish)
        XCTAssertEqual(m.update(OnboardingInputs(ax: true, input: true), now: t0 + 2), [])
        XCTAssertEqual(m.update(OnboardingInputs(ax: true, input: true), now: t0 + 3.1), [.relaunch])
        XCTAssertEqual(m.update(OnboardingInputs(ax: true, input: true), now: t0 + 4), [])
    }

    func testInputAlreadyGrantedAtLaunchNeverRelaunches() {
        var m = OnboardingMachine(inputGrantedAtLaunch: true)
        for i in 0..<10 { XCTAssertEqual(m.update(OnboardingInputs(ax: true, input: true), now: t0 + Double(i)), []) }
        XCTAssertFalse(m.needsRelaunch)
        XCTAssertTrue(m.permissionsReady)
        XCTAssertEqual(m.status(.inputMonitoring), .done)
    }

    func testServerOfflineIsShownButNeverBlocks() {
        var m = OnboardingMachine(inputGrantedAtLaunch: true)
        m.update(OnboardingInputs(ax: true, input: true, server: false), now: t0)
        XCTAssertEqual(m.status(.server), .offline)
        XCTAssertTrue(m.canFinish)
        m.update(OnboardingInputs(ax: true, input: true, server: true), now: t0 + 1)
        XCTAssertEqual(m.status(.server), .done)
    }

    func testLoginStates() {
        var m = OnboardingMachine(inputGrantedAtLaunch: true)
        m.update(OnboardingInputs(ax: true, input: true), now: t0)
        XCTAssertEqual(m.status(.login), .optionalOff)
        m.update(OnboardingInputs(ax: true, input: true, loginNeedsApproval: true), now: t0)
        if case .waiting = m.status(.login) {} else { XCTFail("needs approval should wait") }
        m.update(OnboardingInputs(ax: true, input: true, login: true), now: t0)
        XCTAssertEqual(m.status(.login), .done)
    }

    func testDemoStepAndCompletion() {
        var m = OnboardingMachine(inputGrantedAtLaunch: true)
        m.update(OnboardingInputs(ax: true, input: true), now: t0)
        XCTAssertEqual(m.current, .tryIt)
        m.update(OnboardingInputs(ax: true, input: true, demoWorked: true), now: t0)
        XCTAssertNil(m.current)
        XCTAssertTrue(m.canFinish)
    }

    func testRevokedPermissionReportedOnceAndBlocks() {
        var m = OnboardingMachine(inputGrantedAtLaunch: true)
        m.update(OnboardingInputs(ax: true, input: true), now: t0)
        XCTAssertEqual(m.update(OnboardingInputs(ax: false, input: true), now: t0 + 1), [.permissionLost(.accessibility)])
        XCTAssertEqual(m.update(OnboardingInputs(ax: false, input: true), now: t0 + 2), [])
        XCTAssertFalse(m.canFinish)
        XCTAssertEqual(m.current, .accessibility)
    }

    func testRegrantAfterRevokeAtRuntimeForInputNeedsNoSecondRelaunchLoop() {
        var m = OnboardingMachine(inputGrantedAtLaunch: true)
        m.update(OnboardingInputs(ax: true, input: true), now: t0)
        XCTAssertEqual(m.update(OnboardingInputs(ax: true, input: false), now: t0 + 1), [.permissionLost(.inputMonitoring)])
        XCTAssertEqual(m.update(OnboardingInputs(ax: true, input: true), now: t0 + 2), [])
        XCTAssertFalse(m.needsRelaunch)
    }

    func testWarningText() {
        XCTAssertNil(OnboardingMachine.warning(ax: true, input: true))
        XCTAssertEqual(OnboardingMachine.warning(ax: false, input: true), "Accessibility is off")
        XCTAssertEqual(OnboardingMachine.warning(ax: true, input: false), "Input Monitoring is off")
        XCTAssertNotNil(OnboardingMachine.warning(ax: false, input: false))
    }

    func testShouldShow() {
        XCTAssertTrue(OnboardingMachine.shouldShow(ax: true, input: true, markerExists: false))
        XCTAssertFalse(OnboardingMachine.shouldShow(ax: true, input: true, markerExists: true))
        XCTAssertTrue(OnboardingMachine.shouldShow(ax: true, input: false, markerExists: true))
    }
}
