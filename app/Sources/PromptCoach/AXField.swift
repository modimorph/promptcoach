import CoachCore
import AppKit
import ApplicationServices
import Carbon.HIToolbox

struct FieldInfo {
    var element: AXUIElement
    var pid: pid_t
    var bundleID: String
    var role: String
    var value: String
    var selection: CFRange?

    var isXterm = false

    var caretFrame: CGRect?

    var selectionEditable = false
    var isSecure: Bool { role == "AXSecureTextField" || IsSecureEventInputEnabled() }

    var typedValue: String {
        guard let sel = selection, sel.length > 0 else { return value }
        let ns = value as NSString
        if sel.location + sel.length == ns.length, sel.location <= ns.length {
            return ns.substring(to: sel.location)
        }
        return value
    }
}

enum AX {
    static func attr(_ el: AXUIElement, _ name: String) -> AnyObject? {
        var v: AnyObject?
        return AXUIElementCopyAttributeValue(el, name as CFString, &v) == .success ? v : nil
    }

    static let messagingTimeout: Float = 0.25
    private static let ownPID = ProcessInfo.processInfo.processIdentifier
    private static let lock = NSLock()
    private static var bundleCache: [pid_t: String] = [:]
    private static var slowLogAt = Date.distantPast

    static func focusedField() -> FieldInfo? {
        let t0 = Date()
        defer {
            let ms = Date().timeIntervalSince(t0) * 1000
            if ms > 100 { lock.lock(); let log = Date().timeIntervalSince(slowLogAt) > 60; if log { slowLogAt = Date() }; lock.unlock()
                if log { NSLog("PromptCoach: slow AX focus read %.0f ms (main=%d)", ms, Thread.isMainThread ? 1 : 0) } }
        }
        let sys = AXUIElementCreateSystemWide()
        AXUIElementSetMessagingTimeout(sys, messagingTimeout)

        let appEl: AXUIElement
        if let app = attr(sys, kAXFocusedApplicationAttribute as String) { appEl = app as! AXUIElement }
        else if let front = NSWorkspace.shared.frontmostApplication { appEl = AXUIElementCreateApplication(front.processIdentifier) }
        else { return nil }
        var appPID: pid_t = 0
        AXUIElementGetPid(appEl, &appPID)
        guard appPID != ownPID else { return nil }
        AXUIElementSetMessagingTimeout(appEl, messagingTimeout)
        guard let f = attr(appEl, kAXFocusedUIElementAttribute as String) else {
            enableWebAX(appEl)
            return nil
        }
        let el = f as! AXUIElement
        AXUIElementSetMessagingTimeout(el, messagingTimeout)
        var pid: pid_t = 0
        AXUIElementGetPid(el, &pid)
        guard pid != ownPID else { return nil }
        lock.lock(); var cached = bundleCache[pid]; lock.unlock()
        if cached == nil {
            cached = NSRunningApplication(processIdentifier: pid)?.bundleIdentifier ?? "unknown"
            lock.lock(); bundleCache[pid] = cached; lock.unlock()
        }
        return info(el, pid: pid, bundle: cached!)
    }

    static func info(_ el: AXUIElement, pid: pid_t, bundle: String) -> FieldInfo? {
        let role = (attr(el, kAXRoleAttribute as String) as? String) ?? ""
        let sub = (attr(el, kAXSubroleAttribute as String) as? String) ?? ""
        let value = (attr(el, kAXValueAttribute as String) as? String) ?? ""

        let textRoles: Set<String> = ["AXTextField", "AXTextArea", "AXComboBox", "AXSecureTextField", "AXSearchField"]
        guard textRoles.contains(role) || sub == "AXSecureTextField" else { return nil }
        var sel: CFRange?
        if let r = attr(el, kAXSelectedTextRangeAttribute as String), CFGetTypeID(r) == AXValueGetTypeID() {
            var range = CFRange()
            if AXValueGetValue(r as! AXValue, .cfRange, &range) { sel = range }
        }
        let secure = sub == "AXSecureTextField" ? "AXSecureTextField" : role
        var info = FieldInfo(element: el, pid: pid, bundleID: bundle, role: secure, value: value, selection: sel)
        if value.isEmpty, let classes = attr(el, "AXDOMClassList") as? [Any] {
            info.isXterm = classes.contains { "\($0)" == "xterm-helper-textarea" }
            if info.isXterm { info.caretFrame = frame(el) }
        }
        if let s = sel, s.length > 0 { info.selectionEditable = settable(el, kAXSelectedTextAttribute as String) || settable(el, kAXValueAttribute as String) }
        return info
    }

    static func settable(_ el: AXUIElement, _ name: String) -> Bool {
        var ok: DarwinBoolean = false
        return AXUIElementIsAttributeSettable(el, name as CFString, &ok) == .success && ok.boolValue
    }

