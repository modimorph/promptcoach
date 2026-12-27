import AppKit
import CoachCore

final class KeyMonitor {
    var onKey: ((KeyInput) -> Void)?
    var onVoice: ((VoiceEvent) -> Void)?

    var onDictation: ((DictationEvent) -> Void)?
    var dictation = ShiftDictationInterpreter(config: CaptureConfig.load())

    var onMouseDown: ((MouseInfo) -> Void)?

    var onMouseUp: ((MouseInfo) -> Void)?
    struct MouseInfo { var point: CGPoint; var clickState: Int; var option: Bool; var left: Bool; var shift = false }
    var voice = VoiceKeyInterpreter(config: CaptureConfig.load())
    private var tap: CFMachPort?
    private let ownPID = ProcessInfo.processInfo.processIdentifier
    private let debug = ProcessInfo.processInfo.environment["PROMPTCOACH_DEBUG_KEYS"] == "1"

    static var hasPermission: Bool { CGPreflightListenEventAccess() }

    private var thread: Thread?

    func start() -> Bool {
        let mask = CGEventMask(1 << CGEventType.keyDown.rawValue) | CGEventMask(1 << CGEventType.flagsChanged.rawValue)
            | CGEventMask(1 << CGEventType.leftMouseDown.rawValue) | CGEventMask(1 << CGEventType.rightMouseDown.rawValue)
            | CGEventMask(1 << CGEventType.otherMouseDown.rawValue) | CGEventMask(1 << CGEventType.leftMouseUp.rawValue)
        let cb: CGEventTapCallBack = { _, type, event, refcon in
            let me = Unmanaged<KeyMonitor>.fromOpaque(refcon!).takeUnretainedValue()
            if type == .tapDisabledByTimeout || type == .tapDisabledByUserInput {
                if let t = me.tap { CGEvent.tapEnable(tap: t, enable: true) }
                return Unmanaged.passUnretained(event)
            }
            if type == .leftMouseDown || type == .rightMouseDown || type == .otherMouseDown || type == .leftMouseUp {
                let m = MouseInfo(point: event.location, clickState: Int(event.getIntegerValueField(.mouseEventClickState)),
                                  option: event.flags.contains(.maskAlternate), left: type == .leftMouseDown || type == .leftMouseUp,
                                  shift: event.flags.contains(.maskShift))
                if type == .leftMouseUp { DispatchQueue.main.async { me.onMouseUp?(m) } }
                else { DispatchQueue.main.async { me.onMouseDown?(m) } }
                return Unmanaged.passUnretained(event)
            }
            if let raw = RawKey(type, event) { DispatchQueue.main.async { me.handle(raw) } }
            return Unmanaged.passUnretained(event)
        }
        guard let t = CGEvent.tapCreate(tap: .cgSessionEventTap, place: .tailAppendEventTap, options: .listenOnly,
                                        eventsOfInterest: mask, callback: cb,
                                        userInfo: Unmanaged.passUnretained(self).toOpaque()) else { return false }
        tap = t
        let th = Thread {
            let src = CFMachPortCreateRunLoopSource(nil, t, 0)
            CFRunLoopAddSource(CFRunLoopGetCurrent(), src, .commonModes)
            CGEvent.tapEnable(tap: t, enable: true)
            CFRunLoopRun()
        }
        th.name = "PromptCoach.keytap"
        th.qualityOfService = .userInteractive
        th.start()
        thread = th
        return true
    }

    struct RawKey {
        var flagsChanged: Bool
        var keyCode: Int
        var flags: CGEventFlags
        var chars: String
        var pid: pid_t
        var state: Int64
        var userData: Int64
        init?(_ type: CGEventType, _ event: CGEvent) {
            userData = event.getIntegerValueField(.eventSourceUserData)
            if userData == SystemWriteEnv.ownTag { return nil }
            flagsChanged = type == .flagsChanged
            keyCode = Int(event.getIntegerValueField(.keyboardEventKeycode))
            flags = event.flags
            pid = pid_t(event.getIntegerValueField(.eventSourceUnixProcessID))
            state = event.getIntegerValueField(.eventSourceStateID)
            if flagsChanged { chars = "" } else {
                var len = 0
                var buf = [UniChar](repeating: 0, count: 8)
                event.keyboardGetUnicodeString(maxStringLength: 8, actualStringLength: &len, unicodeString: &buf)
                chars = String(utf16CodeUnits: buf, count: len)
            }
        }
    }

    private func handle(_ e: RawKey) {
        let now = Date()
        let f = e.flags
        if e.flagsChanged {
            let others = f.contains(.maskCommand) || f.contains(.maskAlternate) || f.contains(.maskControl) || f.contains(.maskSecondaryFn)
            let ds = dictation.flags(shift: f.contains(.maskShift), others: others, at: now)
            if debug, !ds.isEmpty { NSLog("PromptCoach keys: dictation %@", "\(ds)") }
            for d in ds { onDictation?(d) }
            guard voice.config.voiceKeyCodes.contains(e.keyCode) else { return }
            let isDown = f.contains(.maskSecondaryFn)
            if debug { NSLog("PromptCoach keys: voice key %d down=%d %@", e.keyCode, isDown ? 1 : 0, origin(e).debugText) }
            for v in voice.voiceKey(isDown: isDown, at: now) { onVoice?(v) }
            return
        }
        for v in voice.keyDown(keyCode: e.keyCode, at: now) { onVoice?(v) }
        for d in dictation.keyDown(keyCode: e.keyCode, at: now) { onDictation?(d) }
        let command = f.contains(.maskCommand)

        let isPaste = command && (e.keyCode == 9 || e.chars.lowercased() == "v")
        let o = isPaste ? origin(e) : (.hardware, "")
        let k = KeyInput(chars: e.chars, keyCode: UInt16(e.keyCode), command: command, control: f.contains(.maskControl),
                         option: f.contains(.maskAlternate), shift: f.contains(.maskShift), origin: o.origin)
        if debug, isPaste { NSLog("PromptCoach keys: Cmd+V %@", o.debugText) }
        onKey?(k)
    }

    private func origin(_ e: RawKey) -> (origin: KeyOrigin, debugText: String) {
        let text = "pid=\(e.pid) state=\(e.state) userData=\(e.userData)"
        guard e.pid > 0, e.pid != ownPID else { return (.hardware, text) }
        let id = NSRunningApplication(processIdentifier: e.pid)?.bundleIdentifier ?? "pid:\(e.pid)"
        return (.synthetic(bundleID: id), text + " bundle=\(id)")
    }
}
