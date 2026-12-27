import AppKit
import CoachCore
import Carbon.HIToolbox

final class CoachPanel: NSPanel {
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

final class PopupController {
    private var panel: NSPanel?
    private var hotkeyIDs: [UInt32] = []
    private var approveKeyID: UInt32?
    private var reloadKeyID: UInt32?
    private var listeningWords: Int?
    private var onDecision: ((String) -> Void)?
    var onReload: (() -> Void)?
    var onRewrite: (() -> Void)?
    var onVersionStep: ((Int) -> Void)?
    var onHistory: (() -> Void)?
    var onHistoryUse: ((String) -> Void)?
    private var headerRow: NSStackView?
    private var diffButton: NSButton?
    private var historyButton: NSButton?
    private var collapseButton: NSButton?
    private var navPrev: NSButton?
    private var navNext: NSButton?
    private var navLabel: NSTextField?
    private var navCount = 0
    private var navShown = 0
    private(set) var historyItems: [(title: String, text: String)] = []
    private(set) var historyIndex = 0
    private(set) var historyOpen = false
    private var historyKeyIDs: [UInt32] = []
    private var historyScroll: NSScrollView?
    private var historyRows: NSStackView?
    private var historyHeight: NSLayoutConstraint?
    private var historyRowButtons: [NSButton] = []
    static let historyRowHeight: CGFloat = 26
    static let historyVisibleRows = 6
    var historyRowCount: Int { historyRowButtons.count }
    var historyListVisible: Bool { !(historyScroll?.isHidden ?? true) }
    var navVisible: Bool { !(navLabel?.isHidden ?? true) }
    private var flipKeyIDs: [UInt32] = []
    private var rewriteKeyID: UInt32?
    static var showFooter: Bool {
        get { UserDefaults.standard.bool(forKey: "boxShowFooter") }
        set { UserDefaults.standard.set(newValue, forKey: "boxShowFooter") }
    }
    static var showContextPreview: Bool {
        get { UserDefaults.standard.bool(forKey: "boxShowContextPreview") }
        set { UserDefaults.standard.set(newValue, forKey: "boxShowContextPreview") }
    }
    static var staysOpen: Bool {
        get { UserDefaults.standard.bool(forKey: "boxStaysOpen") }
        set { UserDefaults.standard.set(newValue, forKey: "boxStaysOpen") }
    }
    var contextText = ""
    private var footerLabel: NSTextField?
    private var contextPreview: NSTextField?
    var footerVisible: Bool { !(footerLabel?.isHidden ?? true) }
    var contextPreviewVisible: Bool { !(contextPreview?.isHidden ?? true) }
    static var showDiff: Bool {
        get { UserDefaults.standard.bool(forKey: "boxShowDiff") }
        set { UserDefaults.standard.set(newValue, forKey: "boxShowDiff") }
    }
    private(set) var versionText: String?
    private var textView: NSTextView?
    private var scroll: NSScrollView?
    private var scrollHeight: NSLayoutConstraint?
    private var statusLabel: NSTextField?
    private var approveButton: NSButton?
    private var rewriteButton: NSButton?
    private var denyButton: NSButton?
    private var observers: [NSObjectProtocol] = []
    private(set) var applying = false
    private var anchor: FieldAnchor?
    private var side: BoxSide?
    private var userPlaced = false
    private var appID = ""
    static var placement: BoxPlacement {
        get { BoxPlacement(rawValue: UserDefaults.standard.string(forKey: "boxPlacement") ?? "") ?? .anchored }
        set { UserDefaults.standard.set(newValue.rawValue, forKey: "boxPlacement") }
    }
    var placedSide: BoxSide? { side }
    private var original = ""
    private var rewrite: String?
    private var streaming: String?
    private var truncated = false
    var layoutStore = PopupLayoutStore()
    var startCollapsed = false
    private(set) var collapsed = false
    var formOverride: Bool?
    var forceFull = false
    private(set) var thinBox = false
    private(set) var manualForm = false
    private(set) var touched = false
    private var animateNext = false
    var onForm: ((Bool, String) -> Void)?
    var pointerCheck = true
    var pointerInside: Bool { pointerCheck && (panel.map { NSMouseInRect(NSEvent.mouseLocation, $0.frame, false) } ?? false) }
    var hasRewrite: Bool { rewrite != nil && !applying }
    static var reduceMotion: Bool { NSWorkspace.shared.accessibilityDisplayShouldReduceMotion }

    func expandByHotkey() {
        guard panel != nil, thinBox else { return }
        manualForm = true
        guard collapsed else { return }
        animateNext = !Self.reduceMotion
        collapsed = false
        applyCollapsed()
        animateNext = false
        onForm?(false, "hotkey")
    }

    @discardableResult
    func autoForm(thin: Bool, why: String) -> Bool {
        guard panel != nil, thinBox, !manualForm, !applying, thin != collapsed else { return false }
        if thin && (pointerInside || historyOpen || touched) { return false }
        animateNext = !Self.reduceMotion
        collapsed = thin
        applyCollapsed()
        animateNext = false
        onForm?(thin, why)
        return true
    }
    private var message: String?
    private var previous: (original: String, rewrite: String)?
    private var pillRow: NSStackView?
    private var pillButton: NSButton?
    private var textArea: NSView?
    private var buttonRow: NSView?
    private var widthConstraints: [NSLayoutConstraint] = []
    private var expandButton: NSButton?
    static var thinFitsContent = true
    private var minTextHeight: CGFloat = 0

    var isVisible: Bool { panel != nil }
    var endedBy = ""
    private(set) var shownAt = Date()
    var visibleSeconds: Double { Date().timeIntervalSince(shownAt) }
    var stateName: String {
        if applying { return "replacing" }
        if listeningWords != nil { return "listening" }
        if message != nil { return rewrite == nil ? "issue" : "ready_issue" }
        return rewrite == nil ? "writing" : "ready"
    }
    var windowNumber: Int? { panel?.windowNumber }
    var panelView: NSView? { panel?.contentView }
    var panelFrame: NSRect? { panel?.frame }
    var scrollView: NSScrollView? { scroll }
    var panelWindow: NSPanel? { panel }
    var statusText: String { statusLabel?.stringValue ?? "" }
    var bodyText: String { textView?.string ?? "" }
    var buttons: [NSButton] { [denyButton, rewriteButton, approveButton].compactMap { $0 } }

