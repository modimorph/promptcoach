#if DEBUG
import AppKit
import CoachCore

enum GuideShot {
    static func run(args: [String]) {
        if let i = args.firstIndex(of: "--compose-shot"), i + 2 < args.count {
            guard let d = try? JSONSerialization.jsonObject(with: Data(contentsOf: URL(fileURLWithPath: args[i + 1]))) as? [String: Any]
            else { print("bad probe"); exit(2) }
            let ok = compose(d, to: args[i + 2]); print("\(args[i + 2]): \(ok ? "wrote" : "FAILED")"); exit(ok ? 0 : 4)
        }
        guard let i = args.firstIndex(of: "--guide-shot"), i + 1 < args.count else { exit(2) }
        let dir = args[i + 1]
        try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        let wasRunning = !NSRunningApplication.runningApplications(withBundleIdentifier: SettingsGuide.settingsBundleID).isEmpty
        let shots: [(String, PermissionKind, StaleHint)] = [
            ("guide-1-accessibility-no-ax", .accessibility, .none),
            ("guide-2-old-build-recovery", .inputMonitoring, .stuck),
        ]
        var ok = true
        for (name, kind, hint) in shots {
            let g = SettingsGuide()
            g.start(kind, step: kind == .accessibility ? 1 : 2, of: 2)
            if hint != .none { g.setHint(StaleDetector.message(hint, kind), recovery: true) }
            let t0 = Date()
            while Date().timeIntervalSince(t0) < 10 && !(g.settingsFrame != nil && g.card.isVisible) {
                RunLoop.current.run(until: Date().addingTimeInterval(0.2))
            }
            RunLoop.current.run(until: Date().addingTimeInterval(1.5))
            let d = GuideDemo.probe(g)
            let wrote = d["settings"] != nil && compose(d, to: "\(dir)/\(name).png")
            print("\(name): \(wrote ? "wrote" : "FAILED") ax=\(d["ax"] ?? "?") target=\(d["target"] ?? "none")")
            ok = ok && wrote
            g.stop()
        }
        if !wasRunning { NSRunningApplication.runningApplications(withBundleIdentifier: SettingsGuide.settingsBundleID).forEach { $0.terminate() } }
        exit(ok ? 0 : 4)
    }

    static func compose(_ d: [String: Any], to out: String) -> Bool {
        func rect(_ k: String) -> (Int, CGRect)? {
            guard let w = d[k] as? [String: Any], let id = w["id"] as? Int, let f = w["frame"] as? [Double], f.count == 4 else { return nil }
            return (id, CGRect(x: f[0], y: f[1], width: f[2], height: f[3]))
        }
        let layers = ["settings", "pointer", "card"].compactMap(rect)
        guard let first = layers.first else { return false }
        let canvas = layers.map(\.1).reduce(first.1) { $0.union($1) }.insetBy(dx: -16, dy: -16).integral
        let img = NSImage(size: canvas.size)
        img.lockFocus()
        NSColor(white: 0.92, alpha: 1).setFill(); NSRect(origin: .zero, size: canvas.size).fill()
        for (id, f) in layers {
            let tmp = NSTemporaryDirectory() + "pc-win-\(id).png"
            var w: NSImage? = NSImage(contentsOfFile: tmp)
            for _ in 0..<3 where w == nil {
                let p = Process(); p.executableURL = URL(fileURLWithPath: "/usr/sbin/screencapture")
                p.arguments = ["-x", "-o", "-l\(id)", tmp]
                try? p.run(); p.waitUntilExit()
                w = NSImage(contentsOfFile: tmp)
                if w == nil { Thread.sleep(forTimeInterval: 0.3) }
            }
            guard let w else { print("capture failed for window \(id)"); img.unlockFocus(); return false }
            w.draw(in: NSRect(x: f.minX - canvas.minX, y: canvas.maxY - f.maxY, width: f.width, height: f.height))
            try? FileManager.default.removeItem(atPath: tmp)
        }
        img.unlockFocus()
        guard let tiff = img.tiffRepresentation, let rep = NSBitmapImageRep(data: tiff),
              let png = rep.representation(using: .png, properties: [:]) else { return false }
        return (try? png.write(to: URL(fileURLWithPath: out))) != nil
    }
}
#endif
