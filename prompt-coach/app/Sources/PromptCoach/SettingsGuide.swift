import AppKit
import ApplicationServices
import QuartzCore
import Carbon.HIToolbox
import CoachCore

final class SettingsGuide {
    static let settingsBundleID = "com.apple.systempreferences"

    private(set) var kind: PermissionKind?
    private(set) var target: GuideTarget?
    private(set) var settingsFrame: CGRect?
    private var timer: Timer?
    private var startedAt = Date()
    private var reopened = false
    private var lastAXScan = Date.distantPast
    private var axTarget: GuideTarget?
    private var axAdd: GuideTarget?
    private var axScans = 0
    private var reRequestedAt: Date?
    private var lastScroll = Date.distantPast
    private var axScanBusy = false
    private(set) var settingsWindowID: CGWindowID?
    private let axQueue = DispatchQueue(label: "promptcoach.guide.ax")
    let pointer = PointerWindow()
    let card = GuideCard()
    var onReset: ((PermissionKind) -> Void)? { didSet { card.onReset = { [weak self] in if let k = self?.kind { self?.onReset?(k) } } } }
    var onRelaunch: (() -> Void)? { didSet { card.onRelaunch = onRelaunch } }

    var onGranted: ((PermissionKind) -> Void)?

    var onDismiss: (() -> Void)?

    var isGranted: (PermissionKind) -> Bool = { $0 == .accessibility ? PermissionProbe.ax() : PermissionProbe.input() }
    private var escID: UInt32?
    private var lastFrame: CGRect?
    private var scanFrame: CGRect?
    private var observer: NSObjectProtocol?
    private var activation: NSObjectProtocol?
    static let singleNote = Notification.Name("local.promptcoach.guide.started")

    var isActive: Bool { kind != nil }