    func show(original: String, near anchor: FieldAnchor?, listeningWords: Int? = nil, onDecision: @escaping (String) -> Void) {
        if panel != nil { restart(original: original, onDecision: onDecision); return }
        shownAt = Date(); endedBy = ""
        applying = false
        previous = nil
        self.onDecision = onDecision
        self.original = original
        self.rewrite = nil
        self.streaming = nil
        self.anchor = anchor
        side = nil; userPlaced = false; outerWidth = 0
        appID = NSWorkspace.shared.frontmostApplication?.bundleIdentifier ?? ""
        message = nil
        minTextHeight = 0
        self.listeningWords = listeningWords
        thinBox = formOverride != nil; manualForm = false; touched = false
        collapsed = formOverride ?? (forceFull ? false : layoutStore.initial(startCollapsed: startCollapsed))
        formOverride = nil; forceFull = false
        build()
        hotkeyIDs = [
            HotKeys.shared.register(keyCode: BoxPolicy.escKeyCode, modifiers: BoxPolicy.denyModifiers) { [weak self] in self?.endedBy = "dismissed_key"; self?.finish("deny") },
            HotKeys.shared.register(keyCode: kVK_ANSI_E, modifiers: cmdKey | optionKey) { [weak self] in self?.toggleCollapsed() },
        ]
        if let n = listeningWords { renderListening(words: n) } else { ensureReloadKey(); renderRewriting() }
        applyCollapsed()
        panel?.orderFrontRegardless()
        let nc = NotificationCenter.default, wc = NSWorkspace.shared.notificationCenter
        watchOutside()
        observers += [
            nc.addObserver(forName: NSApplication.didChangeScreenParametersNotification, object: nil, queue: .main) { [weak self] _ in self?.relayout() },
            wc.addObserver(forName: NSWorkspace.didWakeNotification, object: nil, queue: .main) { [weak self] _ in self?.relayout() },
            wc.addObserver(forName: NSWorkspace.screensDidWakeNotification, object: nil, queue: .main) { [weak self] _ in self?.relayout() },
        ]
    }

    func restart(original: String, onDecision: @escaping (String) -> Void) {
        guard panel != nil else { return }
        self.onDecision = onDecision
        self.original = original
        applying = false
        setRewriting()
    }

    func setRewriting() {
        guard panel != nil else { return }
        listeningWords = nil; ensureReloadKey()
        keepPrevious()
        rewrite = nil; streaming = nil; truncated = false
        disableApprove(); disableRewriteAlias()
        renderRewriting()
    }

    func setListening(text: String, words: Int) {
        guard panel != nil else { return }
        keepPrevious()
        original = text; rewrite = nil; streaming = nil; truncated = false; listeningWords = words
        if let id = reloadKeyID { HotKeys.shared.unregister(id); reloadKeyID = nil }
        disableApprove(); disableRewriteAlias()
        renderListening(words: words)
    }

    private func ensureReloadKey() {
        guard reloadKeyID == nil else { return }
        reloadKeyID = HotKeys.shared.register(keyCode: kVK_ANSI_R, modifiers: cmdKey) { [weak self] in self?.rewriteTapped() }
    }

    private func keepPrevious() { if let rewrite { previous = (original, rewrite) } }

    private func drawBody(_ o: String, _ r: String) {
        let shown = NSMutableAttributedString(attributedString: Self.showDiff ? DiffRenderer.attributed(original: o, rewrite: r) : DiffRenderer.marked(original: o, rewrite: r))
        DiffRenderer.markLocked(shown, lockedTexts)
        textView?.textStorage?.setAttributedString(shown)
    }

    private func drawWaitingBody() {
        if let s = streaming, !s.isEmpty { textView?.textStorage?.setAttributedString(DiffRenderer.plain(s)) }
        else if let p = previous { drawBody(p.original, p.rewrite) }
        else { textView?.textStorage?.setAttributedString(DiffRenderer.plain(original, dim: true)) }
    }

    private func renderListening(words: Int) {
        message = nil
        drawWaitingBody()
        setLine("Listening\u{2026} \(words) \(words == 1 ? "word" : "words")")
        updatePill()
        relayout()
    }

    func setStale(_ text: String) {
        guard panel != nil else { return }
        disableApprove()
        setStatus(text)
    }

    var readyOriginal: String? { panel != nil && rewrite != nil && !truncated && !applying ? original : nil }

    func unstale() {
        guard panel != nil, rewrite != nil, !truncated else { return }
        message = nil
        render()
        enableApprove()
    }

    func clearStatus() {
        guard panel != nil, message != nil else { return }
        message = nil
        if rewrite != nil { render() } else { renderRewriting() }
    }

    func setHandler(_ h: @escaping (String) -> Void) { if panel != nil { onDecision = h } }

    func showFailure(_ text: String, retry: Bool, onDecision: @escaping (String) -> Void) {
        guard panel != nil else { return }
        applying = false
        self.onDecision = onDecision
        if retry { enableApprove() } else { disableApprove() }
        setStatus(text)
    }

    var lockedTexts: [String] = []
    var copyMode = false { didSet { approveButton.map { PopupStyle.setPrimaryTitle($0, copyMode ? "Copy" : "Use it", key: "\u{2318}\u{21A9}") } } }

