// Independent moving text and photo inputs for Clear group validation.
import AppKit

let folder = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
func save(_ image: CGImage, _ name: String) throws {
    precondition(image.width == 600 && image.height == 400)
    let data = NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])!
    try data.write(to: folder.appendingPathComponent(name + ".png"))
}

let url = URL(fileURLWithPath: "reference/groups/rocket.png")
let launch = CGImageSourceCreateImageAtIndex(CGImageSourceCreateWithURL(url as CFURL, nil)!, 0, nil)!
try save(launch.cropping(to: CGRect(x: 20, y: 12, width: 600, height: 400))!, "launch")

let departures = ["King Street", "Marina", "North Shore", "Bayside", "Garden Pier", "West Bank",
                  "King Street", "West Bank", "Bayside", "Marina", "North Shore", "Garden Pier"]
for dark in [false, true] {
    let context = CGContext(data: nil, width: 600, height: 400, bitsPerComponent: 8, bytesPerRow: 2400,
                            space: CGColorSpace(name: CGColorSpace.sRGB)!,
                            bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(cgContext: context, flipped: false)
    context.scaleBy(x: 2, y: 2)
    NSColor(white: dark ? 0.03 : 0.99, alpha: 1).setFill()
    NSRect(x: 0, y: 0, width: 300, height: 200).fill()
    for (i, stop) in departures.enumerated() {
        let time = String(format: "10:%02d", i * 5)
        let label = String(format: "%02d    %@    ", i + 1, time) + stop
        (label as NSString).draw(at: NSPoint(x: 48, y: 184 - 17 * i), withAttributes: [
            .font: NSFont.monospacedSystemFont(ofSize: 12, weight: i % 3 == 0 ? .medium : .regular),
            .foregroundColor: NSColor(white: dark ? 0.96 : 0.08, alpha: 1)
        ])
    }
    NSGraphicsContext.restoreGraphicsState()
    try save(context.makeImage()!, dark ? "timetable-dark" : "timetable-light")
}