    static func frame(_ el: AXUIElement) -> CGRect? {
        guard let p = attr(el, kAXPositionAttribute as String), let s = attr(el, kAXSizeAttribute as String) else { return nil }
        var pt = CGPoint.zero, sz = CGSize.zero
        guard AXValueGetValue(p as! AXValue, .cgPoint, &pt), AXValueGetValue(s as! AXValue, .cgSize, &sz) else { return nil }
        return CGRect(origin: pt, size: sz)
    }

    private static var webAXAsked = Set<pid_t>()

    static func enableWebAX(_ appEl: AXUIElement) {
        var pid: pid_t = 0
        AXUIElementGetPid(appEl, &pid)
        lock.lock(); let asked = webAXAsked.contains(pid); webAXAsked.insert(pid); lock.unlock()
        guard pid > 0, pid != ownPID, !asked else { return }
        let r = AXUIElementSetAttributeValue(appEl, "AXManualAccessibility" as CFString, kCFBooleanTrue)
        if r != .success { _ = AXUIElementSetAttributeValue(appEl, "AXEnhancedUserInterface" as CFString, kCFBooleanTrue) }
    }

    static func fieldAnchor(_ el: AXUIElement) -> FieldAnchor? {
        let h = NSScreen.screens.first?.frame.height ?? 0
        let field = frame(el).map { NSRect(x: $0.origin.x, y: h - $0.origin.y - $0.height, width: $0.width, height: $0.height) }
        var caret: NSRect?
        if let r = attr(el, kAXSelectedTextRangeAttribute as String) {
            var out: AnyObject?
            if AXUIElementCopyParameterizedAttributeValue(el, kAXBoundsForRangeParameterizedAttribute as CFString, r, &out) == .success,
               let o = out, CFGetTypeID(o) == AXValueGetTypeID() {
                var rect = CGRect.zero
                if AXValueGetValue(o as! AXValue, .cgRect, &rect), rect.width + rect.height > 0 { caret = NSRect(x: rect.origin.x, y: h - rect.origin.y - rect.height, width: rect.width, height: rect.height) }
            }
        }
        if caret == nil && field == nil { return nil }
        return FieldAnchor(caret: caret, field: field)
    }

    static func anchorRect(_ el: AXUIElement) -> NSRect? {
        func toCocoa(_ r: CGRect) -> NSRect {
            let h = NSScreen.screens.first?.frame.height ?? 0
            return NSRect(x: r.origin.x, y: h - r.origin.y - r.height, width: r.width, height: r.height)
        }
        if let r = attr(el, kAXSelectedTextRangeAttribute as String) {
            var out: AnyObject?
            if AXUIElementCopyParameterizedAttributeValue(el, kAXBoundsForRangeParameterizedAttribute as CFString, r, &out) == .success,
               let o = out, CFGetTypeID(o) == AXValueGetTypeID() {
                var rect = CGRect.zero
                if AXValueGetValue(o as! AXValue, .cgRect, &rect), rect.width + rect.height > 0 { return toCocoa(rect) }
            }
        }
        if let p = attr(el, kAXPositionAttribute as String), let s = attr(el, kAXSizeAttribute as String) {
            var pt = CGPoint.zero, sz = CGSize.zero
            if AXValueGetValue(p as! AXValue, .cgPoint, &pt), AXValueGetValue(s as! AXValue, .cgSize, &sz) {
                return toCocoa(CGRect(origin: pt, size: sz))
            }
        }
        return nil
    }
}

final class AXTextField: TextFieldAccess {
    let element: AXUIElement
    let bundleID: String
    init(element: AXUIElement, bundleID: String) { self.element = element; self.bundleID = bundleID }

    lazy var isWebContent: Bool = {
        var el: AXUIElement? = element
        for _ in 0..<40 {
            guard let e = el else { return false }
            if (AX.attr(e, kAXRoleAttribute as String) as? String) == "AXWebArea" { return true }
            el = AX.attr(e, kAXParentAttribute as String).map { $0 as! AXUIElement }
        }
        return false
    }()

    func readValue() -> String? { AX.attr(element, kAXValueAttribute as String) as? String }

    func readSelectedRange() -> NSRange? {
        guard let r = AX.attr(element, kAXSelectedTextRangeAttribute as String), CFGetTypeID(r) == AXValueGetTypeID() else { return nil }
        var cf = CFRange()
        guard AXValueGetValue(r as! AXValue, .cfRange, &cf) else { return nil }
        return NSRange(location: cf.location, length: cf.length)
    }

    func setSelectedRange(_ r: NSRange) -> Bool {
        var cf = CFRange(location: r.location, length: r.length)
        guard let v = AXValueCreate(.cfRange, &cf) else { return false }
        return AXUIElementSetAttributeValue(element, kAXSelectedTextRangeAttribute as CFString, v) == .success
    }

    func setSelectedText(_ s: String) -> Bool {
        AXUIElementSetAttributeValue(element, kAXSelectedTextAttribute as CFString, s as CFTypeRef) == .success
    }

