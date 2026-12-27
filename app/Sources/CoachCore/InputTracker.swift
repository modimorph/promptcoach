import Foundation

public struct KeyInput {
    public var chars: String
    public var keyCode: UInt16
    public var command: Bool
    public var control: Bool
    public var option: Bool
    public var shift: Bool
    public var origin: KeyOrigin
    public init(chars: String, keyCode: UInt16 = 0, command: Bool = false, control: Bool = false, option: Bool = false,
                shift: Bool = false, origin: KeyOrigin = .hardware) {
        self.chars = chars; self.keyCode = keyCode; self.command = command; self.control = control; self.option = option
        self.shift = shift; self.origin = origin
    }

    public var isPaste: Bool { command && (chars.lowercased() == "v" || keyCode == 9) }
    public var insertsText: Bool {
        guard !command, !control, !chars.isEmpty else { return false }
        return chars.unicodeScalars.allSatisfy { s in
            s.value >= 0x20 && s.value != 0x7F && !(0xF700...0xF8FF).contains(s.value)
        }
    }
}

public enum InsertKind: String { case typed, stt, paste, other, none }

public struct Capture: Equatable {
    public var text: String
    public var source: String

    public var spans: Provenance

    public var quietSince: Date?
    public init(text: String, source: String, spans: Provenance? = nil, quietSince: Date? = nil) {
        self.text = text; self.source = source
        self.spans = spans ?? Provenance([Span(source == "stt" ? .stt : .typed, text)])
        self.quietSince = quietSince
    }

    public var editableText: String { spans.editableText }
}

public final class InputTracker {
    public private(set) var text = ""

    public private(set) var prov = Provenance()

    public var tainted: Bool { prov.hasLocked }
    public private(set) var usedSTT = false
    public private(set) var lastInsert: InsertKind = .none

    public var config: CaptureConfig

    private var pendingTyped = ""
    private var pendingStamp = Date.distantPast
    private var pasteArmedUntil = Date.distantPast
    private var pasteFromSTT = false
    private var lastSTTPasteKey = Date.distantPast
    private var sttQueue: [(String, Date)] = []
    private var clipboardTexts: [(String, Date)] = []
    private var currentClipboard: String?
    private var lastTransient = Date.distantPast

    private var holdOpen = false
    private var holdEndedAt = Date.distantPast
    private var sessionOpen = false
    private var sessionTouched = Date.distantPast
    private var sessionEndedAt = Date.distantPast
    private var lastSTTInsert = Date.distantPast

    private var dictationUntil = Date.distantPast
    private var dictationStopped = false
    private var lastClipboardChange = Date.distantPast

    public private(set) var lastPasteWasSTT = false

    public private(set) var lastPasteWasDictation = false

    public var pasteWindow: TimeInterval = 1.5
    public var typedWindow: TimeInterval = 2.0
    public var sttWindow: TimeInterval = 5.0

    public init(config: CaptureConfig = CaptureConfig()) { self.config = config }

    public func key(_ k: KeyInput, at now: Date = Date()) {
        expire(now)
        if k.isPaste {
            pasteArmedUntil = now.addingTimeInterval(pasteWindow)
            let dict = dictationPaste(k.origin, at: now)
            pasteFromSTT = isSTT(k.origin) || dict
            lastPasteWasDictation = dict
            lastPasteWasSTT = pasteFromSTT
            if pasteFromSTT { lastSTTPasteKey = now }
            return
        }
        if k.insertsText { pendingTyped += k.chars; pendingStamp = now }

        else if (k.keyCode == 36 || k.keyCode == 76), !k.command, !k.control { pendingTyped += "\n"; pendingStamp = now }
    }

    public func noteSTT(_ s: String, at now: Date = Date()) {
        sttQueue.append((s, now))
    }

    public func noteClipboard(_ s: String?, at now: Date = Date()) {
        noteClipboard(PasteboardChange(types: ["public.utf8-plain-text"], text: s), at: now)
    }

