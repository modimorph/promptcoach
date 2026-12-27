import AppKit
import ApplicationServices

enum LiveDriver {
    static func run(_ path: String, out: (String) -> Void) -> Int32 {
        guard let data = FileManager.default.contents(atPath: path),
              let steps = try? JSONSerialization.jsonObject(with: data) as? [[String: Any]] else { out("bad steps file"); return 2 }
        var expected: String?
        var charDelay: useconds_t = 30_000
        for (i, s) in steps.enumerated() {
            if let b = s["activate"] as? String {
                NSRunningApplication.runningApplications(withBundleIdentifier: b).first?.activate()
                expected = b
                Thread.sleep(forTimeInterval: 0.8)
            }
            if let e = expected, NSWorkspace.shared.frontmostApplication?.bundleIdentifier != e {
                out("STOP step \(i): front is \(NSWorkspace.shared.frontmostApplication?.bundleIdentifier ?? "?"), expected \(e)")
                return 3
            }
            if let t = s["type"] as? String {
                for ch in t {

                    if let e = expected, NSWorkspace.shared.frontmostApplication?.bundleIdentifier != e { out("STOP mid-type: front changed"); return 3 }
                    if ch == "\n" { post(36, []); continue }
                    let u = Array(String(ch).utf16)

                    let (code, shift) = keycode(ch)
                    for down in [true, false] {
                        let ev = CGEvent(keyboardEventSource: src, virtualKey: code, keyDown: down)
                        ev?.flags = shift ? .maskShift : []
                        ev?.keyboardSetUnicodeString(stringLength: u.count, unicodeString: u)
                        ev?.post(tap: .cghidEventTap)
                        usleep(down ? 8_000 : charDelay)
                    }
                }
            }
            if let k = s["key"] as? Int {
                var f: CGEventFlags = []
                for m in (s["mods"] as? [String]) ?? [] {
                    switch m { case "cmd": f.insert(.maskCommand); case "shift": f.insert(.maskShift)
                    case "ctrl": f.insert(.maskControl); case "opt": f.insert(.maskAlternate); default: break }
                }
                post(CGKeyCode(k), f)
            }
            if let c = s["clipboard"] as? String {
                NSPasteboard.general.clearContents(); NSPasteboard.general.setString(c, forType: .string)
            }
            if let c = s["cps"] as? Double, c > 0 { charDelay = useconds_t(max(0, 1_000_000 / c - 8_000)) }
            if let z = s["sleep"] as? Double { Thread.sleep(forTimeInterval: z) }
            if s["require_popup"] != nil {
                let me = ProcessInfo.processInfo.processIdentifier
                let wins = (CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String: Any]]) ?? []
                let shown = wins.contains { w in
                    guard let pid = (w[kCGWindowOwnerPID as String] as? Int).map({ pid_t($0) }), pid != me,
                          ((w[kCGWindowBounds as String] as? [String: Any])?["Width"] as? Double ?? 0) > 100 else { return false }
                    return NSRunningApplication(processIdentifier: pid)?.bundleIdentifier == "local.promptcoach.app"
                }
                if !shown { out("STOP step \(i): no popup on screen"); return 4 }
                out("popup on screen")
            }
            if let mark = s["mark"] as? String {
                FileManager.default.createFile(atPath: "/tmp/pcx/mark-\(mark)", contents: nil)
                Thread.sleep(forTimeInterval: 1.0); out("mark: \(mark)")
            }
            if let label = s["press"] as? String {
                out(boxPress(label) ? "pressed \(label)" : "STOP step \(i): no box button \(label)")
                Thread.sleep(forTimeInterval: 0.6)
            }
            if let label = s["read_clipboard"] as? String { out("\(label): \(NSPasteboard.general.string(forType: .string) ?? "<empty>")") }
            if let label = s["read_box"] as? String { out("\(label): \(boxText())") }
            if let label = s["read_focus"] as? String {
                let v = AX.focusedField().map { $0.value } ?? "<no field>"
                out("\(label): \(v)")
            }
        }
        out("DONE")
        return 0
    }

    static func boxApp() -> AXUIElement? {
        let me = ProcessInfo.processInfo.processIdentifier
        guard let app = NSRunningApplication.runningApplications(withBundleIdentifier: "local.promptcoach.app").first(where: { $0.processIdentifier != me }) else { return nil }
        return AXUIElementCreateApplication(app.processIdentifier)
    }

    static func attr(_ e: AXUIElement, _ a: String) -> AnyObject? {
        var v: AnyObject?; return AXUIElementCopyAttributeValue(e, a as CFString, &v) == .success ? v : nil
    }

    static func walk(_ e: AXUIElement, depth: Int = 0, _ f: (AXUIElement) -> Bool) -> Bool {
        if f(e) { return true }
        guard depth < 14, let kids = attr(e, kAXChildrenAttribute) as? [AXUIElement] else { return false }
        for k in kids where walk(k, depth: depth + 1, f) { return true }
        return false
    }

    static func boxPress(_ label: String) -> Bool {
        guard let app = boxApp(), let wins = attr(app, kAXWindowsAttribute) as? [AXUIElement] else { return false }
        for w in wins where walk(w, { e in
            guard (attr(e, kAXRoleAttribute) as? String) == kAXButtonRole else { return false }
            let names = [attr(e, kAXDescriptionAttribute), attr(e, kAXTitleAttribute)].compactMap { $0 as? String }
            guard names.contains(where: { $0 == label || $0.hasPrefix(label + ",") }) else { return false }
            return AXUIElementPerformAction(e, kAXPressAction as CFString) == .success
        }) { return true }
        return false
    }

    static func boxText() -> String {
        guard let app = boxApp(), let wins = attr(app, kAXWindowsAttribute) as? [AXUIElement] else { return "<no box>" }
        var parts: [String] = []
        for w in wins {
            if let sz = attr(w, kAXSizeAttribute) { var s = CGSize.zero; AXValueGetValue(sz as! AXValue, .cgSize, &s); parts.append("[win \(Int(s.width))x\(Int(s.height))]") }
            _ = walk(w) { e in
                let role = attr(e, kAXRoleAttribute) as? String ?? ""
                if role == kAXButtonRole, let d = attr(e, kAXDescriptionAttribute) as? String, !d.isEmpty { parts.append("<\(d)>") }
                if role == kAXStaticTextRole || role == kAXTextAreaRole, let v = attr(e, kAXValueAttribute) as? String, !v.isEmpty { parts.append(v.replacingOccurrences(of: "\n", with: " / ")) }
                return false
            }
        }
        return parts.joined(separator: " | ")
    }

    static func keycode(_ ch: Character) -> (CGKeyCode, Bool) {
        let lower: [Character: CGKeyCode] = ["a":0,"s":1,"d":2,"f":3,"h":4,"g":5,"z":6,"x":7,"c":8,"v":9,"b":11,"q":12,"w":13,"e":14,"r":15,
            "y":16,"t":17,"1":18,"2":19,"3":20,"4":21,"6":22,"5":23,"=":24,"9":25,"7":26,"-":27,"8":28,"0":29,"]":30,"o":31,"u":32,"[":33,
            "i":34,"p":35,"l":37,"j":38,"'":39,"k":40,";":41,"\\":42,",":43,"/":44,"n":45,"m":46,".":47," ":49,"`":50]
        let shifted: [Character: Character] = ["!":"1","@":"2","#":"3","$":"4","%":"5","^":"6","&":"7","*":"8","(":"9",")":"0","_":"-",
            "+":"=","{":"[","}":"]","|":"\\",":":";","\"":"'","<":",",">":".","?":"/","~":"`"]
        if let c = lower[ch] { return (c, false) }
        if ch.isUppercase, let c = lower[Character(ch.lowercased())] { return (c, true) }
        if let b = shifted[ch], let c = lower[b] { return (c, true) }
        return (0, false)
    }

    static let src = CGEventSource(stateID: .hidSystemState)

    static func post(_ key: CGKeyCode, _ flags: CGEventFlags) {
        for down in [true, false] {
            let e = CGEvent(keyboardEventSource: src, virtualKey: key, keyDown: down)
            e?.flags = down ? flags : []
            e?.post(tap: .cghidEventTap)
            usleep(down ? 20_000 : 40_000)
        }
        if !flags.isEmpty {
            for code: CGKeyCode in [55, 56, 58, 59] {
                let up = CGEvent(keyboardEventSource: src, virtualKey: code, keyDown: false)
                up?.type = .flagsChanged; up?.flags = []; up?.post(tap: .cghidEventTap)
            }
            usleep(30_000)
        }
    }
}