    func start(_ k: PermissionKind, step: Int, of total: Int) {
        stop()
        kind = k; startedAt = Date(); reopened = false; axTarget = nil; axAdd = nil; axScans = 0; reRequestedAt = nil
        lastFrame = nil; scanFrame = nil
        card.configure(kind: k, step: step, of: total)
        card.onDismiss = { [weak self] in self?.dismiss() }

        let me = ProcessInfo.processInfo.processIdentifier
        DistributedNotificationCenter.default().postNotificationName(Self.singleNote, object: "\(me)", userInfo: nil, deliverImmediately: true)
        observer = DistributedNotificationCenter.default().addObserver(forName: Self.singleNote, object: nil, queue: .main) { [weak self] n in
            if (n.object as? String) != "\(me)" { self?.dismiss() }
        }

        activation = NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main) { [weak self] _ in
            self?.tick()
        }
        Self.openPane(k)
        timer = Timer.scheduledTimer(withTimeInterval: 0.15, repeats: true) { [weak self] _ in self?.tick() }
        RunLoop.main.add(timer!, forMode: .common)
    }

    func stop() {
        timer?.invalidate(); timer = nil; kind = nil; target = nil
        hideWindows()
        if let o = observer { DistributedNotificationCenter.default().removeObserver(o); observer = nil }
        if let a = activation { NSWorkspace.shared.notificationCenter.removeObserver(a); activation = nil }
    }

    func dismiss() { guard kind != nil else { return }; stop(); onDismiss?() }

    private func hideWindows() {
        pointer.orderOut(nil); card.orderOut(nil)
        if let id = escID { HotKeys.shared.unregister(id); escID = nil }
    }

    func setHint(_ text: String?, recovery: Bool) { card.setHint(text, recovery: recovery) }

    static func openPane(_ k: PermissionKind) {
        for s in k.paneURLs { if let u = URL(string: s), NSWorkspace.shared.open(u) { return } }
    }

    static func settingsWindow() -> (pid: pid_t, frame: CGRect, id: CGWindowID)? {
        let apps = NSRunningApplication.runningApplications(withBundleIdentifier: settingsBundleID)
        guard let app = apps.first else { return nil }
        let pid = app.processIdentifier
        guard let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]]
        else { return nil }
        var best: (CGRect, CGWindowID)?
        for w in list where (w[kCGWindowOwnerPID as String] as? pid_t) == pid && (w[kCGWindowLayer as String] as? Int) == 0 {
            guard let b = w[kCGWindowBounds as String] as? NSDictionary, let r = CGRect(dictionaryRepresentation: b as CFDictionary),
                  r.width > 200, r.height > 200 else { continue }
            let id = (w[kCGWindowNumber as String] as? CGWindowID) ?? 0
            if best == nil || r.width * r.height > best!.0.width * best!.0.height { best = (r, id) }
        }
        return best.map { (pid, $0.0, $0.1) }
    }

    private func tick() {
        guard let k = kind else { return }
        let granted = isGranted(k)
        let win = Self.settingsWindow()
        if win == nil, !granted, !reopened, Date().timeIntervalSince(startedAt) > 6 { reopened = true; Self.openPane(k) }
        settingsFrame = win?.frame; settingsWindowID = win?.id
        let front = win.map { NSWorkspace.shared.frontmostApplication?.processIdentifier == $0.pid } ?? false
        let stable = win?.frame == lastFrame
        lastFrame = win?.frame
        let now = Date()
        let ax = AXIsProcessTrusted()
        if let w = win, ax, front, now.timeIntervalSince(lastAXScan) > 0.4, !axScanBusy { scanAX(pid: w.pid, window: w.frame) }

        var t: GuideTarget?
        if let w = win, ax {
            if let r = axTarget, w.frame.contains(CGPoint(x: r.rect.midX, y: r.rect.midY)) { t = r }
            else if axScans > 0 {
                if reRequestedAt == nil { reRequestedAt = now; PermissionProbe.request(k) }
                if now.timeIntervalSince(reRequestedAt!) > 5 { t = axAdd }
            }
        }
        target = t
        let d = GuideVisibility.decide(.init(granted: granted, settingsWindow: win != nil, settingsFront: front, frameStable: stable,
                                             scanMatchesFrame: scanFrame == win?.frame, hasTarget: t != nil))
        if d.finished { stop(); onGranted?(k); return }
        guard d.card, let w = win else { hideWindows(); return }
        let ph = NSScreen.screens.first?.frame.height ?? 0
        let winAK = GuideGeometry.toAppKit(w.frame, primaryHeight: ph)
        let screen = NSScreen.screens.first { $0.frame.intersects(winAK) }?.visibleFrame ?? NSScreen.main?.visibleFrame ?? winAK
        let targetAK = t.map { GuideGeometry.toAppKit($0.rect, primaryHeight: ph) }
        if d.pointer, let t, let r = targetAK { pointer.show(target: r, kind: t.kind) } else { pointer.orderOut(nil) }
        card.setTargetKind(t?.kind, axAvailable: ax)
        card.setFrame(GuideGeometry.panelFrame(window: winAK, panel: card.frame.size, screen: screen,
                                               avoid: targetAK?.insetBy(dx: -110, dy: -30)), display: true)
        card.orderFrontRegardless()
        if escID == nil { escID = HotKeys.shared.register(keyCode: kVK_Escape, modifiers: 0) { [weak self] in self?.dismiss() } }
    }

    private func scanAX(pid: pid_t, window: CGRect) {
        axScanBusy = true; lastAXScan = Date()
        let mayScroll = Date().timeIntervalSince(lastScroll) > 1.5
        axQueue.async { [weak self] in
            let app = AXUIElementCreateApplication(pid)
            AXUIElementSetMessagingTimeout(app, 0.25)
            var nodes: [AXNode] = [], els: [AXUIElement] = []
            var win: CFTypeRef?
            if AXUIElementCopyAttributeValue(app, kAXFocusedWindowAttribute as CFString, &win) == .success, let w = win {
                Self.collect(w as! AXUIElement, depth: 0, row: nil, into: &nodes, els: &els)
            }
            if let dump = ProcessInfo.processInfo.environment["PROMPTCOACH_AX_DUMP"] ?? (CommandLine.arguments.contains("--dump-ax") ? NSString("~/.config/prompt-coach/guide-ax.txt").expandingTildeInPath : nil) {
                let lines = nodes.enumerated().map { "\($0.offset)\t\($0.element.role)\trow=\($0.element.row.map(String.init) ?? "-")\t\(Int($0.element.frame.minX)),\(Int($0.element.frame.minY)) \(Int($0.element.frame.width))x\(Int($0.element.frame.height))\t\($0.element.text.prefix(60))" }
                try? lines.joined(separator: "\n").write(toFile: dump, atomically: true, encoding: .utf8)
            }
            let row = GuideGeometry.rowTarget(in: nodes)
            let add = GuideGeometry.addButton(in: nodes)
            var scrolled = false
            if mayScroll, let r = row, let li = r.labelIndex, !window.insetBy(dx: 0, dy: 40).contains(r.rect) {
                scrolled = AXUIElementPerformAction(els[li], "AXScrollToVisible" as CFString) == .success
            }
            DispatchQueue.main.async {
                guard let self else { return }
                self.axTarget = scrolled ? nil : row
                self.scanFrame = scrolled ? nil : window
                self.axAdd = add; self.axScans += 1; self.axScanBusy = false
                if scrolled { self.lastScroll = Date() }
            }
        }
    }

    private static func collect(_ e: AXUIElement, depth: Int, row: Int?, into nodes: inout [AXNode], els: inout [AXUIElement]) {
        guard depth < 40, nodes.count < 4000 else { return }
        func str(_ a: String) -> String? { var v: CFTypeRef?; return AXUIElementCopyAttributeValue(e, a as CFString, &v) == .success ? v as? String : nil }
        let role = str(kAXRoleAttribute) ?? ""
        let text = str(kAXValueAttribute) ?? str(kAXTitleAttribute) ?? str(kAXDescriptionAttribute) ?? ""
        var pos = CGPoint.zero, size = CGSize.zero
        var pv: CFTypeRef?, sv: CFTypeRef?
        if AXUIElementCopyAttributeValue(e, kAXPositionAttribute as CFString, &pv) == .success, let pv { AXValueGetValue(pv as! AXValue, .cgPoint, &pos) }
        if AXUIElementCopyAttributeValue(e, kAXSizeAttribute as CFString, &sv) == .success, let sv { AXValueGetValue(sv as! AXValue, .cgSize, &size) }
        let myRow = role == "AXRow" ? nodes.count : row
        nodes.append(AXNode(role: role, text: text, frame: CGRect(origin: pos, size: size), row: myRow)); els.append(e)
        var kids: CFTypeRef?
        guard AXUIElementCopyAttributeValue(e, kAXChildrenAttribute as CFString, &kids) == .success, let arr = kids as? [AXUIElement] else { return }
        for k in arr { collect(k, depth: depth + 1, row: myRow, into: &nodes, els: &els) }
    }
}

