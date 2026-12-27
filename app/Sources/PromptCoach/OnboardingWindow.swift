import AppKit
import ApplicationServices
import IOKit.hid
import ServiceManagement
import CoachCore

final class OnboardingWindowController: NSObject, NSWindowDelegate, NSTextFieldDelegate {

    static let bg = NSColor(srgbRed: 0.105, green: 0.110, blue: 0.125, alpha: 1)
    static let card = NSColor(srgbRed: 0.150, green: 0.158, blue: 0.178, alpha: 1)
    static let green = NSColor(srgbRed: 0.20, green: 0.78, blue: 0.40, alpha: 1)
    static let amber = NSColor(srgbRed: 0.98, green: 0.72, blue: 0.18, alpha: 1)
    static let red = NSColor(srgbRed: 0.96, green: 0.36, blue: 0.34, alpha: 1)

    private(set) var window: NSWindow!
    private var machine: OnboardingMachine
    private let config: CoachConfig
    private let probe: () -> Void
    private var rows: [OnboardingStep: Row] = [:]
    private var timer: Timer?
    private var serverState: Bool?
    private var lastProbe = Date.distantPast
    private var demoWorked = false
    private var doneButton: NSButton!
    private var headline: NSTextField!
    private var demoField: NSTextField!
    private var demoTimer: Timer?
    private let demoPopup = PopupController()
    private var loginSwitch: NSSwitch!

    let guide = SettingsGuide()
    private var flow = GuideFlow()
    private var paneOpenedAt: [PermissionKind: Date] = [:]
    private let grants = GrantStore()
    private var fresh: (ax: Bool?, input: Bool?) = (nil, nil)
    private var lastFresh = Date.distantPast
    private var freshBusy = false

    private var demoMessage: String?
    private var frozenHints: [PermissionKind: StaleHint] = [:]

    private var frozen: OnboardingInputs?
    var onFinish: (() -> Void)?

    final class Row {
        let tick = NSTextField(labelWithString: "")
        let title = NSTextField(labelWithString: "")
        let detail = NSTextField(wrappingLabelWithString: "")
        let note = NSTextField(labelWithString: "")
        let view = NSView()
        var buttons: [NSButton] = []
        var recovery: [NSButton] = []
    }

    init(config: CoachConfig, inputGrantedAtLaunch: Bool, frozen: OnboardingInputs? = nil, probeServer: @escaping () -> Void = {}) {
        self.config = config
        self.frozen = frozen
        self.probe = probeServer
        machine = OnboardingMachine(inputGrantedAtLaunch: inputGrantedAtLaunch)
        super.init()
        build()
    }

    private func label(_ s: String, size: CGFloat, weight: NSFont.Weight = .regular, color: NSColor = .white) -> NSTextField {
        let t = NSTextField(labelWithString: s)
        t.font = .systemFont(ofSize: size, weight: weight); t.textColor = color
        return t
    }

    private func button(_ title: String, primary: Bool = false, _ action: Selector) -> NSButton {
        let b = NSButton(title: title, target: self, action: action)
        if primary {
            b.isBordered = false; b.wantsLayer = true
            b.layer?.backgroundColor = NSColor.controlAccentColor.cgColor; b.layer?.cornerRadius = 6
            b.attributedTitle = NSAttributedString(string: title, attributes: [
                .font: NSFont.systemFont(ofSize: 13, weight: .semibold), .foregroundColor: NSColor.white])
            b.heightAnchor.constraint(equalToConstant: 26).isActive = true
            b.widthAnchor.constraint(greaterThanOrEqualToConstant: 130).isActive = true
        } else { b.bezelStyle = .rounded }
        return b
    }

