import AppKit
import SwiftUI

private let names = ["standard", "offset", "reversed"]
private let xs: [CGFloat] = [32, 56, 104, 152, 208, 232, 280, 328]

private struct Stamps: View {
    let index: Int
    let selected: Int
    @Environment(\.colorScheme) var scheme
    var sample: PathStudy { PathStudy(state: names[index], hit: { _ in }) }
    let clip = Path(CGRect(x: 16, y: 8, width: 294, height: 118))
    let shapes = [CGRect(x: 0, y: 0, width: 44, height: 32), CGRect(x: 18, y: 12, width: 38, height: 32)]
    var transforms: [CGAffineTransform] {
        let shift: CGFloat = index == 1 ? 18 : 0
        let flip: CGAffineTransform = index == 2 ? .init(a: -1, b: 0, c: 0, d: 1, tx: 320, ty: 0) : .identity
        let positions: [CGAffineTransform] = [
            .init(translationX: 12 + shift, y: 18),
            .init(translationX: 52 + shift, y: 36),
            .init(a: 0, b: 1, c: -1, d: 0, tx: 154 - shift, ty: 60),
            .init(a: -1, b: 0, c: 0, d: 1, tx: 238, ty: 22 + shift),
            .init(a: 1, b: 0.15, c: -0.125, d: 1, tx: 220 - shift, ty: 88)
        ]
        return positions.map { $0.concatenating(flip) }
    }

    func hit(_ point: CGPoint) -> Int {
        guard clip.contains(point) else { return -1 }
        return transforms.lastIndex { t in
            shapes.contains { Path($0).contains(point.applying(t.inverted())) }
        } ?? -1
    }

    func emblem(_ active: Bool) -> some View {
        ZStack(alignment: .topLeading) {
            Rectangle().fill(sample.blue).frame(width: 44, height: 32)
            Rectangle().fill(active ? sample.coral : sample.mint)
                .frame(width: 38, height: 32).offset(x: 18, y: 12)
        }.frame(width: 56, height: 44, alignment: .topLeading)
    }

    var body: some View {
        ZStack(alignment: .topLeading) {
            Color(white: scheme == .dark ? 0.16 : 0.94)
            sample.panel(0).offset(x: 24, y: 40)
            sample.panel(1).offset(x: 200, y: 40)
            sample.panel(2).offset(x: 376, y: 40)
            Canvas { ctx, _ in
                ctx.clip(to: clip)
                for (i, transform) in transforms.enumerated() {
                    var layer = ctx
                    layer.concatenate(transform)
                    layer.draw(ctx.resolveSymbol(id: i == selected)!, at: .zero, anchor: .topLeading)
                }
            } symbols: {
                emblem(false).tag(false)
                emblem(true).tag(true)
            }.frame(width: 320, height: 136).offset(x: 24, y: 192)
            Canvas { ctx, _ in
                let curve = Path { p in
                    p.move(to: CGPoint(x: 6, y: 112))
                    p.addCurve(to: CGPoint(x: 154, y: 26),
                               control1: CGPoint(x: 48, y: 4), control2: CGPoint(x: 102, y: 132))
                }
                let phase: CGFloat = [0, 9, -6][index]
                ctx.stroke(curve, with: .color(sample.coral),
                           style: StrokeStyle(lineWidth: 8, dash: [15, 7, 4], dashPhase: phase))
            }.frame(width: 160, height: 136).offset(x: 376, y: 192)
        }.frame(width: 560, height: 360)
    }
}

@main private enum CanvasReference {
    @MainActor static func main() throws {
        _ = NSApplication.shared
        let out = URL(fileURLWithPath: CommandLine.arguments[1])
        var hits = [String: [Int]]()
        let inputs = [CGPoint(x: 27, y: 195), CGPoint(x: 53, y: 227), CGPoint(x: 105, y: 241),
                      CGPoint(x: 155, y: 272), CGPoint(x: 244, y: 235), CGPoint(x: 264, y: 295),
                      CGPoint(x: 71, y: 227), CGPoint(x: 315, y: 227), CGPoint(x: 38, y: 219)]
        for theme in ["light", "dark"] {
            @MainActor func save<V: View>(_ content: V, _ name: String) throws {
                let view = content.environment(\.displayScale, 2).environment(\.colorScheme, theme == "dark" ? .dark : .light)
                let renderer = ImageRenderer(content: view)
                renderer.scale = 2
                let bitmap = NSBitmapImageRep(cgImage: renderer.cgImage!)
                try bitmap.representation(using: .png, properties: [:])!.write(to: out.appendingPathComponent("\(theme)-\(name).png"))
            }
            for (index, name) in names.enumerated() {
                let sample = Stamps(index: index, selected: -1)
                hits[name] = inputs.map { sample.hit(CGPoint(x: $0.x - 24, y: $0.y - 192)) }
                let path = sample.sample.contour
                hits[name + "-contour"] = xs.map { x in
                    path.contains(CGPoint(x: x - (x > 200 ? 200 : 24), y: 68), eoFill: x > 200) ? 1 : 0
                }
                try save(sample.sample, name)
                for hit in -1...4 {
                    try save(Stamps(index: index, selected: hit), "marks-\(index)-\(hit)")
                }
            }
        }
        let wm = NSWorkspace.shared
        let record: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString, "scale": 2,
            "increaseContrast": wm.accessibilityDisplayShouldIncreaseContrast, "reduceMotion": wm.accessibilityDisplayShouldReduceMotion,
            "reduceTransparency": wm.accessibilityDisplayShouldReduceTransparency,
            "points": inputs.map { [$0.x, $0.y] }, "hits": hits]
        try JSONSerialization.data(withJSONObject: record, options: [.sortedKeys])
            .write(to: out.appendingPathComponent("input.json"))
    }
}
