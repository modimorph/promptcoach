import AppKit
import CoachCore

enum PopupShot {
    static let sample = "helo wrold, im wanna ask abt teh login thing. i dont know wich page r u using, pls check it tomorow. "
        + "the button cant be clicked alot of times and it break stuf. wnat to fix it before friday. "
        + "thx for you help, i recieve the old email yesterday. can u also look at the mobile layout. "
        + "i think the thing is slow on phone. dont change the colors. pls send me the plan, im free tomorow. "
        + "also tell me if the thing abt payments is ready."

    static func run(args: [String], config: CoachConfig) {
        guard let i = args.firstIndex(of: "--popup-shot"), i + 1 < args.count else { exit(2) }
        let out = args[i + 1]
        var cfg = config
        if let u = args.firstIndex(of: "--url"), u + 1 < args.count { cfg.serverURL = args[u + 1] }
        let scrollTest = args.contains("--scroll-test")
        let custom = args.firstIndex(of: "--text").flatMap { $0 + 1 < args.count ? args[$0 + 1] : nil }
        let text = custom ?? (scrollTest ? Array(repeating: sample, count: 8).joined(separator: " ") : sample)
        if let k = args.firstIndex(of: "--appearance"), k + 1 < args.count {
            NSApp.appearance = NSAppearance(named: args[k + 1] == "dark" ? .darkAqua : .aqua)
        }
        let state = args.firstIndex(of: "--state").flatMap { $0 + 1 < args.count ? args[$0 + 1] : nil } ?? "done"
        let frontBefore = NSWorkspace.shared.frontmostApplication?.bundleIdentifier
        let popup = PopupController(); popup.autoHide = false
        popup.layoutStore = PopupLayoutStore(path: NSTemporaryDirectory() + "pc-shot-popup-\(getpid()).json")
        popup.startCollapsed = args.contains("--collapsed")
        let rewriter = FailoverRewriter(config: cfg)
        rewriter.onRoute = { name, ok in print("popup-shot: endpoint \(name) \(ok ? "answered" : "failed, next")") }
        let anchorRect = NSScreen.main.map { NSRect(x: $0.frame.midX - 200, y: $0.frame.midY, width: 400, height: 20) }
        let scene = args.firstIndex(of: "--scene").flatMap { $0 + 1 < args.count ? Scene(kind: args[$0 + 1]) : nil }
        if scene != nil { PopupController.placement = .anchored }
        let anchor = scene?.anchor ?? anchorRect.map { FieldAnchor(field: $0) }
        if state == "listening" { popup.show(original: text, near: anchor, listeningWords: text.split(separator: " ").count) { _ in } }
        else { popup.show(original: text, near: anchor) { _ in } }
        if ["listening", "waiting", "offline", "error", "writing"].contains(state) {
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) {
                if state == "offline" { popup.setStale(BoxIssue.serverOffline.text) }
                if state == "error" { popup.setStale(BoxIssue.badOutput.text) }
                if state == "writing" { popup.update(String(text.prefix(text.count / 2)).replacingOccurrences(of: "helo wrold", with: "Hello world")) }
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) { let ok = popup.snapshot(to: out); print(ok ? "popup-shot: wrote \(out)" : "popup-shot: FAILED"); exit(ok ? 0 : 4) }
            }
            return
        }
        Task {
            do {
                let t0 = Date()
                let first = FirstToken()
                let r = try await rewriter.rewrite(text, onPartial: { t in first.mark(t0); DispatchQueue.main.async { popup.update(t) } })
                await MainActor.run {
                    popup.complete(state == "noop" ? text : r.text, truncated: r.truncated)
                if args.contains("--history-open") {
                    popup.showHistory([(title: "This text \u{00B7} version 1", text: r.text),
                                       (title: "Today 16:40 \u{00B7} Slack", text: "Can you share the release notes before the 5 pm sync? I want to check the migration steps."),
                                       (title: "Today 15:12 \u{00B7} Orca", text: "Check why the deploy job fails on staging and tell me the fix before you push."),
                                       (title: "Today 14:05 \u{00B7} Orca", text: "Add a test for the lock release and tell me how to check it by hand."),
                                       (title: "Today 11:30 \u{00B7} Slack", text: "Thanks for the quick review. I moved the health check to a 2-second poll."),
                                       (title: "Yesterday \u{00B7} Orca", text: "Read the new files since the last run and keep the old results in the cache."),
                                       (title: "Yesterday \u{00B7} Slack", text: "Can we move the standup to 10:30 tomorrow?"),
                                       (title: "24 Dec \u{00B7} Orca", text: "Summarise the failing tests and group them by module.")])
                    popup.historyStep(1)
                }
                    print("popup-shot: rewrite from \(r.endpoint ?? "?"): first words \(first.ms.map(String.init) ?? "-") ms, full \(Int(Date().timeIntervalSince(t0) * 1000)) ms, \(r.text.count) chars from \(text.count), truncated \(r.truncated)")
                }
            } catch {
                FileHandle.standardError.write(Data("popup-shot: rewrite failed: \(error)\n".utf8)); exit(3)
            }
            try? await Task.sleep(nanoseconds: 600_000_000)
            if scrollTest { await MainActor.run { scrollCheck(popup, frontBefore: frontBefore) } }
            if args.contains("--hover-test") { await MainActor.run { hoverCheck(popup) } }
            await MainActor.run {
                var ok = false
                if args.contains("--os-capture"), let n = popup.windowNumber {
                    let p = Process(); p.launchPath = "/usr/sbin/screencapture"
                    p.arguments = ["-x", "-o", "-l", String(n), out]
                    try? p.run(); p.waitUntilExit()
                    ok = p.terminationStatus == 0 && ((try? FileManager.default.attributesOfItem(atPath: out)[.size] as? Int) ?? 0) > 2000
                }
                if let scene { ok = scene.render(popup, text: text, to: out); print("popup-shot: scene \(scene.kind) side \(popup.placedSide?.rawValue ?? "-")") }
                if !ok { ok = popup.snapshot(to: out); print("popup-shot: used in-process render") }
                if args.contains("--both") {
                    let big = popup.panelFrame
                    popup.setCollapsed(true)
                    let pill = popup.panelFrame
                    let cp = out.replacingOccurrences(of: ".png", with: "-collapsed.png")
                    let ok2 = popup.snapshot(to: cp)
                    popup.setCollapsed(false)
                    let back = popup.panelFrame
                    let saved = PopupLayoutStore(path: popup.layoutStore.path).collapsed
                    print("both: expanded \(big.map { "\(Int($0.width))x\(Int($0.height))" } ?? "-"), pill \(pill.map { "\(Int($0.width))x\(Int($0.height))" } ?? "-") top-right ok, back \(back == big ? "same size" : "DIFFERENT"), saved choice \(String(describing: saved)), wrote \(cp) \(ok2)")
                }
                if let f = popup.panelFrame { print("popup frame: \(f)  screen visible: \(NSScreen.main?.visibleFrame ?? .zero)") }
                print(ok ? "popup-shot: wrote \(out)" : "popup-shot: FAILED")
                if args.contains("--hover-test") { DispatchQueue.main.asyncAfter(deadline: .now() + 4) { exit(ok ? 0 : 4) }; return }
                exit(ok ? 0 : 4)
            }
        }
    }

    @MainActor static func scrollCheck(_ popup: PopupController, frontBefore: String?) {
        guard let w = popup.panelWindow, let sv = popup.scrollView else { print("scroll-test: no panel"); exit(5) }
        let before = sv.contentView.bounds.origin.y
        let loc = sv.convert(NSPoint(x: sv.bounds.midX, y: sv.bounds.midY), to: nil)
        var moved: [CGFloat] = [before]
        for delta in [-40, -40, -40] {
            guard let cg = CGEvent(scrollWheelEvent2Source: nil, units: .pixel, wheelCount: 1, wheel1: Int32(delta), wheel2: 0, wheel3: 0),
                  let ev = NSEvent(cgEvent: cg) else { print("scroll-test: cannot build event"); exit(5) }

            let hit = w.contentView?.hitTest(w.contentView!.convert(loc, from: nil)) ?? sv
            _ = ev; hit.scrollWheel(with: ev)
            moved.append(sv.contentView.bounds.origin.y)
        }
        let content = sv.documentView?.frame.height ?? 0
        print("scroll-test: content \(Int(content)) pt, visible \(Int(sv.contentView.bounds.height)) pt, offsets \(moved.map { Int($0) })")
        print("scroll-test: panel key=\(w.isKeyWindow) main=\(w.isMainWindow) app active=\(NSApp.isActive); front app before=\(frontBefore ?? "-") after=\(NSWorkspace.shared.frontmostApplication?.bundleIdentifier ?? "-")")
        let moves = moved.last! != moved.first!
        print(moves && !w.isKeyWindow && !NSApp.isActive ? "scroll-test: PASS" : "scroll-test: FAIL")
    }

    @MainActor static func hoverCheck(_ popup: PopupController) {
        guard let f = popup.panelFrame, let screenH = NSScreen.screens.first?.frame.height else { print("hover-test: no panel"); exit(5) }
        let saved = NSEvent.mouseLocation
        func cpu() -> Double { var u = rusage(); getrusage(RUSAGE_SELF, &u); return Double(u.ru_utime.tv_sec + u.ru_stime.tv_sec) + Double(u.ru_utime.tv_usec + u.ru_stime.tv_usec) / 1e6 }
        let cpu0 = cpu(), t0 = Date()
        var last = Date(), maxGap = 0.0, ticks = 0
        var step = 0
        let timer = Timer(timeInterval: 0.008, repeats: true) { _ in
            let now = Date(); maxGap = max(maxGap, now.timeIntervalSince(last)); last = now; ticks += 1
        }
        RunLoop.main.add(timer, forMode: .common)
        let mover = Timer(timeInterval: 0.016, repeats: true) { m in
            step += 1
            let t = Double(step) / 90.0
            let x = f.minX + 10 + (f.width - 20) * (0.5 + 0.5 * sin(t * 6.28))
            let y = f.minY + 10 + (f.height - 20) * (0.5 + 0.5 * cos(t * 4.1))
            CGWarpMouseCursorPosition(CGPoint(x: x, y: screenH - y))
            if Date().timeIntervalSince(t0) > 3 {
                m.invalidate(); timer.invalidate()
                CGWarpMouseCursorPosition(CGPoint(x: saved.x, y: screenH - saved.y))
                let used = cpu() - cpu0, wall = Date().timeIntervalSince(t0)
                print(String(format: "hover-test: %.1f s, main-thread max gap %.0f ms, ticks %d (ideal %d), CPU %.0f%%", wall, maxGap * 1000, ticks, Int(wall / 0.008), used / wall * 100))
                print(maxGap < 0.25 && used / wall < 0.5 ? "hover-test: PASS" : "hover-test: FAIL")
            }
        }
        RunLoop.main.add(mover, forMode: .common)
    }
}

