import AppKit
import CoachCore
import Carbon.HIToolbox

enum BoxTest {
    static func run() {
        DispatchQueue.main.async {
            var fails = 0
            func check(_ name: String, _ ok: Bool) { print((ok ? "ok   " : "FAIL ") + name); if !ok { fails += 1 } }
            func spin(_ s: TimeInterval) { RunLoop.main.run(until: Date().addingTimeInterval(s)) }
            let popup = PopupController()
            popup.layoutStore = PopupLayoutStore(path: NSTemporaryDirectory() + "pc-box-test-\(getpid()).json")
            var decisions: [String] = []
            var reloads = 0
            popup.onReload = { reloads += 1 }
            let anchor = NSScreen.main.map { NSRect(x: $0.frame.midX - 200, y: $0.frame.midY, width: 400, height: 20) }
            let hk = HotKeys.shared
            func open() { popup.show(original: "helo wrold this is a tset", near: anchor) { decisions.append($0) } }

            check("no box before show; no global keys registered", !popup.isVisible && hk.combos.isEmpty)
            open()
            check("box visible after show", popup.isVisible)
            check("Cmd+Return NOT registered while rewriting (cannot steal it)", !hk.combos.values.contains { $0.keyCode == kVK_Return })
            popup.complete("hello world, this is a test")
            check("Cmd+Return registered once the rewrite is ready", hk.combos.values.contains { $0.keyCode == kVK_Return && $0.modifiers == cmdKey })
            check("Deny key is Option+Esc", hk.combos.values.contains { $0.keyCode == kVK_Escape && $0.modifiers == optionKey })
            check("plain Esc is NOT a global hotkey", !hk.combos.values.contains { $0.keyCode == kVK_Escape && $0.modifiers == 0 })
            check("plain Esc press does nothing", !hk.fire(keyCode: kVK_Escape, modifiers: 0) && popup.isVisible && decisions.isEmpty)
            let win = popup.windowNumber

            spin(2.0)
            check("timeout path: still open after 2 s idle (no timer exists)", popup.isVisible)
            popup.setStale(BoxIssue.targetNotFocused.text)
            check("focus change / field lost focus: box stays", popup.isVisible)
            popup.setStale(BoxIssue.fieldChanged.text)
            check("field changed / submit / typing / paste: box stays", popup.isVisible)
            popup.setStale(BoxIssue.serverOffline.text)
            check("server error: box stays", popup.isVisible)
            popup.setHandler { _ in }
            popup.setStale(BoxIssue.noChange.text)
            check("no-change result / locked change: box stays", popup.isVisible)
            popup.setStale(BoxIssue.paused.text)
            check("pause / off / exclude / pause file: box stays", popup.isVisible)
            NSWorkspace.shared.notificationCenter.post(name: NSWorkspace.didWakeNotification, object: nil)
            NSWorkspace.shared.notificationCenter.post(name: NSWorkspace.screensDidWakeNotification, object: nil)
            NotificationCenter.default.post(name: NSApplication.didChangeScreenParametersNotification, object: nil)
            spin(0.3)
            check("sleep/wake and screen change: box stays", popup.isVisible)
            popup.setCollapsed(true, remember: false)
            check("collapse: pill, box stays", popup.isVisible && popup.collapsed)
            hk.fire(keyCode: kVK_ANSI_E, modifiers: cmdKey | optionKey)
            check("Option+Cmd+E expands, box stays", popup.isVisible && !popup.collapsed)
            popup.setCollapsed(true, remember: false)
            popup.clearStatus()
            check("status cleared, box stays", popup.isVisible)

            let before = reloads
            check("Cmd+R fires reload, box stays", hk.fire(keyCode: kVK_ANSI_R, modifiers: cmdKey) && reloads == before + 1 && popup.isVisible)
            open()
            check("re-trigger refreshes in place: same window, never a second box", popup.isVisible && popup.windowNumber == win)
            popup.complete("hello world, this is a test")

            popup.setStale(BoxIssue.caretMoved.text)
            check("caret moved: Approve key off", !hk.combos.values.contains { $0.keyCode == kVK_Return })
            check("caret moved: the box still knows the ready original", popup.readyOriginal == "helo wrold this is a tset")
            popup.unstale()
            check("unstale: Approve key back, box stays", popup.isVisible && hk.combos.values.contains { $0.keyCode == kVK_Return && $0.modifiers == cmdKey })
            check("Cmd+Return after unstale approves", { let n = decisions.count; let fired = hk.fire(keyCode: kVK_Return, modifiers: cmdKey); return fired && decisions.count == n + 1 && decisions.last == "approve" }())
            if !popup.isVisible { open(); popup.complete("hello world, this is a test") }

            popup.showFailure(BoxIssue.targetNotFocused.text, retry: true) { decisions.append($0) }
            check("failed Approve (target not focused): box stays, Approve key live",
                  popup.isVisible && hk.combos.values.contains { $0.keyCode == kVK_Return })

            var rewrites = 0, steps: [Int] = []
            popup.onRewrite = { rewrites += 1 }
            popup.onVersionStep = { steps.append($0) }
            check("Rewrite key is Option+Cmd+R, not Cmd+R (Reload stays on Cmd+R)",
                  hk.combos.values.contains { $0.keyCode == kVK_ANSI_R && $0.modifiers == (cmdKey | optionKey) }
                  && hk.combos.values.contains { $0.keyCode == kVK_ANSI_R && $0.modifiers == cmdKey })
            check("Option+Cmd+R fires Rewrite, box stays", hk.fire(keyCode: kVK_ANSI_R, modifiers: cmdKey | optionKey) && rewrites == 1 && popup.isVisible)
            check("Cmd+R still only reloads", { let b = reloads; _ = hk.fire(keyCode: kVK_ANSI_R, modifiers: cmdKey); return reloads == b + 1 && rewrites == 1 }())
            check("no flip keys with one version", !hk.combos.values.contains { $0.keyCode == kVK_LeftArrow || $0.keyCode == kVK_RightArrow })
            popup.setVersions(label: "version 2/3", shown: 2, count: 3)
            check("version label shown", popup.versionText == "version 2/3")
            check("flip keys are Option+Cmd+Left/Right (plain arrows are never taken)",
                  hk.combos.values.filter { $0.keyCode == kVK_LeftArrow || $0.keyCode == kVK_RightArrow }.allSatisfy { $0.modifiers == (cmdKey | optionKey) }
                  && hk.combos.values.contains { $0.keyCode == kVK_LeftArrow } && hk.combos.values.contains { $0.keyCode == kVK_RightArrow })
            _ = hk.fire(keyCode: kVK_LeftArrow, modifiers: cmdKey | optionKey); _ = hk.fire(keyCode: kVK_RightArrow, modifiers: cmdKey | optionKey)
            check("arrows report -1 and +1", steps == [-1, 1])
            popup.setRewriting()
            check("while a new version is written: Rewrite key is off", !hk.combos.values.contains { $0.keyCode == kVK_ANSI_R && $0.modifiers == (cmdKey | optionKey) })
            popup.complete("hello world, this is a test, v3")
            check("Rewrite key is back after the new version", hk.combos.values.contains { $0.keyCode == kVK_ANSI_R && $0.modifiers == (cmdKey | optionKey) })
            popup.setVersions(label: nil, shown: 1, count: 1)
            check("back to one version: flip keys freed", !hk.combos.values.contains { $0.keyCode == kVK_LeftArrow || $0.keyCode == kVK_RightArrow })
            popup.setVersions(label: "version 2/2", shown: 2, count: 2)

            decisions = []
            check("Approve key runs the handler", hk.fire(keyCode: kVK_Return, modifiers: cmdKey) && decisions == ["approve"])
            check("Approve: box stays while the replace runs", popup.isVisible && popup.applying)
            check("Approve: Cmd+Return released while replacing", !hk.combos.values.contains { $0.keyCode == kVK_Return })
            popup.close()
            check("replace done: close() closes the box and frees every key (incl. Rewrite and flip keys)", !popup.isVisible && hk.combos.isEmpty)

            decisions = []
            open(); popup.complete("hello world, this is a test")
            check("Option+Esc closes the box (Deny)", hk.fire(keyCode: kVK_Escape, modifiers: optionKey) && !popup.isVisible && decisions == ["deny"])
            check("after Deny no global key is left", hk.combos.isEmpty)
            decisions = []
            open(); popup.complete("hello world, this is a test")
            popup.denyForTest()
            check("Deny button closes the box", !popup.isVisible && decisions == ["deny"] && hk.combos.isEmpty)

            decisions = []; popup.layoutStore = PopupLayoutStore(path: NSTemporaryDirectory() + "pc-box-test2-\(getpid()).json")
            popup.show(original: "helo wrold", near: anchor, listeningWords: 2) { decisions.append($0) }
            check("listening: box visible at once", popup.isVisible)
            check("listening: panel is non-activating and cannot become key", popup.panelWindow.map { ($0.styleMask.contains(.nonactivatingPanel)) && !$0.canBecomeKey } ?? false)
            check("listening: Cmd+R and Cmd+Return are NOT global (no key stolen from the field)", !hk.combos.values.contains { $0.keyCode == kVK_ANSI_R || $0.keyCode == kVK_Return })
            check("listening: Option+Esc (Deny) is registered", hk.combos.values.contains { $0.keyCode == kVK_Escape && $0.modifiers == optionKey })
            popup.setListening(text: "helo wrold this is", words: 4)
            check("listening: word count updates in the box", popup.panelView.map { Self.texts(in: $0).contains("listening\u{2026} 4 words") } ?? false)
            popup.setCollapsed(true, remember: false)
            check("listening collapsed: pill says listening", popup.panelView.map { Self.texts(in: $0).contains { $0.contains("listening") } } ?? false)
            popup.setRewriting()
            check("rewriting collapsed: pill says rewriting", popup.panelView.map { Self.texts(in: $0).contains { $0.contains("rewriting") } } ?? false)
            check("rewriting: Cmd+R is registered", hk.combos.values.contains { $0.keyCode == kVK_ANSI_R && $0.modifiers == cmdKey })
            popup.complete("Hello world, this is a test.")
            check("ready collapsed: pill says ready", popup.panelView.map { Self.texts(in: $0).contains { $0.contains("ready") } } ?? false)
            popup.setListening(text: "helo wrold this is a tset again", words: 7)
            check("typing again: back to listening, Cmd+R and Cmd+Return freed, box stays", popup.isVisible
                  && !hk.combos.values.contains { $0.keyCode == kVK_ANSI_R || $0.keyCode == kVK_Return })
            popup.denyForTest()
            check("listening: Deny button closes, no key left", !popup.isVisible && decisions == ["deny"] && hk.combos.isEmpty)

            decisions = []
            open(); popup.complete("hello world, this is a test")
            func body() -> String { popup.panelView.flatMap { Self.find(NSTextView.self, in: $0) }?.string ?? "" }
            func toggleOn() -> Bool { popup.panelView.flatMap { Self.segmented(in: $0, labels: ["Diff", "Clean"]) }?.isEnabled ?? false }
            func minAlpha() -> Double {
                guard let tv = popup.panelView.flatMap({ Self.find(NSTextView.self, in: $0) }), let st = tv.textStorage, st.length > 0 else { return 0 }
                var lo = 1.0
                st.enumerateAttribute(.foregroundColor, in: NSRange(location: 0, length: st.length)) { v, _, _ in
                    if let c = (v as? NSColor)?.usingColorSpace(.sRGB) { lo = min(lo, Double(c.alphaComponent)) }
                }
                return lo
            }
            check("ready: diff shown, Diff/Clean on", body().contains("hello") && toggleOn())
            popup.setRewriting()
            check("rewriting: the last diff stays on screen", body().contains("hello world") || body().contains("test"))
            check("rewriting: Diff/Clean stays on, Approve is off", toggleOn() && !hk.combos.values.contains { $0.keyCode == kVK_Return })
            check("rewriting: text alpha at least 80%", minAlpha() >= 0.8)
            popup.setStale(BoxIssue.fieldChanged.text)
            check("field changed: Diff/Clean on, status says rewriting soon, text readable",
                  toggleOn() && (popup.panelView.map { Self.texts(in: $0).contains(BoxIssue.fieldChanged.text) } ?? false) && minAlpha() >= 0.8)
            popup.setListening(text: "helo wrold this is a new tset", words: 7)
            check("listening after a diff: diff kept, Diff/Clean on, Approve off", body().contains("test") && toggleOn() && !hk.combos.values.contains { $0.keyCode == kVK_Return })
            popup.complete("Hello world, this is a new test.")
            check("finished rewrite of the current text: Approve key is live again", hk.combos.values.contains { $0.keyCode == kVK_Return && $0.modifiers == cmdKey })
            var history = 0
            popup.onHistory = { history += 1 }
            check("History tab exists in the header", popup.panelView.flatMap { Self.segmented(in: $0, labels: ["Coach", "History"]) } != nil)
            if let tab = popup.panelView.flatMap({ Self.segmented(in: $0, labels: ["Coach", "History"]) }) {
                tab.selectedSegment = 1; _ = tab.sendAction(tab.action, to: tab.target)
                check("History tab opens the history window and snaps back to Coach", history == 1 && tab.selectedSegment == 0 && popup.isVisible)
            }
            popup.denyForTest()
            check("stale checks: Deny closes, no key left", !popup.isVisible && hk.combos.isEmpty)

            print(fails == 0 ? "BOX PASS" : "BOX FAIL (\(fails))")
            exit(fails == 0 ? 0 : 1)
        }
        NSApplication.shared.run()
    }

    static func find<T: NSView>(_ t: T.Type, in v: NSView) -> T? {
        if let x = v as? T { return x }
        for sv in v.subviews { if let x = find(t, in: sv) { return x } }
        return nil
    }
    static func segmented(in v: NSView, labels: [String]) -> NSSegmentedControl? {
        if let c = v as? NSSegmentedControl, c.segmentCount == labels.count, (0..<c.segmentCount).map({ c.label(forSegment: $0) ?? "" }) == labels { return c }
        for sv in v.subviews { if let x = segmented(in: sv, labels: labels) { return x } }
        return nil
    }

    static func texts(in v: NSView) -> [String] {
        var out: [String] = []
        if let t = v as? NSTextField { out.append(t.stringValue) }
        if let b = v as? NSButton { out.append(b.attributedTitle.string); out.append(b.title) }
        for sv in v.subviews where !sv.isHidden { out += texts(in: sv) }
        return out
    }
}