    private func makeRow(_ s: OnboardingStep, buttons: [NSButton], extra: NSView? = nil) -> Row {
        let r = Row()
        r.tick.font = .systemFont(ofSize: 18, weight: .bold)
        r.tick.alignment = .center
        r.tick.widthAnchor.constraint(equalToConstant: 28).isActive = true
        r.title.stringValue = s.title
        r.title.font = .systemFont(ofSize: 14, weight: .semibold); r.title.textColor = .white
        r.detail.stringValue = s.detail
        r.detail.font = .systemFont(ofSize: 12); r.detail.textColor = NSColor(white: 1, alpha: 0.6)
        r.detail.preferredMaxLayoutWidth = 270
        r.detail.maximumNumberOfLines = 2
        r.note.lineBreakMode = .byTruncatingTail
        r.note.font = .systemFont(ofSize: 11.5, weight: .medium)
        let text = NSStackView(views: [r.title, r.detail, r.note])
        text.orientation = .vertical; text.alignment = .leading; text.spacing = 2
        let btns = NSStackView(views: buttons)
        btns.orientation = .vertical; btns.alignment = .trailing; btns.spacing = 6
        r.buttons = buttons
        var views: [NSView] = [r.tick, text]
        let spacer = NSView(); spacer.setContentHuggingPriority(.init(1), for: .horizontal)
        views.append(spacer)
        if !buttons.isEmpty { views.append(btns) }
        let h = NSStackView(views: views)
        h.orientation = .horizontal; h.alignment = .centerY; h.spacing = 10
        h.translatesAutoresizingMaskIntoConstraints = false
        r.view.wantsLayer = true
        r.view.layer?.backgroundColor = Self.card.cgColor
        r.view.layer?.cornerRadius = 10
        r.view.addSubview(h)
        var col: NSView = r.view
        NSLayoutConstraint.activate([
            h.leadingAnchor.constraint(equalTo: r.view.leadingAnchor, constant: 12),
            h.trailingAnchor.constraint(equalTo: r.view.trailingAnchor, constant: -12),
            h.topAnchor.constraint(equalTo: r.view.topAnchor, constant: 10),
        ])
        if let extra {
            extra.translatesAutoresizingMaskIntoConstraints = false
            r.view.addSubview(extra)
            NSLayoutConstraint.activate([
                extra.leadingAnchor.constraint(equalTo: r.view.leadingAnchor, constant: 50),
                extra.trailingAnchor.constraint(equalTo: r.view.trailingAnchor, constant: -12),
                extra.topAnchor.constraint(equalTo: h.bottomAnchor, constant: 8),
                extra.bottomAnchor.constraint(equalTo: r.view.bottomAnchor, constant: -12),
            ])
        } else { h.bottomAnchor.constraint(equalTo: r.view.bottomAnchor, constant: -10).isActive = true }
        col = r.view; _ = col
        rows[s] = r
        return r
    }