final class FirstToken: @unchecked Sendable {
    private let lock = NSLock()
    private(set) var ms: Int?
    func mark(_ t0: Date) { lock.lock(); if ms == nil { ms = Int(Date().timeIntervalSince(t0) * 1000) }; lock.unlock() }
}

struct Scene {
    let kind: String
    let screen: NSRect
    let window: NSRect
    let field: NSRect
    let caret: NSRect

    init?(kind: String) {
        guard let vf = NSScreen.main?.visibleFrame, ["terminal", "browser"].contains(kind) else { return nil }
        self.kind = kind; screen = vf
        let w = NSRect(x: vf.minX + 60, y: vf.minY + 40, width: min(1100, vf.width - 120), height: min(700, vf.height - 80))
        window = w
        if kind == "terminal" {
            field = NSRect(x: w.minX, y: w.minY, width: w.width, height: w.height - 28)
            caret = NSRect(x: w.minX + 40, y: w.minY + 18, width: 2, height: 16)
        } else {
            field = NSRect(x: w.midX - 330, y: w.minY + 70, width: 660, height: 54)
            caret = NSRect(x: w.midX - 310, y: w.minY + 88, width: 2, height: 18)
        }
    }

    var anchor: FieldAnchor { FieldAnchor(caret: caret, field: field) }

