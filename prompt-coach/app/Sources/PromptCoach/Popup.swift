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
    private var rewriteKeyID: UInt32?
    private var flipKeyIDs: [UInt32] = []
    private var rewriteButton: NSButton?
    private var prevButton: NSButton?
    private var nextButton: NSButton?
    private var versionLabel: NSTextField?
    private var versionRow: NSStackView?
    private(set) var versionText: String?
    private var textView: NSTextView?
    private var scroll: NSScrollView?
    private var scrollHeight: NSLayoutConstraint?
    private var statusLabel: NSTextField?
    private var approveButton: NSButton?
    private var modeControl: NSSegmentedControl?
    private var observers: [NSObjectProtocol] = []

    private(set) var applying = false
    private var anchor: NSRect?
    private var original = ""
    private var rewrite: String?
    private var truncated = false
    private var clean = false

    var layoutStore = PopupLayoutStore()
    var startCollapsed = false
    private(set) var collapsed = false
    private var message: String?

    private var previous: (original: String, rewrite: String)?

    var onHistory: (() -> Void)?
    private var tabControl: NSSegmentedControl?
    private var headerRow: NSStackView?
    private var pillRow: NSStackView?
    private var pillButton: NSButton?
    private var textArea: NSView?
    private var buttonRow: NSView?
    private var footerLabel: NSTextField?
    private var widthConstraints: [NSLayoutConstraint] = []

    var options = RewriteOptions() { didSet { refreshOptionsUI() } }
    var onSize: ((RewriteSize) -> Void)?
    var onContextPaste: (() -> Void)?
    var onContextEdit: (() -> Void)?
    var onContextClear: (() -> Void)?

    static var contextExpanded = false
    private var optionsRow: NSStackView?
    private var sizeControl: NSSegmentedControl?
    private var contextToggle: NSButton?
    private var contextSection: NSStackView?
    private var contextPreview: NSTextField?
    private var contextClearButton: NSButton?

    var isVisible: Bool { panel != nil }
    var windowNumber: Int? { panel?.windowNumber }
    var panelView: NSView? { panel?.contentView }
    var panelFrame: NSRect? { panel?.frame }
    var scrollView: NSScrollView? { scroll }
    var panelWindow: NSPanel? { panel }

    func show(original: String, near anchor: NSRect?, listeningWords: Int? = nil, onDecision: @escaping (String) -> Void) {
        if panel != nil { restart(original: original, onDecision: onDecision); return }
        applying = false
        previous = nil
        self.onDecision = onDecision
        self.original = original
        self.rewrite = nil
        self.anchor = anchor
        message = nil
        self.listeningWords = listeningWords
        collapsed = layoutStore.initial(startCollapsed: startCollapsed)
        build()
        hotkeyIDs = [
            HotKeys.shared.register(keyCode: BoxPolicy.escKeyCode, modifiers: BoxPolicy.denyModifiers) { [weak self] in self?.finish("deny") },
            HotKeys.shared.register(keyCode: kVK_ANSI_E, modifiers: cmdKey | optionKey) { [weak self] in self?.toggleCollapsed() },
        ]
        if let n = listeningWords { renderListening(words: n) } else { ensureReloadKey(); renderRewriting(words: 0) }
        applyCollapsed()
        panel?.orderFrontRegardless()
        let nc = NotificationCenter.default, wc = NSWorkspace.shared.notificationCenter
        observers = [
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
        rewrite = nil; truncated = false
        disableApprove(); disableRewrite()
        renderRewriting(words: 0)
    }

    func setListening(text: String, words: Int) {
        guard panel != nil else { return }
        keepPrevious()
        original = text; rewrite = nil; truncated = false; listeningWords = words
        if let id = reloadKeyID { HotKeys.shared.unregister(id); reloadKeyID = nil }
        disableApprove(); disableRewrite()
        renderListening(words: words)
    }

    private func ensureReloadKey() {
        guard reloadKeyID == nil else { return }
        reloadKeyID = HotKeys.shared.register(keyCode: kVK_ANSI_R, modifiers: cmdKey) { [weak self] in self?.reloadTapped() }
    }

    private func keepPrevious() { if let rewrite { previous = (original, rewrite) } }

    private func drawBody(_ o: String, _ r: String) {
        let shown = clean ? NSMutableAttributedString(attributedString: DiffRenderer.plain(r))
                          : NSMutableAttributedString(attributedString: DiffRenderer.attributed(original: o, rewrite: r))
        DiffRenderer.markLocked(shown, lockedTexts)
        textView?.textStorage?.setAttributedString(shown)
    }

    private func drawWaitingBody() {
        if let p = previous { drawBody(p.original, p.rewrite) }
        else { textView?.textStorage?.setAttributedString(DiffRenderer.plain(original)) }
        modeControl?.isEnabled = true
    }

    private func renderListening(words: Int) {
        message = nil
        drawWaitingBody()
        statusLabel?.stringValue = "listening\u{2026} \(words) \(words == 1 ? "word" : "words")"
        updatePill()
        relayout()
    }

    func setStale(_ text: String) {
        guard panel != nil else { return }
        disableApprove()
        modeControl?.isEnabled = true
        setStatus(text)
    }

    var readyOriginal: String? { panel != nil && rewrite != nil && !truncated && !applying ? original : nil }

    func unstale() {
        guard panel != nil, rewrite != nil, !truncated else { return }
        message = nil
        render()
        enableApprove(); enableRewrite()
    }

    func clearStatus() {
        guard panel != nil, message != nil else { return }
        message = nil
        if rewrite != nil { render() } else { renderRewriting(words: 0) }
    }

    func setHandler(_ h: @escaping (String) -> Void) { if panel != nil { onDecision = h } }

    func showFailure(_ text: String, retry: Bool, onDecision: @escaping (String) -> Void) {
        guard panel != nil else { return }
        applying = false
        self.onDecision = onDecision
        if retry { enableApprove() } else { disableApprove() }
        if rewrite != nil { enableRewrite() }
        setStatus(text)
    }

    var lockedTexts: [String] = []

    var copyMode = false { didSet { approveButton?.attributedTitle = Self.approveTitle(copyMode) } }
    static func approveTitle(_ copy: Bool) -> NSAttributedString {
        NSAttributedString(string: copy ? "Copy  ⌘↩" : "Approve  ⌘↩", attributes: [
            .font: NSFont.systemFont(ofSize: 13, weight: .semibold), .foregroundColor: NSColor.white])
    }

    private func build() {
        let width = PopupGeometry.width
        let inner = width - 28
        let title = NSSegmentedControl(labels: ["Coach", "History"], trackingMode: .selectOne, target: self, action: #selector(tabChanged))
        title.selectedSegment = 0
        title.controlSize = .small
        title.segmentStyle = .rounded
        title.setWidth(52, forSegment: 0); title.setWidth(56, forSegment: 1)
        title.toolTip = "History of past rewrites"
        title.setContentHuggingPriority(.required, for: .horizontal)
        title.setContentCompressionResistancePriority(.required, for: .horizontal)
        tabControl = title
        let mode = NSSegmentedControl(labels: ["Diff", "Clean"], trackingMode: .selectOne, target: self, action: #selector(modeChanged))
        mode.selectedSegment = clean ? 1 : 0
        mode.controlSize = .small
        mode.segmentStyle = .rounded
        mode.setContentHuggingPriority(.required, for: .horizontal)
        mode.setContentCompressionResistancePriority(.required, for: .horizontal)
        mode.setWidth(52, forSegment: 0); mode.setWidth(52, forSegment: 1)
        modeControl = mode
        let status = NSTextField(labelWithString: "")
        status.font = .systemFont(ofSize: 11)
        status.textColor = NSColor.labelColor.withAlphaComponent(PopupPalette.minAlpha)
        status.alignment = .right
        status.lineBreakMode = .byTruncatingTail
        status.setContentHuggingPriority(.defaultLow, for: .horizontal)
        status.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        statusLabel = status
        let chevronUp = Self.chevron("chevron.up.circle", "Collapse to a pill", self, #selector(toggleCollapsed))
        let header = NSStackView(views: [title, mode, status, chevronUp])
        header.orientation = .horizontal
        header.spacing = 10
        header.distribution = .fill
        header.alignment = .centerY

        let size = NSSegmentedControl(labels: RewriteSize.allCases.map(\.label), trackingMode: .selectOne, target: self, action: #selector(sizeChanged))
        size.controlSize = .small
        size.segmentStyle = .rounded
        for i in 0..<RewriteSize.allCases.count { size.setWidth(56, forSegment: i) }
        size.toolTip = "Rewrite length: Short = clearly shorter, Medium = about the same, Long = fuller"
        size.setContentHuggingPriority(.required, for: .horizontal)
        sizeControl = size
        let ctxToggle = NSButton(title: "", target: self, action: #selector(contextToggled))
        ctxToggle.isBordered = false
        ctxToggle.toolTip = "Chat lines that help the rewriter understand your message (never copied into it)"
        ctxToggle.setContentHuggingPriority(.required, for: .horizontal)
        contextToggle = ctxToggle
        let optSpacer = NSView()
        optSpacer.setContentHuggingPriority(.defaultLow, for: .horizontal)
        let orow = NSStackView(views: [size, optSpacer, ctxToggle])
        orow.orientation = .horizontal
        orow.spacing = 8
        orow.alignment = .centerY
        optionsRow = orow
        let preview = NSTextField(wrappingLabelWithString: "")
        preview.font = .systemFont(ofSize: 11)
        preview.textColor = NSColor.labelColor.withAlphaComponent(PopupPalette.minAlpha)
        preview.maximumNumberOfLines = 3
        preview.lineBreakMode = .byTruncatingTail
        preview.preferredMaxLayoutWidth = inner
        contextPreview = preview
        let paste = NSButton(title: "Paste clipboard", target: self, action: #selector(contextPasteTapped))
        paste.bezelStyle = .rounded; paste.controlSize = .small
        paste.toolTip = "Use the text on the clipboard as context (copy the chat lines first)"
        let edit = NSButton(title: "Edit\u{2026}", target: self, action: #selector(contextEditTapped))
        edit.bezelStyle = .rounded; edit.controlSize = .small
        let clear = NSButton(title: "Clear", target: self, action: #selector(contextClearTapped))
        clear.bezelStyle = .rounded; clear.controlSize = .small
        contextClearButton = clear
        let crow = NSStackView(views: [paste, edit, clear])
        crow.orientation = .horizontal
        crow.spacing = 6
        let csec = NSStackView(views: [preview, crow])
        csec.orientation = .vertical
        csec.alignment = .leading
        csec.spacing = 6
        contextSection = csec

        let tv = NSTextView(frame: NSRect(x: 0, y: 0, width: inner, height: 40))
        tv.isEditable = false
        tv.isSelectable = true
        tv.drawsBackground = false
        tv.textContainerInset = NSSize(width: 0, height: 3)
        tv.textContainer?.widthTracksTextView = false
        tv.textContainer?.containerSize = NSSize(width: inner, height: .greatestFiniteMagnitude)
        tv.isHorizontallyResizable = false
        tv.isVerticallyResizable = true
        tv.autoresizingMask = []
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
        let h = sv.heightAnchor.constraint(equalToConstant: 44)
        h.isActive = true
        scrollHeight = h

        let deny = NSButton(title: "Deny  \u{2325}Esc", target: self, action: #selector(denyTapped))
        deny.bezelStyle = .rounded
        let reload = NSButton(title: "Reload  ⌘R", target: self, action: #selector(reloadTapped))
        reload.bezelStyle = .rounded
        let approve = NSButton(title: "", target: self, action: #selector(approveTapped))

        approve.isBordered = false
        approve.wantsLayer = true
        approve.layer?.backgroundColor = NSColor.controlAccentColor.cgColor
        approve.layer?.cornerRadius = 6
        approve.translatesAutoresizingMaskIntoConstraints = false
        approve.heightAnchor.constraint(equalToConstant: 24).isActive = true
        approve.widthAnchor.constraint(equalToConstant: 116).isActive = true
        approve.alphaValue = 0.4
        approve.attributedTitle = Self.approveTitle(copyMode)
        approve.isEnabled = false
        approveButton = approve
        let rewriteB = NSButton(title: "Rewrite  \u{2325}\u{2318}R", target: self, action: #selector(rewriteTapped))
        rewriteB.bezelStyle = .rounded
        rewriteB.controlSize = .small
        rewriteB.toolTip = "Ask for a new, different version of the same text"
        rewriteB.isEnabled = false
        rewriteButton = rewriteB
        let prev = Self.chevron("chevron.left.circle", "Previous version (\u{2325}\u{2318}\u{2190})", self, #selector(prevTapped))
        let next = Self.chevron("chevron.right.circle", "Next version (\u{2325}\u{2318}\u{2192})", self, #selector(nextTapped))
        prevButton = prev; nextButton = next
        let vl = NSTextField(labelWithString: "")
        vl.font = .systemFont(ofSize: 11, weight: .medium)
        vl.textColor = NSColor.labelColor.withAlphaComponent(PopupPalette.minAlpha)
        versionLabel = vl
        let spacer = NSView()
        spacer.setContentHuggingPriority(.defaultLow, for: .horizontal)
        let vrow = NSStackView(views: [prev, vl, next, spacer, rewriteB])
        vrow.orientation = .horizontal
        vrow.spacing = 6
        vrow.alignment = .centerY
        versionRow = vrow
        for v in [prev, vl, next] { v.isHidden = true }
        let buttons = NSStackView(views: [deny, reload, approve])
        buttons.orientation = .horizontal
        buttons.spacing = 8

        let foot = NSTextField(wrappingLabelWithString: BoxPolicy.footer)
        foot.font = .systemFont(ofSize: 10)
        foot.textColor = NSColor.labelColor.withAlphaComponent(0.7)
        foot.maximumNumberOfLines = 2
        foot.preferredMaxLayoutWidth = inner
        footerLabel = foot

        let pill = NSButton(title: "", target: self, action: #selector(toggleCollapsed))
        pill.isBordered = false
        pill.alignment = .left
        pill.toolTip = "Expand (\u{2325}\u{2318}E)"
        pill.setContentHuggingPriority(.defaultLow, for: .horizontal)
        pillButton = pill
        let chevronDown = Self.chevron("chevron.down.circle", "Expand (\u{2325}\u{2318}E)", self, #selector(toggleCollapsed))
        let pillRow = NSStackView(views: [pill, chevronDown])
        pillRow.orientation = .horizontal
        pillRow.spacing = 6
        pillRow.alignment = .centerY
        self.pillRow = pillRow
        headerRow = header
        textArea = sv
        buttonRow = buttons
        let stack = NSStackView(views: [header, pillRow, orow, csec, sv, vrow, buttons, foot])
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = 10
        stack.edgeInsets = NSEdgeInsets(top: 12, left: 14, bottom: 12, right: 14)
        for v in [header, buttons] { v.translatesAutoresizingMaskIntoConstraints = false }
        let wh = header.widthAnchor.constraint(equalToConstant: inner)
        let ws = sv.widthAnchor.constraint(equalToConstant: inner)
        let wp = pillRow.widthAnchor.constraint(equalToConstant: inner)
        pillRow.translatesAutoresizingMaskIntoConstraints = false
        let wf = foot.widthAnchor.constraint(equalToConstant: inner)
        foot.translatesAutoresizingMaskIntoConstraints = false
        vrow.translatesAutoresizingMaskIntoConstraints = false
        let wv = vrow.widthAnchor.constraint(equalToConstant: inner)
        orow.translatesAutoresizingMaskIntoConstraints = false
        csec.translatesAutoresizingMaskIntoConstraints = false
        let wo = orow.widthAnchor.constraint(equalToConstant: inner)
        let wc = csec.widthAnchor.constraint(equalToConstant: inner)
        widthConstraints = [wh, ws, wp, wf, wv, wo, wc]
        NSLayoutConstraint.activate(widthConstraints)
        buttons.trailingAnchor.constraint(equalTo: header.trailingAnchor).isActive = true

        let fx = NSVisualEffectView()
        let fxWidth = fx.widthAnchor.constraint(equalToConstant: width)
        fx.material = .popover
        fx.blendingMode = .behindWindow
        fx.state = .active
        fx.wantsLayer = true
        fx.layer?.cornerRadius = 14
        fx.layer?.cornerCurve = .continuous
        fx.layer?.masksToBounds = true
        fx.layer?.borderWidth = 0.5
        fx.layer?.borderColor = NSColor.separatorColor.cgColor
        stack.translatesAutoresizingMaskIntoConstraints = false
        fx.addSubview(stack)
        NSLayoutConstraint.activate([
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
        panel = p
        refreshOptionsUI()
    }

    private func refreshOptionsUI() {
        guard panel != nil else { return }
        sizeControl?.selectedSegment = RewriteSize.allCases.firstIndex(of: options.size) ?? 1
        let n = options.contextLines
        let arrow = Self.contextExpanded ? "\u{25BE}" : "\u{25B8}"
        let label = n == 0 ? "Context: none \(arrow)" : "Context: \(n) \(n == 1 ? "line" : "lines") \(arrow)"
        contextToggle?.attributedTitle = NSAttributedString(string: label, attributes: [
            .font: NSFont.systemFont(ofSize: 11.5, weight: n == 0 ? .regular : .semibold),
            .foregroundColor: n == 0 ? NSColor.secondaryLabelColor : NSColor.controlAccentColor])
        contextPreview?.stringValue = n == 0 ? "Copy a few chat lines, then press Paste clipboard. Used only to understand your message." : options.trimmedContext
        contextClearButton?.isEnabled = n > 0
        contextSection?.isHidden = collapsed || !Self.contextExpanded
        relayout()
    }

    private func enableApprove() {
        guard approveKeyID == nil else { return }
        approveKeyID = HotKeys.shared.register(keyCode: kVK_Return, modifiers: cmdKey) { [weak self] in self?.finish("approve") }
        approveButton?.isEnabled = true
        approveButton?.alphaValue = 1
    }

    private func enableRewrite() {
        rewriteButton?.isEnabled = true
        guard rewriteKeyID == nil else { return }
        rewriteKeyID = HotKeys.shared.register(keyCode: kVK_ANSI_R, modifiers: cmdKey | optionKey) { [weak self] in self?.rewriteTapped() }
    }

    private func disableRewrite() {
        rewriteButton?.isEnabled = false
        if let id = rewriteKeyID { HotKeys.shared.unregister(id); rewriteKeyID = nil }
    }

    func setVersions(label: String?, shown: Int, count: Int) {
        guard panel != nil else { return }
        versionText = label
        versionLabel?.stringValue = label ?? ""
        for v in [prevButton, versionLabel, nextButton] as [NSView?] { v?.isHidden = label == nil }
        prevButton?.isEnabled = shown > 1
        nextButton?.isEnabled = shown < count
        if label != nil, flipKeyIDs.isEmpty {
            flipKeyIDs = [
                HotKeys.shared.register(keyCode: kVK_LeftArrow, modifiers: cmdKey | optionKey) { [weak self] in self?.onVersionStep?(-1) },
                HotKeys.shared.register(keyCode: kVK_RightArrow, modifiers: cmdKey | optionKey) { [weak self] in self?.onVersionStep?(1) },
            ]
        } else if label == nil {
            flipKeyIDs.forEach { HotKeys.shared.unregister($0) }; flipKeyIDs = []
        }
        relayout()
    }

    private func disableApprove() {
        if let id = approveKeyID { HotKeys.shared.unregister(id); approveKeyID = nil }
        approveButton?.isEnabled = false
        approveButton?.alphaValue = 0.4
    }

    private func renderRewriting(words: Int) {
        message = nil
        drawWaitingBody()
        statusLabel?.stringValue = words > 0 ? "rewriting\u{2026} \(words) words" : "rewriting\u{2026}"
        updatePill()
        relayout()
    }

    private func render() {
        guard let rewrite else { return }
        message = nil
        modeControl?.isEnabled = true
        let st = DiffModel.stats(DiffModel.segments(original: original, rewrite: rewrite))
        previous = (original, rewrite)
        drawBody(original, rewrite)
        statusLabel?.stringValue = truncated ? "cut by the length limit: Approve is off"
            : st.isIdentical ? "no change" : "\u{2212}\(st.removedWords)  +\(st.addedWords) words"
        updatePill()
        relayout()
    }

    private func relayout() {
        guard let panel, let tv = textView, let lm = tv.layoutManager, let tc = tv.textContainer, let fx = panel.contentView else { return }
        let screens = Self.screens()
        if collapsed {
            fx.layoutSubtreeIfNeeded()
            let size = fx.fittingSize
            panel.setFrame(PopupGeometry.frame(size: size, anchor: anchor, mouse: NSEvent.mouseLocation, screens: screens), display: true)
            return
        }
        let frameForIndex = { PopupGeometry.screenIndex(anchor: self.anchor, mouse: NSEvent.mouseLocation, screens: screens) }
        let inner = PopupGeometry.width - 28
        tc.containerSize = NSSize(width: inner, height: .greatestFiniteMagnitude)
        lm.ensureLayout(for: tc)
        _ = lm.glyphRange(for: tc)
        let content = lm.usedRect(for: tc).height + 6
        let maxText = screens.isEmpty ? PopupGeometry.maxHeight : PopupGeometry.maxTextHeight(screen: screens[frameForIndex()])
        scrollHeight?.constant = PopupGeometry.textHeight(content: content, maximum: maxText)
        if ProcessInfo.processInfo.environment["COACH_DEBUG_POPUP"] != nil { NSLog("popup content=\(content) max=\(maxText) chars=\(tv.string.count) glyphs=\(lm.numberOfGlyphs) used=\(lm.usedRect(for: tc))") }
        tv.frame = NSRect(x: 0, y: 0, width: inner, height: content)
        fx.layoutSubtreeIfNeeded()
        let size = fx.fittingSize
        panel.setFrame(PopupGeometry.frame(size: size, anchor: anchor, mouse: NSEvent.mouseLocation, screens: screens), display: true)
        tv.scroll(.zero)
    }

    static func screens() -> [ScreenInfo] { NSScreen.screens.map { ScreenInfo(frame: $0.frame, visibleFrame: $0.visibleFrame) } }

    func update(_ partial: String) {
        guard panel != nil, rewrite == nil, listeningWords == nil else { return }
        let n = partial.split(whereSeparator: { $0.isWhitespace }).count
        statusLabel?.stringValue = "rewriting\u{2026} \(n) words"
    }

    func complete(_ text: String, truncated: Bool = false) {
        guard panel != nil else { return }
        listeningWords = nil; ensureReloadKey()
        rewrite = text; self.truncated = truncated
        render()
        if truncated { disableApprove() } else { enableApprove() }
        enableRewrite()
    }

    func setStatus(_ text: String) { message = text; statusLabel?.stringValue = text; updatePill(); if collapsed { relayout() } }

    private func updatePill() {
        guard let pillButton else { return }
        var removed = 0, added = 0, identical = false
        if let rewrite {
            let st = DiffModel.stats(DiffModel.segments(original: original, rewrite: rewrite))
            removed = st.removedWords; added = st.addedWords; identical = st.isIdentical
        }
        let t = PopupLayoutStore.pillText(rewriting: rewrite == nil, removed: removed, added: added, identical: identical,
                                          message: truncated ? "cut by the length limit" : message, listeningWords: listeningWords)
        pillButton.attributedTitle = NSAttributedString(string: t, attributes: [
            .font: NSFont.systemFont(ofSize: 12.5, weight: .medium), .foregroundColor: NSColor.labelColor])
    }

    private func applyCollapsed() {
        guard panel != nil else { return }
        updatePill()
        headerRow?.isHidden = collapsed
        textArea?.isHidden = collapsed
        buttonRow?.isHidden = collapsed
        versionRow?.isHidden = collapsed
        optionsRow?.isHidden = collapsed
        contextSection?.isHidden = collapsed || !Self.contextExpanded
        footerLabel?.isHidden = collapsed
        pillRow?.isHidden = !collapsed
        let inner = (collapsed ? PopupGeometry.pillWidth : PopupGeometry.width) - 28
        let outer = collapsed ? PopupGeometry.pillWidth : PopupGeometry.width
        for (i, c) in widthConstraints.enumerated() { c.constant = i == widthConstraints.count - 1 ? outer : inner }
        (panel?.contentView?.subviews.first as? NSStackView)?.edgeInsets = collapsed
            ? NSEdgeInsets(top: 7, left: 14, bottom: 7, right: 10) : NSEdgeInsets(top: 12, left: 14, bottom: 12, right: 14)
        panel?.contentView?.layer?.cornerRadius = collapsed ? 15 : 14
        relayout()
    }

    @objc func toggleCollapsed() { setCollapsed(!collapsed) }

    func setCollapsed(_ value: Bool, remember: Bool = true) {
        guard panel != nil, value != collapsed else { return }
        collapsed = value
        if remember { layoutStore.set(value) }
        applyCollapsed()
    }

    static func chevron(_ symbol: String, _ tip: String, _ target: AnyObject, _ action: Selector) -> NSButton {
        let b = NSButton(title: "", target: target, action: action)
        b.image = NSImage(systemSymbolName: symbol, accessibilityDescription: tip)
        b.isBordered = false
        b.contentTintColor = .secondaryLabelColor
        b.toolTip = tip
        b.setContentHuggingPriority(.required, for: .horizontal)
        return b
    }

    @objc private func modeChanged() {
        clean = modeControl?.selectedSegment == 1
        if rewrite != nil { let m = message; render(); if let m { setStatus(m) } }
        else if let p = previous { drawBody(p.original, p.rewrite); relayout() }
    }
    @objc private func tabChanged() {
        guard tabControl?.selectedSegment == 1 else { return }
        tabControl?.selectedSegment = 0
        onHistory?()
    }
    @objc private func sizeChanged() {
        guard let i = sizeControl?.selectedSegment, i >= 0, i < RewriteSize.allCases.count else { return }
        let s = RewriteSize.allCases[i]
        guard s != options.size else { return }
        onSize?(s)
    }
    @objc private func contextToggled() { Self.contextExpanded.toggle(); refreshOptionsUI() }
    @objc private func contextPasteTapped() { onContextPaste?() }
    @objc private func contextEditTapped() { onContextEdit?() }
    @objc private func contextClearTapped() { onContextClear?() }
    @objc private func approveTapped() { finish("approve") }
    @objc private func denyTapped() { finish("deny") }
    func denyForTest() { denyTapped() }
    @objc private func reloadTapped() { onReload?() }
    @objc private func rewriteTapped() { guard rewrite != nil, !applying else { return }; onRewrite?() }
    @objc private func prevTapped() { onVersionStep?(-1) }
    @objc private func nextTapped() { onVersionStep?(1) }

    private func finish(_ decision: String) {
        let cb = onDecision
        if decision == "approve" {
            guard !applying, rewrite != nil else { return }
            applying = true
            disableApprove(); disableRewrite()
            onDecision = nil
            setStatus("replacing\u{2026}")
            cb?(decision)
            return
        }
        close()
        cb?(decision)
    }

    func close() {
        observers.forEach { NotificationCenter.default.removeObserver($0); NSWorkspace.shared.notificationCenter.removeObserver($0) }
        observers = []
        applying = false
        hotkeyIDs.forEach { HotKeys.shared.unregister($0) }; hotkeyIDs = []
        approveKeyID.map { HotKeys.shared.unregister($0) }; approveKeyID = nil
        reloadKeyID.map { HotKeys.shared.unregister($0) }; reloadKeyID = nil; listeningWords = nil
        rewriteKeyID.map { HotKeys.shared.unregister($0) }; rewriteKeyID = nil
        flipKeyIDs.forEach { HotKeys.shared.unregister($0) }; flipKeyIDs = []
        optionsRow = nil; sizeControl = nil; contextToggle = nil; contextSection = nil; contextPreview = nil; contextClearButton = nil
        rewriteButton = nil; prevButton = nil; nextButton = nil; versionLabel = nil; versionRow = nil; versionText = nil
        panel?.orderOut(nil); panel = nil
        headerRow = nil; pillRow = nil; pillButton = nil; textArea = nil; buttonRow = nil; footerLabel = nil; widthConstraints = []
        textView = nil; scroll = nil; scrollHeight = nil; statusLabel = nil; approveButton = nil; modeControl = nil; tabControl = nil
        previous = nil
        onDecision = nil
    }

    func snapshot(to path: String) -> Bool {
        guard let v = panelView, let rep = v.bitmapImageRepForCachingDisplay(in: v.bounds) else { return false }
        v.cacheDisplay(in: v.bounds, to: rep)
        guard let png = rep.representation(using: .png, properties: [:]) else { return false }
        return (try? png.write(to: URL(fileURLWithPath: path))) != nil
    }
}
