import Foundation

public struct TriggerConfig: Codable, Equatable {
    public enum Mode: String, Codable { case pause, hotkey, both }
    public var mode: Mode = .pause

    public var pauseMs: Int = 2000
    public var minChars: Int = 12
    public var minWords: Int = 3

    public var boxDelayS: Double = 7

    public var rerunPauseMs: Int = 500

    public var boxEarlyIdleMs: Int = 1000

    public var speculate = true
    public var specDebounceMs: Int = 400
    public var specMinIntervalMs: Int = 400
    public var specEveryWords: Int = 4
    public var specMinChars: Int = 6
    public var thinWhileTyping = true
    public var expandIdleMs: Int = 2000
    public init() {}

    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: K.self)
        mode = try c.decodeIfPresent(Mode.self, forKey: .mode) ?? mode
        pauseMs = try c.decodeIfPresent(Int.self, forKey: .pauseMs) ?? pauseMs
        minChars = try c.decodeIfPresent(Int.self, forKey: .minChars) ?? minChars
        minWords = try c.decodeIfPresent(Int.self, forKey: .minWords) ?? minWords
        boxDelayS = try c.decodeIfPresent(Double.self, forKey: .boxDelayS) ?? c.decodeIfPresent(Double.self, forKey: .box_delay_s) ?? boxDelayS
        rerunPauseMs = try c.decodeIfPresent(Int.self, forKey: .rerunPauseMs) ?? rerunPauseMs
        boxEarlyIdleMs = try c.decodeIfPresent(Int.self, forKey: .boxEarlyIdleMs) ?? boxEarlyIdleMs
        speculate = try c.decodeIfPresent(Bool.self, forKey: .speculate) ?? speculate
        specDebounceMs = try c.decodeIfPresent(Int.self, forKey: .specDebounceMs) ?? specDebounceMs
        specMinIntervalMs = try c.decodeIfPresent(Int.self, forKey: .specMinIntervalMs) ?? specMinIntervalMs
        specEveryWords = try c.decodeIfPresent(Int.self, forKey: .specEveryWords) ?? specEveryWords
        specMinChars = try c.decodeIfPresent(Int.self, forKey: .specMinChars) ?? specMinChars
        thinWhileTyping = try c.decodeIfPresent(Bool.self, forKey: .thinWhileTyping) ?? thinWhileTyping
        expandIdleMs = try c.decodeIfPresent(Int.self, forKey: .expandIdleMs) ?? expandIdleMs
    }
    enum K: String, CodingKey { case mode, pauseMs, minChars, minWords, boxDelayS, box_delay_s, rerunPauseMs, boxEarlyIdleMs, speculate, specDebounceMs, specMinIntervalMs, specEveryWords, specMinChars, thinWhileTyping, expandIdleMs }
}

public struct CoachConfig: Codable, Equatable {
    public var enabled = true

    public var serverURL = ""
    public var model = "coach"

    public var apiKeyEnv: String? = nil
    public var modelVersionFallback = "unknown"

    public var arm = "champion"
    public var explore = false

    public var postEditWindowSec = 20.0

    public var systemPrompt = PromptStore.fallbackV9
    public private(set) var systemPromptIsCustom = false

    public var promptDir = PromptStore.defaultDir

    public var promptCycle = ["v10"]
    public var thinFitsContent = true
    public var claudeCodeKeepsLines = true
    public var claudeCodeFallbackLines = false
    public var recipe = "c2"
    public var recipeDir = Recipe.defaultDir
    public private(set) var loadedRecipe: Recipe?
    public var temperature = 0.2

    public var maxTokens = 2048
    public var requestTimeoutSec = 10.0
    public var maxChars = 6000
    public var trigger = TriggerConfig()

    public var selection = SelectionConfig()

    public var popupTimeoutSec = 30.0

    public var startCollapsed = false

    public var denyBundleIDs = ["com.apple.keychainaccess", "com.1password.1password", "com.agilebits.onepassword7",
                                "com.bitwarden.desktop", "com.apple.Passwords"]