    public func noteClipboard(_ c: PasteboardChange, at now: Date = Date()) {
        lastClipboardChange = now
        if c.isTransient { lastTransient = now; return }
        currentClipboard = c.text
        if let s = c.text, !s.isEmpty { clipboardTexts.append((s, now)) }
    }

    public func voice(_ e: VoiceEvent, at now: Date = Date()) {
        switch e {
        case .holdStart: holdOpen = true
        case .holdEnd: if holdOpen { holdOpen = false; holdEndedAt = now }
        case .cancel: holdOpen = false
        case .sessionStart: sessionOpen = true; sessionTouched = now; holdOpen = false
        case .sessionEnd: if sessionOpen { sessionOpen = false; sessionEndedAt = now }
        }
    }

    public func dictation(_ e: DictationEvent, at now: Date = Date()) {
        switch e {
        case .start:
            dictationUntil = now.addingTimeInterval(config.dictationMaxRecordSec + config.dictationAwaitSec)
            dictationStopped = false
        case .stop:
            dictationUntil = now.addingTimeInterval(config.dictationAwaitSec)
            dictationStopped = true
        case .cancel:
            dictationUntil = .distantPast
        }
    }

    public func dictationOpen(at now: Date) -> Bool { now <= dictationUntil }

    private func dictationPaste(_ o: KeyOrigin, at now: Date) -> Bool {
        guard dictationOpen(at: now) else { return false }
        let clipFresh = now.timeIntervalSince(lastClipboardChange) <= config.dictationClipboardLeadSec
            && lastClipboardChange <= now.addingTimeInterval(0.05)
        guard clipFresh else { return false }
        var synthetic = false
        if case .synthetic = o { synthetic = true }
        guard synthetic || dictationStopped else { return false }
        dictationUntil = .distantPast
        return true
    }

    public func voiceActive(at now: Date) -> Bool {
        if holdOpen { return true }
        if sessionOpen {
            if now.timeIntervalSince(max(sessionTouched, lastSTTInsert)) <= config.sessionIdleSec { return true }
            sessionOpen = false; sessionEndedAt = now
        }
        let lastEnd = max(holdEndedAt, sessionEndedAt)
        return now.timeIntervalSince(lastEnd) <= config.voiceGraceSec
    }

    public func focusChanged(to value: String, at now: Date = Date()) {
        text = value
        prov = Provenance(locked: value)
        usedSTT = false
        pendingTyped = ""
        lastInsert = .none
    }

    public func markProgrammaticWrite(value: String) {
        text = value
        prov = Provenance(locked: value)
        usedSTT = false
        pendingTyped = ""
        pasteArmedUntil = .distantPast
    }

    @discardableResult
    public func valueChanged(_ new: String, at now: Date = Date()) -> InsertKind {
        expire(now)
        if new == text { return .none }
        let d = Self.splice(old: text, new: new)
        defer {
            text = new
            if new.isEmpty { prov = Provenance(); usedSTT = false; pendingTyped = "" }
            if prov.text != new { prov = Provenance(locked: new) }
        }
        guard !d.inserted.isEmpty else { prov.replace(d.range, with: "", kind: .typed); lastInsert = .none; return .none }

        let kind = classify(d.inserted, at: now)
        lastInsert = kind
        let spanKind: SpanKind
        switch kind {
        case .typed: spanKind = .typed
        case .stt: usedSTT = true; lastSTTInsert = now; spanKind = .stt
        case .paste: spanKind = .pasted
        default: spanKind = .other
        }

        if spanKind == .pasted, let c = pasteCandidate(in: d.inserted), let r = d.inserted.range(of: c), c != d.inserted {
            let pre = String(d.inserted[..<r.lowerBound]), post = String(d.inserted[r.upperBound...])
            prov.replace(d.range, with: post, kind: .typed)
            prov.replace(d.range.lowerBound..<d.range.lowerBound, with: c, kind: .pasted)
            prov.replace(d.range.lowerBound..<d.range.lowerBound, with: pre, kind: .typed)
            return kind
        }
        prov.replace(d.range, with: d.inserted, kind: spanKind)
        return kind
    }

