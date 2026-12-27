import Foundation

public struct FieldSnapshot: Equatable {

    public var fieldID: Int
    public var bundleID: String
    public var role: String

    public var text: String

    public var range: NSRange

    public var source: String

    public var capturable: Bool

    public var spans: Provenance

    public var keystroke: Bool = false

    public var quietSince: Date?

    public var whole: Bool = false

    public var unsafeRead: Bool = false

    public var wholeReadPending: Bool = false

    public var capture: Capture { Capture(text: text, source: source, spans: spans, quietSince: quietSince) }
    public init(fieldID: Int, bundleID: String, role: String, text: String, range: NSRange, source: String, capturable: Bool,
                spans: Provenance? = nil, keystroke: Bool = false) {
        self.fieldID = fieldID; self.bundleID = bundleID; self.role = role; self.text = text; self.range = range
        self.source = source; self.capturable = capturable
        self.spans = spans ?? Provenance([Span(source == "stt" ? .stt : .typed, text)])
        self.keystroke = keystroke
    }
}

public enum WriteMethod: String, CaseIterable {
    case axSelectedText, axValue, keysClipboard, none

    case editor
    public var logValue: String {
        switch self { case .axSelectedText, .axValue: return "ax"; case .keysClipboard: return "clipboard"; case .none: return "none"; case .editor: return "editor" }
    }
}

public enum WriteFailure: String, Equatable {
    case focusMoved = "focus_moved"
    case textChanged = "text_changed"
    case notCapturable = "not_capturable"
    case unreadable = "unreadable"
    case verifyFailed = "verify_failed"
    case noMethod = "no_method"
}

public enum WriteOutcome: Equatable {
    case written(WriteMethod)
    case failed(WriteFailure)
    public var ok: Bool { if case .written = self { return true }; return false }
}

public protocol TextFieldAccess: AnyObject {
    var bundleID: String { get }

    var isWebContent: Bool { get }
    func readValue() -> String?
    func readSelectedRange() -> NSRange?
    func setSelectedRange(_ r: NSRange) -> Bool
    func setSelectedText(_ s: String) -> Bool
    func setValue(_ s: String) -> Bool
    func isSame(as other: TextFieldAccess) -> Bool
}

public protocol WriteEnvironment: AnyObject {
    func focusedField() -> TextFieldAccess?
    func sendSelectAll()
    func sendShiftLeft(_ count: Int)
    func sendPaste()

    func setClipboard(_ text: String)
    func restoreClipboard()
    func pause(ms: Int) async
}

public struct ReplaceEngine {
    public var config: CaptureConfig
    public var verifyTries = 4

    public var lateVerifyTries = 16
    public var verifyStepMs = 60
    public var pasteSettleMs = 250

    public init(config: CaptureConfig) { self.config = config }

    public func order(for field: TextFieldAccess) -> [WriteMethod] {
        let names: [String]
        if config.clipboardFirstBundleIDs.contains(field.bundleID) { names = config.clipboardFirstOrder }
        else if field.isWebContent { names = config.webOrder }
        else { names = config.nativeOrder }
        return names.compactMap { WriteMethod(rawValue: $0) }.filter { $0 != .none && !(field.isWebContent && $0 == .axValue) }
    }

    public static func locate(_ original: String, in value: String, hint: NSRange) -> NSRange? {
        let ns = value as NSString
        if hint.location != NSNotFound, NSMaxRange(hint) <= ns.length, ns.substring(with: hint) == original { return hint }
        let first = ns.range(of: original)
        guard first.location != NSNotFound else { return nil }
        let after = NSMaxRange(first)
        if after < ns.length, ns.range(of: original, range: NSRange(location: after, length: ns.length - after)).location != NSNotFound {
            return nil
        }
        return first
    }

