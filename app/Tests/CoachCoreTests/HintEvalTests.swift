import XCTest
@testable import CoachCore

final class HintEvalTests: XCTestCase {
    func testHintsOnFrozenPrompts() async throws {
        guard let path = ProcessInfo.processInfo.environment["HINT_EVAL"] else { throw XCTSkip("set HINT_EVAL to a prompts jsonl to run") }
        let texts = try String(contentsOfFile: path, encoding: .utf8).split(separator: "\n").compactMap { line -> String? in
            guard let d = line.data(using: .utf8), let o = try? JSONSerialization.jsonObject(with: d) as? [String: Any] else { return nil }
            return o["text"] as? String
        }
        let g = Glossary.load()
        var off = CoachConfig(); off.glossaryHints = false
        var on = CoachConfig(); on.glossaryHints = true
        let rOff = OpenAIRewriter(config: off), rOn = OpenAIRewriter(config: on, glossary: g)
        var withHints = 0, same = 0, addedNames = 0, addedNumbers = 0, failed = 0
        var msOff: [Int] = [], msOn: [Int] = [], firstOff: [Int] = [], firstOn: [Int] = []
        func digits(_ s: String) -> Set<String> {
            Set(s.split { !$0.isNumber }.map(String.init).filter { !$0.isEmpty })
        }
        final class First: @unchecked Sendable { var ms: Int?; let t0 = Date(); func mark() { if ms == nil { ms = Int(Date().timeIntervalSince(t0) * 1000) } } }
        for t in texts {
            let h = g.hints(for: t, limit: on.hintLimit)
            guard !h.isEmpty else { continue }
            withHints += 1
            do {
                let f0 = First()
                let a = try await rOff.rewrite(t, onPartial: { _ in f0.mark() })
                msOff.append(Int(Date().timeIntervalSince(f0.t0) * 1000))
                let f1 = First()
                let b = try await rOn.rewrite(t, onPartial: { _ in f1.mark() })
                msOn.append(Int(Date().timeIntervalSince(f1.t0) * 1000))
                firstOff.append(f0.ms ?? -1); firstOn.append(f1.ms ?? -1)
                if a.text == b.text { same += 1 }
                let extraOn = g.addedTerms(original: t, rewrite: b.text).count, extraOff = g.addedTerms(original: t, rewrite: a.text).count
                if extraOn > extraOff { addedNames += 1 }
                if !digits(b.text).subtracting(digits(t)).isEmpty && digits(a.text).subtracting(digits(t)).isEmpty { addedNumbers += 1 }
            } catch { failed += 1 }
        }
        func med(_ x: [Int]) -> Int { x.isEmpty ? -1 : x.sorted()[x.count / 2] }
        print("HINT EVAL prompts \(texts.count), with hints \(withHints), identical output \(same), more glossary names with hints \(addedNames), new numbers only with hints \(addedNumbers), failed \(failed)")
        print("HINT EVAL median full ms off \(med(msOff)) on \(med(msOn)); median first words ms off \(med(firstOff)) on \(med(firstOn))")
    }
}
