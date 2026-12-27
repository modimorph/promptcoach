import Foundation
import CryptoKit

public struct SpecPolicy: Equatable {
    public var debounceMs = 400
    public var minIntervalMs = 400
    public var everyWords = 4
    public var minChars = 6
    public var minWords = 2
    public var cacheSize = 8
    public var failBackoffS = 5.0
    public init() {}
    public init(_ t: TriggerConfig) {
        debounceMs = t.specDebounceMs; minIntervalMs = t.specMinIntervalMs; everyWords = max(1, t.specEveryWords); minChars = t.specMinChars
    }
}

public enum SpecDecision: Equatable { case none, start, cancelAndStart, cancel }

public struct SpecScheduler: Equatable {
    public var policy: SpecPolicy
    private var text = ""
    private var lastChange = Date.distantPast
    public private(set) var inflightKey: String?
    private var lastStart = Date.distantPast
    private var lastStartWords = 0
    private var failedKey: String?
    private var failedAt = Date.distantPast
    public init(policy: SpecPolicy = SpecPolicy()) { self.policy = policy }

    public mutating func tick(key: String, words: Int, eligible: Bool, cached: Bool, now: Date) -> SpecDecision {
        if key != text { text = key; lastChange = now }
        guard eligible else { return inflightKey != nil ? .cancel : .none }
        if cached { return inflightKey != nil && inflightKey != key ? .cancel : .none }
        if inflightKey == key { return .none }

        if failedKey == key, now.timeIntervalSince(failedAt) < policy.failBackoffS { return .none }
        guard now.timeIntervalSince(lastStart) * 1000 >= Double(policy.minIntervalMs) else { return .none }
        let paused = now.timeIntervalSince(lastChange) * 1000 >= Double(policy.debounceMs)
        let enoughWords = abs(words - lastStartWords) >= policy.everyWords
        guard paused || enoughWords else { return .none }
        return inflightKey != nil ? .cancelAndStart : .start
    }

    public mutating func started(key: String, words: Int, now: Date) { inflightKey = key; lastStart = now; lastStartWords = words }
    public mutating func finished(key: String) { if inflightKey == key { inflightKey = nil } }
    public mutating func cancelled() { inflightKey = nil }
    public mutating func failed(key: String, now: Date) { if inflightKey == key { inflightKey = nil }; failedKey = key; failedAt = now }
    public mutating func reset() { self = SpecScheduler(policy: policy) }
}

public struct SpecStats: Equatable {
    public var requests = 0
    public var cacheHits = 0
    public var joins = 0
    public var cancels = 0
    public init() {}
}

public final class SpeculativeEngine: @unchecked Sendable {
    public typealias Output = SpanRewriter.Output
    public typealias Runner = @Sendable (Provenance, (@Sendable (String) -> Void)?) async throws -> Output
    public enum Source: String { case cache, joined, fresh }
    public struct Fetched { public var output: Output; public var source: Source }

    private final class Entry: @unchecked Sendable {
        let key: String
        var task: Task<Output, Error>!
        var latest: String?
        var subs: [Int: @Sendable (String) -> Void] = [:]
        var next = 0
        init(key: String) { self.key = key }
    }

    private let lock = NSLock()
    private let run: Runner
    private var sched: SpecScheduler
    private var cache: [String: Output] = [:]
    private var order: [String] = []
    private var entry: Entry?
    private var _stats = SpecStats()

    public init(policy: SpecPolicy, run: @escaping Runner) { self.run = run; sched = SpecScheduler(policy: policy) }

    public var policyForGate: SpecPolicy { lock.lock(); defer { lock.unlock() }; return sched.policy }
    public var stats: SpecStats { lock.lock(); defer { lock.unlock() }; return _stats }
    public func resetStats() { lock.lock(); _stats = SpecStats(); lock.unlock() }

    public static func key(_ spans: Provenance, salt: String = "") -> String {
        var h = SHA256()
        for s in spans.spans { h.update(data: Data(s.kind.rawValue.utf8)); h.update(data: Data([0])); h.update(data: Data(s.text.utf8)); h.update(data: Data([1])) }
        if !salt.isEmpty { h.update(data: Data([2])); h.update(data: Data(salt.utf8)) }
        return h.finalize().map { String(format: "%02x", $0) }.joined().prefix(24).description
    }

