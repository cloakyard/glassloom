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
  // A sheet dims the underlying detail. Vision can merge its count
  // with the sheet edge. Run a second, independent pass on the header
  // without providing any expected strings or changing the full read.
  var detail = [String]()
  if CommandLine.arguments.contains("--detail") {
    let scale = CGFloat(image.width) / 680
    guard let header = image.cropping(to: CGRect(
      x: 202 * scale, y: 75 * scale, width: 192 * scale, height: 43 * scale
    )) else { fatalError("Missing detail header") }
    try VNImageRequestHandler(cgImage: header).perform([request])
    detail = (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }
  }
  var record: [String: Any] = [
    "lines": lines, "sha256": SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined(),
  ]
  if !detail.isEmpty { record["detailLines"] = detail }
  result[name] = record
}
try JSONSerialization.data(withJSONObject: result, options: [.prettyPrinted, .sortedKeys]).write(
  to: dir.appendingPathComponent(timing ? "settling-readback.json" : "readback.json"))