    private func build() {
        let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 560, height: 640),
                         styleMask: [.titled, .closable, .fullSizeContentView], backing: .buffered, defer: false)
        w.title = "Prompt Coach"
        w.titlebarAppearsTransparent = true
        w.titleVisibility = .hidden
        w.appearance = NSAppearance(named: .darkAqua)
        w.backgroundColor = Self.bg
        w.isReleasedWhenClosed = false
        w.delegate = self
        window = w

        headline = label("Set up Prompt Coach", size: 22, weight: .bold)
        let sub = label("Two quick permissions. macOS asks you; this window ticks each step as you answer.", size: 12.5,
                        color: NSColor(white: 1, alpha: 0.6))
        let axReset = button("Reset and re-add", primary: true, #selector(resetAX)), axRel = button("Relaunch", #selector(relaunchNow))
        let ax = makeRow(.accessibility, buttons: [
            button("Guide me", primary: true, #selector(askAX)), button("Open the pane", #selector(openAXPane)), axReset, axRel])
        ax.recovery = [axReset, axRel]
        let imReset = button("Reset and re-add", primary: true, #selector(resetInput)), imRel = button("Relaunch now", #selector(relaunchNow))
        let im = makeRow(.inputMonitoring, buttons: [
            button("Guide me", primary: true, #selector(askInput)), button("Open the pane", #selector(openInputPane)), imReset, imRel])
        im.recovery = [imReset, imRel]
        guide.onReset = { [weak self] k in self?.resetAndReAdd(k) }
        guide.onRelaunch = { [weak self] in self?.relaunchApp(guide: nil) }
        guide.onGranted = { [weak self] _ in self?.refresh() }
        guide.onDismiss = { [weak self] in self?.flow.stop() }
        _ = makeRow(.server, buttons: [button("Check again", #selector(recheckServer))])
        loginSwitch = NSSwitch(); loginSwitch.target = self; loginSwitch.action = #selector(loginToggled)
        let lr = makeRow(.login, buttons: [])
        let lrStack = lr.view.subviews.first as? NSStackView
        lrStack?.addArrangedSubview(loginSwitch)

        demoField = NSTextField()
        demoField.placeholderString = "Type a messy sentence, then wait one second"
        demoField.font = .systemFont(ofSize: 13)
        demoField.delegate = self
        demoField.heightAnchor.constraint(equalToConstant: 26).isActive = true
        _ = makeRow(.tryIt, buttons: [], extra: demoField)

        doneButton = button("Done", primary: true, #selector(finish))
        let foot = NSStackView(views: [NSView(), doneButton])
        foot.orientation = .horizontal
        let stack = NSStackView(views: [headline, sub] + OnboardingStep.allCases.map { rows[$0]!.view } + [foot])
        stack.orientation = .vertical; stack.alignment = .leading; stack.spacing = 10
        stack.setCustomSpacing(18, after: sub)
        stack.translatesAutoresizingMaskIntoConstraints = false
        let content = NSView()
        content.wantsLayer = true
        content.layer?.backgroundColor = Self.bg.cgColor
        content.widthAnchor.constraint(equalToConstant: 560).isActive = true
        content.addSubview(stack)
        for v in OnboardingStep.allCases.map({ rows[$0]!.view }) + [foot] { v.widthAnchor.constraint(equalTo: stack.widthAnchor).isActive = true }
        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo: content.leadingAnchor, constant: 28),
            stack.trailingAnchor.constraint(equalTo: content.trailingAnchor, constant: -28),
            stack.topAnchor.constraint(equalTo: content.topAnchor, constant: 40),
            stack.bottomAnchor.constraint(lessThanOrEqualTo: content.bottomAnchor, constant: -20),
        ])
        w.contentView = content
        content.layoutSubtreeIfNeeded()
        w.setContentSize(NSSize(width: 560, height: max(560, stack.fittingSize.height + 70)))
        w.center()
        refresh()
    }

    func show() {
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        guard frozen == nil, timer == nil else { return }
        probe()
        let t = Timer(timeInterval: 1, repeats: true) { [weak self] _ in self?.tick() }
        RunLoop.main.add(t, forMode: .common)
        timer = t
    }

    var isOpen: Bool { window.isVisible }

    func setServer(_ ok: Bool) { serverState = ok }

    private func tick() {
        refresh()

        let missing = !PermissionProbe.ax() || !PermissionProbe.input()
        if missing && !freshBusy && Date().timeIntervalSince(lastFresh) > 3 {
            freshBusy = true; lastFresh = Date()
            PermissionProbe.freshCheck { [weak self] a, i in self?.fresh = (a, i); self?.freshBusy = false }
        }
        if !missing { fresh = (nil, nil) }
    }

    func refresh() {
        let inputs: OnboardingInputs
        if let f = frozen { inputs = f } else {
            if Date().timeIntervalSince(lastProbe) > 4 { lastProbe = Date(); probe() }
            let st = SMAppService.mainApp.status
            inputs = OnboardingInputs(ax: PermissionProbe.ax(), input: PermissionProbe.input(), server: serverState,
                                      login: st == .enabled, loginNeedsApproval: st == .requiresApproval, demoWorked: demoWorked,
                                      axFresh: fresh.ax, inputFresh: fresh.input)
            grants.remember(cdhash: PermissionProbe.cdhash, ax: inputs.ax, input: inputs.input)
        }
        for a in machine.update(inputs) {
            if case .relaunch = a { relaunchApp(guide: nil) }
        }
        if frozen == nil {
            for a in flow.update(ax: inputs.ax, input: inputs.input) {
                switch a {
                case .next(let k): startGuide(k)
                case .finished:
                    guide.stop()
                    NSApp.activate(ignoringOtherApps: true); window.makeKeyAndOrderFront(nil)
                }
            }
        }
        render()
    }

    func inject(_ i: OnboardingInputs) { frozen = i; refresh() }

    private func render() {
        let cur = machine.current
        for s in OnboardingStep.allCases {
            let r = rows[s]!
            let st = machine.status(s)
            r.note.stringValue = ""
            switch st {
            case .done: r.tick.stringValue = "\u{2713}"; r.tick.textColor = Self.green; r.note.stringValue = s == .login ? "On" : "Granted"
            case .todo: r.tick.stringValue = "\u{25CB}"; r.tick.textColor = NSColor(white: 1, alpha: 0.35)
            case .waiting(let m): r.tick.stringValue = "\u{25D4}"; r.tick.textColor = Self.amber; r.note.stringValue = m; r.note.textColor = Self.amber
            case .offline: r.tick.stringValue = "\u{2715}"; r.tick.textColor = Self.red
                r.note.stringValue = "Offline. The app keeps logging; popups start when the server is back."; r.note.textColor = Self.red
            case .optionalOff: r.tick.stringValue = "\u{25CB}"; r.tick.textColor = NSColor(white: 1, alpha: 0.35); r.note.stringValue = "Off"; r.note.textColor = NSColor(white: 1, alpha: 0.5)
            }
            if st == .done && (s == .accessibility || s == .inputMonitoring || s == .server) { r.note.textColor = Self.green }
            r.view.layer?.borderWidth = (s == cur) ? 1.5 : 0
            r.view.layer?.borderColor = NSColor.controlAccentColor.cgColor
            if let k = s.permission {
                let h = hint(k)
                let recovery = h == .oldBuild || h == .stuck
                for b in r.buttons where !r.recovery.contains(b) { b.isHidden = st == .done || st.isWaiting || recovery }
                r.recovery[0].isHidden = !recovery
                r.recovery[1].isHidden = !(recovery || (k == .inputMonitoring && machine.needsRelaunch))
                if st == .todo, let m = StaleDetector.message(h, k) { r.note.stringValue = m; r.note.textColor = Self.amber }
                if guide.kind == k { guide.setHint(recovery ? StaleDetector.message(h, k) : nil, recovery: recovery) }
            }
            if s == .tryIt, let m = demoMessage { r.note.stringValue = m; r.note.textColor = Self.red }
        }
        loginSwitch.state = machine.status(.login) == .done ? .on : .off
        doneButton.isEnabled = machine.canFinish
        doneButton.alphaValue = machine.canFinish ? 1 : 0.4
        headline.stringValue = machine.canFinish ? "You are set" : "Set up Prompt Coach"
    }

    @objc private func askAX() { PermissionProbe.request(.accessibility); startGuide(.accessibility) }
    @objc private func openAXPane() { paneOpenedAt[.accessibility] = Date(); SettingsGuide.openPane(.accessibility) }
    @objc private func askInput() { PermissionProbe.request(.inputMonitoring); startGuide(.inputMonitoring) }
    @objc private func openInputPane() { paneOpenedAt[.inputMonitoring] = Date(); SettingsGuide.openPane(.inputMonitoring) }
    @objc private func resetAX() { resetAndReAdd(.accessibility) }
    @objc private func resetInput() { resetAndReAdd(.inputMonitoring) }

    private func startGuide(_ k: PermissionKind) {
        if k == .inputMonitoring { PermissionProbe.request(.inputMonitoring) }
        paneOpenedAt[k] = Date()
        flow.start(k)
        guide.start(k, step: k == .accessibility ? 1 : 2, of: 2)
    }

    func resetAndReAdd(_ k: PermissionKind) {
        let rc = PermissionProbe.reset(k)
        grants.clear()
        if rc != 0 { NSLog("PromptCoach: tccutil reset failed (%d)", rc) }
        relaunchApp(guide: k)
    }

    func resumeGuide(_ k: PermissionKind) { PermissionProbe.request(k); startGuide(k) }

    func hint(_ k: PermissionKind) -> StaleHint {
        if let h = frozenHints[k] { return h }
        let granted = k == .accessibility ? machine.inputs.ax : machine.inputs.input
        return StaleDetector.evaluate(granted: granted, paneOpenedAt: paneOpenedAt[k], now: Date(),
                                      lastGrantedCDHash: grants.lastGranted(k), currentCDHash: PermissionProbe.cdhash)
    }
    @objc private func relaunchNow() { relaunchApp(guide: nil) }
    @objc private func recheckServer() { serverState = nil; lastProbe = .distantPast; refresh() }

    @objc private func loginToggled() {
        do {
            if loginSwitch.state == .on { try SMAppService.mainApp.register() } else { try SMAppService.mainApp.unregister() }
        } catch {
            NSLog("PromptCoach: login item change failed: \(error)")
            let a = NSAlert(); a.messageText = "Could not change \"Open at login\""
            a.informativeText = "\(error.localizedDescription)\nInstall the app in Applications first, then try again."
            a.beginSheetModal(for: window)
        }
        refresh()
    }

    @objc private func finish() {
        guard machine.canFinish else { return }
        Onboarding.markDone()
        demoPopup.close()
        guide.stop()
        window.close()
        onFinish?()
    }

    func windowWillClose(_ notification: Notification) {
        timer?.invalidate(); timer = nil; demoTimer?.invalidate(); demoPopup.close(); guide.stop(); flow.stop()
        if machine.permissionsReady { Onboarding.markDone() }
    }

    func relaunchApp(guide: PermissionKind? = nil) {
        guard frozen == nil else { return }
        let path = Bundle.main.bundlePath
        guard path.hasSuffix(".app") else { NSLog("PromptCoach: relaunch skipped (not an app bundle)"); return }
        Onboarding.markResume(guide: guide?.rawValue ?? "")
        self.guide.stop()
        let p = Process()
        p.executableURL = URL(fileURLWithPath: "/bin/sh")
        p.arguments = ["-c", "sleep 1; /usr/bin/open -n \"$1\"", "sh", path]
        try? p.run()
        NSApp.terminate(nil)
    }

    func controlTextDidChange(_ obj: Notification) {
        demoTimer?.invalidate()
        demoTimer = Timer.scheduledTimer(withTimeInterval: 0.9, repeats: false) { [weak self] _ in self?.demoFire() }
    }

    private func demoFire() {
        let text = demoField.stringValue
        guard text.count >= 12, text.split(separator: " ").count >= 3 else { return }
        if case .message(let m)? = TryIt.before(server: serverState) { showDemo(.message(m)); return }
        demoMessage = nil
        let anchor = window.convertToScreen(demoField.convert(demoField.bounds, to: nil))
        demoPopup.startCollapsed = false
        demoPopup.show(original: text, near: FieldAnchor(field: anchor)) { [weak self] decision in
            guard let self else { return }
            DispatchQueue.main.async {
                if decision == "approve", let r = self.demoRewrite { self.demoField.stringValue = r }
                self.demoPopup.close()
            }
        }
        let rw = OpenAIRewriter(config: config)
        let me = SelfBox(self)
        Task {
            let outcome: TryIt.Outcome
            do {
                let r = try await rw.rewrite(text, onPartial: { t in DispatchQueue.main.async { me.c?.demoPopup.update(t) } })
                outcome = TryIt.after(.success(r.text))
            } catch { outcome = TryIt.after(.failure(error)) }
            await MainActor.run { me.c?.showDemo(outcome) }
        }
    }
    private var demoRewrite: String?
    private func showDemo(_ o: TryIt.Outcome) {
        switch o {
        case .rewrite(let t):
            demoRewrite = t; demoMessage = nil; demoWorked = true; demoPopup.complete(t)
        case .message(let m):
            demoRewrite = nil; demoMessage = m; demoPopup.close()
        }
        refresh()
    }

    func snapshot(to path: String) -> Bool {
        window.layoutIfNeeded()
        guard let v = window.contentView, let rep = v.bitmapImageRepForCachingDisplay(in: v.bounds) else { return false }
        v.cacheDisplay(in: v.bounds, to: rep)
        guard let png = rep.representation(using: .png, properties: [:]) else { return false }
        return (try? png.write(to: URL(fileURLWithPath: path))) != nil
    }

    func demoOfflineForShot(text: String) {
        demoField.stringValue = text
        showDemo(.message(TryIt.offlineMessage))
    }
    func setFrozenHints(_ h: [PermissionKind: StaleHint]) { frozenHints = h; refresh() }
}

final class SelfBox: @unchecked Sendable { weak var c: OnboardingWindowController?; init(_ c: OnboardingWindowController) { self.c = c } }

private extension StepStatus { var isWaiting: Bool { if case .waiting = self { return true }; return false } }
private extension OnboardingStep {
    var permission: PermissionKind? { self == .accessibility ? .accessibility : self == .inputMonitoring ? .inputMonitoring : nil }
}

enum OnboardingShot {
    static func run(args: [String], config: CoachConfig) {
        guard let i = args.firstIndex(of: "--onboarding-shot"), i + 1 < args.count else { exit(2) }
        let dir = args[i + 1]
        try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        let steps: [(String, OnboardingInputs)] = [
            ("onboarding-1-accessibility", OnboardingInputs()),
            ("onboarding-2-input-monitoring", OnboardingInputs(ax: true)),
            ("onboarding-3-relaunch", OnboardingInputs(ax: true, input: true)),
            ("onboarding-4-server-login", OnboardingInputs(ax: true, input: true, server: false, login: false)),
            ("onboarding-5-try-it", OnboardingInputs(ax: true, input: true, server: true, login: true, demoWorked: true)),
            ("onboarding-6-old-build", OnboardingInputs(server: false)),
            ("onboarding-7-try-it-offline", OnboardingInputs(ax: true, input: true, server: false, login: false)),
        ]
        var ok = true
        for (name, input) in steps {
            let launched = name != "onboarding-3-relaunch" && name != "onboarding-2-input-monitoring"
            let c = OnboardingWindowController(config: config, inputGrantedAtLaunch: launched ? true : false, frozen: input)
            c.show()
            RunLoop.current.run(until: Date().addingTimeInterval(0.4))
            let path = "\(dir)/\(name).png"
            if name == "onboarding-6-old-build" { c.setFrozenHints([.accessibility: .oldBuild, .inputMonitoring: .stuck]) }
            if name == "onboarding-7-try-it-offline" { c.demoOfflineForShot(text: "Hey hro woyu ydoing?") }
            RunLoop.current.run(until: Date().addingTimeInterval(0.2))
            let r = c.snapshot(to: path)
            print("\(name): \(r ? "wrote" : "FAILED") \(path)")
            ok = ok && r
            c.window.orderOut(nil)
        }
        exit(ok ? 0 : 4)
    }
}
