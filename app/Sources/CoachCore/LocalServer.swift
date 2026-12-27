import Foundation

public struct LocalServerConfig: Codable, Equatable, Sendable {
    public var endpoint = "mac"
    public var executable = "/opt/homebrew/bin/llama-server"
    public var arguments: [String] = []
    public var lowPriority = true
    public var startTimeoutSec = 30.0
    public var pidFile = "~/.config/prompt-coach/local-server.pid"
    public var logFile = "~/cluster/prompt-coach/logs/local-server.log"
    public var logMaxBytes = 2_000_000
    public var healthPath = "/health"
    public init() {}

    public static let presetURL = "http://127.0.0.1:8091/v1"
    public static var preset: LocalServerConfig {
        var c = LocalServerConfig()
        c.endpoint = "mac"
        c.executable = "/opt/homebrew/bin/llama-server"
        c.arguments = ["-m", "~/models/prompt-coach/Qwen3-0.6B-Q8_0.gguf", "--lora", "~/models/prompt-coach/q06-sft-lora-f16.gguf",
                       "--alias", "coach", "--host", "127.0.0.1", "--port", "8091", "-np", "1", "-c", "4096", "-fa", "on", "-ngl", "99",
                       "--jinja", "--reasoning-budget", "0", "--cache-ram", "256", "--sleep-idle-seconds", "900", "--prio", "-1", "--metrics"]
        c.lowPriority = true
        return c
    }

    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: K.self)
        endpoint = try c.decodeIfPresent(String.self, forKey: .endpoint) ?? endpoint
        executable = try c.decodeIfPresent(String.self, forKey: .executable) ?? executable
        arguments = try c.decodeIfPresent([String].self, forKey: .arguments) ?? arguments
        lowPriority = try c.decodeIfPresent(Bool.self, forKey: .lowPriority) ?? lowPriority
        startTimeoutSec = try c.decodeIfPresent(Double.self, forKey: .startTimeoutSec) ?? startTimeoutSec
        pidFile = try c.decodeIfPresent(String.self, forKey: .pidFile) ?? pidFile
        logFile = try c.decodeIfPresent(String.self, forKey: .logFile) ?? logFile
        logMaxBytes = try c.decodeIfPresent(Int.self, forKey: .logMaxBytes) ?? logMaxBytes
        healthPath = try c.decodeIfPresent(String.self, forKey: .healthPath) ?? healthPath
    }
    enum K: String, CodingKey { case endpoint, executable, arguments, lowPriority, startTimeoutSec, pidFile, logFile, logMaxBytes, healthPath }

    public enum Problem: Error, Equatable { case notLocalhost(String), noExecutable(String) }

    public static let localHosts: Set<String> = ["127.0.0.1", "localhost", "::1"]

    public func launchArguments() throws -> [String] {
        var a = arguments
        if let i = a.firstIndex(where: { $0 == "--host" || $0 == "-host" }) {
            guard i + 1 < a.count, Self.localHosts.contains(a[i + 1]) else { throw Problem.notLocalhost(i + 1 < a.count ? a[i + 1] : "") }
        } else if let h = a.first(where: { $0.hasPrefix("--host=") }) {
            guard Self.localHosts.contains(String(h.dropFirst(7))) else { throw Problem.notLocalhost(String(h.dropFirst(7))) }
        } else {
            a += ["--host", "127.0.0.1"]
        }
        return a
    }

    public func command() throws -> (executable: String, arguments: [String]) {
        let exe = NSString(string: executable).expandingTildeInPath
        guard FileManager.default.isExecutableFile(atPath: exe) else { throw Problem.noExecutable(exe) }
        let args = try launchArguments().map { NSString(string: $0).expandingTildeInPath }
        return lowPriority ? ("/usr/sbin/taskpolicy", ["-c", "utility", exe] + args) : (exe, args)
    }
}

public final class LocalServerManager: @unchecked Sendable {
    public let config: LocalServerConfig
    public let healthURL: URL?
    private let lock = NSLock()
    private func locked<T>(_ f: () -> T) -> T { lock.lock(); defer { lock.unlock() }; return f() }
    private var process: Process?
    private var ready = false
    private var starting = false
    public private(set) var lastError: String?

    public init(config: LocalServerConfig, endpointURL: String) {
        self.config = config
        healthURL = LocalServerManager.healthURL(endpointURL: endpointURL, path: config.healthPath)
    }

    public var endpointName: String { config.endpoint }

    public static func healthURL(endpointURL: String, path: String) -> URL? {
        var base = endpointURL.trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        if path.hasPrefix("/health"), base.hasSuffix("/v1") { base = String(base.dropLast(3)) }
        return URL(string: base + (path.hasPrefix("/") ? path : "/" + path))
    }
    public var isRunning: Bool { lock.lock(); defer { lock.unlock() }; return process?.isRunning ?? false }
    public var isReady: Bool { lock.lock(); defer { lock.unlock() }; return ready && (process?.isRunning ?? true) }
    public var pid: Int32? { lock.lock(); defer { lock.unlock() }; return process?.isRunning == true ? process?.processIdentifier : nil }

