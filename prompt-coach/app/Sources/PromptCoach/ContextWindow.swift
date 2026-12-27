import AppKit

final class EditKeysTextView: NSTextView {
    override func performKeyEquivalent(with event: NSEvent) -> Bool {
        guard event.type == .keyDown, event.modifierFlags.intersection(.deviceIndependentFlagsMask).subtracting(.shift) == .command,
              let k = event.charactersIgnoringModifiers?.lowercased() else { return super.performKeyEquivalent(with: event) }
        switch k {
        case "v": paste(nil); return true
        case "c": copy(nil); return true
        case "x": cut(nil); return true
        case "a": selectAll(nil); return true
        case "z": if event.modifierFlags.contains(.shift) { undoManager?.redo() } else { undoManager?.undo() }; return true
        default: return super.performKeyEquivalent(with: event)
        }
    }
}

final class ContextWindowController: NSObject, NSWindowDelegate {
    private var window: NSWindow?
    private var textView: EditKeysTextView?
    private var previousApp: NSRunningApplication?

    var onSave: ((String) -> Void)?

    func show(text: String) {
        let front = NSWorkspace.shared.frontmostApplication
        if front?.processIdentifier != ProcessInfo.processInfo.processIdentifier { previousApp = front }
        if window == nil { build() }
        textView?.string = text
        textView?.selectAll(nil)
        NSApp.activate(ignoringOtherApps: true)
        window?.makeKeyAndOrderFront(nil)
        window?.makeFirstResponder(textView)
    }

    private func build() {
        let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 520, height: 300),
                         styleMask: [.titled, .closable, .resizable], backing: .buffered, defer: false)
        w.title = "Prompt Coach \u{2014} Context"
        w.isReleasedWhenClosed = false
        w.level = .floating
        w.delegate = self
        w.center()
        let hint = NSTextField(wrappingLabelWithString: "Paste a few chat lines (for example a Slack thread). The rewriter uses them only to understand your message. They stay until you clear them and are never saved to disk.")
        hint.font = .systemFont(ofSize: 11)
        hint.textColor = .secondaryLabelColor
        let tv = EditKeysTextView(frame: NSRect(x: 0, y: 0, width: 480, height: 180))
        tv.isRichText = false
        tv.allowsUndo = true
        tv.font = .systemFont(ofSize: 13)
        tv.isAutomaticQuoteSubstitutionEnabled = false
        tv.isAutomaticDashSubstitutionEnabled = false
        tv.isVerticallyResizable = true
        tv.autoresizingMask = [.width]
        tv.textContainer?.widthTracksTextView = true
        textView = tv
        let sv = NSScrollView()
        sv.documentView = tv
        sv.hasVerticalScroller = true
        sv.borderType = .bezelBorder
        let clear = NSButton(title: "Clear", target: self, action: #selector(clearTapped))
        clear.bezelStyle = .rounded
        let cancel = NSButton(title: "Cancel", target: self, action: #selector(cancelTapped))
        cancel.bezelStyle = .rounded
        cancel.keyEquivalent = "\u{1b}"
        let save = NSButton(title: "Save", target: self, action: #selector(saveTapped))
        save.bezelStyle = .rounded
        let spacer = NSView()
        spacer.setContentHuggingPriority(.defaultLow, for: .horizontal)
        let buttons = NSStackView(views: [clear, spacer, cancel, save])
        buttons.orientation = .horizontal
        let stack = NSStackView(views: [hint, sv, buttons])
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = 10
        stack.edgeInsets = NSEdgeInsets(top: 14, left: 16, bottom: 14, right: 16)
        stack.translatesAutoresizingMaskIntoConstraints = false
        let content = NSView()
        content.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo: content.leadingAnchor), stack.trailingAnchor.constraint(equalTo: content.trailingAnchor),
            stack.topAnchor.constraint(equalTo: content.topAnchor), stack.bottomAnchor.constraint(equalTo: content.bottomAnchor),
            sv.widthAnchor.constraint(equalTo: stack.widthAnchor, constant: -32), buttons.widthAnchor.constraint(equalTo: sv.widthAnchor),
            hint.widthAnchor.constraint(equalTo: sv.widthAnchor), sv.heightAnchor.constraint(greaterThanOrEqualToConstant: 160),
        ])
        w.contentView = content
        window = w
    }

    @objc private func clearTapped() { textView?.string = "" }
    @objc private func cancelTapped() { finish(save: false) }
    @objc private func saveTapped() { finish(save: true) }
    func windowWillClose(_ notification: Notification) { restoreFocus() }

    private func finish(save: Bool) {
        let text = textView?.string ?? ""
        window?.orderOut(nil)
        restoreFocus()
        if save { onSave?(text) }
    }

    private func restoreFocus() {
        if let app = previousApp, !app.isTerminated { app.activate(options: []) }
        previousApp = nil
    }
}
