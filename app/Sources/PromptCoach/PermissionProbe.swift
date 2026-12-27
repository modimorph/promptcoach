import AppKit
import ApplicationServices
import IOKit.hid
import Security
import CoachCore

enum PermissionProbe {
    static func ax() -> Bool { AXIsProcessTrusted() }

    static func input() -> Bool { CGPreflightListenEventAccess() || hidAccess() == kIOHIDAccessTypeGranted }

    static func hidAccess() -> IOHIDAccessType { IOHIDCheckAccess(kIOHIDRequestTypeListenEvent) }

    static func hidText() -> String {
        switch hidAccess() {
        case kIOHIDAccessTypeGranted: return "granted"
        case kIOHIDAccessTypeDenied: return "denied"
        default: return "unknown (no entry yet)"
        }
    }

    static let cdhash: String? = {
        var code: SecCode?
        guard SecCodeCopySelf([], &code) == errSecSuccess, let code else { return nil }
        var st: SecStaticCode?
        guard SecCodeCopyStaticCode(code, [], &st) == errSecSuccess, let st else { return nil }
        var info: CFDictionary?
        guard SecCodeCopySigningInformation(st, SecCSFlags(rawValue: kSecCSSigningInformation), &info) == errSecSuccess,
              let d = info as? [String: Any], let u = d[kSecCodeInfoUnique as String] as? Data else { return nil }
        return u.map { String(format: "%02x", $0) }.joined()
    }()

    static func freshCheck(_ done: @escaping (Bool?, Bool?) -> Void) {
        guard let exe = Bundle.main.executablePath else { done(nil, nil); return }
        DispatchQueue.global(qos: .utility).async {
            let p = Process(); let out = Pipe()
            p.executableURL = URL(fileURLWithPath: exe)
            p.arguments = ["--check-permissions"]
            p.standardOutput = out; p.standardError = FileHandle.nullDevice
            var ax: Bool?, im: Bool?
            if (try? p.run()) != nil {
                p.waitUntilExit()
                let s = String(decoding: out.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
                for line in s.split(separator: "\n") {
                    if line.hasPrefix("Accessibility:") { ax = line.contains("GRANTED") }
                    if line.hasPrefix("Input Monitoring:") { im = line.contains("GRANTED") }
                }
            }
            DispatchQueue.main.async { done(ax, im) }
        }
    }

    @discardableResult
    static func reset(_ k: PermissionKind) -> Int32 {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: TCCReset.tool)
        p.arguments = TCCReset.arguments(k)
        p.standardOutput = FileHandle.nullDevice; p.standardError = FileHandle.nullDevice
        guard (try? p.run()) != nil else { return -1 }
        p.waitUntilExit()
        NSLog("PromptCoach: tccutil %@ -> %d", TCCReset.arguments(k).joined(separator: " "), p.terminationStatus)
        return p.terminationStatus
    }

    static func request(_ k: PermissionKind) {
        switch k {
        case .accessibility:
            let opts = [kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String: true] as CFDictionary
            _ = AXIsProcessTrustedWithOptions(opts)
        case .inputMonitoring:
            _ = CGRequestListenEventAccess()
            _ = IOHIDRequestAccess(kIOHIDRequestTypeListenEvent)
        }
    }
}
