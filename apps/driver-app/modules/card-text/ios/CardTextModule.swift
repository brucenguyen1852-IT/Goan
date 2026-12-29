import ExpoModulesCore
import Vision

public class CardTextModule: Module {
  public func definition() -> ModuleDefinition {
    Name("CardText")

    AsyncFunction("read") { (uri: URL) -> [String] in
      let request = VNRecognizeTextRequest()
      request.recognitionLanguages = ["vi-VT", "en-US"]
      request.usesLanguageCorrection = false
      try VNImageRequestHandler(url: uri).perform([request])
      return (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }
    }
  }
}
