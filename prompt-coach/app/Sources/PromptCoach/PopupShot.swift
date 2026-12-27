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
        let text = scrollTest ? Array(repeating: sample, count: 8).joined(separator: " ") : sample
        let frontBefore = NSWorkspace.shared.frontmostApplication?.bundleIdentifier
        let popup = PopupController()
        popup.layoutStore = PopupLayoutStore(path: NSTemporaryDirectory() + "pc-shot-popup-\(getpid()).json")
        popup.startCollapsed = args.contains("--collapsed")

        var opts = RewriteOptions()
        if let k = args.firstIndex(of: "--size"), k + 1 < args.count, let sz = RewriteSize(rawValue: args[k + 1]) { opts.size = sz }
        if let k = args.firstIndex(of: "--context-file"), k + 1 < args.count, let c = try? String(contentsOfFile: args[k + 1], encoding: .utf8) {
            opts.chatContext = c; PopupController.contextExpanded = true
        }
        popup.options = opts
        let rewriter = OpenAIRewriter(config: cfg, options: RewriteOptionsStore(opts))
        let anchor = NSScreen.main.map { NSRect(x: $0.frame.midX - 200, y: $0.frame.midY, width: 400, height: 20) }
        popup.show(original: text, near: anchor) { _ in }
        Task {
            do {
                let r = try await rewriter.rewrite(text, onPartial: { t in DispatchQueue.main.async { popup.update(t) } })
                await MainActor.run { popup.complete(r.text, truncated: r.truncated) }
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