    var pidPath: String { NSString(string: config.pidFile).expandingTildeInPath }

    public func probe(timeout: TimeInterval = 0.8) async -> Bool {
        guard let u = healthURL, LocalNetwork.allowed(u.absoluteString) else { return false }
        var r = URLRequest(url: u); r.timeoutInterval = timeout
        let s = URLSession(configuration: .ephemeral, delegate: LocalRedirectGuard.shared, delegateQueue: nil)
        defer { s.invalidateAndCancel() }
        guard let (_, resp) = try? await s.data(for: r), let h = resp as? HTTPURLResponse else { return false }
        return (200..<300).contains(h.statusCode)
    }

    public func killStale() {
        guard let s = try? String(contentsOfFile: pidPath, encoding: .utf8), let p = Int32(s.trimmingCharacters(in: .whitespacesAndNewlines)), p > 1 else { return }
        let exe = (NSString(string: config.executable).expandingTildeInPath as NSString).lastPathComponent
        let ps = Process(); ps.launchPath = "/bin/ps"; ps.arguments = ["-p", String(p), "-o", "command="]
        let pipe = Pipe(); ps.standardOutput = pipe; ps.standardError = FileHandle.nullDevice
        try? ps.run(); ps.waitUntilExit()
        let cmd = String(data: pipe.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
        if !exe.isEmpty, cmd.contains(exe) { kill(p, SIGTERM) }
        try? FileManager.default.removeItem(atPath: pidPath)
    }

    func rotateLog() -> FileHandle? {
        let path = NSString(string: config.logFile).expandingTildeInPath
        let fm = FileManager.default
        try? fm.createDirectory(atPath: (path as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
        if let sz = (try? fm.attributesOfItem(atPath: path)[.size] as? Int) ?? nil, sz > config.logMaxBytes {
            try? fm.removeItem(atPath: path + ".1"); try? fm.moveItem(atPath: path, toPath: path + ".1")
        }
        if !fm.fileExists(atPath: path) { fm.createFile(atPath: path, contents: nil) }
        let h = FileHandle(forWritingAtPath: path); h?.seekToEndOfFile()
        return h
    }

    @discardableResult
    public func start() -> Bool {
        lock.lock()
        if process?.isRunning == true || starting { lock.unlock(); return true }
        starting = true
        lock.unlock()
        defer { lock.lock(); starting = false; lock.unlock() }
        do {
            let cmd = try config.command()
            let p = Process()
            p.executableURL = URL(fileURLWithPath: cmd.executable)
            p.arguments = cmd.arguments
            let log = rotateLog()
            p.standardOutput = log ?? FileHandle.nullDevice
            p.standardError = log ?? FileHandle.nullDevice
            p.standardInput = FileHandle.nullDevice
            p.terminationHandler = { [weak self] _ in self?.lock.lock(); self?.ready = false; self?.lock.unlock() }
            try p.run()
            try? FileManager.default.createDirectory(atPath: (pidPath as NSString).deletingLastPathComponent, withIntermediateDirectories: true)
            try? String(p.processIdentifier).write(toFile: pidPath, atomically: true, encoding: .utf8)
            lock.lock(); process = p; ready = false; lastError = nil; lock.unlock()
            return true
        } catch {
            lock.lock(); lastError = "\(error)"; lock.unlock()
            return false
        }
    }

    public func waitReady(timeout: TimeInterval) async -> Bool {
        let end = Date().addingTimeInterval(timeout)
        while Date() < end {
            if await probe() { locked { ready = true }; return true }
            let dead = locked { process.map { !$0.isRunning } ?? false }
            if dead { return false }
            try? await Task.sleep(nanoseconds: 250_000_000)
        }
        return false
    }

    public func prepare(wait: Bool) async -> Bool {
        if isReady { return true }
        if await probe() { locked { ready = true }; return true }
        guard start() else { return false }
        if wait { return await waitReady(timeout: config.startTimeoutSec) }
        Task.detached { [weak self] in guard let self else { return }; _ = await self.waitReady(timeout: self.config.startTimeoutSec) }
        return false
    }

    public func stop() {
        lock.lock(); let p = process; process = nil; ready = false; lock.unlock()
        guard let p, p.isRunning else { try? FileManager.default.removeItem(atPath: pidPath); return }
        p.terminate()
        let end = Date().addingTimeInterval(2)
        while p.isRunning && Date() < end { usleep(50_000) }
        if p.isRunning { kill(p.processIdentifier, SIGKILL) }
        try? FileManager.default.removeItem(atPath: pidPath)
    }
}
