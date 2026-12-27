import Foundation

public struct RewriteResult: Equatable {
    public var text: String
    public var latencyMs: Int
    public var modelVersion: String

    public var arm: String? = nil
    public var explore: Bool? = nil

    public var truncated: Bool = false

    public var promptVersion: String? = nil

    public var rewriteSize: String? = nil
    public var contextChars: Int? = nil
    public var endpoint: String? = nil
    public var hints: [String]? = nil
    public init(text: String, latencyMs: Int, modelVersion: String, arm: String? = nil, explore: Bool? = nil,
                truncated: Bool = false, promptVersion: String? = nil) {
        self.text = text; self.latencyMs = latencyMs; self.modelVersion = modelVersion; self.arm = arm
        self.explore = explore; self.truncated = truncated; self.promptVersion = promptVersion
    }
}

public enum RewriteError: Error, Equatable { case badURL, http(Int), emptyReply, decode, lockedChanged, promptEcho, notLocal(String) }

public enum PromptEcho {
    public static let limit = 0.30
    static func grams(_ s: String, _ n: Int = 4) -> [String] {
        let w = s.lowercased().split(whereSeparator: { !$0.isLetter && !$0.isNumber && $0 != "'" }).map(String.init)
        guard w.count >= n else { return [] }
        return (0...(w.count - n)).map { w[$0..<($0 + n)].joined(separator: " ") }
    }
    public static func overlap(output: String, system: String, input: String) -> Double {
        let g = grams(output)
        guard g.count >= 5 else { return 0 }
        let sys = Set(grams(system)), inp = Set(grams(input))
        return Double(g.filter { sys.contains($0) && !inp.contains($0) }.count) / Double(g.count)
    }
    public static func isEcho(output: String, system: String, input: String) -> Bool {
        overlap(output: output, system: system, input: input) > limit
    }

    public static let contextLimit = 0.5
    public static func isContextEcho(output: String, context: String, input: String) -> Bool {
        !context.isEmpty && overlap(output: output, system: context, input: input) > contextLimit
    }
}

public protocol Rewriter {

    func rewrite(_ text: String, onPartial: (@Sendable (String) -> Void)?) async throws -> RewriteResult

    func rewrite(_ text: String, context: RewriteContext?, onPartial: (@Sendable (String) -> Void)?) async throws -> RewriteResult

    func rewrite(_ text: String, context: RewriteContext?, variation: RewriteVariation?, onPartial: (@Sendable (String) -> Void)?) async throws -> RewriteResult
}

public extension Rewriter {

    func rewrite(_ text: String, context: RewriteContext?, variation: RewriteVariation?, onPartial: (@Sendable (String) -> Void)?) async throws -> RewriteResult {
        try await rewrite(text, context: context, onPartial: onPartial)
    }
    func rewrite(_ text: String) async throws -> RewriteResult { try await rewrite(text, onPartial: nil) }

    func rewrite(_ text: String, context: RewriteContext?, onPartial: (@Sendable (String) -> Void)?) async throws -> RewriteResult {
        try await rewrite(text, onPartial: onPartial)
    }
}

public struct SpanRewriter {
    public let base: Rewriter
    public init(base: Rewriter) { self.base = base }

    public struct Output {
        public var result: RewriteResult
        public var plan: RewritePlan

        public var spans: Provenance
    }