    func setValue(_ s: String) -> Bool {
        AXUIElementSetAttributeValue(element, kAXValueAttribute as CFString, s as CFTypeRef) == .success
    }

    func isSame(as other: TextFieldAccess) -> Bool {
        guard let o = other as? AXTextField else { return false }
        return CFEqual(element, o.element)
    }
}

final class SystemWriteEnv: WriteEnvironment {
    private let guardPB = ClipboardGuard()

    func focusedField() -> TextFieldAccess? {
        guard let f = AX.focusedField() else { return nil }
        return AXTextField(element: f.element, bundleID: f.bundleID)
    }
    func sendSelectAll() { Self.post(key: 0x00, flags: .maskCommand) }
    func sendShiftLeft(_ count: Int) { for _ in 0..<count { Self.post(key: 0x7B, flags: .maskShift, hold: 2_000) } }
    func sendPaste() { Self.post(key: 0x09, flags: .maskCommand) }
    func setClipboard(_ text: String) { guardPB.snapshot(); guardPB.setTemporary(text) }
    func restoreClipboard() { guardPB.restore() }
    func pause(ms: Int) async { try? await Task.sleep(nanoseconds: UInt64(ms) * 1_000_000) }

    static let ownTag: Int64 = 0x50434F41

    static func post(key: CGKeyCode, flags: CGEventFlags, hold: useconds_t = 30_000) {
        let src = CGEventSource(stateID: .privateState)
        for down in [true, false] {
            let e = CGEvent(keyboardEventSource: src, virtualKey: key, keyDown: down)
            e?.flags = flags
            e?.setIntegerValueField(.eventSourceUserData, value: ownTag)
            e?.post(tap: .cghidEventTap)
            if down { usleep(hold) }
        }
    }
}

final class FieldWriter {
    enum Method: String { case ax, clipboard, none }
    let config: CoachConfig
    let engine: ReplaceEngine
    let env = SystemWriteEnv()
    init(config: CoachConfig, capture: CaptureConfig = CaptureConfig.load()) {
        self.config = config
        var c = capture
        c.clipboardFirstBundleIDs = Array(Set(c.clipboardFirstBundleIDs + config.clipboardFirstBundleIDs))
        engine = ReplaceEngine(config: c)
    }

    func replace(_ snapshot: FieldSnapshot, with text: String, element: AXUIElement) async -> WriteOutcome {
        await engine.replace(snapshot, with: text, in: AXTextField(element: element, bundleID: snapshot.bundleID), env: env)
    }

    func write(_ text: String, to field: FieldInfo) async -> Method {
        let len = (field.typedValue as NSString).length
        let snap = FieldSnapshot(fieldID: 0, bundleID: field.bundleID, role: field.role, text: field.typedValue,
                                 range: NSRange(location: 0, length: len), source: "typed", capturable: true)
        switch await replace(snap, with: text, element: field.element) {
        case .written(let m): return m == .keysClipboard ? .clipboard : .ax
        case .failed(let f): NSLog("PromptCoach: write-back failed: \(f.rawValue)"); return .none
        }
    }
}

extension AX {

    static func probeText() -> String {
        guard let front = NSWorkspace.shared.frontmostApplication else { return "front: none" }
        let appEl = AXUIElementCreateApplication(front.processIdentifier)
        AXUIElementSetMessagingTimeout(appEl, 1.0)
        var out = ["front: \(front.bundleIdentifier ?? "?") pid=\(front.processIdentifier) trusted=\(AXIsProcessTrusted())"]
        if let f = focusedField() { out.append("focusedField(): \(f.bundleID) \(f.role) len=\((f.value as NSString).length) xterm=\(f.isXterm)") }
        else { out.append("focusedField(): nil") }
        guard let f = attr(appEl, kAXFocusedUIElementAttribute as String) else { out.append("focused: none"); return out.joined(separator: "\n") }
        let el = f as! AXUIElement
        for a in ["AXRole", "AXSubrole", "AXRoleDescription", "AXDOMClassList", "AXDOMIdentifier", "AXNumberOfCharacters"] {
            let v = attr(el, a)
            let s: String
            if let arr = v as? [Any] { s = arr.map { "\($0)" }.joined(separator: ",") } else { s = v.map { "\($0)" } ?? "nil" }
            out.append("\(a): \(s)")
        }
        let value = attr(el, kAXValueAttribute as String) as? String
        out.append("AXValue: " + (value.map { "length=\(($0 as NSString).length) lines=\($0.split(separator: "\n", omittingEmptySubsequences: false).count)" } ?? "nil"))
        if let r = attr(el, kAXSelectedTextRangeAttribute as String), CFGetTypeID(r) == AXValueGetTypeID() {
            var range = CFRange(); if AXValueGetValue(r as! AXValue, .cfRange, &range) { out.append("selection: \(range.location),\(range.length)") }
        }
        return out.joined(separator: "\n")
    }
}