    public var capture: Capture? {
        let t = prov.editableText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !t.isEmpty else { return nil }
        return Capture(text: text, source: prov.hasSTT ? "stt" : "typed", spans: prov)
    }

    private func isSTT(_ o: KeyOrigin) -> Bool {
        if case .synthetic(let id) = o { return config.sttBundleIDs.contains(id) }
        return false
    }

    private func classify(_ ins: String, at now: Date) -> InsertKind {
        let voice = voiceActive(at: now)
        let transientRecent = now.timeIntervalSince(lastTransient) <= config.transientWindowSec

        if now <= pasteArmedUntil {
            pasteArmedUntil = .distantPast
            if pasteFromSTT { return .stt }
            if transientRecent && voice { return .stt }
            return .paste
        }

        if !pendingTyped.isEmpty {
            if pendingTyped.hasPrefix(ins) {
                pendingTyped.removeFirst(ins.count)
                return .typed
            }
            if ins.count <= pendingTyped.count + 2, !matchesClipboard(ins) {
                pendingTyped = ""
                return .typed
            }
        }

        if matchesClipboard(ins) { return .paste }

        if transientRecent {
            let sttKey = now.timeIntervalSince(lastSTTPasteKey) <= config.transientWindowSec
            return (voice || sttKey) ? .stt : .paste
        }

        if let i = sttQueue.firstIndex(where: { Self.norm($0.0) == Self.norm(ins) || $0.0.contains(ins) }) {
            sttQueue.remove(at: i)
            return .stt
        }

        if voice { return .stt }
        return .other
    }

    private func pasteCandidate(in ins: String) -> String? {
        var cands = clipboardTexts.map(\.0)
        if let c = currentClipboard { cands.append(c) }
        return cands.filter { $0.count >= 2 && ins.contains($0) }.max { $0.count < $1.count }
    }

    private func matchesClipboard(_ ins: String) -> Bool {
        guard ins.count > 1 else { return false }
        var cands = clipboardTexts.map(\.0)
        if let c = currentClipboard { cands.append(c) }
        return cands.contains { c in
            guard !c.isEmpty else { return false }
            if c == ins || Self.norm(c) == Self.norm(ins) { return true }
            if c.count >= 2, ins.contains(c) { return true }
            if ins.count >= 12, c.contains(ins) { return true }
            return false
        }
    }

    private func expire(_ now: Date) {
        if !pendingTyped.isEmpty, now.timeIntervalSince(pendingStamp) > typedWindow { pendingTyped = "" }
        sttQueue.removeAll { now.timeIntervalSince($0.1) > sttWindow }
        clipboardTexts.removeAll { now.timeIntervalSince($0.1) > 30 }
    }

    static func norm(_ s: String) -> String {
        s.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
    }

    static func splice(old: String, new: String) -> (range: Range<Int>, inserted: String) {
        let o = Array(old), n = Array(new)
        var p = 0
        while p < o.count, p < n.count, o[p] == n[p] { p += 1 }
        var s = 0
        while s < o.count - p, s < n.count - p, o[o.count - 1 - s] == n[n.count - 1 - s] { s += 1 }
        return (p..<(o.count - s), String(n[p..<(n.count - s)]))
    }

    static func diff(old: String, new: String) -> (inserted: String, removed: Int) {
        let o = Array(old), n = Array(new)
        var p = 0
        while p < o.count, p < n.count, o[p] == n[p] { p += 1 }
        var s = 0
        while s < o.count - p, s < n.count - p, o[o.count - 1 - s] == n[n.count - 1 - s] { s += 1 }
        return (String(n[p..<(n.count - s)]), o.count - p - s)
    }
}
