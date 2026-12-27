import Foundation

public struct ExcludeStore {
    public static var defaultPath: String { NSString("~/.config/prompt-coach/excluded.json").expandingTildeInPath }
    public let path: String
    public private(set) var added: [String]

    public init(path: String = ExcludeStore.defaultPath) {
        self.path = path
        if let d = try? Data(contentsOf: URL(fileURLWithPath: path)), let a = try? JSONDecoder().decode([String].self, from: d) { added = a } else { added = [] }
    }
    public func effective(base: [String]) -> Set<String> { Set(base).union(added) }
    public func isExcluded(_ id: String, base: [String]) -> Bool { effective(base: base).contains(id) }

    @discardableResult
    public mutating func toggle(_ id: String, base: [String]) -> Bool {
        guard !id.isEmpty, !base.contains(id) else { return true }
        if let i = added.firstIndex(of: id) { added.remove(at: i) } else { added.append(id) }
        save()
        return added.contains(id)
    }
    private func save() {
        let dir = (path as NSString).deletingLastPathComponent
        try? FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true)
        if let d = try? JSONEncoder().encode(added) { try? d.write(to: URL(fileURLWithPath: path), options: .atomic) }
    }
}

public struct PauseState {
    public private(set) var until: Date?
    public init() {}
    public func isPaused(at now: Date = Date()) -> Bool { until.map { now < $0 } ?? false }
    public mutating func pause(for sec: TimeInterval = 3600, at now: Date = Date()) { until = now.addingTimeInterval(sec) }
    public mutating func resume() { until = nil }
    public func remainingMin(at now: Date = Date()) -> Int { until.map { max(0, Int(ceil($0.timeIntervalSince(now) / 60))) } ?? 0 }
}

public struct ServerStatus: Equatable {
    public var lastLatencyMs: Int?
    public var reachable: Bool?
    public init() {}
    public var isOffline: Bool { reachable == false }
    public var reachText: String { reachable == nil ? "Server: not checked" : (reachable! ? "Server: reachable" : "Server: offline (no popups, text still logged)") }
    public var latencyText: String { lastLatencyMs.map { "Last rewrite: \($0) ms" } ?? "Last rewrite: -" }
}

public enum Onboarding {

    public static var markerPath: String { NSString("~/.config/prompt-coach/onboarded").expandingTildeInPath }

    public static func needed(axGranted: Bool, inputGranted: Bool, markerPath: String = Onboarding.markerPath) -> Bool {
        OnboardingMachine.shouldShow(ax: axGranted, input: inputGranted, markerExists: FileManager.default.fileExists(atPath: markerPath))
    }

    public static var resumePath: String { NSString("~/.config/prompt-coach/resume-onboarding").expandingTildeInPath }

    public static func markResume(guide: String = "", path: String = Onboarding.resumePath) {
        try? FileManager.default.createDirectory(atPath: (path as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
        FileManager.default.createFile(atPath: path, contents: Data(guide.utf8))
    }

    public static func consumeResume(path: String = Onboarding.resumePath) -> String? {
        guard let d = FileManager.default.contents(atPath: path) else { return nil }
        try? FileManager.default.removeItem(atPath: path)
        return String(decoding: d, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
    }
    public static func markDone(markerPath: String = Onboarding.markerPath) {
        try? FileManager.default.createDirectory(atPath: (markerPath as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
        FileManager.default.createFile(atPath: markerPath, contents: Data())
    }
}
