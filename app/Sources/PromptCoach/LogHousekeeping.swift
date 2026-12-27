import Foundation

enum LogHousekeeping {
    static let limits: [(String, Int)] = [
        ("~/cluster/prompt-coach/logs/spec-metrics.jsonl", 5_000_000),
        ("~/cluster/prompt-coach/logs/launchd-app.log", 5_000_000),
    ]

    static func run() {
        for (raw, max) in limits { trim(NSString(string: raw).expandingTildeInPath, max: max) }
    }

    static func trim(_ path: String, max: Int) {
        let fm = FileManager.default
        guard let sz = (try? fm.attributesOfItem(atPath: path)[.size] as? Int) ?? nil, sz > max else { return }
        try? fm.removeItem(atPath: path + ".1")
        try? fm.copyItem(atPath: path, toPath: path + ".1")
        if let h = FileHandle(forWritingAtPath: path) { try? h.truncate(atOffset: 0); try? h.close() }
    }
}
