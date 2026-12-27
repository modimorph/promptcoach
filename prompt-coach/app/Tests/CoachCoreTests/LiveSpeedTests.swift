import XCTest
@testable import CoachCore

final class LiveSpeedTests: XCTestCase {
    struct Run: Codable { var mode: String; var words: Int; var typingS: Double; var boxAfterLastKeyMs: Int; var readyAfterLastKeyMs: Int; var source: String }

    func simulate(words n: Int, early: Bool, base: OpenAIRewriter) async throws -> Run {
        let vocab = "please check why the prompt coach box keeps getting stuck after I paste an image and then make the rewrite show up much faster for short prompts in the terminal".split(separator: " ").map(String.init)
        let words = (0..<n).map { vocab[$0 % vocab.count] }
        let cfg = TriggerConfig()
        let spec = SpeculativeEngine(policy: SpecPolicy(cfg)) { spans, onPartial in
            try await SpanRewriter(base: base).rewrite(spans, onPartial: onPartial)
        }
        var listen = ListenMachine()
        let start = Date()
        let typingS = Double(n) / 3.6
        func text(at t: Double) -> String { let k = min(n, Int(t * 3.6 + 1)); return words.prefix(k).joined(separator: " ") }
        _ = listen.snapshot(fieldID: 1, text: "", editableWords: 0, now: start)
        var boxAt: Double?
        var lastText = "", lastChangeT = 0.0
        while true {
            try await Task.sleep(nanoseconds: 150_000_000)
            let now = Date(), t = now.timeIntervalSince(start)
            let tx = t <= typingS ? text(at: t) : words.joined(separator: " ")
            if tx != lastText { lastText = tx; lastChangeT = t }
            let prov = Provenance([Span(.typed, tx)])
            let w = ListenMachine.words(tx)
            spec.tick(prov, eligible: tx.count >= cfg.specMinChars && w >= cfg.minWords - 1, now: now)
            if boxAt == nil {
                let boxRule = tx.count >= cfg.minChars && w >= cfg.minWords
                let e: TimeInterval? = early && boxRule && spec.peek(prov) != nil ? Double(cfg.boxEarlyIdleMs) / 1000 : nil
                if case .show = listen.snapshot(fieldID: 1, text: tx, editableWords: w, now: now, boxDelay: cfg.boxDelayS, earlyAfter: e) { boxAt = t }
            }

            if let b = boxAt, t > typingS, t - lastChangeT >= (b > typingS ? 0 : Double(cfg.rerunPauseMs) / 1000) {
                let f = try await spec.fetch(prov, onPartial: nil)
                let ready = Date().timeIntervalSince(start)
                return Run(mode: early ? "new" : "old", words: n, typingS: (typingS * 100).rounded() / 100,
                           boxAfterLastKeyMs: Int(((b - typingS) * 1000).rounded()), readyAfterLastKeyMs: Int(((ready - typingS) * 1000).rounded()),
                           source: f.source.rawValue)
            }
            if t > 30 { throw XCTSkip("no box in 30 s") }
        }
    }

    func testLiveTimings() async throws {
        guard ProcessInfo.processInfo.environment["PC_LIVE"] == "1" else { throw XCTSkip("set PC_LIVE=1 (needs the PC server)") }
        let base = OpenAIRewriter(config: (try? CoachConfig.load()) ?? CoachConfig())
        let enc = JSONEncoder(); enc.outputFormatting = .sortedKeys
        for n in [8, 15, 30] {
            for early in [false, true] {
                let r = try await simulate(words: n, early: early, base: base)
                print("LIVE " + String(decoding: try enc.encode(r), as: UTF8.self))
            }
        }
    }
}
