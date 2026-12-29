// Produce the same 300 × 200 pt inputs for native SwiftUI and shader readback.
import AppKit

let directory = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
func save(_ image: CGImage, _ name: String) throws {
    precondition(image.width == 600 && image.height == 400)
    let png = NSBitmapImageRep(cgImage: image).representation(using: .png, properties: [:])!
    try png.write(to: directory.appendingPathComponent(name + ".png"))
}

let url = URL(fileURLWithPath: "crates/glassloom/examples/fieldwork/river.jpg")
let input = CGImageSourceCreateWithURL(url as CFURL, nil)!
let river = CGImageSourceCreateImageAtIndex(input, 0, nil)!
let center = CGRect(x: (river.width - 600) / 2, y: (river.height - 400) / 2, width: 600, height: 400)
try save(river.cropping(to: center)!, "river")

for dark in [false, true] {
    let context = CGContext(data: nil, width: 600, height: 400, bitsPerComponent: 8, bytesPerRow: 2400,
                            space: CGColorSpace(name: CGColorSpace.sRGB)!,
                            bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(cgContext: context, flipped: false)
    context.scaleBy(x: 2, y: 2)
    NSColor(srgbRed: dark ? 0.08 : 0.98, green: dark ? 0.10 : 0.98, blue: dark ? 0.14 : 0.96, alpha: 1).setFill()
    NSRect(x: 0, y: 0, width: 300, height: 200).fill()
    let lines = [
        "Field observations      ·      Lower river",
        "08:14    A heron rises above the reeds.",
        "08:26    Crosswind on the west bank.",
        "08:38    Ripples widen at the bend.",
        "09:02    Eddies along the gravel bar.",
        "09:11    The far bank is back in sight.",
        "09:27    High water covers the path.",
        "09:45    Light returns over the valley.",
        "10:16    Still water beyond the bridge."
    ]
    for (i, text) in lines.enumerated() {
        (text as NSString).draw(at: NSPoint(x: 12, y: 177 - 22 * i), withAttributes: [
            .font: NSFont.systemFont(ofSize: 14, weight: i == 0 ? .semibold : .regular),
            .foregroundColor: NSColor(white: dark ? 0.93 : 0.12, alpha: 1)
        ])
    }
    NSGraphicsContext.restoreGraphicsState()
    try save(context.makeImage()!, dark ? "notes-dark" : "notes-light")
}