    public func replace(_ snapshot: FieldSnapshot, with rewrite: String, in field: TextFieldAccess,
                        env: WriteEnvironment) async -> WriteOutcome {
        guard snapshot.capturable else { return .failed(.notCapturable) }
        guard focusOK(field, env) else { return .failed(.focusMoved) }
        guard let value = field.readValue() else { return .failed(.unreadable) }
        guard var r = Self.locate(snapshot.text, in: value, hint: snapshot.range) else { return .failed(.textChanged) }
        let ns = value as NSString

        if let sel = field.readSelectedRange(), sel.length > 0, sel.location == NSMaxRange(r), NSMaxRange(sel) == ns.length {
            r.length += sel.length
        }
        let prefix = ns.substring(to: r.location)
        let suffix = ns.substring(from: NSMaxRange(r))
        let expected = prefix + rewrite + suffix
        var lastFailure: WriteFailure = .noMethod

        for m in order(for: field) {
            guard focusOK(field, env) else { return .failed(.focusMoved) }
            guard field.readValue() == value else { return .failed(.textChanged) }
            var attempted = false
            switch m {
            case .axSelectedText:
                if field.setSelectedRange(r), field.readSelectedRange() == r {
                    attempted = field.setSelectedText(rewrite)
                }
            case .axValue:
                attempted = field.setValue(expected)
            case .keysClipboard:
                guard await select(r, in: field, value: value, original: ns.substring(with: r), env: env) else { continue }
                guard focusOK(field, env) else { return .failed(.focusMoved) }
                env.setClipboard(rewrite)
                await env.pause(ms: 40)
                env.sendPaste()
                await env.pause(ms: pasteSettleMs)
                env.restoreClipboard()
                attempted = true
            case .none, .editor: continue
            }
            guard attempted else { continue }

            let late = m == .keysClipboard
            switch await verify(field, expected: expected, prefix: prefix, rewrite: rewrite, before: value, env: env,
                                tries: late ? lateVerifyTries : verifyTries) {
            case .ok: return .written(m)
            case .unchanged where late: return .failed(.noMethod)
            case .unchanged: lastFailure = .noMethod; continue
            case .wrong: return .failed(.verifyFailed)
            }
        }
        return .failed(lastFailure)
    }

    private func focusOK(_ field: TextFieldAccess, _ env: WriteEnvironment) -> Bool {
        guard let f = env.focusedField() else { return false }
        return f.isSame(as: field)
    }

    private func select(_ r: NSRange, in field: TextFieldAccess, value: String, original: String, env: WriteEnvironment) async -> Bool {
        let len = (value as NSString).length
        let sel = field.readSelectedRange()

        let tailSelected = sel.map { $0.length > 0 && NSMaxRange($0) == len && $0.location == NSMaxRange(r) } ?? false
        if r.location == 0 && (NSMaxRange(r) == len || tailSelected) {
            env.sendSelectAll()
            await env.pause(ms: 40)
            return true
        }
        if field.setSelectedRange(r), field.readSelectedRange() == r { return true }
        if let s = field.readSelectedRange(), s.length == 0, s.location == NSMaxRange(r) {
            env.sendShiftLeft(original.count)
            await env.pause(ms: 40)
            if let after = field.readSelectedRange() { return after == r }
            return true
        }
        return false
    }

    enum Verify { case ok, unchanged, wrong }

    private func verify(_ field: TextFieldAccess, expected: String, prefix: String, rewrite: String, before: String,
                        env: WriteEnvironment, tries: Int) async -> Verify {
        var last: String? = nil
        for i in 0..<tries {
            if i > 0 { await env.pause(ms: verifyStepMs) }
            last = field.readValue()
            guard let v = last else { continue }
            if v == expected || WriteVerify.sameText(v, expected) { return .ok }

            if v.hasPrefix(prefix + rewrite), let s = field.readSelectedRange(), s.length > 0,
               NSMaxRange(s) == (v as NSString).length, s.location == (prefix + rewrite as NSString).length { return .ok }
        }
        return last == nil || last == before ? .unchanged : .wrong
    }
}

public enum WriteVerify {
    public static func normalized(_ s: String) -> String {
        var t = s
        for (a, b) in [("\u{2018}", "'"), ("\u{2019}", "'"), ("\u{201C}", "\""), ("\u{201D}", "\""), ("\u{00A0}", " "), ("\r\n", "\n"), ("\r", "\n"), ("\u{2028}", "\n")] {
            t = t.replacingOccurrences(of: a, with: b)
        }
        return t.split(separator: "\n", omittingEmptySubsequences: false).map { $0.trimmingCharacters(in: .whitespaces) }
            .joined(separator: "\n").trimmingCharacters(in: .whitespacesAndNewlines)
    }

    public static func sameText(_ a: String, _ b: String) -> Bool { normalized(a) == normalized(b) }
}

public struct FieldWatch {
    public private(set) var watched: FieldSnapshot?
    public private(set) var lastEmitted: FieldSnapshot?
    public init() {}

    public mutating func begin(_ s: FieldSnapshot) { watched = s; lastEmitted = s }
    public mutating func end() { watched = nil; lastEmitted = nil }

    public mutating func observe(_ s: FieldSnapshot?) -> FieldSnapshot? {
        guard let w = watched, let s, s.fieldID == w.fieldID else { return nil }
        guard let last = lastEmitted, s.text != last.text || s.capturable != last.capturable else { return nil }
        lastEmitted = s
        return s
    }

    public var approveTarget: FieldSnapshot? { lastEmitted ?? watched }
}
