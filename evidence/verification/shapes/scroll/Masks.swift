// Rasterize the native paths at the same dimensions, origin and scale as the Web tile.
import SwiftUI
import AppKit

@available(macOS 26, *)
func render(_ directory: URL) throws {
    let sizes = [(128,64), (96,64), (65,64), (64,64), (64,65), (64,80), (44,80), (120,44), (128,64)]
    try JSONEncoder().encode(sizes.map { [$0.0, $0.1] }).write(to: directory.appendingPathComponent("sizes.json"))
    for scale in [1, 2] {
        let frame = CGSize(width: 152, height: 96)
        let image = CGContext(data: nil, width: 152 * scale, height: 96 * scale * sizes.count,
                              bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceGray(),
                              bitmapInfo: CGImageAlphaInfo.none.rawValue)!
        image.scaleBy(x: CGFloat(scale), y: CGFloat(scale))
        image.setFillColor(gray: 1, alpha: 1)
        for (w,h) in sizes.reversed() {
            let box = CGRect(x: (frame.width - CGFloat(w))/2, y: (frame.height - CGFloat(h))/2,
                             width: CGFloat(w), height: CGFloat(h))
            image.addPath(DefaultGlassEffectShape().path(in: box).cgPath)
            image.fillPath()
            image.translateBy(x: 0, y: frame.height)
        }
        let data = NSBitmapImageRep(cgImage: image.makeImage()!).representation(using: .png, properties: [:])!
        try data.write(to: directory.appendingPathComponent("swiftui-\(scale).png"))
    }
    try (ProcessInfo.processInfo.operatingSystemVersionString + "\n").write(
        to: directory.appendingPathComponent("swiftui.txt"), atomically: true, encoding: .utf8)
}

if #available(macOS 26, *) {
    try render(URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true))
} else {
    fatalError("Requires SwiftUI glass")
}
