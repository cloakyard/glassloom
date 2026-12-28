// Read the visible detail and count independently of either accessibility tree.
import AppKit
import CryptoKit
import Vision

let directory = URL(fileURLWithPath: CommandLine.arguments[1])
let observations = try JSONSerialization.jsonObject(with: Data(contentsOf: directory.appendingPathComponent("observations.json"))) as! [String: Any]
var result = [String: Any]()
for state in observations["states"] as! [[String: Any]] {
    let name = state["state"] as! String, scale = state["scale"] as! CGFloat
    let data = try Data(contentsOf: directory.appendingPathComponent(name+".png"))
    let image = NSBitmapImageRep(data: data)!.cgImage!
    var lines = [String]()
    // Later versions also show a review count below the 16 pt count row.
    // Keep that neighboring line out of both OCR regions.
    for (y, height, width) in [(76, 24, 245), (100, 16, 80)] {
        let region = CGRect(x: 205*scale, y: CGFloat(y)*scale, width: CGFloat(width)*scale, height: CGFloat(height)*scale)
        let text = VNRecognizeTextRequest()
        text.recognitionLevel = .accurate
        text.usesLanguageCorrection = false
        text.recognitionLanguages = ["en-US"]
        try VNImageRequestHandler(cgImage: image.cropping(to: region)!).perform([text])
        lines.append((text.results ?? []).sorted { $0.boundingBox.minX < $1.boundingBox.minX }
            .compactMap { $0.topCandidates(1).first?.string }.joined(separator: " "))
    }
    result[name] = ["lines":lines, "sha256":SHA256.hash(data: data).map { String(format:"%02x",$0) }.joined()]
}
try JSONSerialization.data(withJSONObject: result, options:[.prettyPrinted,.sortedKeys]).write(to:directory.appendingPathComponent("readback.json"))