final class PointerWindow: NSWindow {
    private let art = PointerView()
    init() {
        super.init(contentRect: .zero, styleMask: .borderless, backing: .buffered, defer: true)
        isOpaque = false; backgroundColor = .clear; hasShadow = false; ignoresMouseEvents = true
        level = .floating; isReleasedWhenClosed = false
        collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        contentView = art
    }
    func show(target: CGRect, kind: GuideTargetKind) {
        let pad: CGFloat = 8
        let arrowW: CGFloat = 90
        let r = target.insetBy(dx: -pad, dy: -pad)
        let f = CGRect(x: r.minX - arrowW, y: r.minY, width: r.width + arrowW, height: max(r.height, 40))
        art.kind = kind; art.arrowW = arrowW
        if frame != f { setFrame(f, display: true) }
        art.needsDisplay = true
        if !isVisible { orderFrontRegardless(); art.startPulse() }
    }
}

final class PointerView: NSView {
    var kind: GuideTargetKind = .rowSwitch
    var arrowW: CGFloat = 90
    override var isFlipped: Bool { false }
    func startPulse() {
        wantsLayer = true
        let a = CABasicAnimation(keyPath: "opacity")
        a.fromValue = 1; a.toValue = 0.35; a.duration = 0.7; a.autoreverses = true; a.repeatCount = .infinity
        layer?.add(a, forKey: "pulse")
    }
    override func draw(_ dirtyRect: NSRect) {
        let accent = NSColor.systemOrange
        let box = NSRect(x: arrowW, y: 0, width: bounds.width - arrowW, height: bounds.height).insetBy(dx: 2, dy: 2)
        accent.setStroke()
        if kind != .addButton {
            let p = NSBezierPath(roundedRect: box, xRadius: 10, yRadius: 10)
            p.lineWidth = 3.5
            accent.withAlphaComponent(0.10).setFill(); p.fill(); p.stroke()
        }

        let y = box.midY
        let tip = NSPoint(x: arrowW - 4, y: y)
        let shaft = NSBezierPath()
        shaft.move(to: NSPoint(x: 6, y: y)); shaft.line(to: NSPoint(x: tip.x - 16, y: y))
        shaft.lineWidth = 6; shaft.lineCapStyle = .round; shaft.stroke()
        let head = NSBezierPath()
        head.move(to: tip); head.line(to: NSPoint(x: tip.x - 22, y: y + 14)); head.line(to: NSPoint(x: tip.x - 22, y: y - 14)); head.close()
        accent.setFill(); head.fill()
    }
}

