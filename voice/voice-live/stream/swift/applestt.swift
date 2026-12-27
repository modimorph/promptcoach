

import Foundation
import Speech
import AVFoundation
import CoreMedia

func emit(_ d: [String: Any]) {
  if let j = try? JSONSerialization.data(withJSONObject: d), let s = String(data: j, encoding: .utf8) {
    FileHandle.standardOutput.write((s + "\n").data(using: .utf8)!)
  }
}

@main struct AppleSTT { static func main() async {
  let args = CommandLine.arguments
  let kind = args.count > 1 ? args[1] : "st"
  let loc = Locale(identifier: args.count > 2 ? args[2] : "en-US")
  do {
    let module: any SpeechModule
    let results: AsyncThrowingStream<(Bool, AttributedString, CMTimeRange), Error>
    if kind == "dt" {
      let t = DictationTranscriber(locale: loc, contentHints: [], transcriptionOptions: [.punctuation], reportingOptions: [.volatileResults, .frequentFinalization], attributeOptions: [.audioTimeRange])
      module = t
      results = AsyncThrowingStream { c in Task.detached { do { for try await r in t.results { c.yield((r.isFinal, r.text, r.range)) }; c.finish() } catch { c.finish(throwing: error) } } }
    } else {
      let t = SpeechTranscriber(locale: loc, transcriptionOptions: [], reportingOptions: [.volatileResults, .fastResults], attributeOptions: [.audioTimeRange])
      module = t
      results = AsyncThrowingStream { c in Task.detached { do { for try await r in t.results { c.yield((r.isFinal, r.text, r.range)) }; c.finish() } catch { c.finish(throwing: error) } } }
    }
    let fast = ProcessInfo.processInfo.environment["APPLESTT_OPTS"] ?? "1"
    let opts: SpeechAnalyzer.Options? = fast == "1" ? SpeechAnalyzer.Options(priority: .userInitiated, modelRetention: .processLifetime, ignoresResourceLimits: true) : nil
    let analyzer = SpeechAnalyzer(modules: [module], options: opts)
    guard let fmt = await SpeechAnalyzer.bestAvailableAudioFormat(compatibleWith: [module]) else { emit(["error": "no format"]); exit(2) }
    let inFmt = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 16000, channels: 1, interleaved: true)!
    let conv = AVAudioConverter(from: inFmt, to: fmt)
    let (stream, cont) = AsyncStream<AnalyzerInput>.makeStream()
    if fast == "1" { try? await analyzer.prepareToAnalyze(in: fmt) }
    try await analyzer.start(inputSequence: stream)
    emit(["ready": true, "format": fmt.description, "module": kind])
    let reader = Task.detached {
      do {
        for try await (fin, text, range) in results {
          var words: [[Any]] = []
          for run in text.runs {
            let w = String(text[run.range].characters)
            if let tr = run.audioTimeRange { words.append([w, tr.start.seconds, tr.end.seconds]) } else { words.append([w, -1, -1]) }
          }
          emit(["wall": Date().timeIntervalSince1970, "final": fin, "a0": range.start.seconds, "a1": range.end.seconds,
                "text": String(text.characters), "words": words])
        }
      } catch { emit(["error": "\(error)"]) }
    }
    let done = DispatchSemaphore(value: 0)
    let th = Thread {
    let fh = FileHandle.standardInput
    var pending = Data()
    while true {
      let d = fh.availableData
      if d.isEmpty { break }
      pending.append(d)
      let n = (pending.count / 2) & ~0
      if n < 160 { continue }
      let bytes = n * 2
      let buf = AVAudioPCMBuffer(pcmFormat: inFmt, frameCapacity: AVAudioFrameCount(n))!
      buf.frameLength = AVAudioFrameCount(n)
      pending.prefix(bytes).withUnsafeBytes { p in memcpy(buf.int16ChannelData![0], p.baseAddress!, bytes) }
      pending.removeFirst(bytes)
      var outBuf: AVAudioPCMBuffer = buf
      if let conv = conv, fmt != inFmt {
        let cap = AVAudioFrameCount(Double(n) * fmt.sampleRate / 16000.0) + 32
        let o = AVAudioPCMBuffer(pcmFormat: fmt, frameCapacity: cap)!
        var given = false
        var err: NSError?
        conv.convert(to: o, error: &err) { _, st in
          if given { st.pointee = .noDataNow; return nil }
          given = true; st.pointee = .haveData; return buf }
        outBuf = o
      }
      cont.yield(AnalyzerInput(buffer: outBuf))
    }
      done.signal()
    }
    th.start()
    await withCheckedContinuation { (k: CheckedContinuation<Void, Never>) in DispatchQueue.global().async { done.wait(); k.resume() } }
    cont.finish()
    try await analyzer.finalizeAndFinishThroughEndOfInput()
    _ = await reader.result
    emit(["eof": true])
  } catch { emit(["error": "\(error)"]); exit(1) }
}}
