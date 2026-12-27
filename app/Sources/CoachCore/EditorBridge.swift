import Foundation

public struct EditorBridgeFiles {
    public let dir: String
    public init(dir: String = EditorBridgeFiles.defaultDir) { self.dir = dir }
    public static var defaultDir: String { NSString("~/.config/prompt-coach/editor").expandingTildeInPath }

    public var installedMarker: String { dir + "/installed" }

    public enum Mode: String { case read, write }
    public enum Result: Equatable {
        case read(String)
        case written
        case changed(String?)
        case unsafe(String)
    }

    public static func nonce() -> String { UUID().uuidString }

    private func path(_ name: String) -> String { dir + "/" + name }
    private func atomicWrite(_ s: String, _ name: String) throws {
        let tmp = path(name + ".part-" + Self.nonce())
        try Data(s.utf8).write(to: URL(fileURLWithPath: tmp))
        chmod(tmp, 0o600)
        guard rename(tmp, path(name)) == 0 else { unlink(tmp); throw CocoaError(.fileWriteUnknown) }
    }

    public func ensureDir() throws {
        try FileManager.default.createDirectory(atPath: dir, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
    }

    public func prepare(_ mode: Mode, nonce: String, expect: String? = nil, new: String? = nil, ttl: Int = 4, now: Date = Date()) throws {
        try ensureDir()
        cleanup(nonce)
        if mode == .write {
            try atomicWrite(expect ?? "", "expect-" + nonce)
            try atomicWrite(new ?? "", "new-" + nonce)
        }
        let deadline = Int(now.timeIntervalSince1970) + ttl
        try atomicWrite("\(mode.rawValue)\n\(nonce)\n\(deadline)\n", "request")
    }

    public func result(_ mode: Mode, nonce: String) -> Result? {
        switch mode {
        case .read:

            guard let raw = try? String(contentsOfFile: path("read-" + nonce), encoding: .utf8) else { return nil }
            switch ClaudeEditorFile.parse(raw) {
            case .prompt(let p): return .read(p)
            case .unsafe(let why): return .unsafe(why)
            }
        case .write:
            guard let d = try? String(contentsOfFile: path("done-" + nonce), encoding: .utf8) else { return nil }
            if d.hasPrefix("written") { return .written }
            if d.hasPrefix("unsafe") { return .unsafe("helper: editor header without reply marker") }
            guard let raw = try? String(contentsOfFile: path("read-" + nonce), encoding: .utf8) else { return .changed(nil) }
            switch ClaudeEditorFile.parse(raw) {
            case .prompt(let p): return .changed(p)
            case .unsafe(let why): return .unsafe(why)
            }
        }
    }

    public func withdraw() -> Bool {
        let tmp = path("withdrawn-" + Self.nonce())
        guard rename(path("request"), tmp) == 0 else { return false }
        unlink(tmp)
        return true
    }

    public func cleanup(_ nonce: String) {
        for n in ["read-", "done-", "expect-", "new-"] { unlink(path(n + nonce)) }
    }

    public func installedAt() -> Date? {
        (try? FileManager.default.attributesOfItem(atPath: installedMarker))?[.modificationDate] as? Date
    }
}

public enum ClaudePaneDetector {
    public struct Proc: Equatable {
        public var pid: Int32, ppid: Int32, tpgid: Int32
        public var tty: String
        public var comm: String
        public var started: Date?
        public init(pid: Int32, ppid: Int32, tpgid: Int32, tty: String, comm: String, started: Date? = nil) {
            self.pid = pid; self.ppid = ppid; self.tpgid = tpgid; self.tty = tty; self.comm = comm; self.started = started
        }
    }

    public struct Verdict: Equatable {
        public var ok: Bool
        public var tty: String?
        public var why: String
    }

    public static func isClaude(_ comm: String) -> Bool {
        (comm as NSString).lastPathComponent == "claude"
    }