final class GuideCard: NSPanel {
    private let stepLabel = NSTextField(labelWithString: "")
    private let titleLabel = NSTextField(labelWithString: "")
    private let body = NSTextField(wrappingLabelWithString: "")
    private let hint = NSTextField(wrappingLabelWithString: "")
    private let icon = DragAppIcon()
    private let resetButton = NSButton(title: "Reset and re-add", target: nil, action: nil)
    private let relaunchButton = NSButton(title: "Relaunch", target: nil, action: nil)
    private var kind: PermissionKind = .accessibility
    private var targetKind: GuideTargetKind??
    private var axAvailable = false
    var onReset: (() -> Void)?
    var onRelaunch: (() -> Void)?
    var onDismiss: (() -> Void)?
    private let closeButton = NSButton(title: "\u{2715}", target: nil, action: nil)

    init() {
        super.init(contentRect: NSRect(x: 0, y: 0, width: 440, height: 150),
                   styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: true)
        isOpaque = false; backgroundColor = .clear; hasShadow = true; level = .floating
        isReleasedWhenClosed = false; becomesKeyOnlyIfNeeded = true; hidesOnDeactivate = false
        collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
        let bg = DismissView(); bg.wantsLayer = true
        bg.onClick = { [weak self] in self?.onDismiss?() }
        bg.layer?.backgroundColor = OnboardingWindowController.bg.cgColor
        bg.layer?.cornerRadius = 14; bg.layer?.borderWidth = 1.5
        bg.layer?.borderColor = NSColor.systemOrange.cgColor
        stepLabel.font = .systemFont(ofSize: 11, weight: .semibold); stepLabel.textColor = .systemOrange
        titleLabel.font = .systemFont(ofSize: 15, weight: .bold); titleLabel.textColor = .white
        body.font = .systemFont(ofSize: 12.5); body.textColor = NSColor(white: 1, alpha: 0.8); body.preferredMaxLayoutWidth = 330
        hint.font = .systemFont(ofSize: 11.5, weight: .medium); hint.textColor = OnboardingWindowController.amber
        hint.preferredMaxLayoutWidth = 330; hint.isHidden = true
        resetButton.target = self; resetButton.action = #selector(reset); resetButton.bezelStyle = .rounded
        relaunchButton.target = self; relaunchButton.action = #selector(relaunch); relaunchButton.bezelStyle = .rounded
        resetButton.isHidden = true; relaunchButton.isHidden = true
        let btns = NSStackView(views: [resetButton, relaunchButton]); btns.spacing = 8
        let text = NSStackView(views: [stepLabel, titleLabel, body, hint, btns])
        text.orientation = .vertical; text.alignment = .leading; text.spacing = 4
        icon.widthAnchor.constraint(equalToConstant: 56).isActive = true
        icon.heightAnchor.constraint(equalToConstant: 56).isActive = true
        let iconCol = NSStackView(views: [icon, Self.small("Drag me")])
        iconCol.orientation = .vertical; iconCol.spacing = 2
        let row = NSStackView(views: [iconCol, text]); row.alignment = .top; row.spacing = 14
        row.translatesAutoresizingMaskIntoConstraints = false
        bg.addSubview(row)
        NSLayoutConstraint.activate([
            row.leadingAnchor.constraint(equalTo: bg.leadingAnchor, constant: 16),
            row.trailingAnchor.constraint(equalTo: bg.trailingAnchor, constant: -16),
            row.topAnchor.constraint(equalTo: bg.topAnchor, constant: 14),
            row.bottomAnchor.constraint(lessThanOrEqualTo: bg.bottomAnchor, constant: -14),
            bg.widthAnchor.constraint(equalToConstant: 440),
        ])
        closeButton.isBordered = false; closeButton.target = self; closeButton.action = #selector(close(_:))
        closeButton.font = .systemFont(ofSize: 13, weight: .bold); closeButton.contentTintColor = NSColor(white: 1, alpha: 0.6)
        closeButton.toolTip = "Close the guide (Esc)"
        closeButton.translatesAutoresizingMaskIntoConstraints = false
        bg.addSubview(closeButton)
        NSLayoutConstraint.activate([closeButton.topAnchor.constraint(equalTo: bg.topAnchor, constant: 6),
                                     closeButton.trailingAnchor.constraint(equalTo: bg.trailingAnchor, constant: -8)])
        contentView = bg
    }

