import Carbon.HIToolbox
import AppKit

final class HotKeys {
    static let shared = HotKeys()
    private var handlers: [UInt32: () -> Void] = [:]
    private var refs: [UInt32: EventHotKeyRef] = [:]
    private var next: UInt32 = 1
    private var installed = false

    private(set) var combos: [UInt32: (keyCode: Int, modifiers: Int)] = [:]

    @discardableResult func fire(keyCode: Int, modifiers: Int) -> Bool {
        guard let id = combos.first(where: { $0.value.keyCode == keyCode && $0.value.modifiers == modifiers })?.key, let h = handlers[id] else { return false }
        h(); return true
    }

    @discardableResult
    func register(keyCode: Int, modifiers: Int, _ handler: @escaping () -> Void) -> UInt32 {
        installIfNeeded()
        let id = next; next += 1
        var ref: EventHotKeyRef?
        let hkID = EventHotKeyID(signature: OSType(0x50434F41), id: id)
        let st = RegisterEventHotKey(UInt32(keyCode), UInt32(modifiers), hkID, GetApplicationEventTarget(), 0, &ref)
        if st == noErr, let ref { refs[id] = ref; handlers[id] = handler; combos[id] = (keyCode, modifiers) }
        return id
    }

    func unregister(_ id: UInt32) {
        if let r = refs.removeValue(forKey: id) { UnregisterEventHotKey(r) }
        handlers[id] = nil; combos[id] = nil
    }

    private func installIfNeeded() {
        guard !installed else { return }
        installed = true
        var spec = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
        InstallEventHandler(GetApplicationEventTarget(), { _, event, _ -> OSStatus in
            var hk = EventHotKeyID()
            GetEventParameter(event, EventParamName(kEventParamDirectObject), EventParamType(typeEventHotKeyID), nil,
                              MemoryLayout<EventHotKeyID>.size, nil, &hk)
            DispatchQueue.main.async { HotKeys.shared.handlers[hk.id]?() }
            return noErr
        }, 1, &spec, nil, nil)
    }
}