    func render(_ popup: PopupController, text: String, to path: String) -> Bool {
        guard let pv = popup.panelView, let pf = popup.panelFrame, let rep = pv.bitmapImageRepForCachingDisplay(in: pv.bounds) else { return false }
        pv.cacheDisplay(in: pv.bounds, to: rep)
        let box = NSImage(size: pv.bounds.size); box.addRepresentation(rep)
        let dark = NSApp.effectiveAppearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua
        let img = NSImage(size: screen.size, flipped: false) { _ in
            func local(_ r: NSRect) -> NSRect { r.offsetBy(dx: -screen.minX, dy: -screen.minY) }
            (dark ? NSColor(white: 0.12, alpha: 1) : NSColor(white: 0.82, alpha: 1)).setFill(); NSRect(origin: .zero, size: screen.size).fill()
            let wr = local(window)
            let terminal = kind == "terminal"
            (terminal ? NSColor(white: 0.08, alpha: 1) : NSColor.white).setFill()
            NSBezierPath(roundedRect: wr, xRadius: 10, yRadius: 10).fill()
            NSColor(white: terminal ? 0.18 : 0.93, alpha: 1).setFill(); NSRect(x: wr.minX, y: wr.maxY - 28, width: wr.width, height: 28).fill()
            let mono = NSFont.monospacedSystemFont(ofSize: 13, weight: .regular)
            let ink: [NSAttributedString.Key: Any] = [.font: terminal ? mono : NSFont.systemFont(ofSize: 14), .foregroundColor: terminal ? NSColor(white: 0.85, alpha: 1) : NSColor(white: 0.2, alpha: 1)]
            if terminal {
                for i in 0..<14 { NSAttributedString(string: i % 3 == 0 ? "\u{25CF} Read src/login.ts (120 lines)" : "  test output line \(i)", attributes: ink).draw(at: NSPoint(x: wr.minX + 20, y: wr.maxY - 60 - CGFloat(i) * 22)) }
                NSAttributedString(string: "> " + text, attributes: ink).draw(in: NSRect(x: wr.minX + 20, y: local(caret).minY - 2, width: wr.width - 40, height: 20))
            } else {
                for i in 0..<8 { NSColor(white: 0.9, alpha: 1).setFill(); NSRect(x: wr.minX + 120, y: wr.maxY - 90 - CGFloat(i) * 40, width: wr.width - 240 - CGFloat(i % 3) * 80, height: 14).fill() }
                let fr = local(field)
                NSColor.white.setFill(); let fp = NSBezierPath(roundedRect: fr, xRadius: 12, yRadius: 12); fp.fill()
                NSColor(white: 0.75, alpha: 1).setStroke(); fp.stroke()
                NSAttributedString(string: text, attributes: ink).draw(in: fr.insetBy(dx: 18, dy: 16))
            }
            box.draw(in: local(pf))
            return true
        }
        let fieldCover = PopupGeometry.covered(pf, field), windowCover = PopupGeometry.covered(pf, window)
        let caretCover = PopupGeometry.covered(pf, PopupGeometry.avoidRect(anchor, screen: ScreenInfo(frame: NSScreen.main!.frame, visibleFrame: screen)))
        print(String(format: "scene %@: field covered %.0f%%, window covered %.0f%%, caret line covered %.0f%%", kind, fieldCover * 100, windowCover * 100, caretCover * 100))
        guard let tiff = img.tiffRepresentation, let b = NSBitmapImageRep(data: tiff), let png = b.representation(using: .png, properties: [:]) else { return false }
        return (try? png.write(to: URL(fileURLWithPath: path))) != nil
    }
}
