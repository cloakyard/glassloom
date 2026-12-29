import AppKit
import SwiftUI

private let size = CGSize(width: 200, height: 144)
private let clip = Path(ellipseIn: CGRect(x: 4, y: 4, width: 192, height: 136))
private let marks = [
    CGRect(x: 0, y: 0, width: 44, height: 32),
    CGRect(x: 18, y: 12, width: 38, height: 32)
]

private struct Emblem: View {
    let dark: Bool
    var body: some View {
        ZStack(alignment: .topLeading) {
            Rectangle().fill(dark ? Color(red: 0.75, green: 0.5, blue: 1) : Color(red: 0.25, green: 0.5, blue: 1))
                .frame(width: 44, height: 32)
            Rectangle().fill(Color(red: 1, green: 0.5, blue: 0.25))
                .frame(width: 38, height: 32).offset(x: 18, y: 12)
        }
        .frame(width: 56, height: 44, alignment: .topLeading)
        .compositingGroup()
    }
}

private struct Scene {
    let mode: String
    let shift: CGFloat
    let dark: Bool
    let mirror: Bool
    var blend: GraphicsContext.BlendMode {
        switch mode {
        case "multiply": .multiply
        case "screen": .screen
        case "difference": .difference
        default: .normal
        }
    }
    var flip: CGAffineTransform {
        mirror ? CGAffineTransform(a: -1, b: 0, c: 0, d: 1, tx: size.width, ty: 0) : .identity
    }
    var stamps: [CGAffineTransform] {
        [
            CGAffineTransform(translationX: 12 + shift, y: 18),
            CGAffineTransform(translationX: 52 + shift, y: 36),
            CGAffineTransform(a: 0, b: 1, c: -1, d: 0, tx: 154 - shift, ty: 60),
            CGAffineTransform(a: -1, b: 0, c: 0, d: 1, tx: 184, ty: 22 + shift),
            CGAffineTransform(a: 1, b: 0.15, c: -0.125, d: 1, tx: 40 - shift, ty: 88)
        ]
    }
    var body: some View {
        Canvas(opaque: true, colorMode: .nonLinear) { ctx, extent in
            let base = dark ? Color(red: 0.125, green: 0.25, blue: 0.5) : Color(red: 0.75, green: 0.875, blue: 1)
            ctx.fill(Path(CGRect(origin: .zero, size: extent)), with: .color(base))
            ctx.concatenate(flip)
            ctx.clip(to: clip)
            guard let emblem = ctx.resolveSymbol(id: 1) else { fatalError("Symbol missing") }
            for transform in stamps {
                var layer = ctx
                layer.concatenate(transform)
                layer.opacity = 0.75
                layer.blendMode = blend
                layer.drawLayer { group in
                    group.draw(emblem, at: .zero, anchor: .topLeading)
                }
            }
        } symbols: {
            Emblem(dark: dark).tag(1)
        }
        .frame(width: size.width, height: size.height)
        .accessibilityLabel("Five emblems")
    }

    // Canvas does not expose the individual symbols as controls. Classify
    // points against the SwiftUI paths in reverse drawing order.
    func hits() -> [Int] {
        let shapes = marks.map { Path($0) }
        let layers = stamps.map { $0.concatenating(flip).inverted() }
        return (0..<450).map { index in
            let point = CGPoint(x: Double(index % 25 * 8) + 4.27, y: Double(index / 25 * 8) + 4.39)
            guard clip.contains(point.applying(flip.inverted())) else { return -1 }
            for i in layers.indices.reversed() {
                let p = point.applying(layers[i])
                if shapes.contains(where: { $0.contains(p) }) { return i }
            }
            return -1
        }
    }
}

@main private enum CaptureSymbols {
    @MainActor static func main() throws {
        _ = NSApplication.shared
        let out = URL(fileURLWithPath: CommandLine.arguments[1])
        let wm = NSWorkspace.shared
        var hits: [String: [Int]] = [:]
        for scale: CGFloat in [1, 2] {
            for mirror in [false, true] {
                for step in 0...2 {
                    let key = "\(mirror ? "rtl" : "ltr")-\(step)"
                    for mode in ["normal", "multiply", "screen", "difference"] {
                        let scene = Scene(mode: mode, shift: CGFloat(step) * 9, dark: scale == 2, mirror: mirror)
                        if hits[key] == nil { hits[key] = scene.hits() }
                        let content = scene.body.environment(\.colorScheme, scale == 2 ? .dark : .light)
                            .environment(\.displayScale, scale)
                        let renderer = ImageRenderer(content: content)
                        renderer.scale = scale
                        let image = NSBitmapImageRep(cgImage: renderer.cgImage!)
                        let name = "\(mode)-\(key)-\(Int(scale)).png"
                        try image.representation(using: .png, properties: [:])!.write(to: out.appendingPathComponent(name))
                    }
                }
            }
        }
        let data: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
            "increaseContrast": wm.accessibilityDisplayShouldIncreaseContrast,
            "reduceMotion": wm.accessibilityDisplayShouldReduceMotion,
            "reduceTransparency": wm.accessibilityDisplayShouldReduceTransparency,
            "hits": hits]
        try JSONSerialization.data(withJSONObject: data, options: [.sortedKeys])
            .write(to: out.appendingPathComponent("input.json"))
    }
}
