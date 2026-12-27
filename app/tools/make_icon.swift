import AppKit
func draw(_ px: Int) -> Data {
    let s = CGFloat(px)
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px, bitsPerSample: 8, samplesPerPixel: 4,
                               hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    let inset = s * 0.09, r = NSRect(x: inset, y: inset, width: s - 2 * inset, height: s - 2 * inset)
    let bg = NSBezierPath(roundedRect: r, xRadius: s * 0.2, yRadius: s * 0.2)
    NSGradient(colors: [NSColor(srgbRed: 1.0, green: 0.55, blue: 0.20, alpha: 1), NSColor(srgbRed: 0.85, green: 0.25, blue: 0.45, alpha: 1)])!
        .draw(in: bg, angle: -60)
    let b = NSRect(x: s * 0.22, y: s * 0.34, width: s * 0.56, height: s * 0.40)
    let bubble = NSBezierPath(roundedRect: b, xRadius: s * 0.08, yRadius: s * 0.08)
    let tail = NSBezierPath()
    tail.move(to: NSPoint(x: s * 0.32, y: b.minY + 1)); tail.line(to: NSPoint(x: s * 0.28, y: s * 0.24)); tail.line(to: NSPoint(x: s * 0.44, y: b.minY + 1)); tail.close()
    NSColor.white.setFill(); bubble.fill(); tail.fill()
    let ink = NSColor(srgbRed: 0.85, green: 0.30, blue: 0.35, alpha: 1)
    ink.setFill()
    for (i, w) in [0.38, 0.30, 0.22].enumerated() {
        NSBezierPath(roundedRect: NSRect(x: s * 0.29, y: b.maxY - s * (0.10 + 0.085 * Double(i)), width: s * w, height: s * 0.04),
                     xRadius: s * 0.02, yRadius: s * 0.02).fill()
    }
    let check = NSBezierPath()
    check.move(to: NSPoint(x: s * 0.56, y: s * 0.45)); check.line(to: NSPoint(x: s * 0.61, y: s * 0.40)); check.line(to: NSPoint(x: s * 0.70, y: s * 0.52))
    check.lineWidth = s * 0.035; check.lineCapStyle = .round; check.lineJoinStyle = .round
    NSColor(srgbRed: 0.20, green: 0.70, blue: 0.40, alpha: 1).setStroke(); check.stroke()
    NSGraphicsContext.restoreGraphicsState()
    return rep.representation(using: .png, properties: [:])!
}
let set = "/tmp/PromptCoach.iconset"
try? FileManager.default.removeItem(atPath: set)
try! FileManager.default.createDirectory(atPath: set, withIntermediateDirectories: true)
for p in [16, 32, 128, 256, 512] {
    try! draw(p).write(to: URL(fileURLWithPath: "\(set)/icon_\(p)x\(p).png"))
    try! draw(p * 2).write(to: URL(fileURLWithPath: "\(set)/icon_\(p)x\(p)@2x.png"))
}
let t = Process(); t.executableURL = URL(fileURLWithPath: "/usr/bin/iconutil")
t.arguments = ["-c", "icns", set, "-o", "Resources/AppIcon.icns"]; try! t.run(); t.waitUntilExit()
try! draw(512).write(to: URL(fileURLWithPath: "docs/app-icon.png"))
print("Resources/AppIcon.icns exit \(t.terminationStatus)")
