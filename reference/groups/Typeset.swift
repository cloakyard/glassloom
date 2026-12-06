// Regenerate the common 2× scrolling page with swift reference/groups/Typeset.swift.
import AppKit

let lines = [
    "From the field",
    "Before the first ferry left the pier, the",
    "water was still. A thin line of sunlight",
    "caught the windows across the bay.",
    "By seven, gulls had gathered along",
    "the rail. A deckhand lifted the rope",
    "and the shoreline began to recede.",
    "Across the channel",
    "The wind picked up beyond the wall."
]
for dark in [false, true] {
    let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: 600, pixelsHigh: 400,
                                  bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                                  colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)
    NSColor(srgbRed: dark ? 0.10 : 0.98, green: dark ? 0.11 : 0.97, blue: dark ? 0.13 : 0.94, alpha: 1).setFill()
    NSRect(x: 0, y: 0, width: 600, height: 400).fill()
    for (i, line) in lines.enumerated() {
        let heading = i == 0 || i == 7
        line.draw(at: NSPoint(x: 24, y: 346 - 42*i), withAttributes: [
            .font: NSFont.systemFont(ofSize: heading ? 34 : 28, weight: heading ? .semibold : .regular),
            .foregroundColor: NSColor(white: dark ? 0.94 : 0.11, alpha: 1)
        ])
    }
    NSGraphicsContext.current = nil
    let url = URL(fileURLWithPath: "reference/groups/page-" + (dark ? "dark" : "light") + ".png")
    try bitmap.representation(using: .png, properties: [:])!.write(to: url)
}
