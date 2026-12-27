import AppKit
import ApplicationServices
import ServiceManagement
import CoachCore

let args = CommandLine.arguments
let cfgPath = args.firstIndex(of: "--config").map { args[$0 + 1] } ?? CoachConfig.defaultPath

if args.contains("--check-permissions") {

    let ax = PermissionProbe.ax()
    let im = PermissionProbe.input()
    let lines = ["Accessibility:    \(ax ? "GRANTED" : "MISSING")",
                 "Input Monitoring: \(im ? "GRANTED" : "MISSING")  (CGPreflight \(CGPreflightListenEventAccess()), IOHID \(PermissionProbe.hidText()))",
                 "cdhash:           \(PermissionProbe.cdhash ?? "unknown")",
                 "Config:           \(cfgPath) \(FileManager.default.fileExists(atPath: cfgPath) ? "(found)" : "(absent, defaults)")"]
    lines.forEach { print($0) }
    if let i = args.firstIndex(of: "--out"), i + 1 < args.count { try? (lines.joined(separator: "\n") + "\n").write(toFile: args[i + 1], atomically: true, encoding: .utf8) }
    exit(ax && im ? 0 : 1)
}

func emit(_ s: String) {
    print(s)
    if let i = args.firstIndex(of: "--out"), i + 1 < args.count { try? (s + "\n").write(toFile: args[i + 1], atomically: true, encoding: .utf8) }
}
func loginText(_ st: SMAppService.Status) -> String {
    switch st { case .enabled: return "enabled"; case .requiresApproval: return "requires-approval"
    case .notRegistered: return "not-registered"; case .notFound: return "not-found"; @unknown default: return "unknown" }
}
if args.contains("--probe-focus") {

    let wait = args.firstIndex(of: "--probe-focus").flatMap { i in i + 1 < args.count ? Double(args[i + 1]) : nil } ?? 0
    if wait > 0 { Thread.sleep(forTimeInterval: wait) }
    emit(AX.probeText())
    exit(0)
}
if let i = args.firstIndex(of: "--post-keys"), i + 1 < args.count {
    var lines: [String] = []
    let rc = LiveDriver.run(args[i + 1]) { print($0); lines.append($0) }
    if let o = args.firstIndex(of: "--out"), o + 1 < args.count { try? (lines.joined(separator: "\n") + "\n").write(toFile: args[o + 1], atomically: true, encoding: .utf8) }
    exit(rc)
}
if args.contains("--ax-target") { AXSelectionTest.runTarget() }
if args.contains("--ax-selection-test") {
    AXSelectionTest.run(out: args.firstIndex(of: "--out").flatMap { $0 + 1 < args.count ? args[$0 + 1] : nil })
}
if args.contains("--login-status") { emit("Login item: \(loginText(SMAppService.mainApp.status))"); exit(0) }
if args.contains("--enable-login-item") || args.contains("--disable-login-item") {
    do {
        if args.contains("--enable-login-item") { if SMAppService.mainApp.status != .enabled { try SMAppService.mainApp.register() } }
        else { try SMAppService.mainApp.unregister() }
    } catch { FileHandle.standardError.write(Data("login item: \(error)\n".utf8)) }
    let st = SMAppService.mainApp.status
    emit("Login item: \(loginText(st))")
    exit(args.contains("--enable-login-item") ? (st == .enabled ? 0 : 1) : (st == .enabled ? 1 : 0))
}

let config: CoachConfig
do { config = try CoachConfig.load(path: cfgPath) } catch {
    FileHandle.standardError.write(Data("Bad config \(cfgPath): \(error)\n".utf8)); exit(2)
}

if args.contains("--history") {
    let n = args.firstIndex(of: "-n").flatMap { $0 + 1 < args.count ? Int(args[$0 + 1]) : nil } ?? 20
    let path = args.firstIndex(of: "--events").flatMap { $0 + 1 < args.count ? args[$0 + 1] : nil } ?? config.resolvedEventsPath
    let lines = HistoryModel.cli(path: path, count: n, approvedOnly: args.contains("--approved"))
    emit(lines.isEmpty ? "no rewrites in the log yet" : lines.joined(separator: "\n"))
    exit(0)
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
if args.contains("--onboarding-shot") { OnboardingShot.run(args: args, config: config) }
if args.contains("--guide-demo") { GuideDemo.run(args: args) }
#if DEBUG
if args.contains("--guide-shot") || args.contains("--compose-shot") { GuideShot.run(args: args) }
#endif
if args.contains("--box-test") { BoxTest.run() }
if args.contains("--history-test") { HistoryTest.run(args: args) }
if args.contains("--popup-shot") { PopupShot.run(args: args, config: config); app.run() }
let controller = AppController(config: config)
controller.start()
if !PermissionProbe.ax() || !PermissionProbe.input() {
    NSLog("PromptCoach: permissions missing. The onboarding window guides the user.")
}
app.run()
