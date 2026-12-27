import Foundation

public struct CoachEvent: Codable, Equatable {
    public var id: String
    public var ts: String
    public var source: String
    public var app: String
    public var original: String
    public var rewrite: String
    public var decision: String
    public var finalText: String
    public var latencyMs: Int
    public var modelVersion: String
    public var trigger: String?
    public var fieldRole: String?
    public var writeMethod: String?
    public var timeToActionMs: Int?
    public var postEdit: String?
    public var arm: String?
    public var explore: Bool?

    public var spans: [LoggedSpan]?

    public var segments: [LoggedSegment]?

    public var sttRaw: String?

    public var sttAudioRef: String?

    public var versions: [LoggedVersion]?

    public var approvedVersion: Int?

    public var promptVersion: String?

    public var rewriteSize: String?

    public var contextChars: Int?
    public var endpoint: String?
    public var hints: [String]?

    enum CodingKeys: String, CodingKey {
        case id, ts, source, app, original, rewrite, decision
        case finalText = "final_text", latencyMs = "latency_ms", modelVersion = "model_version"
        case trigger, fieldRole = "field_role", writeMethod = "write_method"
        case timeToActionMs = "time_to_action_ms", postEdit = "post_edit", arm, explore, spans, segments
        case sttRaw = "stt_raw", sttAudioRef = "stt_audio_ref", versions, approvedVersion = "approved_version", promptVersion = "prompt_version"
        case rewriteSize = "rewrite_size", contextChars = "context_chars"
        case endpoint, hints
    }

    public init(id: String = UUID().uuidString, ts: Date = Date(), source: String, app: String, original: String,
                rewrite: String, decision: String, finalText: String, latencyMs: Int, modelVersion: String,
                trigger: String? = nil, fieldRole: String? = nil, writeMethod: String? = nil,
                timeToActionMs: Int? = nil, postEdit: String? = nil, arm: String? = nil, explore: Bool? = nil) {
        self.id = id; self.ts = EventLog.iso(ts); self.source = source; self.app = app; self.original = original
        self.rewrite = rewrite; self.decision = decision; self.finalText = finalText; self.latencyMs = latencyMs
        self.modelVersion = modelVersion; self.trigger = trigger; self.fieldRole = fieldRole; self.writeMethod = writeMethod
        self.timeToActionMs = timeToActionMs; self.postEdit = postEdit; self.arm = arm; self.explore = explore
    }

    public func withPostEdit(_ text: String, at: Date = Date()) -> CoachEvent {
        var e = self
        e.ts = EventLog.iso(at)
        e.postEdit = String(text.prefix(PostEditWatcher.maxChars))
        return e
    }
}

public final class EventLog {
    public let path: String
    private let queue = DispatchQueue(label: "promptcoach.eventlog")

    public init(path: String) { self.path = path }

    static func iso(_ d: Date) -> String {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        f.timeZone = .current
        return f.string(from: d)
    }

    public func append(_ e: CoachEvent) throws {
        let enc = JSONEncoder()
        enc.outputFormatting = [.withoutEscapingSlashes]
        var data = try enc.encode(e)
        data.append(0x0A)
        try queue.sync {
            let url = URL(fileURLWithPath: path)
            try FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
            if !FileManager.default.fileExists(atPath: path) {
                FileManager.default.createFile(atPath: path, contents: nil, attributes: [.posixPermissions: 0o600])
            }
            let h = try FileHandle(forWritingTo: url)
            defer { try? h.close() }
            try h.seekToEnd()
            try h.write(contentsOf: data)
            try h.synchronize()
        }
    }

    public func readAll() -> [CoachEvent] {
        guard let s = try? String(contentsOfFile: path, encoding: .utf8) else { return [] }
        let dec = JSONDecoder()
        return s.split(separator: "\n").compactMap { try? dec.decode(CoachEvent.self, from: Data($0.utf8)) }
    }
}

public struct CoachStats: Equatable {
    public var todayCount = 0
    public var approved = 0
    public var denied = 0
    public var modelVersion = "-"

    public var approveRate: Double? { approved + denied == 0 ? nil : Double(approved) / Double(approved + denied) }

    public static func compute(_ events: [CoachEvent], now: Date = Date(), calendar: Calendar = .current) -> CoachStats {
        var s = CoachStats()
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        var newest = Date.distantPast
        for e in events {
            let d = f.date(from: e.ts)
            if let d, !e.modelVersion.isEmpty, e.modelVersion != "unknown", d >= newest { newest = d; s.modelVersion = e.modelVersion }
            if let d, calendar.isDate(d, inSameDayAs: now) {
                s.todayCount += 1
                if e.decision == "approve" { s.approved += 1 }
                if e.decision == "deny" { s.denied += 1 }
            }
        }
        return s
    }
}
