import AppKit
import SwiftUI

private struct Tile: View {
    let kind: String
    let inset: EdgeInsets
    var fill: some View { ContainerRelativeShape().fill(.primary).padding(inset) }

    @ViewBuilder var body: some View {
        switch kind {
        case "capsule": fill.containerShape(Capsule(style: .circular))
        case "circle": fill.containerShape(Circle())
        case "continuous": fill.containerShape(RoundedRectangle(cornerRadius: 38, style: .continuous))
        case "uneven":
            fill.containerShape(UnevenRoundedRectangle(topLeadingRadius: 12, bottomLeadingRadius: 38,
                bottomTrailingRadius: 26, topTrailingRadius: 54, style: .circular))
        case "nested":
            ContainerRelativeShape().fill(.primary).padding(5)
                .containerShape(RoundedRectangle(cornerRadius: 24, style: .continuous)).padding(inset)
                .containerShape(RoundedRectangle(cornerRadius: 38, style: .circular))
        default: fill.containerShape(RoundedRectangle(cornerRadius: 38, style: .circular))
        }
    }
}

private struct Ink {
    let index: Int
    var style: StrokeStyle {
        switch index {
        case 0: StrokeStyle(lineWidth: 10, lineCap: .butt, lineJoin: .miter, miterLimit: 4)
        case 1: StrokeStyle(lineWidth: 10, lineCap: .round, lineJoin: .round, dash: [24, 16], dashPhase: 7)
        default: StrokeStyle(lineWidth: 10, lineCap: .square, lineJoin: .bevel, dash: [44, 20], dashPhase: 20)
        }
    }
    let path = Path { p in
        p.move(to: CGPoint(x: 2, y: 68))
        p.addLine(to: CGPoint(x: 40, y: 26))
        p.addLine(to: CGPoint(x: 73, y: 92))
        p.addCurve(to: CGPoint(x: 144, y: 56), control1: CGPoint(x: 120, y: 110),
                   control2: CGPoint(x: 99, y: 10))
    }
    let clip = Path(ellipseIn: CGRect(x: 7, y: 10, width: 146, height: 108))
    func transform(_ rtl: Bool) -> CGAffineTransform {
        let t = CGAffineTransform(a: 0.95, b: 0.18, c: -0.10, d: 0.87, tx: 12, ty: 2)
        return rtl ? t.concatenating(CGAffineTransform(a: -1, b: 0, c: 0, d: 1, tx: 160, ty: 0)) : t
    }
    func probes(_ rtl: Bool) -> [Int] {
        let contour = path.strokedPath(style)
        let inverse = transform(rtl).inverted()
        return (0..<256).map { i in
            let p = CGPoint(x: i % 16 * 10 + 5, y: i / 16 * 8 + 4)
            return clip.contains(p) && contour.contains(p.applying(inverse)) ? 1 : 0
        }
    }
    func view(_ rtl: Bool) -> some View {
        Canvas { ctx, _ in
            ctx.clip(to: clip)
            ctx.concatenate(transform(rtl))
            ctx.stroke(path, with: .color(.primary), style: style)
        }
    }
}

@main private enum ShapeParity {
    @MainActor static func main() throws {
        _ = NSApplication.shared
        let out = URL(fileURLWithPath: CommandLine.arguments[1])
        let wm = NSWorkspace.shared
        var hits: [String: [Int]] = [:]
        for rtl in [false, true] {
            let dir = rtl ? "rtl" : "ltr"
            for scale: CGFloat in [1, 2] {
                let dark = scale == 2
                @MainActor func capture(_ name: String, _ image: some View) throws {
                    let body = image.frame(width: 160, height: 128)
                        .environment(\.colorScheme, dark ? .dark : .light).environment(\.displayScale, scale)
                    let renderer = ImageRenderer(content: body)
                    renderer.scale = scale
                    let image = NSBitmapImageRep(cgImage: renderer.cgImage!)
                    let file = "\(name)-\(dir)-\(Int(scale)).png"
                    try image.representation(using: .png, properties: [:])!.write(to: out.appendingPathComponent(file))
                }
                for name in ["circular", "continuous", "capsule", "circle", "uneven", "nested"] {
                    for step in 0...2 {
                        let d = CGFloat(step) * 4
                        let edges = EdgeInsets(top: 8+d, leading: 22-d, bottom: 18-d, trailing: 5+d)
                        try capture("\(name)-\(step)", Tile(kind: name, inset: edges)
                            .environment(\.layoutDirection, rtl ? .rightToLeft : .leftToRight))
                    }
                }
                for index in 0...2 {
                    let ink = Ink(index: index)
                    try capture("line-\(index)", ink.view(rtl))
                    hits["line-\(index)-\(dir)"] = ink.probes(rtl)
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
