import AppKit
import CoachCore

enum GuideDemo {
    static var probePath: String { NSString("~/.config/prompt-coach/guide-probe.json").expandingTildeInPath }

    static func run(args: [String]) {
        guard let i = args.firstIndex(of: "--guide-demo"), i + 1 < args.count,
              let kind = PermissionKind(rawValue: args[i + 1]) else { print("usage: --guide-demo accessibility|inputMonitoring [SECONDS]"); exit(2) }
        let secs = (i + 2 < args.count ? Double(args[i + 2]) : nil) ?? 15
        PermissionProbe.request(kind)
        let g = SettingsGuide()

        #if DEBUG
        if args.contains("--ignore-grant") { g.isGranted = { _ in false } }
        #endif
        g.start(kind, step: kind == .accessibility ? 1 : 2, of: 2)
        let t0 = Date()
        while Date().timeIntervalSince(t0) < secs {
            RunLoop.current.run(until: Date().addingTimeInterval(0.5))
            write(probe(g), to: probePath)
            if !g.isActive { break }
        }
        g.stop()
        exit(0)
    }

    static func probe(_ g: SettingsGuide) -> [String: Any] {
        let ph = NSScreen.screens.first?.frame.height ?? 0
        func tl(_ r: CGRect) -> [Double] { [Double(r.minX), Double(ph - r.maxY), Double(r.width), Double(r.height)] }
        func raw(_ r: CGRect) -> [Double] { [Double(r.minX), Double(r.minY), Double(r.width), Double(r.height)] }
        var d: [String: Any] = ["ts": Date().timeIntervalSince1970, "ax": AXIsProcessTrusted(), "kind": g.kind?.rawValue ?? "none"]
        if let f = g.settingsFrame, let id = g.settingsWindowID { d["settings"] = ["id": Int(id), "frame": raw(f)] }
        if let t = g.target { d["target"] = ["kind": "\(t.kind)", "frame": raw(t.rect)] }
        if g.card.isVisible { d["card"] = ["id": g.card.windowNumber, "frame": tl(g.card.frame)] }
        if g.pointer.isVisible { d["pointer"] = ["id": g.pointer.windowNumber, "frame": tl(g.pointer.frame)] }
        return d
    }

    static func write(_ d: [String: Any], to path: String) {
        try? FileManager.default.createDirectory(atPath: (path as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
        if let data = try? JSONSerialization.data(withJSONObject: d, options: [.prettyPrinted, .sortedKeys]) {
            FileManager.default.createFile(atPath: path, contents: data)
        }
    }
}