    public func rewrite(_ input: Provenance, variation: RewriteVariation? = nil, outer: RewriteContext? = nil, unlockOther: Bool = false,
                        onPartial: (@Sendable (String) -> Void)?) async throws -> Output {
        let spans = input.lockingBrackets()
        var plan = unlockOther ? RewritePlan(spans, editable: { $0.editable || $0 == .other }) : RewritePlan(spans)
        let targets = plan.targets
        guard !targets.isEmpty else {

            return Output(result: RewriteResult(text: spans.text, latencyMs: 0, modelVersion: "none"), plan: plan, spans: spans)
        }
        guard plan.hasLocked else {
            let ctx = (outer.map { $0.before.isEmpty && $0.after.isEmpty } ?? true) ? nil : outer
            let r = try await base.rewrite(spans.text, context: ctx, variation: variation, onPartial: onPartial)
            if let i = targets.first { plan.setRewrite(i, r.text) }
            var out = r
            out.text = plan.spliced()
            return Output(result: out, plan: plan, spans: spans)
        }
        var last: RewriteResult?
        var latency = 0
        var truncated = false
        for i in targets {
            let snapshot = plan
            let r = try await base.rewrite(plan.core(i), context: plan.context(i, outer: outer), variation: variation, onPartial: onPartial.map { cb in
                { @Sendable (t: String) in cb(snapshot.spliced(partial: (i, t))) }
            })
            if last == nil { latency = r.latencyMs }
            truncated = truncated || r.truncated
            plan.setRewrite(i, r.text)
            last = r
        }
        let text = plan.spliced()

        guard plan.lockedIntact(in: text) else { throw RewriteError.lockedChanged }
        var out = last!
        out.text = text; out.latencyMs = latency; out.truncated = truncated
        return Output(result: out, plan: plan, spans: spans)
    }
}

public final class OpenAIRewriter: Rewriter {
    let config: CoachConfig
    let session: URLSession

    public let options: RewriteOptionsStore
    public let glossary: Glossary?

    public init(config: CoachConfig, options: RewriteOptionsStore = RewriteOptionsStore(), glossary: Glossary? = nil) {
        self.config = config
        self.options = options
        self.glossary = config.glossaryHints || config.loadedRecipe?.theme != nil ? (glossary ?? Glossary.load(dir: config.glossaryDir)) : nil
        let c = URLSessionConfiguration.ephemeral
        c.timeoutIntervalForRequest = config.requestTimeoutSec
        c.timeoutIntervalForResource = config.requestTimeoutSec * 2
        c.waitsForConnectivity = false
        session = URLSession(configuration: c, delegate: LocalRedirectGuard.shared, delegateQueue: nil)
    }

    public func rewrite(_ text: String, onPartial: (@Sendable (String) -> Void)? = nil) async throws -> RewriteResult {
        try await rewrite(text, context: nil, onPartial: onPartial)
    }

    public static func systemPrompt(_ base: String, context: RewriteContext?) -> String {
        guard let c = context, !(c.before.isEmpty && c.after.isEmpty) else { return base }
        return base + "\n\nThe user message is ONE PART of a longer message. The other parts were pasted and stay unchanged. "
            + "Rewrite only the user message. Do not repeat, answer or rewrite the other parts.\n"
            + "Text before the part: <<<\(c.before)>>>\nText after the part: <<<\(c.after)>>>"
    }

    public func rewrite(_ text: String, context: RewriteContext?, onPartial: (@Sendable (String) -> Void)?) async throws -> RewriteResult {
        try await rewrite(text, context: context, variation: nil, onPartial: onPartial)
    }

    public func promptUsed(_ variation: RewriteVariation?) -> (text: String, version: String) {
        config.resolvedPrompt(variation?.promptVersion ?? config.promptVersion(forIndex: 1))
    }

    public func body(_ text: String, context: RewriteContext?, variation: RewriteVariation?) -> [String: Any] {
        body(text, context: context, variation: variation, options: options.current)
    }

    public func textType(_ text: String, app: String = "") -> String {
        TextType.classify(text, app: app, recipe: config.loadedRecipe)
    }

    private func recipeText(_ ref: String?) -> String? { ref.flatMap { Recipe.text($0, dir: config.promptDir) } }

    private func sizeTemplate(_ size: RewriteSize) -> String? { recipeText(config.loadedRecipe?.sizes?[size.rawValue]) }

    public func themeBlock(_ text: String) -> String? {
        guard let th = config.loadedRecipe?.theme, let g = glossary, let tpl = recipeText(th.prompt),
              let found = g.theme(for: text, terms: th.terms ?? 3, minScore: th.minScore ?? 4), !found.terms.isEmpty else { return nil }
        return tpl.replacingOccurrences(of: "{theme}", with: found.domain)
            .replacingOccurrences(of: "{terms}", with: found.terms.map(\.term).joined(separator: ", "))
    }

