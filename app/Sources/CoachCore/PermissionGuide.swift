import Foundation
import CoreGraphics

public enum PermissionKind: String, CaseIterable, Sendable {
    case accessibility, inputMonitoring

    public var tccService: String { self == .accessibility ? "Accessibility" : "ListenEvent" }
    public var paneAnchor: String { self == .accessibility ? "Privacy_Accessibility" : "Privacy_ListenEvent" }

    public var paneURLs: [String] {
        ["x-apple.systempreferences:com.apple.settings.PrivacySecurity.extension?\(paneAnchor)",
         "x-apple.systempreferences:com.apple.preference.security?\(paneAnchor)"]
    }
    public var title: String { self == .accessibility ? "Accessibility" : "Input Monitoring" }
}

public enum TCCReset {
    public static let bundleID = "local.promptcoach.app"
    public static let tool = "/usr/bin/tccutil"
    public static func arguments(_ k: PermissionKind) -> [String] { ["reset", k.tccService, bundleID] }
}

public enum StaleHint: Equatable, Sendable {
    case none
    case waitingForSwitch
    case oldBuild
    case stuck
}

public enum StaleDetector {

    public static let stuckAfter: TimeInterval = 15

    public static func evaluate(granted: Bool, paneOpenedAt: Date?, now: Date,
                                lastGrantedCDHash: String?, currentCDHash: String?) -> StaleHint {
        if granted { return .none }
        if let last = lastGrantedCDHash, let cur = currentCDHash, !last.isEmpty, last != cur { return .oldBuild }
        guard let opened = paneOpenedAt else { return .none }
        return now.timeIntervalSince(opened) >= stuckAfter ? .stuck : .waitingForSwitch
    }

    public static func message(_ h: StaleHint, _ k: PermissionKind) -> String? {
        switch h {
        case .none: return nil
        case .waitingForSwitch: return "Switch PromptCoach on in System Settings. This ticks by itself."
        case .oldBuild: return "The switch belongs to an older build. Click Reset and re-add, then switch it on again."
        case .stuck: return "Switched on and still not ticking? It may be an old build: Reset and re-add, or Relaunch."
        }
    }
}

public struct GrantRecord: Codable, Equatable, Sendable {
    public var cdhash: String
    public var ax: Bool
    public var input: Bool
    public init(cdhash: String, ax: Bool, input: Bool) { self.cdhash = cdhash; self.ax = ax; self.input = input }
}

public struct GrantStore {
    public let path: String
    public init(path: String = NSString("~/.config/prompt-coach/grants.json").expandingTildeInPath) { self.path = path }
    public func load() -> GrantRecord? {
        guard let d = FileManager.default.contents(atPath: path) else { return nil }
        return try? JSONDecoder().decode(GrantRecord.self, from: d)
    }

