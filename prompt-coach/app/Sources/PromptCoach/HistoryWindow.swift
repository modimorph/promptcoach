import AppKit
import CoachCore

final class HistoryWindowController: NSObject, NSTableViewDataSource, NSTableViewDelegate, NSSearchFieldDelegate, NSWindowDelegate {
    private var window: NSWindow?
    private var table: NSTableView!
    private var search: NSSearchField!
    private var preview: NSTextView!
    private var copyButton: NSButton!
    private var countLabel: NSTextField!
    private var all: [HistoryEntry] = []
    private(set) var rows: [HistoryEntry] = []
    private let eventsPath: String
    private let queue = DispatchQueue(label: "PromptCoach.history", qos: .userInitiated)

    init(eventsPath: String) { self.eventsPath = eventsPath }

    var isVisible: Bool { window?.isVisible ?? false }
    var windowRef: NSWindow? { window }

    func show(activate: Bool = true, reload doReload: Bool = true) {
        if window == nil { build() }
        if doReload { reload() }
        if activate { NSApp.activate(ignoringOtherApps: true); window?.makeKeyAndOrderFront(nil) }
        else { window?.orderFront(nil) }
    }

    func reload(then done: (() -> Void)? = nil) {
        let path = eventsPath
        queue.async { [weak self] in
            let entries = HistoryModel.entries(from: EventLog(path: path).readAll())
            DispatchQueue.main.async { self?.set(entries); done?() }
        }
    }

    func set(_ entries: [HistoryEntry]) {
        all = entries
        applyFilter()
    }

    private func applyFilter() {
        rows = HistoryModel.filter(all, query: search?.stringValue ?? "")
        table?.reloadData()
        countLabel?.stringValue = rows.count == all.count ? "\(all.count) rewrites" : "\(rows.count) of \(all.count)"
        if !rows.isEmpty { table?.selectRowIndexes([0], byExtendingSelection: false) }
        showSelected()
    }

    private func build() {
        let w = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 760, height: 520),
                         styleMask: [.titled, .closable, .resizable, .miniaturizable], backing: .buffered, defer: false)
        w.title = "Prompt Coach \u{2014} History"
        w.isReleasedWhenClosed = false
        w.delegate = self
        w.center()
        let search = NSSearchField()
        search.placeholderString = "Search the rewrites"
        search.delegate = self
        search.translatesAutoresizingMaskIntoConstraints = false
        self.search = search
        let count = NSTextField(labelWithString: "")
        count.font = .systemFont(ofSize: 11); count.textColor = .secondaryLabelColor
        countLabel = count

        let t = NSTableView()
        t.dataSource = self; t.delegate = self
        t.allowsMultipleSelection = false
        t.rowHeight = 22
        for (id, title, width) in [("time", "Time", 100.0), ("app", "App", 90.0), ("line", "First line", 420.0), ("out", "Result", 100.0)] {
            let c = NSTableColumn(identifier: NSUserInterfaceItemIdentifier(id)); c.title = title; c.width = width
            if id == "line" { c.resizingMask = .autoresizingMask }
            t.addTableColumn(c)
        }
        table = t
        let ts = NSScrollView(); ts.documentView = t; ts.hasVerticalScroller = true; ts.borderType = .bezelBorder
        ts.translatesAutoresizingMaskIntoConstraints = false

        let pv = NSTextView()
        pv.isEditable = false; pv.isSelectable = true; pv.font = .systemFont(ofSize: 14)
        pv.textContainerInset = NSSize(width: 6, height: 6)
        pv.isVerticallyResizable = true; pv.isHorizontallyResizable = false
        pv.autoresizingMask = [.width]
        pv.textContainer?.widthTracksTextView = true
        preview = pv
        let ps = NSScrollView(); ps.documentView = pv; ps.hasVerticalScroller = true; ps.borderType = .bezelBorder
        ps.translatesAutoresizingMaskIntoConstraints = false
        let copy = NSButton(title: "Copy", target: self, action: #selector(copyTapped))
        copy.bezelStyle = .rounded; copy.isEnabled = false
        copyButton = copy
        let top = NSStackView(views: [search, count]); top.orientation = .horizontal; top.spacing = 10
        let bottom = NSStackView(views: [NSView(), copy]); bottom.orientation = .horizontal
        let stack = NSStackView(views: [top, ts, ps, bottom])
        stack.orientation = .vertical; stack.alignment = .leading; stack.spacing = 8
        stack.edgeInsets = NSEdgeInsets(top: 12, left: 12, bottom: 12, right: 12)
        stack.translatesAutoresizingMaskIntoConstraints = false
        let cv = NSView(); cv.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo: cv.leadingAnchor), stack.trailingAnchor.constraint(equalTo: cv.trailingAnchor),
            stack.topAnchor.constraint(equalTo: cv.topAnchor), stack.bottomAnchor.constraint(equalTo: cv.bottomAnchor),
            top.widthAnchor.constraint(equalTo: stack.widthAnchor, constant: -24),
            ts.widthAnchor.constraint(equalTo: stack.widthAnchor, constant: -24),
            ps.widthAnchor.constraint(equalTo: stack.widthAnchor, constant: -24),
            bottom.widthAnchor.constraint(equalTo: stack.widthAnchor, constant: -24),
            ts.heightAnchor.constraint(greaterThanOrEqualToConstant: 180),
            ps.heightAnchor.constraint(greaterThanOrEqualToConstant: 120),
        ])
        w.contentView = cv
        window = w
    }

    func numberOfRows(in tableView: NSTableView) -> Int { rows.count }

    func tableView(_ tableView: NSTableView, viewFor tableColumn: NSTableColumn?, row: Int) -> NSView? {
        guard let id = tableColumn?.identifier.rawValue, row < rows.count else { return nil }
        let r = rows[row]
        let text: String
        switch id {
        case "time": text = HistoryModel.timeText(r.date)
        case "app": text = r.app
        case "line": text = r.firstLine
        default: text = r.outcome.label
        }
        let cell = NSTextField(labelWithString: text)
        cell.lineBreakMode = .byTruncatingTail
        cell.textColor = id == "out" && r.outcome == .denied ? .systemRed : id == "out" && r.outcome == .approved ? .systemGreen : .labelColor
        return cell
    }

    func tableViewSelectionDidChange(_ notification: Notification) { showSelected() }

    var selectedEntry: HistoryEntry? { let i = table?.selectedRow ?? -1; return i >= 0 && i < rows.count ? rows[i] : nil }

    private func showSelected() {
        guard preview != nil else { return }
        if let e = selectedEntry {
            preview.string = e.clean; copyButton.isEnabled = true
        } else { preview.string = ""; copyButton.isEnabled = false }
    }

    func controlTextDidChange(_ obj: Notification) { applyFilter() }

    @objc func copyTapped() {
        guard let e = selectedEntry else { return }
        let pb = NSPasteboard.general
        pb.clearContents(); pb.setString(e.clean, forType: .string)
    }

    func setQuery(_ q: String) { search?.stringValue = q; applyFilter() }
}

