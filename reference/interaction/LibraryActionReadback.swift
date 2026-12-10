// Bind visible text to the window image without consulting its accessibility tree.
import AppKit
import CryptoKit
import Vision

let dir = URL(fileURLWithPath: CommandLine.arguments[1])
let timing = CommandLine.arguments.dropFirst(2).first == "--settling"
let report =
  try JSONSerialization.jsonObject(
    with: Data(contentsOf: dir.appendingPathComponent(timing ? "settling.json" : "observations.json"))) as! [String: Any]
var result = [String: Any]()
for state in report["states"] as! [[String: Any]] {
  let name = state["state"] as! String
  let data = try Data(contentsOf: dir.appendingPathComponent(name + ".png"))
  guard let image = NSBitmapImageRep(data: data)?.cgImage else {
    fatalError("Unreadable image: " + name)
  }
  let request = VNRecognizeTextRequest()
  request.recognitionLevel = .accurate
  request.usesLanguageCorrection = false
  request.recognitionLanguages = ["en-US"]
  try VNImageRequestHandler(cgImage: image).perform([request])
  let lines = (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }
  result[name] = [
    "lines": lines, "sha256": SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined(),
  ]
}
try JSONSerialization.data(withJSONObject: result, options: [.prettyPrinted, .sortedKeys]).write(
  to: dir.appendingPathComponent(timing ? "settling-readback.json" : "readback.json"))