    public func remember(cdhash: String?, ax: Bool, input: Bool) {
        guard let cdhash, ax || input else { return }
        let r = GrantRecord(cdhash: cdhash, ax: ax, input: input)
        if load() == r { return }
        try? FileManager.default.createDirectory(atPath: (path as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
        if let d = try? JSONEncoder().encode(r) { FileManager.default.createFile(atPath: path, contents: d) }
    }
    public func clear() { try? FileManager.default.removeItem(atPath: path) }

    public func lastGranted(_ k: PermissionKind) -> String? {
        guard let r = load() else { return nil }
        return (k == .accessibility ? r.ax : r.input) ? r.cdhash : nil
    }
}

public struct AXNode: Equatable, Sendable {
    public var role: String
    public var text: String
    public var frame: CGRect
    public var row: Int?
    public init(role: String, text: String, frame: CGRect, row: Int? = nil) {
        self.role = role; self.text = text; self.frame = frame; self.row = row
    }
}

public enum GuideTargetKind: Equatable, Sendable {
    case rowSwitch
    case row
    case addButton
}

public struct GuideTarget: Equatable, Sendable {
    public var kind: GuideTargetKind
    public var rect: CGRect
    public var labelIndex: Int?
    public init(kind: GuideTargetKind, rect: CGRect, labelIndex: Int? = nil) { self.kind = kind; self.rect = rect; self.labelIndex = labelIndex }
}

public enum GuideGeometry {

    public static let appNames: Set<String> = ["PromptCoach", "Prompt Coach"]
    static let textRoles: Set<String> = ["AXStaticText", "AXTextField", "AXCell", "AXButton", "AXRow"]
    static let switchRoles: Set<String> = ["AXSwitch", "AXCheckBox", "AXToggle"]
    static let addTitles: Set<String> = ["+", "Add", "add", "Add Item", "Add item"]

    public static func rowTarget(in nodes: [AXNode]) -> GuideTarget? {
        guard let li = nodes.firstIndex(where: { textRoles.contains($0.role) && !$0.frame.isEmpty
            && appNames.contains($0.text.trimmingCharacters(in: .whitespaces)) }) else { return nil }
        let label = nodes[li]
        let switches = nodes.filter { switchRoles.contains($0.role) && !$0.frame.isEmpty }

        var sw: AXNode? = label.row.flatMap { r in switches.first { $0.row == r } }
        if sw == nil {
            let tol = max(label.frame.height * 0.75, 10)
            sw = switches.filter { $0.row == nil || label.row == nil }
                .filter { abs($0.frame.midY - label.frame.midY) <= tol && $0.frame.minX >= label.frame.maxX }
                .min { abs($0.frame.midY - label.frame.midY) < abs($1.frame.midY - label.frame.midY) }
        }
        if let sw { return GuideTarget(kind: .rowSwitch, rect: sw.frame, labelIndex: li) }
        return GuideTarget(kind: .row, rect: label.frame, labelIndex: li)
    }

    public static func addButton(in nodes: [AXNode]) -> GuideTarget? {
        nodes.first { $0.role == "AXButton" && !$0.frame.isEmpty && addTitles.contains($0.text.trimmingCharacters(in: .whitespaces)) }
            .map { GuideTarget(kind: .addButton, rect: $0.frame) }
    }

    public static func toAppKit(_ r: CGRect, primaryHeight: CGFloat) -> CGRect {
        CGRect(x: r.minX, y: primaryHeight - r.maxY, width: r.width, height: r.height)
    }

    public static func panelFrame(window w: CGRect, panel: CGSize, screen s: CGRect, avoid: CGRect? = nil) -> CGRect {
        let gap: CGFloat = 12
        let y = min(max(w.maxY - panel.height, s.minY + 8), s.maxY - panel.height - 8)
        let x = min(max(w.midX - panel.width / 2, s.minX + 8), s.maxX - panel.width - 8)
        let candidates = [
            CGRect(x: w.maxX + gap, y: y, width: panel.width, height: panel.height),
            CGRect(x: w.minX - gap - panel.width, y: y, width: panel.width, height: panel.height),
            CGRect(x: x, y: w.maxY + gap, width: panel.width, height: panel.height),
            CGRect(x: x, y: w.minY - gap - panel.height, width: panel.width, height: panel.height),
        ]
        if let c = candidates.first(where: { s.contains($0) && !($0.intersects(avoid ?? .null)) }) { return c }

        let px = min(w.maxX - panel.width - 16, s.maxX - panel.width - 8)
        let top = CGRect(x: px, y: min(w.maxY, s.maxY) - panel.height - 56, width: panel.width, height: panel.height)
        let bottom = CGRect(x: px, y: max(w.minY, s.minY) + 16, width: panel.width, height: panel.height)
        guard let a = avoid else { return bottom }
        if !bottom.intersects(a) && !top.intersects(a) { return abs(a.midY - bottom.midY) > abs(a.midY - top.midY) ? bottom : top }
        return bottom.intersects(a) ? top : bottom
    }
}

public enum GuideAction: Equatable, Sendable {
    case next(PermissionKind)
    case finished
}

public struct GuideFlow: Sendable {
    public private(set) var step: PermissionKind?
    public init() {}
    public mutating func start(_ k: PermissionKind) { step = k }
    public mutating func stop() { step = nil }

    public mutating func update(ax: Bool, input: Bool) -> [GuideAction] {
        guard let s = step else { return [] }
        switch s {
        case .accessibility where ax:
            if input { step = nil; return [.finished] }
            step = .inputMonitoring; return [.next(.inputMonitoring)]
        case .inputMonitoring where input:
            step = nil; return [.finished]
        default: return []
        }
    }
}

public enum TryIt {
    public static let offlineMessage = "Rewrite server offline \u{2014} start the PC"

    public enum Outcome: Equatable, Sendable {
        case rewrite(String)
        case message(String)
    }

    public static func before(server: Bool?) -> Outcome? { server == false ? .message(offlineMessage) : nil }

    public static func after(_ r: Result<String, Error>) -> Outcome {
        switch r {
        case .success(let t):
            let s = t.trimmingCharacters(in: .whitespacesAndNewlines)
            return s.isEmpty ? .message("The server sent an empty rewrite.") : .rewrite(s)
        case .failure(let e):
            if let u = e as? URLError, [.cannotConnectToHost, .timedOut, .notConnectedToInternet, .networkConnectionLost,
                                        .cannotFindHost, .dnsLookupFailed].contains(u.code) { return .message(offlineMessage) }
            if case RewriteError.http(let c) = e { return .message("Rewrite server error (HTTP \(c)).") }
            return .message(offlineMessage)
        }
    }
}

public enum GuideVisibility {
    public struct Facts: Equatable, Sendable {
        public var granted: Bool
        public var settingsWindow: Bool
        public var settingsFront: Bool
        public var frameStable: Bool
        public var scanMatchesFrame: Bool
        public var hasTarget: Bool
        public init(granted: Bool, settingsWindow: Bool, settingsFront: Bool, frameStable: Bool, scanMatchesFrame: Bool, hasTarget: Bool) {
            self.granted = granted; self.settingsWindow = settingsWindow; self.settingsFront = settingsFront
            self.frameStable = frameStable; self.scanMatchesFrame = scanMatchesFrame; self.hasTarget = hasTarget
        }
    }
    public struct Decision: Equatable, Sendable {
        public var card: Bool, pointer: Bool, finished: Bool
        public init(card: Bool, pointer: Bool, finished: Bool) { self.card = card; self.pointer = pointer; self.finished = finished }
    }
    public static func decide(_ f: Facts) -> Decision {
        if f.granted { return Decision(card: false, pointer: false, finished: true) }
        guard f.settingsWindow && f.settingsFront else { return Decision(card: false, pointer: false, finished: false) }
        return Decision(card: true, pointer: f.hasTarget && f.frameStable && f.scanMatchesFrame, finished: false)
    }
}