    public func body(_ text: String, context: RewriteContext?, variation: RewriteVariation?, options o: RewriteOptions) -> [String: Any] {
        let used = promptUsed(variation)
        let recipe = config.loadedRecipe.flatMap { $0.name == used.version ? $0 : nil }
        let rule = recipe?.types == nil ? nil : recipe?.rule(for: textType(text, app: o.app))
        var base = recipeText(rule?.prompt) ?? used.text
        if let cb = RewritePrompt.contextBlock(o.chatContext, dir: config.promptDir) { base += "\n\n" + cb }
        var system = Self.systemPrompt(base, context: context)
        var b: [String: Any] = [
            "model": config.model,
            "temperature": config.temperature,
            "max_tokens": Self.maxTokens(for: text, cap: config.maxTokens),
            "stream": true,
            "chat_template_kwargs": ["enable_thinking": false],
        ]
        if let t = rule?.temperature { b["temperature"] = t }
        if let v = variation {
            system += v.promptHint()
            b["temperature"] = v.temperature(base: rule?.temperature ?? config.temperature)
            b["seed"] = v.seed
        }
        if let hb = RewritePrompt.hintBlock(hints(for: text), dir: config.promptDir, version: used.version, template: recipeText(recipe?.hints)) { system += "\n\n" + hb }
        if recipe != nil, let tb = themeBlock(text) { system += "\n\n" + tb }
        system += "\n\n" + RewritePrompt.sizeLine(o.size, text: text, dir: config.promptDir, version: used.version, template: recipe == nil ? nil : sizeTemplate(o.size))
        var messages: [[String: String]] = [["role": "system", "content": system]]
        for ex in rule?.examples ?? [] { messages += [["role": "user", "content": ex.input], ["role": "assistant", "content": ex.output]] }
        messages.append(["role": "user", "content": text])
        b["messages"] = messages
        return b
    }

    public static func maxTokens(for text: String, cap: Int) -> Int {
        min(cap, max(256, text.count / 2 + 128))
    }

    public func hints(for text: String) -> [GlossaryHint] {
        config.glossaryHints ? glossary?.hints(for: text, limit: config.hintLimit) ?? [] : []
    }