    public var clipboardFirstBundleIDs = ["com.google.Chrome", "com.google.Chrome.canary", "org.chromium.Chromium"]
    public var eventsPath = "~/cluster/prompt-coach/data/events.jsonl"

    public var syncTarget = ""

    public var editorBridge = true

    public var editorReadIdleMs = 1200

    public var debugLog = "~/cluster/prompt-coach/logs/app-debug.log"
    public var endpoints: [EndpointConfig]? = nil
    public var endpointCooldownSec = 30.0
    public var failoverTimeoutSec = 2.5
    public var glossaryDir = Glossary.defaultDir
    public var glossaryHints = true
    public var hintLimit = 2
    public var localServer: LocalServerConfig? = nil
    public var localFallback = false

    public var resolvedEndpoints: [EndpointConfig] {
        let list = (endpoints ?? []).filter { !$0.url.trimmingCharacters(in: .whitespaces).isEmpty }
        let base = list.isEmpty ? [EndpointConfig(name: "pc", url: serverURL, model: model)] : list
        guard localFallback, let ls = resolvedLocalServer, !base.contains(where: { $0.name == ls.endpoint }) else { return base }
        return base + [EndpointConfig(name: ls.endpoint, url: LocalServerConfig.presetURL, model: "coach")]
    }

    public var refusedAddresses: [String] {
        var urls = resolvedEndpoints.map(\.url)
        urls += (loadedRecipe?.types ?? [:]).values.compactMap { $0.endpoint?.url }
        var seen = Set<String>()
        return urls.filter { !LocalNetwork.allowed($0) }.map { LocalNetwork.host($0) }.filter { seen.insert($0).inserted }
    }

    public var resolvedLocalServer: LocalServerConfig? { localServer ?? (localFallback ? LocalServerConfig.preset : nil) }

    public init() {
        systemPrompt = PromptStore.text(promptCycle[0], dir: promptDir) ?? PromptStore.fallback(promptCycle[0])
        applyRecipe()
    }

    public mutating func applyRecipe() {
        loadedRecipe = nil
        guard !systemPromptIsCustom, !recipe.isEmpty else { return }
        guard let r = Recipe.load(recipe, dir: recipeDir) else { NSLog("PromptCoach: recipe \(recipe) not found in \(recipeDir), using promptCycle"); return }
        guard let text = Recipe.text(r.prompt, dir: promptDir) else { NSLog("PromptCoach: recipe \(r.name) prompt \(r.prompt) missing, using promptCycle"); return }
        loadedRecipe = r
        promptCycle = [r.name]
        systemPrompt = text
        if let t = r.temperature { temperature = t }
        if let m = r.maxTokens { maxTokens = m }
        if let h = r.hintLimit { hintLimit = h }
        if let g = r.glossaryHints { glossaryHints = g }
    }

    public func promptVersion(forIndex n: Int) -> String {
        systemPromptIsCustom || promptCycle.isEmpty ? "custom" : promptCycle[(max(n, 1) - 1) % promptCycle.count]
    }

    public func resolvedPrompt(_ version: String) -> (text: String, version: String) {
        if systemPromptIsCustom || version == promptCycle.first || version == "custom" { return (systemPrompt, systemPromptIsCustom ? "custom" : (promptCycle.first ?? "v0")) }
        if let t = PromptStore.text(version, dir: promptDir) { return (t, version) }
        return (systemPrompt, promptCycle.first ?? "v0")
    }

