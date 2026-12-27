import Foundation
import Speech
@main struct P { static func main() async {
  print("auth", SFSpeechRecognizer.authorizationStatus().rawValue)
  if let r = SFSpeechRecognizer(locale: Locale(identifier: "en-US")) { print("sf available", r.isAvailable, "onDevice", r.supportsOnDeviceRecognition) }
  if #available(macOS 26.0, *) {
    print("ST available", SpeechTranscriber.isAvailable)
    let inst = await SpeechTranscriber.installedLocales
    print("ST installed", inst.map{$0.identifier})
    let sup = await SpeechTranscriber.supportedLocales
    print("ST supported count", sup.count, sup.prefix(5).map{$0.identifier})
    let dt = await DictationTranscriber.installedLocales
    print("DT installed", dt.map{$0.identifier})
    let t = SpeechTranscriber(locale: Locale(identifier:"en-US"), transcriptionOptions: [], reportingOptions: [.volatileResults, .fastResults], attributeOptions: [.audioTimeRange])
    let st = await AssetInventory.status(forModules: [t])
    print("asset status", st)
  }
}}