enum HistoryTest {
    static func run(args: [String]) {
        DispatchQueue.main.async {
            var fails = 0
            func check(_ n: String, _ ok: Bool) { print((ok ? "ok   " : "FAIL ") + n); if !ok { fails += 1 } }
            let path = NSTemporaryDirectory() + "pc-history-test-\(getpid()).jsonl"
            try? FileManager.default.removeItem(atPath: path)
            let log = EventLog(path: path)
            func add(_ id: String, _ ts: String, _ dec: String, _ orig: String, _ rw: String, app: String, spans: [LoggedSpan]? = nil) {
                var e = CoachEvent(id: id, source: "typed", app: app, original: orig, rewrite: rw, decision: dec, finalText: dec == "approve" ? rw : orig,
                                   latencyMs: 5, modelVersion: "m")
                e.ts = ts; e.spans = spans; try? log.append(e)
            }
            add("1", "2026-11-19T09:00:00.000+03:00", "approve", "helo", "Hello team, please review the plan.", app: "com.apple.mail")
            add("2", "2026-11-20T10:00:00.000+03:00", "deny", "wnat fix", "I want to fix the login page.\nThen ship it.", app: "com.tinyspeck.slackmacgap")
            add("3", "2026-11-20T11:00:00.000+03:00", "approve", "see HIDDEN-PASTE-42 pls", "See HIDDEN-PASTE-42 please.", app: "com.apple.Terminal",
                spans: [LoggedSpan(kind: "typed", start: 0, end: 4), LoggedSpan(kind: "pasted", start: 4, end: 19), LoggedSpan(kind: "typed", start: 19, end: 23)])
            let w = HistoryWindowController(eventsPath: path)
            w.show(activate: false, reload: false)
            w.set(HistoryModel.entries(from: log.readAll()))
            check("window visible, 3 rows, newest first", w.isVisible && w.rows.map(\.id) == ["3", "2", "1"])
            check("first row selected: preview holds its clean text, pasted text masked",
                  w.selectedEntry?.id == "3" && !(w.selectedEntry?.clean.contains("HIDDEN-PASTE-42") ?? true) && w.selectedEntry?.clean.contains(HistoryModel.maskedPaste) == true)
            w.setQuery("login")
            check("search narrows to the matching rewrite", w.rows.map(\.id) == ["2"] && w.selectedEntry?.id == "2")
            let oldClip = NSPasteboard.general.string(forType: .string)
            w.copyTapped()
            let copied = NSPasteboard.general.string(forType: .string)
            if let o = oldClip { NSPasteboard.general.clearContents(); NSPasteboard.general.setString(o, forType: .string) }
            check("Copy puts the clean version on the clipboard", copied == "I want to fix the login page.\nThen ship it.")
            w.setQuery("")
            check("empty search shows all again", w.rows.count == 3)
            if let i = args.firstIndex(of: "--shot"), i + 1 < args.count, let v = w.windowRef?.contentView,
               let rep = v.bitmapImageRepForCachingDisplay(in: v.bounds) {
                v.cacheDisplay(in: v.bounds, to: rep)
                try? rep.representation(using: .png, properties: [:])?.write(to: URL(fileURLWithPath: args[i + 1]))
                print("shot: \(args[i + 1])")
            }
            try? FileManager.default.removeItem(atPath: path)
            print(fails == 0 ? "HISTORY PASS" : "HISTORY FAIL (\(fails))")
            exit(fails == 0 ? 0 : 1)
        }
        NSApplication.shared.run()
    }
}
