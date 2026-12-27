import Foundation

public struct StagedClip: Equatable {
    public var utt: String
    public var wav: String
    public var raw: String
    public var at: Date
}

public final class AudioStore {
    public let root: String
    public let sourceWav: String
    public let ffmpeg: String?
    public var maxAgeSec: TimeInterval = 1800
    public var maxSourceAgeSec: TimeInterval = 120
    public var bitrate = "16k"
    private(set) var staged: [StagedClip] = []
    private var lastStagedMTime: Date?
    private let fm = FileManager.default
    private let lock = NSLock()

    public init(root: String, sourceWav: String, ffmpeg: String? = AudioStore.findFFmpeg()) {
        self.root = root; self.sourceWav = sourceWav; self.ffmpeg = ffmpeg
    }

    public static func defaultRoot() -> String { NSString("~/cluster/prompt-coach/data/audio").expandingTildeInPath }
    public static func defaultSourceWav() -> String { NSTemporaryDirectory() + "hs-dictation-last.wav" }
    public static func findFFmpeg() -> String? {
        ["/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"].first { FileManager.default.isExecutableFile(atPath: $0) }
    }

    private var stagingDir: String { root + "/.staging" }

    @discardableResult
    public func stage(raw: String?, at now: Date = Date()) -> Bool {
        lock.lock(); defer { lock.unlock() }
        purge(now)
        guard let attrs = try? fm.attributesOfItem(atPath: sourceWav), let m = attrs[.modificationDate] as? Date,
              (attrs[.size] as? Int ?? 0) > 44 else { return false }
        guard now.timeIntervalSince(m) <= maxSourceAgeSec, m != lastStagedMTime else { return false }
        do {
            try fm.createDirectory(atPath: stagingDir, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
            let dst = stagingDir + "/" + UUID().uuidString + ".wav"
            try fm.copyItem(atPath: sourceWav, toPath: dst)
            lastStagedMTime = m
            let clip = StagedClip(utt: UUID().uuidString.lowercased(), wav: dst,
                                  raw: (raw ?? "").trimmingCharacters(in: .whitespacesAndNewlines), at: now)
            staged.append(clip)
            ledger(["kind": "stage", "utt": clip.utt, "ts": AudioStore.iso(now), "bytes": (attrs[.size] as? Int ?? 0),
                    "chars": clip.raw.count])
            return true
        } catch { NSLog("PromptCoach: audio stage failed: \(error)"); return false }
    }

    public func claim(eventID: String, at now: Date = Date()) -> (ref: String, raw: String)? {
        lock.lock(); defer { lock.unlock() }
        purge(now)
        guard !staged.isEmpty, let ffmpeg else { return nil }
        let clips = staged
        let day = AudioStore.dayString(now)
        let dir = root + "/" + day
        let out = dir + "/" + eventID + ".opus"
        do { try fm.createDirectory(atPath: dir, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700]) } catch { return nil }
        var args = ["-nostdin", "-loglevel", "error", "-y"]
        for c in clips { args += ["-i", c.wav] }
        if clips.count > 1 {
            let ins = (0..<clips.count).map { "[\($0):a]" }.joined()
            args += ["-filter_complex", "\(ins)concat=n=\(clips.count):v=0:a=1[a]", "-map", "[a]"]
        }
        args += ["-ac", "1", "-ar", "16000", "-c:a", "libopus", "-b:a", bitrate, "-application", "voip", out]
        guard AudioStore.run(ffmpeg, args, timeout: 8), fm.fileExists(atPath: out) else {
            try? fm.removeItem(atPath: out); return nil
        }
        try? fm.setAttributes([.posixPermissions: 0o600], ofItemAtPath: out)
        for c in clips { try? fm.removeItem(atPath: c.wav) }
        staged.removeAll()
        let ref = "audio/" + day + "/" + eventID + ".opus"
        ledger(["kind": "claim", "utts": clips.map(\.utt), "event": eventID, "ref": ref, "ts": AudioStore.iso(now)])
        return (ref, clips.map(\.raw).filter { !$0.isEmpty }.joined(separator: "\n"))
    }