    public static func decide(procs: [Proc], atime: [String: Date], frontPID: Int32, frontName: String, lastKey: Date,
                              installedAt: Date?, tolerance: TimeInterval = 2.0) -> Verdict {
        guard let installed = installedAt else { return Verdict(ok: false, tty: nil, why: "helper not installed") }
        let byPID = Dictionary(procs.map { ($0.pid, $0) }, uniquingKeysWith: { a, _ in a })
        func belongs(_ p: Proc) -> Bool {
            var cur: Proc? = p; var hops = 0
            let name = frontName.lowercased()
            while let c = cur, hops < 32 {
                if c.pid == frontPID { return true }
                if !name.isEmpty, c.comm.lowercased().contains(name) { return true }
                if c.ppid <= 1 { return false }
                cur = byPID[c.ppid]; hops += 1
            }
            return false
        }
        var fg: [String: Proc] = [:]
        for p in procs where p.tty != "??" && !p.tty.isEmpty && p.pid == p.tpgid { fg[p.tty] = p }
        let recent = fg.filter { tty, p in
            guard let a = atime[tty], a >= lastKey.addingTimeInterval(-tolerance) else { return false }
            return belongs(p)
        }
        guard !recent.isEmpty else { return Verdict(ok: false, tty: nil, why: "no pane of the front app read our keys") }
        for (tty, p) in recent {
            guard isClaude(p.comm) else { return Verdict(ok: false, tty: tty, why: "foreground is not claude") }
            guard let s = p.started, s > installed else { return Verdict(ok: false, tty: tty, why: "claude started before the editor bridge was installed") }
        }
        let tty = recent.keys.sorted().first
        return Verdict(ok: true, tty: tty, why: recent.count == 1 ? "claude" : "claude (\(recent.count) panes)")
    }

    public static func parse(ps out: String) -> [Proc] {
        let f = DateFormatter(); f.locale = Locale(identifier: "en_US_POSIX"); f.dateFormat = "EEE MMM d HH:mm:ss yyyy"
        return out.split(separator: "\n").compactMap { line in
            let parts = line.split(separator: " ", omittingEmptySubsequences: true)
            guard parts.count >= 10, let pid = Int32(parts[0]), let ppid = Int32(parts[1]), let tpgid = Int32(parts[2]) else { return nil }
            let started = f.date(from: parts[3...7].joined(separator: " "))
            let tty = String(parts[8])
            let comm = parts[9...].joined(separator: " ")
            return Proc(pid: pid, ppid: ppid, tpgid: tpgid, tty: tty, comm: comm, started: started)
        }
    }
}

extension Provenance {

    public static func fromWholeInput(_ text: String, pasted: [String], stt: [String]) -> Provenance {
        let chars = Array(text)
        var kind = [SpanKind](repeating: .typed, count: chars.count)
        var taken = [Bool](repeating: false, count: chars.count)
        func mark(_ needle: String, _ k: SpanKind) {
            let n = Array(needle)
            guard !n.isEmpty, n.count <= chars.count else { return }
            var i = 0
            while i + n.count <= chars.count {
                if !taken[i], Array(chars[i..<(i + n.count)]) == n, !taken[i..<(i + n.count)].contains(true) {
                    for j in i..<(i + n.count) { kind[j] = k; taken[j] = true }
                    return
                }
                i += 1
            }
        }
        for p in pasted.sorted(by: { $0.count > $1.count }) where p.trimmingCharacters(in: .whitespacesAndNewlines).count > 0 { mark(p, .pasted) }
        for s in stt.sorted(by: { $0.count > $1.count }) where s.trimmingCharacters(in: .whitespacesAndNewlines).count > 0 { mark(s, .stt) }
        var spans: [Span] = []
        var i = 0
        while i < chars.count {
            var j = i
            while j < chars.count && kind[j] == kind[i] { j += 1 }
            spans.append(Span(kind[i], String(chars[i..<j])))
            i = j
        }
        return Provenance(spans)
    }
}
