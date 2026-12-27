import AppKit
import CoachCore
import Carbon.HIToolbox

enum BoxTest {
    static func run() {
        DispatchQueue.main.async {
            var fails = 0
            func check(_ name: String, _ ok: Bool) { print((ok ? "ok   " : "FAIL ") + name); if !ok { fails += 1 } }
            func spin(_ s: TimeInterval) { RunLoop.main.run(until: Date().addingTimeInterval(s)) }
            let popup = PopupController(); popup.autoHide = false
            let keepDiff = PopupController.showDiff; PopupController.showDiff = false
            PopupController.secondPressGuardSec = 0
            popup.layoutStore = PopupLayoutStore(path: NSTemporaryDirectory() + "pc-box-test-\(getpid()).json")
            var decisions: [String] = []
            var reloads = 0
            var rewritesEarly = 0
            popup.onReload = { reloads += 1 }
            let anchorRect = NSScreen.main.map { NSRect(x: $0.frame.midX - 200, y: $0.frame.midY, width: 400, height: 20) }; let anchor = anchorRect.map { FieldAnchor(field: $0) }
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
            check("Cmd+R with a ready rewrite asks for a new version, box stays", { let r = rewritesEarly; popup.onRewrite = { rewritesEarly += 1 }; let f = hk.fire(keyCode: kVK_ANSI_R, modifiers: cmdKey); return f && rewritesEarly == r + 1 && reloads == before && popup.isVisible }())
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
            check("Rewrite keys: Cmd+R, and the old Option+Cmd+R still works", hk.combos.values.contains { $0.keyCode == kVK_ANSI_R && $0.modifiers == (cmdKey | optionKey) }
                  && hk.combos.values.contains { $0.keyCode == kVK_ANSI_R && $0.modifiers == cmdKey })
            check("Option+Cmd+R fires Rewrite", { let r = rewrites; _ = hk.fire(keyCode: kVK_ANSI_R, modifiers: cmdKey | optionKey); let ok = rewrites == r + 1; rewrites = r; return ok }())
            for _ in 0..<5 { _ = hk.fire(keyCode: kVK_ANSI_R, modifiers: cmdKey) }
            check("Cmd+R pressed 5 times fast: 5 rewrite requests, box stays", rewrites == 5 && popup.isVisible)
            for _ in 0..<5 { popup.rewriteForTest() }
            check("Rewrite button pressed 5 times: 5 rewrite requests", rewrites == 10 && popup.isVisible)
            check("no flip keys with one version", !hk.combos.values.contains { $0.keyCode == kVK_LeftArrow || $0.keyCode == kVK_RightArrow })
            popup.clearStatus()
            popup.setVersions(label: "version 2/3", shown: 2, count: 3)
            check("version shown in the state line", popup.versionText == "version 2/3" && popup.statusText.contains("Version 2/3"))
            check("flip keys are Option+Cmd+Left/Right (plain arrows are never taken)",
                  hk.combos.values.filter { $0.keyCode == kVK_LeftArrow || $0.keyCode == kVK_RightArrow }.allSatisfy { $0.modifiers == (cmdKey | optionKey) }
                  && hk.combos.values.contains { $0.keyCode == kVK_LeftArrow } && hk.combos.values.contains { $0.keyCode == kVK_RightArrow })
            _ = hk.fire(keyCode: kVK_LeftArrow, modifiers: cmdKey | optionKey); _ = hk.fire(keyCode: kVK_RightArrow, modifiers: cmdKey | optionKey)
            check("arrows report -1 and +1", steps == [-1, 1])
            popup.setRewriting()
            let rb = reloads
            check("while writing: Cmd+R re-runs (reload), never dropped", hk.fire(keyCode: kVK_ANSI_R, modifiers: cmdKey) && reloads == rb + 1 && rewrites == 10)
            popup.approveForTest()
            check("while writing: Use it does nothing and says so, text unchanged", popup.isVisible && !popup.applying && popup.statusText.contains("unchanged"))
            PopupController.forgetPlaces(); let prevPlace = PopupController.placement; PopupController.placement = .anchored; popup.setAnchor(nil); popup.setAnchor(anchor)
            let topBefore = popup.panelFrame?.maxY ?? 0
            popup.update("Hello wor")
            check("while writing: words appear as they arrive", popup.bodyText == "Hello wor")
            popup.update(String(repeating: "Hello world again and again. ", count: 12))
            let pf = popup.panelFrame ?? .zero
            check("anchored: box never covers the field (0%)", anchorRect.map { PopupGeometry.covered(pf, $0) == 0 } ?? false)
            check("anchored: box sits below the field and its top edge stays put while words arrive" + (popup.placedSide == .below && abs(pf.maxY - topBefore) < 0.5 ? "" : " [side \(popup.placedSide?.rawValue ?? "-") frame \(pf) top before \(topBefore) anchor \(anchorRect ?? .zero) screens \(NSScreen.screens.map { $0.frame })]"), popup.placedSide == .below && abs(pf.maxY - topBefore) < 0.5)
            check("anchored: box stays inside the visible screen", NSScreen.screens.contains { $0.visibleFrame.insetBy(dx: -1, dy: -1).contains(pf) })
            PopupController.placement = prevPlace
            popup.complete("hello world, this is a test, v3")
            check("rewrite back: Cmd+R asks for a new version again", { let r = rewrites; _ = hk.fire(keyCode: kVK_ANSI_R, modifiers: cmdKey); return rewrites == r + 1 }())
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
            check("listening: word count updates in the box", popup.panelView.map { Self.texts(in: $0).contains("Listening\u{2026} 4 words") } ?? false)
            popup.setCollapsed(true, remember: false)
            check("listening collapsed: pill says listening", popup.panelView.map { Self.texts(in: $0).contains { $0.contains("Listening") } } ?? false)
            popup.setRewriting()
            check("rewriting collapsed: pill says rewriting", popup.panelView.map { Self.texts(in: $0).contains { $0.contains("Writing") } } ?? false)
            check("rewriting: Cmd+R is registered", hk.combos.values.contains { $0.keyCode == kVK_ANSI_R && $0.modifiers == cmdKey })
            popup.complete("Hello world, this is a test.")
            check("ready collapsed: pill says ready", popup.panelView.map { Self.texts(in: $0).contains { $0.contains("Ready") } } ?? false)
            popup.setListening(text: "helo wrold this is a tset again", words: 7)
            check("typing again: back to listening, Cmd+R and Cmd+Return freed, box stays", popup.isVisible
                  && !hk.combos.values.contains { $0.keyCode == kVK_ANSI_R || $0.keyCode == kVK_Return })
            popup.denyForTest()
            check("listening: Deny button closes, no key left", !popup.isVisible && decisions == ["deny"] && hk.combos.isEmpty)

            decisions = []
            open(); popup.complete("hello world, this is a test")
            func body() -> String { popup.panelView.flatMap { Self.find(NSTextView.self, in: $0) }?.string ?? "" }
            func minAlpha() -> Double {
                guard let tv = popup.panelView.flatMap({ Self.find(NSTextView.self, in: $0) }), let st = tv.textStorage, st.length > 0 else { return 0 }
                var lo = 1.0
                st.enumerateAttribute(.foregroundColor, in: NSRange(location: 0, length: st.length)) { v, _, _ in
                    if let c = (v as? NSColor)?.usingColorSpace(.sRGB) { lo = min(lo, Double(c.alphaComponent)) }
                }
                return lo
            }
            check("ready: clean rewrite shown", body() == "hello world, this is a test")
            check("3 actions at the bottom + 3 quiet icons on top (diff, history, collapse); version arrows only with 2+ versions [\(Self.controls(in: popup.panelView!).count) controls]", Self.controls(in: popup.panelView!).count == (popup.navVisible ? 8 : 6))
            popup.setVersions(label: nil, shown: 1, count: 1)
            let oneHidden = !popup.navVisible && Self.controls(in: popup.panelView!).count == 6
            popup.setVersions(label: "version 2/3", shown: 2, count: 3)
            check("versions: hidden with one, \"2 of 3\" with arrows when there are more", oneHidden && popup.navVisible && Self.controls(in: popup.panelView!).count == 8)
            popup.setVersions(label: nil, shown: 1, count: 1)
            check("VoiceOver labels on the three buttons", popup.buttons.map { $0.accessibilityLabel() ?? "" }.allSatisfy { !$0.isEmpty } && popup.buttons.count == 3)
            let diffStart = PopupController.showDiff
            let cleanBody = body()
            popup.diffTapped()
            check("diff: one press switches to the difference and is remembered", PopupController.showDiff != diffStart && UserDefaults.standard.bool(forKey: "boxShowDiff") == PopupController.showDiff && body() != cleanBody)
            for _ in 0..<9 { popup.diffTapped() }
            check("diff: 10 fast presses end where they started, box stays", PopupController.showDiff == diffStart && popup.isVisible && body() == cleanBody)
            var used: [String] = []
            popup.onHistoryUse = { used.append($0) }
            popup.onHistory = {}
            popup.historyTapped(); popup.historyTapped()
            popup.deliverHistory([(title: "late", text: "late")])
            check("History pressed twice while loading: stays closed", !popup.historyListVisible && !popup.historyWanted)
            popup.historyTapped(); popup.deliverHistory([(title: "a", text: "one")])
            check("History pressed once: list opens when loaded", popup.historyListVisible)
            popup.historyTapped()
            popup.onHistory = nil
            popup.showHistory([])
            check("history empty: says so, Use it off, box stays", popup.historyOpen && popup.bodyText.hasPrefix("No history") && !popup.approveReady)
            popup.historyTapped()
            check("history button again closes it and the rewrite is back", !popup.historyOpen && body() == cleanBody && popup.approveReady)
            let long = String(repeating: "a very long earlier prompt with many words ", count: 120)
            popup.showHistory([(title: "This text \u{00B7} version 1", text: "first"), (title: "10:02 \u{00B7} Slack", text: long), (title: "09:00 \u{00B7} Orca", text: "third")])
            check("history: a list of 3 rows is shown, plain Up/Down are never taken", popup.historyListVisible && popup.historyRowCount == 3 && !hk.fire(keyCode: kVK_DownArrow, modifiers: 0) && !hk.fire(keyCode: kVK_UpArrow, modifiers: 0))
            _ = hk.fire(keyCode: kVK_DownArrow, modifiers: cmdKey | optionKey); _ = hk.fire(keyCode: kVK_DownArrow, modifiers: cmdKey | optionKey); _ = hk.fire(keyCode: kVK_DownArrow, modifiers: cmdKey | optionKey)
            check("history: Option+Cmd+Down moves, stops at the end", popup.historyIndex == 2)
            popup.historySelect(0)
            check("history: a click on a row selects it", popup.historyIndex == 0 && popup.bodyText == "first")
            _ = hk.fire(keyCode: kVK_DownArrow, modifiers: cmdKey | optionKey)
            check("history: very long entry shown in full, box inside the screen", popup.bodyText == long && (popup.panelFrame.map { f in NSScreen.screens.contains { $0.visibleFrame.insetBy(dx: -1, dy: -1).contains(f) } } ?? false))
            check("history: Cmd+Return is live", popup.approveReady)
            popup.approveForTest()
            check("history: Use it hands the chosen text over once and closes history", used == [long] && !popup.historyOpen)
            check("history closed: its keys are freed and the list is gone", !hk.fire(keyCode: kVK_DownArrow, modifiers: cmdKey | optionKey) && !popup.historyListVisible)
            popup.complete("hello world, this is a test")
            check("each shortcut appears once", ["\u{2318}\u{21A9}", "\u{2318}R", "\u{2325}\u{238B}"].allSatisfy { k in popup.buttons.filter { $0.attributedTitle.string.contains(k) }.count == 1 })
            check("primary label contrast at least 4.5:1", Contrast.ratio(.white, PopupStyle.primaryFill) >= 4.5)
            for appearance in [NSAppearance.Name.aqua, .darkAqua] {
                NSAppearance(named: appearance)!.performAsCurrentDrawingAppearance {
                    let fg = NSColor.labelColor.usingColorSpace(.sRGB)!
                    let backs: [CGFloat] = appearance == .aqua ? [0.93, 199.0 / 255, 187.0 / 255] : [0.16, 75.0 / 255, 86.0 / 255]
                    let worst = backs.map { b -> CGFloat in let bg = NSColor(white: b, alpha: 1); return Contrast.ratio(Contrast.over(fg, alpha: PopupStyle.secondaryAlpha, on: bg), bg) }.min() ?? 0
                    check("\(appearance.rawValue): state line, key hints and not-ready Use it at least 4.5:1 on panel and button backgrounds (worst \(String(format: "%.2f", worst)))", worst >= 4.5)
                }
            }
            popup.setRewriting()
            check("rewriting: Use it is hidden until there is something new to use; Dismiss and Rewrite stay [\(Self.controls(in: popup.panelView!).count)]", !popup.approveReady && popup.buttons.filter { !$0.isHidden }.count == 2 && Self.controls(in: popup.panelView!).count == (popup.navVisible ? 7 : 5))
            check("rewriting: the last rewrite stays on screen", body().contains("hello world") || body().contains("test"))
            check("rewriting: Use it is off", !hk.combos.values.contains { $0.keyCode == kVK_Return })
            check("rewriting: text alpha at least 80%", minAlpha() >= 0.8)
            popup.setStale(BoxIssue.fieldChanged.text)
            check("field changed: state line says so, text readable",
                  (popup.panelView.map { Self.texts(in: $0).contains(BoxIssue.fieldChanged.text) } ?? false) && minAlpha() >= 0.8)
            popup.setListening(text: "helo wrold this is a new tset", words: 7)
            check("listening after a rewrite: text kept, Use it off", body().contains("test") && !hk.combos.values.contains { $0.keyCode == kVK_Return })
            popup.complete("Hello world, this is a new test.")
            check("finished rewrite of the current text: Use it key is live again", hk.combos.values.contains { $0.keyCode == kVK_Return && $0.modifiers == cmdKey })
            popup.setStale(BoxIssue.serverOffline.text)
            check("PC offline: one line says the text is unchanged", popup.statusText.contains("unchanged"))
            popup.denyForTest()
            check("stale checks: Dismiss closes, no key left", !popup.isVisible && hk.combos.isEmpty)
            open()
            for _ in 0..<3 { popup.denyForTest() }
            check("Dismiss pressed 3 times fast: closes once, no crash", !popup.isVisible && hk.combos.isEmpty)
            decisions = []
            open(); popup.complete("hello")
            popup.approveForTest(); popup.approveForTest(); _ = hk.fire(keyCode: kVK_Return, modifiers: cmdKey)
            check("Use it pressed 3 times fast: one approve", decisions == ["approve"])
            popup.close()
            PopupController.secondPressGuardSec = 1.5
            decisions = []; open(); popup.complete("hello")
            popup.approveForTest()
            check("while the write runs: a second Cmd+Return is swallowed, never passed to the app", popup.secondPressGuarded && hk.fire(keyCode: kVK_Return, modifiers: cmdKey) && popup.secondPressesSwallowed == 1 && decisions == ["approve"])
            popup.close()
            check("after the write: the guard stays for a moment", popup.secondPressGuarded && hk.fire(keyCode: kVK_Return, modifiers: cmdKey) && popup.secondPressesSwallowed == 2)
            PopupController.secondPressGuardSec = 0
            popup.dropSecondPressGuard()
            check("second-press guard ends: no key left", hk.combos.isEmpty)
            PopupController.secondPressGuardSec = 1.5
            decisions = []; open(); popup.complete("hello"); popup.guardUntilActivity = true
            popup.approveForTest(); popup.close()
            check("terminal: guard holds after the write until other input", popup.secondPressGuarded && hk.fire(keyCode: kVK_Return, modifiers: cmdKey))
            popup.userActivity()
            check("terminal: any other key ends the guard, Cmd+Return is free again", !popup.secondPressGuarded && hk.combos.isEmpty)
            decisions = []; open(); popup.complete("hello"); popup.approveForTest(); popup.close()
            open(); popup.complete("second rewrite")
            check("terminal: a new box takes Cmd+Return for its own rewrite", !popup.secondPressGuarded && hk.fire(keyCode: kVK_Return, modifiers: cmdKey) && decisions.last == "approve")
            popup.close(); popup.dropSecondPressGuard(); popup.guardUntilActivity = false
            PopupController.secondPressGuardSec = 0
            open(); popup.complete(String(repeating: "word ", count: 3000))
            check("very long text: box stays inside the screen and scrolls", (popup.panelFrame?.height ?? 9999) <= (NSScreen.main?.visibleFrame.height ?? 0))
            popup.denyForTest()
            popup.show(original: "", near: anchor) { decisions.append($0) }
            popup.complete("")
            check("empty text: no crash", popup.isVisible)
            popup.denyForTest()
            decisions = []; open(); popup.complete("hello world")
            popup.hideForLater()
            check("click outside, scroll or app change: box goes away as no decision (timeout), never a write", !popup.isVisible && decisions == ["timeout"])
            decisions = []; open(); popup.complete("hello world"); popup.approveForTest(); popup.hideForLater()
            check("hide never interrupts a running write", popup.isVisible && decisions == ["approve"])
            popup.close()
            let keep = (PopupController.showFooter, PopupController.showContextPreview, PopupController.staysOpen)
            PopupController.showFooter = false; PopupController.showContextPreview = false; PopupController.staysOpen = false
            popup.autoHide = true
            decisions = []; open(); popup.complete("hello world")
            check("extras off by default: no footer, no context preview, box watches outside clicks",
                  !popup.footerVisible && !popup.contextPreviewVisible && popup.watchingOutside)
            let calmH = popup.panelFrame?.height ?? 0
            popup.close()
            PopupController.showFooter = true; PopupController.showContextPreview = true; PopupController.staysOpen = true
            popup.contextText = "Anna: can you send the report\nMe: yes after lunch"
            decisions = []; open(); popup.complete("hello world")
            check("extras on: footer and context preview shown, box taller", popup.footerVisible && popup.contextPreviewVisible && (popup.panelFrame?.height ?? 0) > calmH)
            check("box stays open: no outside watcher", !popup.watchingOutside)
            popup.toggleCollapsed()
            check("extras hidden while collapsed", !popup.footerVisible && !popup.contextPreviewVisible)
            popup.toggleCollapsed()
            PopupController.staysOpen = false; popup.staysOpenChanged()
            check("stays-open turned off while open: outside watcher back", popup.watchingOutside)
            popup.close()
            popup.contextText = ""
            popup.autoHide = false
            (PopupController.showFooter, PopupController.showContextPreview, PopupController.staysOpen) = keep

            var forms: [String] = []
            popup.onForm = { thin, why in forms.append((thin ? "thin:" : "full:") + why) }
            func nearEdge(_ f: NSRect?) -> CGFloat {
                guard let f, let a = anchorRect else { return -1 }
                return f.midY > a.midY ? f.minY : f.maxY
            }
            func thinOpen(_ text: String = "helo wrold this is a tset") {
                decisions = []; forms = []
                popup.formOverride = true
                popup.show(original: text, near: anchor, listeningWords: 6) { decisions.append($0) }
            }
            let pointerWasInside = { () -> Bool in popup.pointerInside }
            thinOpen()
            check("thin: 7 s box opens as the thin line", popup.isVisible && popup.collapsed && popup.thinBox)
            popup.complete("Hello world, this is a test.")
            let thinFrame = popup.panelFrame
            check("thin: Cmd+Return works on the thin line with a ready rewrite", hk.combos.values.contains { $0.keyCode == kVK_Return && $0.modifiers == cmdKey })
            check("thin: never covers the field", anchorRect.map { !(thinFrame ?? .zero).intersects($0) } ?? false)
            check("thin: pause opens the full rewrite", popup.autoForm(thin: false, why: "idle") && !popup.collapsed && forms == ["full:idle"])
            spin(0.3)
            let fullFrame = popup.panelFrame
            check("thin/full: same anchor edge (\(nearEdge(thinFrame)) vs \(nearEdge(fullFrame)))", abs(nearEdge(thinFrame) - nearEdge(fullFrame)) <= 1)
            check("thin line only as wide as its content and never wider than the full box (\(Int(thinFrame?.width ?? 0)) <= \(Int(fullFrame?.width ?? 0)))",
                  (thinFrame?.width ?? 999) <= (fullFrame?.width ?? 0) + 0.5 && (thinFrame?.width ?? 999) < PopupGeometry.pillWidth)
            check("opening grows, never shrinks", (fullFrame?.width ?? 0) >= (thinFrame?.width ?? 999) && (fullFrame?.height ?? 0) > (thinFrame?.height ?? 999))
            check("full: never covers the field", anchorRect.map { !(fullFrame ?? .zero).intersects($0) } ?? false)
            popup.pointerCheck = true
            if NSMouseInRect(NSEvent.mouseLocation, fullFrame ?? .zero, false) { check("full + pointer over the box: does not shrink", !popup.autoForm(thin: true, why: "typing") && !popup.collapsed) }
            popup.pointerCheck = false
            check("full: typing goes back to the thin line", popup.autoForm(thin: true, why: "typing") && popup.collapsed)
            spin(0.3)
            check("thin again: frame back at the thin size and place", abs((popup.panelFrame?.height ?? 0) - (thinFrame?.height ?? 0)) <= 1 && abs(nearEdge(popup.panelFrame) - nearEdge(thinFrame)) <= 1)
            check("thin: same form asked twice changes nothing", !popup.autoForm(thin: true, why: "typing") && forms.count == 2)
            popup.autoForm(thin: false, why: "idle"); popup.diffTapped()
            check("full + Diff touched: does not shrink", !popup.autoForm(thin: true, why: "typing") && !popup.collapsed)
            popup.diffTapped(); popup.close()
            thinOpen(); popup.complete("Hello world, this is a test."); popup.autoForm(thin: false, why: "idle")
            popup.showHistory([(title: "a", text: "one"), (title: "b", text: "two")])
            check("full + History open: does not shrink", !popup.autoForm(thin: true, why: "typing") && !popup.collapsed)
            popup.close()
            let rememberedBefore = popup.layoutStore.initial(startCollapsed: false)
            thinOpen(); popup.complete("Hello world, this is a test.")
            popup.toggleCollapsed()
            check("manual expand holds: pause and typing no longer change the form", !popup.collapsed && !popup.autoForm(thin: true, why: "typing") && !popup.collapsed && forms == ["full:manual"])
            popup.toggleCollapsed()
            check("manual collapse holds", popup.collapsed && !popup.autoForm(thin: false, why: "idle") && popup.collapsed)
            check("manual choice in a thin box is not remembered for the next box", popup.layoutStore.initial(startCollapsed: false) == rememberedBefore)
            popup.close()
            thinOpen(); popup.complete("Hello world, this is a test."); popup.expandByHotkey()
            check("hotkey on a thin box: full at once and it holds", !popup.collapsed && !popup.autoForm(thin: true, why: "typing") && forms == ["full:hotkey"])
            popup.close()
            popup.layoutStore.set(true)
            popup.forceFull = true; decisions = []; open()
            check("hotkey box opens full even when collapse was remembered", popup.isVisible && !popup.collapsed && !popup.thinBox)
            popup.close(); popup.layoutStore.set(false)
            thinOpen("ok go"); popup.complete("OK, go.")
            let tinyThin = popup.panelFrame ?? .zero
            popup.autoForm(thin: false, why: "idle"); spin(0.3)
            let tinyFull = popup.panelFrame ?? .zero
            check("very short text: thin line still not wider than its full box (\(Int(tinyThin.width)) <= \(Int(tinyFull.width)))", tinyThin.width <= tinyFull.width + 0.5)
            popup.close()
            thinOpen(String(repeating: "word ", count: 400)); popup.complete(String(repeating: "Word ", count: 3000)); popup.autoForm(thin: false, why: "idle"); spin(0.3)
            check("thin box, long text: full stays inside the screen", (popup.panelFrame?.height ?? 9999) <= (NSScreen.main?.visibleFrame.height ?? 0))
            popup.autoForm(thin: true, why: "typing"); spin(0.3)
            check("thin box, long text: thin line is one line high", (popup.panelFrame?.height ?? 999) < 60)
            popup.close()
            if NSScreen.screens.count > 1 {
                let s2 = NSScreen.screens[1].frame
                let a2 = FieldAnchor(field: NSRect(x: s2.midX - 200, y: s2.midY, width: 400, height: 20))
                PopupController.forgetPlaces()
                decisions = []; popup.formOverride = true
                popup.show(original: "helo wrold this is a tset", near: a2, listeningWords: 6) { decisions.append($0) }
                popup.complete("Hello world, this is a test.")
                let t2 = popup.panelFrame ?? .zero
                popup.autoForm(thin: false, why: "idle"); spin(0.3)
                let f2 = popup.panelFrame ?? .zero
                check("second display: thin not wider than full", t2.width <= f2.width + 0.5)
                check("second display: thin and full both on that display (\(t2) \(f2) in \(s2))", s2.contains(t2) && s2.contains(f2))
                popup.close()
            } else {
                print("skip second display: one screen")
            }
            popup.onForm = nil; popup.pointerCheck = true; _ = pointerWasInside

            PopupController.showDiff = keepDiff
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
    static func controls(in v: NSView) -> [NSControl] {
        var out: [NSControl] = []
        if v.isHidden { return [] }
        if let c = v as? NSControl, !(c is NSTextField) { out.append(c) }
        for sv in v.subviews { out += controls(in: sv) }
        return out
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