    public var salt: @Sendable () -> String = { "" }
    private func cacheKey(_ spans: Provenance) -> String { Self.key(spans, salt: salt()) }

    public func peek(_ spans: Provenance) -> Output? {
        let k = cacheKey(spans); lock.lock(); defer { lock.unlock() }; return cache[k]
    }

    public func tick(_ spans: Provenance, eligible: Bool, now: Date) {
        let k = cacheKey(spans)
        let words = ListenMachine.words(spans.editableText)
        lock.lock(); defer { lock.unlock() }
        switch sched.tick(key: k, words: words, eligible: eligible, cached: cache[k] != nil, now: now) {
        case .none: break
        case .cancel: cancelLocked()
        case .start: startLocked(spans, k, words: words, now: now)
        case .cancelAndStart: cancelLocked(); startLocked(spans, k, words: words, now: now)
        }
    }

    public func fetch(_ spans: Provenance, onPartial: (@Sendable (String) -> Void)?) async throws -> Fetched {
        let b = begin(spans, onPartial)
        if let out = b.cached { return Fetched(output: out, source: .cache) }
        let e = b.entry!
        defer { unsubscribe(e, b.id) }
        return Fetched(output: try await e.task.value, source: b.source)
    }

    private struct Begin { var cached: Output?; var entry: Entry?; var source: Source; var id: Int }
    private func begin(_ spans: Provenance, _ onPartial: (@Sendable (String) -> Void)?) -> Begin {
        let k = cacheKey(spans)
        lock.lock(); defer { lock.unlock() }
        if let out = cache[k] { _stats.cacheHits += 1; return Begin(cached: out, entry: nil, source: .cache, id: -1) }
        let e: Entry, source: Source
        if let cur = entry, cur.key == k { e = cur; source = .joined; _stats.joins += 1 }
        else { cancelLocked(); e = startLocked(spans, k, words: ListenMachine.words(spans.editableText), now: Date()); source = .fresh }
        var id = -1
        if let cb = onPartial { id = e.next; e.next += 1; e.subs[id] = cb; if let l = e.latest { cb(l) } }
        return Begin(cached: nil, entry: e, source: source, id: id)
    }
    private func unsubscribe(_ e: Entry, _ id: Int) {
        guard id >= 0 else { return }
        lock.lock(); e.subs[id] = nil; lock.unlock()
    }

    public func cancelInflight() { lock.lock(); cancelLocked(); lock.unlock() }

    public func reset() { lock.lock(); cancelLocked(); sched.reset(); lock.unlock() }

    private func cancelLocked() {
        if let e = entry { e.task.cancel(); _stats.cancels += 1 }
        entry = nil; sched.cancelled()
    }

    @discardableResult
    private func startLocked(_ spans: Provenance, _ k: String, words: Int, now: Date) -> Entry {
        let e = Entry(key: k)
        entry = e; sched.started(key: k, words: words, now: now); _stats.requests += 1
        let run = self.run
        e.task = Task.detached(priority: .utility) { [weak self] in
            do {
                guard let owner = self else { throw CancellationError() }
                let out = try await run(spans, { text in
                    owner.lock.lock(); e.latest = text; let cbs = Array(e.subs.values); owner.lock.unlock()
                    for cb in cbs { cb(text) }
                })
                self?.finish(e, out)
                return out
            } catch { self?.fail(e, cancelled: Task.isCancelled || error is CancellationError); throw error }
        }
        return e
    }

    private func finish(_ e: Entry, _ out: Output) {
        lock.lock(); defer { lock.unlock() }
        guard !e.task.isCancelled else { return }
        cache[e.key] = out; order.removeAll { $0 == e.key }; order.append(e.key)
        while order.count > sched.policy.cacheSize { cache[order.removeFirst()] = nil }
        if entry === e { entry = nil; sched.finished(key: e.key) }
    }

    private func fail(_ e: Entry, cancelled: Bool) {
        lock.lock(); defer { lock.unlock() }
        if entry === e { entry = nil; if cancelled { sched.finished(key: e.key) } else { sched.failed(key: e.key, now: Date()) } }
    }
}
