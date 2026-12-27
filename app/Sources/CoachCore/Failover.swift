import Foundation

public struct EndpointConfig: Codable, Equatable, Sendable {
    public var name: String
    public var url: String
    public var model: String?
    public var timeoutSec: Double?
    public init(name: String, url: String, model: String? = nil, timeoutSec: Double? = nil) {
        self.name = name; self.url = url; self.model = model; self.timeoutSec = timeoutSec
    }
}

public final class EndpointHealth: @unchecked Sendable {
    private let lock = NSLock()
    private func locked<T>(_ f: () -> T) -> T { lock.lock(); defer { lock.unlock() }; return f() }
    private var downUntil: [String: Date] = [:]
    private var failures: [String: Int] = [:]
    public let baseCooldown: TimeInterval
    public let maxCooldown: TimeInterval
    public init(baseCooldown: TimeInterval = 30, maxCooldown: TimeInterval = 300) {
        self.baseCooldown = baseCooldown; self.maxCooldown = maxCooldown
    }

    public func isDown(_ name: String, now: Date = Date()) -> Bool {
        lock.lock(); defer { lock.unlock() }
        return (downUntil[name] ?? .distantPast) > now
    }

    public func fail(_ name: String, now: Date = Date()) {
        lock.lock(); defer { lock.unlock() }
        let n = (failures[name] ?? 0) + 1
        failures[name] = n
        downUntil[name] = now.addingTimeInterval(min(maxCooldown, baseCooldown * pow(2, Double(n - 1))))
    }

    public func ok(_ name: String) {
        lock.lock(); defer { lock.unlock() }
        failures[name] = 0
        downUntil[name] = nil
    }

    public func order<T>(_ items: [T], name: (T) -> String, now: Date = Date()) -> [T] {
        let up = items.filter { !isDown(name($0), now: now) }
        return up.isEmpty ? items : up
    }
}

public final class FailoverRewriter: Rewriter, @unchecked Sendable {
    public let routes: [(endpoint: EndpointConfig, rewriter: OpenAIRewriter)]
    public let health: EndpointHealth
    private let lock = NSLock()
    private var last: String?
    private func locked<T>(_ f: () -> T) -> T { lock.lock(); defer { lock.unlock() }; return f() }
    public var lastEndpoint: String? { lock.lock(); defer { lock.unlock() }; return last }
    public var onRoute: (@Sendable (String, Bool) -> Void)?
    public var localServer: LocalServerManager?
    public private(set) var typeRoutes: [String: (endpoint: EndpointConfig, rewriter: OpenAIRewriter)] = [:]
    private let optionsStore: RewriteOptionsStore
    public let refused: [String]

    public init(config: CoachConfig, options: RewriteOptionsStore = RewriteOptionsStore(), health: EndpointHealth? = nil) {
        let eps = config.resolvedEndpoints
        self.health = health ?? EndpointHealth(baseCooldown: config.endpointCooldownSec, maxCooldown: max(config.endpointCooldownSec, 300))
        let shared: Glossary? = config.glossaryHints || config.loadedRecipe?.theme != nil ? Glossary.load(dir: config.glossaryDir) : nil
        routes = eps.enumerated().map { i, ep in
            var c = config
            c.serverURL = ep.url
            c.model = ep.model ?? config.model
            let isLast = i == eps.count - 1
            c.requestTimeoutSec = ep.timeoutSec ?? (isLast ? config.requestTimeoutSec : min(config.requestTimeoutSec, config.failoverTimeoutSec))
            return (ep, OpenAIRewriter(config: c, options: options, glossary: shared))
        }
        optionsStore = options
        refused = config.refusedAddresses
        for r in refused { NSLog("PromptCoach: refused address \(r): not on the home network") }
        for (type, rule) in config.loadedRecipe?.types ?? [:] {
            guard let ep = rule.endpoint else { continue }
            var c = config
            c.serverURL = ep.url
            c.model = ep.model ?? config.model
            c.requestTimeoutSec = ep.timeoutSec ?? config.failoverTimeoutSec
            typeRoutes[type] = (ep, OpenAIRewriter(config: c, options: options, glossary: shared))
        }
        if let ls = config.resolvedLocalServer, let ep = eps.first(where: { $0.name == ls.endpoint }) {
            localServer = LocalServerManager(config: ls, endpointURL: ep.url)
        }
    }

    public static func failsOver(_ error: Error) -> Bool {
        if error is CancellationError { return false }
        if let u = error as? URLError { return u.code != .cancelled }
        if let r = error as? RewriteError {
            switch r {
            case .badURL, .emptyReply, .decode: return true
            case .http(let code): return code >= 500 || code == 404 || code == 408 || code == 429
            case .lockedChanged, .promptEcho, .notLocal: return false
            }
        }
        return (error as NSError).domain == NSURLErrorDomain
    }

    public func rewrite(_ text: String, onPartial: (@Sendable (String) -> Void)?) async throws -> RewriteResult {
        try await rewrite(text, context: nil, variation: nil, onPartial: onPartial)
    }

    public func rewrite(_ text: String, context: RewriteContext?, onPartial: (@Sendable (String) -> Void)?) async throws -> RewriteResult {
        try await rewrite(text, context: context, variation: nil, onPartial: onPartial)
    }

    public func rewrite(_ text: String, context: RewriteContext?, variation: RewriteVariation?, onPartial: (@Sendable (String) -> Void)?) async throws -> RewriteResult {
        if let bad = refused.first {
            NSLog("PromptCoach: rewriting blocked, address not on the home network: \(bad)")
            throw RewriteError.notLocal(bad)
        }
        var lastError: Error = RewriteError.badURL
        var order = health.order(routes, name: { $0.endpoint.name })
        if !typeRoutes.isEmpty, let first = routes.first,
           let tr = typeRoutes[first.rewriter.textType(text, app: optionsStore.current.app)], !health.isDown(tr.endpoint.name, now: Date()) {
            order.insert(tr, at: 0)
        }
        for (i, route) in order.enumerated() {
            try Task.checkCancellation()
            if let ls = localServer, ls.endpointName == route.endpoint.name {
                guard await ls.prepare(wait: i == order.count - 1) else {
                    onRoute?(route.endpoint.name, false)
                    lastError = URLError(.cannotConnectToHost)
                    continue
                }
            }
            do {
                var r = try await route.rewriter.rewrite(text, context: context, variation: variation, onPartial: onPartial)
                health.ok(route.endpoint.name)
                r.endpoint = route.endpoint.name
                locked { last = route.endpoint.name }
                onRoute?(route.endpoint.name, true)
                return r
            } catch {
                guard Self.failsOver(error), !Task.isCancelled else { throw error }
                health.fail(route.endpoint.name)
                onRoute?(route.endpoint.name, false)
                lastError = error
            }
        }
        throw lastError
    }
}