    private func build() {
        let width = PopupGeometry.width
        let inner = width - PopupStyle.pad * 2
        let status = NSTextField(labelWithString: "")
        status.font = PopupStyle.lineFont
        status.textColor = PopupStyle.secondaryText
        status.lineBreakMode = .byTruncatingTail
        status.setAccessibilityRole(.staticText)
        statusLabel = status
        status.setContentHuggingPriority(NSLayoutConstraint.Priority(1), for: .horizontal)
        status.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        let prevB = PopupStyle.iconButton("chevron.left", tip: "Previous version (\u{2325}\u{2318}\u{2190})", label: "Previous version", target: self, action: #selector(navPrevTapped))
        let nextB = PopupStyle.iconButton("chevron.right", tip: "Next version (\u{2325}\u{2318}\u{2192})", label: "Next version", target: self, action: #selector(navNextTapped))
        let navL = NSTextField(labelWithString: "")
        navL.font = PopupStyle.keyFont
        navL.textColor = PopupStyle.secondaryText
        navPrev = prevB; navNext = nextB; navLabel = navL
        let diffB = PopupStyle.iconButton("plus.forwardslash.minus", tip: "Show the difference to your text", label: "Show difference", target: self, action: #selector(diffTapped))
        let histB = PopupStyle.iconButton("clock.arrow.circlepath", tip: "History: earlier versions and prompts", label: "History", target: self, action: #selector(historyTapped))
        let collB = PopupStyle.iconButton("chevron.up", tip: "Collapse (\u{2325}\u{2318}E)", label: "Collapse, Option Command E", target: self, action: #selector(toggleCollapsed))
        diffButton = diffB; historyButton = histB; collapseButton = collB
        let headSpacer = NSView()
        headSpacer.setContentHuggingPriority(NSLayoutConstraint.Priority(1), for: .horizontal)
        let header = NSStackView(views: [status, headSpacer, prevB, navL, nextB, diffB, histB, collB])
        header.orientation = .horizontal
        header.spacing = 4
        header.alignment = .centerY
        header.setCustomSpacing(10, after: nextB)
        headerRow = header
        updateNav(); updateDiffButton()

        let tv = NSTextView(frame: NSRect(x: 0, y: 0, width: inner, height: 40))
        tv.isEditable = false
        tv.isSelectable = true
        tv.drawsBackground = false
        tv.textContainerInset = NSSize(width: 0, height: 2)
        tv.textContainer?.lineFragmentPadding = 0
        tv.textContainer?.widthTracksTextView = false
        tv.textContainer?.containerSize = NSSize(width: inner, height: .greatestFiniteMagnitude)
        tv.isHorizontallyResizable = false
        tv.isVerticallyResizable = true
        tv.autoresizingMask = []
        tv.setAccessibilityLabel("Rewrite")
        textView = tv
        let sv = NSScrollView()
        sv.documentView = tv
        sv.hasVerticalScroller = true
        sv.autohidesScrollers = true
        sv.scrollerStyle = .overlay
        sv.drawsBackground = false
        sv.borderType = .noBorder
        sv.usesPredominantAxisScrolling = true
        sv.translatesAutoresizingMaskIntoConstraints = false
        scroll = sv
        let h = sv.heightAnchor.constraint(equalToConstant: 24)
        h.isActive = true
        scrollHeight = h

        let deny = PopupStyle.quietButton("Dismiss", key: "\u{2325}\u{238B}", target: self, action: #selector(denyTapped))
        deny.setAccessibilityLabel("Dismiss, Option Escape")
        denyButton = deny
        let rewriteB = PopupStyle.quietButton("Rewrite", key: "\u{2318}R", target: self, action: #selector(rewriteTapped))
        rewriteB.setAccessibilityLabel("Rewrite again, Command R")
        rewriteB.toolTip = "A new, different version of your text"
        rewriteButton = rewriteB
        let approve = PopupStyle.primaryButton(copyMode ? "Copy" : "Use it", key: "\u{2318}\u{21A9}", target: self, action: #selector(approveTapped))
        approve.setAccessibilityLabel("Use it, Command Return")
        approveButton = approve
        setApproveEnabled(false)
        let spacer = NSView()
        spacer.setContentHuggingPriority(.defaultLow, for: .horizontal)
        let buttons = NSStackView(views: [spacer, deny, rewriteB, approve])
        buttons.orientation = .horizontal
        buttons.spacing = PopupStyle.gap
        buttons.alignment = .centerY

        let pill = NSButton(title: "", target: self, action: #selector(toggleCollapsed))
        pill.isBordered = false
        pill.alignment = .left
        pill.toolTip = "Expand (\u{2325}\u{2318}E)"
        pill.setContentHuggingPriority(.defaultLow, for: .horizontal)
        pillButton = pill
        let expandB = PopupStyle.iconButton("chevron.down", tip: "Expand (\u{2325}\u{2318}E)", label: "Expand, Option Command E", target: self, action: #selector(toggleCollapsed))
        expandButton = expandB
        let pillSpacer = NSView()
        pillSpacer.setContentHuggingPriority(NSLayoutConstraint.Priority(1), for: .horizontal)
        let pillRow = NSStackView(views: [pill, pillSpacer, expandB])
        pillRow.orientation = .horizontal
        self.pillRow = pillRow
        textArea = sv
        buttonRow = buttons
        let rows = NSStackView()
        rows.orientation = .vertical
        rows.alignment = .leading
        rows.spacing = 0
        rows.translatesAutoresizingMaskIntoConstraints = false
        let flip = FlippedView()
        flip.translatesAutoresizingMaskIntoConstraints = false
        flip.addSubview(rows)
        NSLayoutConstraint.activate([rows.leadingAnchor.constraint(equalTo: flip.leadingAnchor), rows.trailingAnchor.constraint(equalTo: flip.trailingAnchor),
                                     rows.topAnchor.constraint(equalTo: flip.topAnchor), rows.bottomAnchor.constraint(equalTo: flip.bottomAnchor)])
        let hs = NSScrollView()
        hs.documentView = flip
        hs.hasVerticalScroller = true
        hs.autohidesScrollers = true
        hs.scrollerStyle = .overlay
        hs.drawsBackground = false
        hs.borderType = .noBorder
        hs.translatesAutoresizingMaskIntoConstraints = false
        flip.widthAnchor.constraint(equalTo: hs.contentView.widthAnchor).isActive = true
        let hh = hs.heightAnchor.constraint(equalToConstant: 0)
        hh.isActive = true
        hs.isHidden = true
        hs.setAccessibilityLabel("History list")
        historyScroll = hs; historyRows = rows; historyHeight = hh
        let preview = NSTextField(wrappingLabelWithString: "")
        preview.font = .systemFont(ofSize: 11)
        preview.textColor = PopupStyle.secondaryText
        preview.maximumNumberOfLines = 3
        preview.lineBreakMode = .byTruncatingTail
        preview.preferredMaxLayoutWidth = inner
        preview.setAccessibilityLabel("Chat context")
        preview.translatesAutoresizingMaskIntoConstraints = false
        contextPreview = preview
        let foot = NSTextField(wrappingLabelWithString: BoxPolicy.footer)
        foot.font = .systemFont(ofSize: 10)
        foot.textColor = PopupStyle.secondaryText
        foot.maximumNumberOfLines = 2
        foot.preferredMaxLayoutWidth = inner
        foot.translatesAutoresizingMaskIntoConstraints = false
        footerLabel = foot
        let stack = NSStackView(views: [header, pillRow, hs, preview, sv, buttons, foot])
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = PopupStyle.gap
        stack.setCustomSpacing(PopupStyle.gap * 1.5, after: sv)
        stack.edgeInsets = NSEdgeInsets(top: PopupStyle.pad, left: PopupStyle.pad, bottom: PopupStyle.pad, right: PopupStyle.pad)
        for v in [header, pillRow, buttons] as [NSView] { v.translatesAutoresizingMaskIntoConstraints = false }
        widthConstraints = [header.widthAnchor.constraint(equalToConstant: inner), sv.widthAnchor.constraint(equalToConstant: inner),
                            pillRow.widthAnchor.constraint(equalToConstant: inner), buttons.widthAnchor.constraint(equalToConstant: inner),
                            hs.widthAnchor.constraint(equalToConstant: inner), preview.widthAnchor.constraint(equalToConstant: inner),
                            foot.widthAnchor.constraint(equalToConstant: inner)]
        NSLayoutConstraint.activate(widthConstraints)

        let fx = NSVisualEffectView()
        let fxWidth = fx.widthAnchor.constraint(equalToConstant: width)
        fx.material = .popover
        fx.blendingMode = .behindWindow
        fx.state = .active
        fx.wantsLayer = true
        fx.layer?.cornerRadius = PopupStyle.radius
        fx.layer?.cornerCurve = .continuous
        fx.layer?.masksToBounds = true
        fx.layer?.borderWidth = NSWorkspace.shared.accessibilityDisplayShouldIncreaseContrast ? 1 : 0.5
        fx.layer?.borderColor = NSColor.separatorColor.cgColor
        stack.translatesAutoresizingMaskIntoConstraints = false
        let tint = MaterialTint()
        tint.translatesAutoresizingMaskIntoConstraints = false
        fx.addSubview(tint)
        fx.addSubview(stack)
        NSLayoutConstraint.activate([
            tint.leadingAnchor.constraint(equalTo: fx.leadingAnchor),
            tint.trailingAnchor.constraint(equalTo: fx.trailingAnchor),
            tint.topAnchor.constraint(equalTo: fx.topAnchor),
            tint.bottomAnchor.constraint(equalTo: fx.bottomAnchor),
            stack.leadingAnchor.constraint(equalTo: fx.leadingAnchor),
            stack.trailingAnchor.constraint(equalTo: fx.trailingAnchor),
            stack.topAnchor.constraint(equalTo: fx.topAnchor),
            stack.bottomAnchor.constraint(equalTo: fx.bottomAnchor),
            fxWidth,
        ])
        widthConstraints.append(fxWidth)

        let p = CoachPanel(contentRect: NSRect(x: 0, y: 0, width: width, height: 120),
                           styleMask: [.borderless, .nonactivatingPanel], backing: .buffered, defer: false)
        p.contentView = fx
        p.isOpaque = false
        p.backgroundColor = .clear
        p.hasShadow = true
        p.level = .statusBar
        p.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        p.hidesOnDeactivate = false
        p.isReleasedWhenClosed = false
        p.becomesKeyOnlyIfNeeded = true
        p.isMovableByWindowBackground = true
        observers.append(NotificationCenter.default.addObserver(forName: NSWindow.didMoveNotification, object: p, queue: .main) { [weak self] _ in self?.userMoved() })
        p.animationBehavior = .none
        p.setAccessibilityLabel("Prompt Coach")
        panel = p
    }

    private func setLine(_ s: String) {
        statusLabel?.isHidden = s.isEmpty || collapsed
        statusLabel?.stringValue = s
        statusLabel?.setAccessibilityValue(s)
    }

    private(set) var approveReady = false
    private func setApproveEnabled(_ on: Bool) {
        approveReady = on
        approveButton?.isHidden = !on
        approveButton.map { PopupStyle.paintPrimary($0, enabled: on) }
        approveButton?.setAccessibilityHelp(on ? "Writes the rewrite into your field" : "Not ready yet. Your text is unchanged")
    }

    func redraw() { if rewrite != nil { let m = message; render(); if let m { setStatus(m) } } }

    private func enableRewriteAlias() {
        guard rewriteKeyID == nil else { return }
        rewriteKeyID = HotKeys.shared.register(keyCode: kVK_ANSI_R, modifiers: cmdKey | optionKey) { [weak self] in self?.rewriteTapped() }
    }

    private func disableRewriteAlias() {
        if let id = rewriteKeyID { HotKeys.shared.unregister(id); rewriteKeyID = nil }
    }

    private func enableApprove() {
        setApproveEnabled(true)
        guard approveKeyID == nil else { return }
        dropSecondPressGuard()
        approveKeyID = HotKeys.shared.register(keyCode: kVK_Return, modifiers: cmdKey) { [weak self] in self?.endedBy = "used_key"; self?.finish("approve") }
    }

    private func disableApprove() {
        if let id = approveKeyID { HotKeys.shared.unregister(id); approveKeyID = nil }
        setApproveEnabled(false)
    }

    func setVersions(label: String?, shown: Int, count: Int) {
        guard panel != nil else { return }
        navShown = shown; navCount = count; updateNav()
        versionText = label
        if label != nil, flipKeyIDs.isEmpty {
            flipKeyIDs = [
                HotKeys.shared.register(keyCode: kVK_LeftArrow, modifiers: cmdKey | optionKey) { [weak self] in self?.onVersionStep?(-1) },
                HotKeys.shared.register(keyCode: kVK_RightArrow, modifiers: cmdKey | optionKey) { [weak self] in self?.onVersionStep?(1) },
            ]
        } else if label == nil {
            flipKeyIDs.forEach { HotKeys.shared.unregister($0) }; flipKeyIDs = []
        }
        if rewrite != nil, message == nil { render() }
    }

    private func renderRewriting() {
        message = nil
        drawWaitingBody()
        setLine("Writing\u{2026}")
        updatePill()
        relayout()
    }

    private func render() {
        guard let rewrite, !historyOpen else { return }
        message = nil
        streaming = nil
        let st = DiffModel.stats(DiffModel.segments(original: original, rewrite: rewrite))
        previous = (original, rewrite)
        drawBody(original, rewrite)
        var line = truncated ? "Cut by the length limit \u{2014} Use it is off"
            : st.isIdentical ? "Already good \u{2014} nothing to change"
            : "\(max(st.addedWords, st.removedWords)) \(max(st.addedWords, st.removedWords) == 1 ? "word" : "words") changed"
        if !truncated && !st.isIdentical { textView?.setAccessibilityValue(line + ". " + rewrite); line = "" }
        if let v = versionText { line += (line.isEmpty ? "" : "  \u{00B7}  ") + v.replacingOccurrences(of: "version ", with: "Version ") + "  \u{2325}\u{2318}\u{2190}\u{2192}" }
        setLine(line)
        updatePill()
        relayout()
    }

    private func relayout() {
        guard let panel, let tv = textView, let lm = tv.layoutManager, let tc = tv.textContainer, let fx = panel.contentView else { return }
        let screens = Self.screens()
        if collapsed {
            if Self.thinFitsContent { setOuterWidth(min(pillContentWidth(), fullWidth())) }
            fx.layoutSubtreeIfNeeded()
            place(fx.fittingSize, screens)
            return
        }
        let idx = PopupGeometry.screenIndex(anchor: anchor?.any, mouse: NSEvent.mouseLocation, screens: screens)
        let natural = (tv.textStorage?.size().width ?? 0).rounded(.up) + 2
        let buttonsW = buttons.filter { !$0.isHidden }.reduce(CGFloat(0)) { $0 + $1.fittingSize.width } + PopupStyle.gap * 2 + PopupStyle.gap
        let statusW = (statusLabel?.isHidden ?? true) ? 0 : (statusLabel?.intrinsicContentSize.width ?? 0)
        let want = min(PopupGeometry.width, max(PopupStyle.minWidth, max(natural, buttonsW, statusW) + PopupStyle.pad * 2))
        if want > outerWidth { setOuterWidth(want) }
        lastFullWidth = outerWidth
        let inner = outerWidth - PopupStyle.pad * 2
        tc.containerSize = NSSize(width: inner, height: .greatestFiniteMagnitude)
        lm.ensureLayout(for: tc)
        _ = lm.glyphRange(for: tc)
        let content = lm.usedRect(for: tc).height + 4
        let maxText = screens.isEmpty ? PopupGeometry.maxHeight : PopupGeometry.maxTextHeight(screen: screens[idx])
        let target = PopupGeometry.textHeight(content: content, minimum: 24, maximum: maxText)
        let height = rewrite == nil ? max(target, minTextHeight) : target
        if rewrite == nil { minTextHeight = height }
        scrollHeight?.constant = height
        tv.frame = NSRect(x: 0, y: 0, width: inner, height: max(content, height))
        fx.layoutSubtreeIfNeeded()
        place(fx.fittingSize, screens)
        if streaming == nil { tv.scroll(.zero) } else { tv.scrollToEndOfDocument(nil) }
    }

    func setAnchor(_ a: FieldAnchor?) {
        guard panel != nil, a != anchor else { return }
        anchor = a
        if !userPlaced { side = nil }
        relayout()
    }

    private func place(_ size: NSSize, _ screens: [ScreenInfo]) {
        guard let panel else { return }
        if userPlaced {
            var f = panel.frame
            f.origin.y = f.maxY - size.height; f.size = size
            setPanelFrame(f); return
        }
        if Self.placement == .anchored, let saved = Self.savedOrigin(appID), !screens.isEmpty {
            let r = NSRect(origin: saved, size: size)
            let s = screens[PopupGeometry.screenIndex(anchor: r, mouse: NSEvent.mouseLocation, screens: screens)]
            let avoid = anchor.flatMap { PopupGeometry.avoidRect($0, screen: s) } ?? .null
            if s.visibleFrame.contains(r), !r.intersects(avoid) { moving = true; setPanelFrame(r); moving = false; side = .corner; return }
        }
        let p = PopupGeometry.placedFrame(size: size, placement: Self.placement, anchor: anchor, mouse: NSEvent.mouseLocation, screens: screens, keep: side)
        side = p.side
        moving = true; setPanelFrame(p.frame); moving = false
    }

    private func setPanelFrame(_ f: NSRect) {
        guard let panel else { return }
        if animateNext, panel.frame != f {
            NSAnimationContext.runAnimationGroup { ctx in
                ctx.duration = 0.16
                ctx.timingFunction = CAMediaTimingFunction(name: .easeOut)
                panel.animator().setFrame(f, display: true)
            }
        } else {
            panel.setFrame(f, display: true)
        }
    }

    private var moving = false
    private var outerWidth: CGFloat = 0
    private var lastFullWidth: CGFloat = 0

    func fullWidth() -> CGFloat {
        let natural = ((textView?.textStorage?.size().width ?? 0).rounded(.up)) + 2
        let buttonsW = buttons.filter { !$0.isHidden }.reduce(CGFloat(0)) { $0 + $1.fittingSize.width } + PopupStyle.gap * 3
        let statusW = (statusLabel?.stringValue.isEmpty ?? true) ? 0 : (statusLabel?.intrinsicContentSize.width ?? 0)
        let want = min(PopupGeometry.width, max(PopupStyle.minWidth, max(natural, buttonsW, statusW) + PopupStyle.pad * 2))
        return max(want, lastFullWidth)
    }

    func pillContentWidth() -> CGFloat {
        (pillButton?.intrinsicContentSize.width ?? 0).rounded(.up) + (expandButton?.intrinsicContentSize.width ?? 16) + PopupStyle.gap * 2 + PopupStyle.pad * 2 + 10
    }

    private func setOuterWidth(_ w: CGFloat) {
        outerWidth = w
        for (i, c) in widthConstraints.enumerated() { c.constant = i == widthConstraints.count - 1 ? w : w - PopupStyle.pad * 2 }
    }
    private var monitors: [Any] = []
    var autoHide = true

    private func watchOutside() {
        guard autoHide, !Self.staysOpen, monitors.isEmpty else { return }
        if let m = NSEvent.addGlobalMonitorForEvents(matching: [.leftMouseDown, .rightMouseDown, .scrollWheel], handler: { [weak self] ev in
            let pt = NSEvent.mouseLocation
            guard let self, let f = self.panel?.frame, !f.contains(pt) else { return }
            if let fr = self.anchor?.field ?? self.anchor?.caret, fr.insetBy(dx: -4, dy: -4).contains(pt) { return }
            self.hideForLater(ev.type == .scrollWheel ? "scrolled_away" : "clicked_away")
        }) { monitors.append(m) }
        outsideObservers.append(NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main) { [weak self] n in
            guard let self, let a = n.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication else { return }
            if a.processIdentifier != ProcessInfo.processInfo.processIdentifier, a.bundleIdentifier != self.appID { self.hideForLater("app_changed") }
        })
    }
    private var outsideObservers: [NSObjectProtocol] = []
    private func stopWatchingOutside() {
        monitors.forEach { NSEvent.removeMonitor($0) }; monitors = []
        outsideObservers.forEach { NSWorkspace.shared.notificationCenter.removeObserver($0) }; outsideObservers = []
    }
    var watchingOutside: Bool { !monitors.isEmpty }

    func hideForLater(_ why: String = "hidden") {
        guard panel != nil, !applying else { return }
        endedBy = why
        finish("timeout")
    }
    private func userMoved() {
        guard !moving, let panel, NSEvent.pressedMouseButtons & 1 != 0 else { return }
        userPlaced = true
        if !appID.isEmpty { Self.saveOrigin(panel.frame.origin, app: appID) }
    }

    static func savedOrigin(_ app: String) -> NSPoint? {
        guard !app.isEmpty, let d = UserDefaults.standard.dictionary(forKey: "boxPlaceByApp")?[app] as? [Double], d.count == 2 else { return nil }
        return NSPoint(x: d[0], y: d[1])
    }
    static func saveOrigin(_ p: NSPoint, app: String) {
        var all = UserDefaults.standard.dictionary(forKey: "boxPlaceByApp") ?? [:]
        all[app] = [Double(p.x), Double(p.y)]
        UserDefaults.standard.set(all, forKey: "boxPlaceByApp")
    }
    static func forgetPlaces() { UserDefaults.standard.removeObject(forKey: "boxPlaceByApp") }

    static func screens() -> [ScreenInfo] { NSScreen.screens.map { ScreenInfo(frame: $0.frame, visibleFrame: $0.visibleFrame) } }

    func update(_ partial: String) {
        guard panel != nil, rewrite == nil, listeningWords == nil else { return }
        streaming = partial
        if historyOpen { return }
        textView?.textStorage?.setAttributedString(DiffRenderer.plain(partial))
        if message == nil { setLine("Writing\u{2026}") }
        relayout()
    }

    func complete(_ text: String, truncated: Bool = false) {
        guard panel != nil else { return }
        listeningWords = nil; ensureReloadKey()
        rewrite = text; self.truncated = truncated
        render()
        if truncated { disableApprove() } else { enableApprove() }
        enableRewriteAlias()
    }

    func setStatus(_ text: String) { message = text; setLine(text); updatePill(); if collapsed { relayout() } }

    private func updatePill() {
        guard let pillButton else { return }
        var removed = 0, added = 0, identical = false
        if let rewrite {
            let st = DiffModel.stats(DiffModel.segments(original: original, rewrite: rewrite))
            removed = st.removedWords; added = st.addedWords; identical = st.isIdentical
        }
        let t = PopupLayoutStore.pillText(rewriting: rewrite == nil, removed: removed, added: added, identical: identical,
                                          message: truncated ? "cut by the length limit" : message, listeningWords: listeningWords)
        pillButton.attributedTitle = NSAttributedString(string: t, attributes: [.font: PopupStyle.lineFont, .foregroundColor: NSColor.labelColor])
        if collapsed, Self.thinFitsContent, !pillSizing, abs(min(pillContentWidth(), fullWidth()) - outerWidth) > 1 { pillSizing = true; relayout(); pillSizing = false }
    }
    private var pillSizing = false

    private func applyCollapsed() {
        guard panel != nil else { return }
        updatePill()
        statusLabel?.isHidden = collapsed
        headerRow?.isHidden = collapsed
        textArea?.isHidden = collapsed
        buttonRow?.isHidden = collapsed
        pillRow?.isHidden = !collapsed
        historyScroll?.isHidden = collapsed || !historyOpen
        applyExtras()
        if collapsed { setOuterWidth(Self.thinFitsContent ? min(pillContentWidth(), fullWidth()) : PopupGeometry.pillWidth) } else { outerWidth = 0 }
        relayout()
    }

    func applyExtras() {
        footerLabel?.isHidden = collapsed || !Self.showFooter
        let ctx = contextText.trimmingCharacters(in: .whitespacesAndNewlines)
        contextPreview?.stringValue = ctx.isEmpty ? "No chat context. Menu: Chat context, Paste clipboard. Used only to understand your message." : ctx
        contextPreview?.isHidden = collapsed || !Self.showContextPreview
    }

    func staysOpenChanged() {
        if Self.staysOpen { stopWatchingOutside() } else if panel != nil { watchOutside() }
    }

    @objc func toggleCollapsed() {
        guard panel != nil else { return }
        if thinBox { manualForm = true; setCollapsed(!collapsed, remember: false); onForm?(collapsed, "manual") } else { setCollapsed(!collapsed) }
    }

    func setCollapsed(_ value: Bool, remember: Bool = true) {
        guard panel != nil, value != collapsed else { return }
        collapsed = value
        if remember { layoutStore.set(value) }
        applyCollapsed()
    }

    @objc private func approveTapped() { endedBy = "used_button"; finish("approve") }
    @objc private func denyTapped() { endedBy = "dismissed_button"; finish("deny") }
    func denyForTest() { denyTapped() }
    func rewriteForTest() { rewriteTapped() }
    func approveForTest() { approveTapped() }

    @objc private func rewriteTapped() {
        guard panel != nil, !applying else { return }
        if rewrite != nil && !truncated { onRewrite?() } else { onReload?() }
    }

    private func finish(_ decision: String) {
        if decision == "approve", historyOpen {
            guard historyIndex < historyItems.count, !applying else { return }
            let t = historyItems[historyIndex].text
            endedBy = "used_history"
            closeHistory()
            onHistoryUse?(t)
            return
        }
        let cb = onDecision
        if decision == "approve" {
            guard !applying, rewrite != nil, !truncated else {
                if rewrite == nil, panel != nil, message == nil { setLine("Still writing \u{2014} your text is unchanged") }
                return
            }
            applying = true
            disableApprove()
            armSecondPressGuard()
            onDecision = nil
            setStatus("Replacing\u{2026}")
            cb?(decision)
            return
        }
        close()
        cb?(decision)
    }

    @objc private func navPrevTapped() { onVersionStep?(-1) }
    @objc private func navNextTapped() { onVersionStep?(1) }

    private func updateNav() {
        let show = navCount > 1 && !historyOpen
        [navPrev, navNext].forEach { $0?.isHidden = !show }
        navLabel?.isHidden = !show
        navLabel?.stringValue = "\(navShown) of \(navCount)"
        navPrev?.isEnabled = navShown > 1
        navNext?.isEnabled = navShown < navCount
    }

    private func updateDiffButton() {
        PopupStyle.setIconOn(diffButton, Self.showDiff)
        diffButton?.toolTip = Self.showDiff ? "Show the clean text" : "Show the difference to your text"
        diffButton?.setAccessibilityLabel(Self.showDiff ? "Show clean text" : "Show difference")
        diffButton?.setAccessibilityValue(Self.showDiff ? "on" : "off")
    }

    @objc func diffTapped() {
        touched = true
        Self.showDiff.toggle()
        updateDiffButton()
        if historyOpen { drawHistory() } else if rewrite != nil { render() }
    }

    @objc func historyTapped() {
        touched = true
        if historyOpen { closeHistory() } else if historyWanted { historyWanted = false } else { historyWanted = true; onHistory?() }
    }
    private(set) var historyWanted = false
    func deliverHistory(_ items: [(title: String, text: String)]) {
        guard historyWanted else { return }
        historyWanted = false
        showHistory(items)
    }

    func showHistory(_ items: [(title: String, text: String)]) {
        guard panel != nil, !applying else { return }
        historyItems = items; historyIndex = 0; historyOpen = true
        if historyKeyIDs.isEmpty {
            historyKeyIDs = [
                HotKeys.shared.register(keyCode: kVK_UpArrow, modifiers: cmdKey | optionKey) { [weak self] in self?.historyStep(-1) },
                HotKeys.shared.register(keyCode: kVK_DownArrow, modifiers: cmdKey | optionKey) { [weak self] in self?.historyStep(1) },
            ]
        }
        PopupStyle.setIconOn(historyButton, true)
        historyButton?.setAccessibilityValue("open")
        buildHistoryRows()
        historyScroll?.isHidden = collapsed
        updateNav()
        drawHistory()
    }

    func historyStep(_ d: Int) {
        guard historyOpen, !historyItems.isEmpty else { return }
        historyIndex = min(max(historyIndex + d, 0), historyItems.count - 1)
        drawHistory()
    }

    func historySelect(_ i: Int) {
        guard historyOpen, historyItems.indices.contains(i) else { return }
        historyIndex = i
        drawHistory()
    }

    @objc private func historyRowTapped(_ b: NSButton) { historySelect(b.tag) }

    private func buildHistoryRows() {
        historyRowButtons.forEach { $0.removeFromSuperview() }; historyRowButtons = []
        guard let rows = historyRows else { return }
        let inner = PopupGeometry.width - PopupStyle.pad * 2
        for (i, it) in historyItems.enumerated() {
            let b = NSButton(title: "", target: self, action: #selector(historyRowTapped(_:)))
            b.tag = i
            b.isBordered = false
            b.alignment = .left
            b.wantsLayer = true
            b.layer?.cornerRadius = 6
            b.lineBreakMode = .byTruncatingTail
            b.translatesAutoresizingMaskIntoConstraints = false
            b.heightAnchor.constraint(equalToConstant: Self.historyRowHeight).isActive = true
            b.widthAnchor.constraint(equalToConstant: inner).isActive = true
            b.setAccessibilityLabel(it.title + ". " + HistoryModel.firstLine(it.text))
            rows.addArrangedSubview(b)
            historyRowButtons.append(b)
        }
        historyHeight?.constant = CGFloat(min(historyItems.count, Self.historyVisibleRows)) * Self.historyRowHeight
        paintHistoryRows()
    }

    private func paintHistoryRows() {
        for (i, b) in historyRowButtons.enumerated() where historyItems.indices.contains(i) {
            let it = historyItems[i], on = i == historyIndex
            let para = NSMutableParagraphStyle(); para.lineBreakMode = .byTruncatingTail
            let t = NSMutableAttributedString(string: "  " + HistoryModel.firstLine(it.text, max: 48),
                                              attributes: [.font: on ? PopupStyle.primaryFont : PopupStyle.buttonFont, .foregroundColor: NSColor.labelColor, .paragraphStyle: para])
            t.append(NSAttributedString(string: "   " + it.title, attributes: [.font: PopupStyle.keyFont, .foregroundColor: PopupStyle.secondaryText, .paragraphStyle: para]))
            b.attributedTitle = t
            b.layer?.backgroundColor = on ? NSColor.controlAccentColor.withAlphaComponent(0.14).cgColor : nil
            b.setAccessibilitySelected(on)
        }
        if historyRowButtons.indices.contains(historyIndex) { historyRowButtons[historyIndex].scrollToVisible(historyRowButtons[historyIndex].bounds) }
    }

    private func drawHistory() {
        guard panel != nil, historyOpen else { return }
        if historyItems.isEmpty {
            historyScroll?.isHidden = true
            textView?.textStorage?.setAttributedString(DiffRenderer.plain("No history yet. Your rewrites will show here."))
            setLine("History")
            setApproveEnabled(false)
        } else {
            let it = historyItems[historyIndex]
            textView?.textStorage?.setAttributedString(DiffRenderer.plain(it.text))
            textView?.setAccessibilityValue(it.title + ". " + it.text)
            setLine("History \(historyIndex + 1) of \(historyItems.count)  \u{00B7}  \u{2325}\u{2318}\u{2191}\u{2193}")
            paintHistoryRows()
            enableApprove()
        }
        relayout()
        textView?.scroll(.zero)
    }

    func closeHistory() {
        guard historyOpen else { return }
        historyKeyIDs.forEach { HotKeys.shared.unregister($0) }; historyKeyIDs = []
        historyOpen = false; historyItems = []; historyIndex = 0
        PopupStyle.setIconOn(historyButton, false)
        historyButton?.setAccessibilityValue("closed")
        historyRowButtons.forEach { $0.removeFromSuperview() }; historyRowButtons = []
        historyScroll?.isHidden = true; historyHeight?.constant = 0
        updateNav()
        guard panel != nil else { return }
        if rewrite != nil { render(); if truncated { disableApprove() } else { enableApprove() } }
        else if let n = listeningWords { disableApprove(); renderListening(words: n) }
        else { disableApprove(); renderRewriting() }
    }

    private var secondPressID: UInt32?
    private(set) var secondPressesSwallowed = 0
    static var secondPressGuardSec = 1.5
    static var terminalGuardMaxSec = 15.0
    var guardUntilActivity = false
    private var guardWatchers: [Any] = []
    private var guardObservers: [NSObjectProtocol] = []

    func userActivity() {
        guard secondPressID != nil, !applying else { return }
        dropSecondPressGuard()
    }
    var secondPressGuarded: Bool { secondPressID != nil }

    private func armSecondPressGuard() {
        guard secondPressID == nil, Self.secondPressGuardSec > 0 else { return }
        secondPressID = HotKeys.shared.register(keyCode: kVK_Return, modifiers: cmdKey) { [weak self] in self?.secondPressesSwallowed += 1 }
    }

    private func endSecondPressGuardSoon() {
        guard let id = secondPressID else { return }
        if guardUntilActivity {
            if let m = NSEvent.addGlobalMonitorForEvents(matching: [.leftMouseDown, .rightMouseDown], handler: { [weak self] _ in self?.userActivity() }) { guardWatchers.append(m) }
            guardObservers.append(NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didActivateApplicationNotification, object: nil, queue: .main) { [weak self] _ in self?.userActivity() })
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + (guardUntilActivity ? Self.terminalGuardMaxSec : Self.secondPressGuardSec)) { [weak self] in
            guard let self, self.secondPressID == id else { return }
            self.dropSecondPressGuard()
        }
    }

    func dropSecondPressGuard() {
        if let id = secondPressID { HotKeys.shared.unregister(id); secondPressID = nil }
        guardWatchers.forEach { NSEvent.removeMonitor($0) }; guardWatchers = []
        guardObservers.forEach { NSWorkspace.shared.notificationCenter.removeObserver($0) }; guardObservers = []
    }

    func close() {
        historyKeyIDs.forEach { HotKeys.shared.unregister($0) }; historyKeyIDs = []; historyOpen = false; historyItems = []
        observers.forEach { NotificationCenter.default.removeObserver($0); NSWorkspace.shared.notificationCenter.removeObserver($0) }
        observers = []
        stopWatchingOutside()
        applying = false
        hotkeyIDs.forEach { HotKeys.shared.unregister($0) }; hotkeyIDs = []
        approveKeyID.map { HotKeys.shared.unregister($0) }; approveKeyID = nil
        endSecondPressGuardSoon()
        reloadKeyID.map { HotKeys.shared.unregister($0) }; reloadKeyID = nil; listeningWords = nil
        flipKeyIDs.forEach { HotKeys.shared.unregister($0) }; flipKeyIDs = []
        disableRewriteAlias()
        rewriteButton = nil; denyButton = nil; versionText = nil
        panel?.orderOut(nil); panel = nil
        thinBox = false; manualForm = false; touched = false
        footerLabel = nil; contextPreview = nil
        pillRow = nil; pillButton = nil; textArea = nil; buttonRow = nil; widthConstraints = []; expandButton = nil; lastFullWidth = 0
        textView = nil; scroll = nil; scrollHeight = nil; statusLabel = nil; approveButton = nil
        previous = nil; streaming = nil
        onDecision = nil
    }

    func snapshot(to path: String) -> Bool {
        guard let v = panelView, let rep = v.bitmapImageRepForCachingDisplay(in: v.bounds) else { return false }
        v.cacheDisplay(in: v.bounds, to: rep)
        guard let png = rep.representation(using: .png, properties: [:]) else { return false }
        return (try? png.write(to: URL(fileURLWithPath: path))) != nil
    }
}

final class MaterialTint: NSView {
    static let lightAlpha: CGFloat = 0.78
    override init(frame: NSRect) { super.init(frame: frame); wantsLayer = true }
    required init?(coder: NSCoder) { super.init(coder: coder); wantsLayer = true }
    override var wantsUpdateLayer: Bool { true }
    override func hitTest(_ point: NSPoint) -> NSView? { nil }
    override func updateLayer() {
        let dark = effectiveAppearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua
        layer?.backgroundColor = dark ? nil : NSColor.white.withAlphaComponent(Self.lightAlpha).cgColor
    }
    override func viewDidChangeEffectiveAppearance() { super.viewDidChangeEffectiveAppearance(); needsDisplay = true }
}

enum PopupStyle {
    static let pad: CGFloat = 16
    static let gap: CGFloat = 8
    static let radius: CGFloat = 14
    static let lineFont = NSFont.systemFont(ofSize: 12)
    static let buttonFont = NSFont.systemFont(ofSize: 12)
    static let primaryFont = NSFont.systemFont(ofSize: 12, weight: .medium)
    static let keyFont = NSFont.systemFont(ofSize: 11)
    static let minWidth: CGFloat = 300
    static let buttonHeight: CGFloat = 24
    static let secondaryAlpha: CGFloat = 0.8
    static var secondaryText: NSColor { NSColor.labelColor.withAlphaComponent(secondaryAlpha) }

    static var primaryFill: NSColor {
        let a = NSColor.controlAccentColor.usingColorSpace(.sRGB) ?? .systemBlue
        var f: CGFloat = 0
        while Contrast.ratio(.white, a.blended(withFraction: f, of: .black) ?? a) < 4.6 && f < 0.6 { f += 0.05 }
        return a.blended(withFraction: f, of: .black) ?? a
    }

    static func title(_ text: String, key: String, color: NSColor, keyColor: NSColor, font: NSFont = buttonFont) -> NSAttributedString {
        let s = NSMutableAttributedString(string: text, attributes: [.font: font, .foregroundColor: color])
        s.append(NSAttributedString(string: "  " + key, attributes: [.font: keyFont, .foregroundColor: keyColor]))
        return s
    }

    static func setIconOn(_ b: NSButton?, _ on: Bool) {
        guard let b else { return }
        b.wantsLayer = true
        b.layer?.cornerRadius = 5
        b.contentTintColor = on ? NSColor.controlAccentColor : secondaryText
        b.layer?.backgroundColor = on ? NSColor.controlAccentColor.withAlphaComponent(0.16).cgColor : nil
    }

    static func iconButton(_ symbol: String, tip: String, label: String, target: AnyObject, action: Selector) -> NSButton {
        let img = NSImage(systemSymbolName: symbol, accessibilityDescription: label)?
            .withSymbolConfiguration(NSImage.SymbolConfiguration(pointSize: 11, weight: .regular)) ?? NSImage()
        let b = NSButton(image: img, target: target, action: action)
        b.isBordered = false
        b.imagePosition = .imageOnly
        b.contentTintColor = secondaryText
        b.toolTip = tip
        b.setAccessibilityLabel(label)
        b.translatesAutoresizingMaskIntoConstraints = false
        b.widthAnchor.constraint(equalToConstant: 20).isActive = true
        b.heightAnchor.constraint(equalToConstant: 18).isActive = true
        return b
    }

    static func quietButton(_ text: String, key: String, target: AnyObject, action: Selector) -> NSButton {
        let b = HoverButton(title: text, target: target, action: action)
        b.isBordered = false
        b.wantsLayer = true
        b.layer?.cornerRadius = 6
        b.attributedTitle = title(text, key: key, color: .labelColor, keyColor: secondaryText)
        b.translatesAutoresizingMaskIntoConstraints = false
        b.heightAnchor.constraint(equalToConstant: buttonHeight).isActive = true
        b.widthAnchor.constraint(greaterThanOrEqualToConstant: b.intrinsicContentSize.width + 16).isActive = true
        return b
    }

    static func primaryButton(_ text: String, key: String, target: AnyObject, action: Selector) -> NSButton {
        let b = quietButton(text, key: key, target: target, action: action)
        (b as? HoverButton)?.hoverFill = false
        setPrimaryTitle(b, text, key: key)
        return b
    }

    static func setPrimaryTitle(_ b: NSButton, _ text: String, key: String) {
        b.attributedTitle = title(text, key: key, color: .white, keyColor: NSColor.white.withAlphaComponent(0.85), font: primaryFont)
        paintPrimary(b, enabled: b.layer?.backgroundColor == primaryFill.cgColor)
    }

    static func paintPrimary(_ b: NSButton, enabled: Bool) {
        if enabled {
            b.layer?.backgroundColor = primaryFill.cgColor
            let t = NSMutableAttributedString(attributedString: b.attributedTitle)
            t.addAttribute(.foregroundColor, value: NSColor.white, range: NSRange(location: 0, length: t.length))
            b.attributedTitle = t
        } else {
            b.layer?.backgroundColor = nil
            let t = NSMutableAttributedString(attributedString: b.attributedTitle)
            t.addAttribute(.foregroundColor, value: secondaryText, range: NSRange(location: 0, length: t.length))
            b.attributedTitle = t
        }
    }
}

final class HoverButton: NSButton {
    var hoverFill = true
    private var area: NSTrackingArea?
    override func updateTrackingAreas() {
        super.updateTrackingAreas()
        if let area { removeTrackingArea(area) }
        let a = NSTrackingArea(rect: bounds, options: [.mouseEnteredAndExited, .activeAlways, .inVisibleRect], owner: self, userInfo: nil)
        addTrackingArea(a); area = a
    }
    override func mouseEntered(with event: NSEvent) { if hoverFill { layer?.backgroundColor = NSColor.labelColor.withAlphaComponent(0.08).cgColor } }
    override func mouseExited(with event: NSEvent) { if hoverFill { layer?.backgroundColor = nil } }
}

enum Contrast {
    static func luminance(_ c: NSColor) -> CGFloat {
        let s = c.usingColorSpace(.sRGB) ?? c
        func ch(_ v: CGFloat) -> CGFloat { v <= 0.03928 ? v / 12.92 : pow((v + 0.055) / 1.055, 2.4) }
        return 0.2126 * ch(s.redComponent) + 0.7152 * ch(s.greenComponent) + 0.0722 * ch(s.blueComponent)
    }

    static func ratio(_ a: NSColor, _ b: NSColor) -> CGFloat {
        let l1 = luminance(a), l2 = luminance(b)
        return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)
    }

    static func over(_ fg: NSColor, alpha: CGFloat, on bg: NSColor) -> NSColor {
        let f = fg.usingColorSpace(.sRGB) ?? fg, g = bg.usingColorSpace(.sRGB) ?? bg
        return NSColor(srgbRed: f.redComponent * alpha + g.redComponent * (1 - alpha), green: f.greenComponent * alpha + g.greenComponent * (1 - alpha),
                       blue: f.blueComponent * alpha + g.blueComponent * (1 - alpha), alpha: 1)
    }
}

final class FlippedView: NSView {
    override var isFlipped: Bool { true }
}