    private func purge(_ now: Date) {
        let old = staged.filter { now.timeIntervalSince($0.at) > maxAgeSec }
        for c in old {
            var rec: [String: Any] = ["kind": "orphan", "utt": c.utt, "ts": AudioStore.iso(now), "staged_at": AudioStore.iso(c.at),
                                      "raw": c.raw]
            if let ref = encodeOrphan(c) { rec["ref"] = ref }
            ledger(rec)
            try? fm.removeItem(atPath: c.wav)
        }
        staged.removeAll { now.timeIntervalSince($0.at) > maxAgeSec }
    }

    @discardableResult
    public func recoverStaging(at now: Date = Date()) -> Int {
        lock.lock(); defer { lock.unlock() }
        guard let names = try? fm.contentsOfDirectory(atPath: stagingDir) else { return 0 }
        let mine = Set(staged.map(\.wav))
        var n = 0
        for name in names where name.hasSuffix(".wav") {
            let path = stagingDir + "/" + name
            if mine.contains(path) { continue }
            let m = (try? fm.attributesOfItem(atPath: path)[.modificationDate] as? Date) ?? now
            let clip = StagedClip(utt: UUID().uuidString.lowercased(), wav: path, raw: "", at: m ?? now)
            var rec: [String: Any] = ["kind": "orphan", "utt": clip.utt, "ts": AudioStore.iso(now), "staged_at": AudioStore.iso(clip.at),
                                      "raw": "", "recovered": true]
            if let ref = encodeOrphan(clip) { rec["ref"] = ref }
            ledger(rec)
            try? fm.removeItem(atPath: path)
            n += 1
        }
        return n
    }

    private func encodeOrphan(_ c: StagedClip) -> String? {
        guard let ffmpeg else { return nil }
        let day = AudioStore.dayString(c.at), dir = root + "/" + day, out = dir + "/u-" + c.utt + ".opus"
        guard (try? fm.createDirectory(atPath: dir, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])) != nil,
              AudioStore.run(ffmpeg, ["-nostdin", "-loglevel", "error", "-y", "-i", c.wav, "-ac", "1", "-ar", "16000",
                                      "-c:a", "libopus", "-b:a", bitrate, "-application", "voip", out], timeout: 8),
              fm.fileExists(atPath: out) else { return nil }
        try? fm.setAttributes([.posixPermissions: 0o600], ofItemAtPath: out)
        return "audio/" + day + "/u-" + c.utt + ".opus"
    }

    public func expire(at now: Date = Date()) {
        lock.lock(); defer { lock.unlock() }
        purge(now)
    }

    public func flushOrphans(at now: Date = Date()) {
        lock.lock(); defer { lock.unlock() }
        purge(now.addingTimeInterval(maxAgeSec + 1))
    }

    public var ledgerPath: String { root + "/stt-log.jsonl" }
    private func ledger(_ rec: [String: Any]) {
        guard let data = try? JSONSerialization.data(withJSONObject: rec, options: [.sortedKeys]) else { return }
        try? fm.createDirectory(atPath: root, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        if !fm.fileExists(atPath: ledgerPath) { fm.createFile(atPath: ledgerPath, contents: nil, attributes: [.posixPermissions: 0o600]) }
        guard let h = FileHandle(forWritingAtPath: ledgerPath) else { return }
        defer { try? h.close() }
        h.seekToEndOfFile(); h.write(data); h.write(Data([0x0a]))
    }

    static func iso(_ d: Date) -> String {
        let f = ISO8601DateFormatter(); f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]; f.timeZone = .current
        return f.string(from: d)
    }

    static func dayString(_ d: Date) -> String {
        let f = DateFormatter(); f.dateFormat = "yyyy-MM-dd"; f.timeZone = .current; f.locale = Locale(identifier: "en_US_POSIX")
        return f.string(from: d)
    }

    static func run(_ exe: String, _ args: [String], timeout: TimeInterval) -> Bool {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: exe); p.arguments = args
        p.standardOutput = FileHandle.nullDevice; p.standardError = FileHandle.nullDevice
        do { try p.run() } catch { return false }
        let end = Date().addingTimeInterval(timeout)
        while p.isRunning && Date() < end { usleep(10_000) }
        if p.isRunning { p.terminate(); return false }
        return p.terminationStatus == 0
    }
}