    public init(from d: Decoder) throws {
        let c = try d.container(keyedBy: K.self)
        func get<T: Decodable>(_ k: K, _ def: T) throws -> T { try c.decodeIfPresent(T.self, forKey: k) ?? def }
        enabled = try get(.enabled, enabled)
        serverURL = try get(.serverURL, serverURL)
        model = try get(.model, model)
        apiKeyEnv = try c.decodeIfPresent(String.self, forKey: .apiKeyEnv)
        modelVersionFallback = try get(.modelVersionFallback, modelVersionFallback)
        arm = try get(.arm, arm)
        explore = try get(.explore, explore)
        postEditWindowSec = try get(.postEditWindowSec, postEditWindowSec)
        promptDir = try get(.promptDir, promptDir)
        promptCycle = try get(.promptCycle, promptCycle)
        if let custom = try c.decodeIfPresent(String.self, forKey: .systemPrompt), !custom.isEmpty {
            systemPrompt = custom; systemPromptIsCustom = true
        } else { let v = promptCycle.first ?? "v9"; systemPrompt = PromptStore.text(v, dir: promptDir) ?? PromptStore.fallback(v) }
        thinFitsContent = try get(.thinFitsContent, thinFitsContent)
        claudeCodeKeepsLines = try get(.claudeCodeKeepsLines, claudeCodeKeepsLines)
        claudeCodeFallbackLines = try get(.claudeCodeFallbackLines, claudeCodeFallbackLines)
        recipeDir = try get(.recipeDir, recipeDir)
        if c.contains(.recipe) { recipe = try get(.recipe, recipe) } else if c.contains(.promptCycle) { recipe = "" }
        applyRecipe()
        temperature = try get(.temperature, temperature)
        maxTokens = try get(.maxTokens, maxTokens)
        requestTimeoutSec = try get(.requestTimeoutSec, requestTimeoutSec)
        maxChars = try get(.maxChars, maxChars)
        trigger = try get(.trigger, trigger)
        selection = try get(.selection, selection)
        popupTimeoutSec = try get(.popupTimeoutSec, popupTimeoutSec)
        startCollapsed = try get(.startCollapsed, startCollapsed)
        denyBundleIDs = try get(.denyBundleIDs, denyBundleIDs)
        clipboardFirstBundleIDs = try get(.clipboardFirstBundleIDs, clipboardFirstBundleIDs)
        eventsPath = try get(.eventsPath, eventsPath)
        syncTarget = try get(.syncTarget, syncTarget)
        editorBridge = try get(.editorBridge, editorBridge)
        editorReadIdleMs = try get(.editorReadIdleMs, editorReadIdleMs)
        debugLog = try get(.debugLog, debugLog)
        endpoints = try c.decodeIfPresent([EndpointConfig].self, forKey: .endpoints)
        endpointCooldownSec = try get(.endpointCooldownSec, endpointCooldownSec)
        failoverTimeoutSec = try get(.failoverTimeoutSec, failoverTimeoutSec)
        glossaryDir = try get(.glossaryDir, glossaryDir)
        glossaryHints = try get(.glossaryHints, glossaryHints)
        hintLimit = try get(.hintLimit, hintLimit)
        localServer = try c.decodeIfPresent(LocalServerConfig.self, forKey: .localServer)
        localFallback = try get(.localFallback, localFallback)
    }
    enum K: String, CodingKey {
        case enabled, serverURL, model, apiKeyEnv, modelVersionFallback, arm, explore, postEditWindowSec, systemPrompt, temperature, maxTokens, promptDir, promptCycle
        case requestTimeoutSec, maxChars, trigger, selection, popupTimeoutSec, startCollapsed, denyBundleIDs, clipboardFirstBundleIDs
        case eventsPath, syncTarget, editorBridge, editorReadIdleMs, debugLog
        case endpoints, endpointCooldownSec, failoverTimeoutSec, glossaryDir, glossaryHints, hintLimit, localServer, localFallback
        case recipe, recipeDir, thinFitsContent, claudeCodeKeepsLines, claudeCodeFallbackLines
    }

    public static var defaultPath: String { NSString("~/.config/prompt-coach/config.json").expandingTildeInPath }
    public var resolvedEventsPath: String { NSString(string: eventsPath).expandingTildeInPath }

    public static func load(path: String = defaultPath) throws -> CoachConfig {
        guard FileManager.default.fileExists(atPath: path) else { return CoachConfig() }
        return try JSONDecoder().decode(CoachConfig.self, from: Data(contentsOf: URL(fileURLWithPath: path)))
    }
}