    public func rewrite(_ text: String, context: RewriteContext?, variation: RewriteVariation?, onPartial: (@Sendable (String) -> Void)?) async throws -> RewriteResult {
        guard LocalNetwork.allowed(config.serverURL) else {
            NSLog("PromptCoach: refused address \(LocalNetwork.host(config.serverURL)): not on the home network")
            throw RewriteError.notLocal(LocalNetwork.host(config.serverURL))
        }
        guard var url = URL(string: config.serverURL) else { throw RewriteError.badURL }
        url.appendPathComponent("chat/completions")
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue("text/event-stream", forHTTPHeaderField: "Accept")
        if let env = config.apiKeyEnv, let key = ProcessInfo.processInfo.environment[env], !key.isEmpty {
            req.setValue("Bearer \(key)", forHTTPHeaderField: "Authorization")
        }
        let opts = options.current
        let body = self.body(text, context: context, variation: variation, options: opts)
        let echoSystem = promptUsed(variation).text + "\n" + RewritePrompt.sizeLine(opts.size, text: text, dir: config.promptDir, version: promptUsed(variation).version)
        let ctxSent = opts.hasContext ? RewritePrompt.sentContext(opts.chatContext, dir: config.promptDir) : ""
        func echoed(_ out: String) -> Bool {
            PromptEcho.isEcho(output: out, system: echoSystem, input: text) || PromptEcho.isContextEcho(output: out, context: ctxSent, input: text)
        }
        req.httpBody = try JSONSerialization.data(withJSONObject: body)

        let t0 = DispatchTime.now()
        func elapsed() -> Int { Int(Double(DispatchTime.now().uptimeNanoseconds - t0.uptimeNanoseconds) / 1e6) }

        let (bytes, resp) = try await session.bytes(for: req)
        if let h = resp as? HTTPURLResponse, !(200..<300).contains(h.statusCode) {
            if (300..<400).contains(h.statusCode) { throw RewriteError.notLocal(LocalNetwork.host(h.value(forHTTPHeaderField: "Location") ?? "redirect")) }
            throw RewriteError.http(h.statusCode)
        }
        let ctype = ((resp as? HTTPURLResponse)?.value(forHTTPHeaderField: "Content-Type") ?? "").lowercased()

        var model: String?
        var arm = Self.headerArm(resp), explore = Self.headerExplore(resp)
        func pickServe(_ o: [String: Any]) {
            if arm == nil, let a = o["arm"] as? String, !a.isEmpty { arm = a }
            if explore == nil, let x = o["explore"] as? Bool { explore = x }
        }
        var acc = ""
        var truncated = false
        if ctype.contains("json") && !ctype.contains("event-stream") {

            var data = Data()
            for try await b in bytes { data.append(b) }
            guard let obj = try JSONSerialization.jsonObject(with: data) as? [String: Any],
                  let choices = obj["choices"] as? [[String: Any]],
                  let msg = choices.first?["message"] as? [String: Any],
                  let raw = msg["content"] as? String else { throw RewriteError.decode }
            acc = raw; model = obj["model"] as? String; pickServe(obj)
            truncated = (choices.first?["finish_reason"] as? String) == "length"
        } else {
            var sawChunk = false
            for try await line in bytes.lines {
                guard let d = Self.sseData(line) else { continue }
                if d == "[DONE]" { break }
                guard let obj = try? JSONSerialization.jsonObject(with: Data(d.utf8)) as? [String: Any] else { continue }
                if let m = obj["model"] as? String, !m.isEmpty { model = m }
                pickServe(obj)
                guard let choices = obj["choices"] as? [[String: Any]], let first = choices.first else { continue }
                sawChunk = true
                if (first["finish_reason"] as? String) == "length" { truncated = true }
                if let delta = first["delta"] as? [String: Any], let piece = delta["content"] as? String, !piece.isEmpty {
                    acc += piece
                    if let onPartial { let c = Self.clean(acc, partial: true)
                        if !c.isEmpty, !echoed(c) { onPartial(c) } }
                }
            }
            if !sawChunk { throw RewriteError.decode }
        }
        let out = Self.clean(acc)
        guard !out.isEmpty else { throw RewriteError.emptyReply }
        if echoed(out) { throw RewriteError.promptEcho }
        var result = RewriteResult(text: out, latencyMs: elapsed(), modelVersion: model ?? config.modelVersionFallback,
                                   arm: arm, explore: explore, truncated: truncated, promptVersion: promptUsed(variation).version)
        result.rewriteSize = opts.size.rawValue
        result.contextChars = ctxSent.count
        let used = hints(for: text).map(\.term)
        result.hints = used.isEmpty ? nil : used
        return result
    }

    static func headerArm(_ r: URLResponse) -> String? {
        let v = (r as? HTTPURLResponse)?.value(forHTTPHeaderField: "X-Coach-Arm")?.trimmingCharacters(in: .whitespaces)
        return (v?.isEmpty ?? true) ? nil : v
    }

    static func headerExplore(_ r: URLResponse) -> Bool? {
        switch (r as? HTTPURLResponse)?.value(forHTTPHeaderField: "X-Coach-Explore")?.lowercased().trimmingCharacters(in: .whitespaces) {
        case "1", "true", "yes": return true
        case "0", "false", "no": return false
        default: return nil
        }
    }

    static func sseData(_ line: String) -> String? {
        guard line.hasPrefix("data:") else { return nil }
        let v = line.dropFirst(5).trimmingCharacters(in: .whitespaces)
        return v.isEmpty ? nil : v
    }

    static func clean(_ s: String, partial: Bool = false) -> String {
        var t = s
        while let a = t.range(of: "<think>"), let b = t.range(of: "</think>", range: a.upperBound..<t.endIndex) {
            t.removeSubrange(a.lowerBound..<b.upperBound)
        }
        if partial, let a = t.range(of: "<think>") { t.removeSubrange(a.lowerBound..<t.endIndex) }
        return t.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