    @objc private func close(_ s: Any?) { onDismiss?() }

    private static func small(_ s: String) -> NSTextField {
        let t = NSTextField(labelWithString: s); t.font = .systemFont(ofSize: 10); t.textColor = NSColor(white: 1, alpha: 0.5); return t
    }

    func configure(kind: PermissionKind, step: Int, of total: Int) {
        self.kind = kind; targetKind = nil
        stepLabel.stringValue = "STEP \(step) OF \(total) \u{00B7} \(kind.title.uppercased())"
        titleLabel.stringValue = "Switch on PromptCoach"
        setHint(nil, recovery: false)
        setTargetKind(nil, axAvailable: false)
    }

    func setTargetKind(_ t: GuideTargetKind?, axAvailable ax: Bool) {
        guard targetKind == nil || targetKind! != t || ax != axAvailable else { return }
        targetKind = .some(t); axAvailable = ax
        switch t {
        case .rowSwitch?: body.stringValue = "Click the switch the arrow points at. macOS may ask for your password. This card closes by itself when it works."
        case .row?: body.stringValue = "The marked row is PromptCoach. Switch it on. This card closes by itself when it works."
        case .addButton?: body.stringValue = "PromptCoach is not in the list. Drag the icon on the left into the list, or click + (arrow) and pick PromptCoach in Applications."
        case nil:
            body.stringValue = ax
                ? "Looking for PromptCoach in the list..."
                : "Find PromptCoach in the list and click its switch. Not in the list? Drag the icon on the left into the list. This card closes by itself when it works."
        }
        fit()
    }

    func setHint(_ text: String?, recovery: Bool) {
        hint.stringValue = text ?? ""; hint.isHidden = text == nil
        resetButton.isHidden = !recovery; relaunchButton.isHidden = !recovery
        fit()
    }

    private func fit() {
        guard let v = contentView else { return }
        v.layoutSubtreeIfNeeded()
        let h = max(120, v.fittingSize.height)
        if abs(frame.height - h) > 1 { setContentSize(NSSize(width: 440, height: h)) }
    }

    @objc private func reset() { onReset?() }
    @objc private func relaunch() { onRelaunch?() }
}

final class DragAppIcon: NSImageView, NSDraggingSource {
    var bundleURL: URL {
        let b = Bundle.main.bundleURL
        return b.pathExtension == "app" ? b : URL(fileURLWithPath: "/Applications/PromptCoach.app")
    }
    override init(frame: NSRect) { super.init(frame: frame); setup() }
    required init?(coder: NSCoder) { super.init(coder: coder); setup() }
    private func setup() {
        image = NSWorkspace.shared.icon(forFile: bundleURL.path)
        imageScaling = .scaleProportionallyUpOrDown
        isEditable = false
        unregisterDraggedTypes()
        toolTip = "Drag into the list in System Settings"
    }

    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func mouseDown(with event: NSEvent) {

        let item = NSDraggingItem(pasteboardWriter: bundleURL as NSURL)
        item.setDraggingFrame(bounds, contents: image)
        beginDraggingSession(with: [item], event: event, source: self)
    }
    func draggingSession(_ session: NSDraggingSession, sourceOperationMaskFor context: NSDraggingContext) -> NSDragOperation { .copy }
}

final class DismissView: NSView {
    var onClick: (() -> Void)?
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func mouseDown(with event: NSEvent) { onClick?() }
}
