// Render one row per prescribed geometry at native backing scale.
// The two desktop rows (solid and live) share this reference silhouette.
import AppKit
import SwiftUI

private struct Sample: View, Encodable {
    let delta: CGFloat
    let inner: CGFloat?

    var parent: CGFloat { 30 + delta }

    private func child(_ minimum: CGFloat) -> some View {
        ConcentricRectangle(corners: .concentric(minimum: .fixed(minimum)))
    }

    @ViewBuilder private var nested: some View {
        if let inner {
            child(12)
                .padding(8)
                .containerShape(RoundedRectangle(cornerRadius: inner, style: .circular))
                .padding(4)
        } else {
            child(12).padding(12)
        }
    }

    var body: some View {
        let outer = RoundedRectangle(cornerRadius: parent, style: .circular)
        HStack(spacing: 0) {
            child(0)
                .padding(8)
                .frame(width: 160, height: 160)
                .containerShape(outer)
            nested
                .frame(width: 160, height: 160)
                .containerShape(outer)
            child(12)
                .padding(EdgeInsets(top: 10, leading: 22, bottom: 18, trailing: 6 + delta / 2))
                .frame(width: 160, height: 160)
                .containerShape(outer)
                .environment(\.layoutDirection, .rightToLeft)
        }.foregroundStyle(.white).background(.black)
    }
}

@main private enum InheritedCorners {
    @MainActor static func main() throws {
        precondition(CommandLine.arguments.count == 2, "Supply a reference output directory")
        let out = URL(fileURLWithPath: CommandLine.arguments[1])
        let deltas: [CGFloat] = [0, 4, 12, 22, 28, 24, 16, 8, 4, 0, 0, 0]
        let rows = deltas.enumerated().map { index, delta in
            Sample(delta: delta, inner: (1...8).contains(index) ? 48 - delta : nil)
        }
        for scale: CGFloat in [1, 2] {
            func render(_ appearance: ColorScheme) throws -> Data {
                // Give every sample the same origin. In one tall SwiftUI view
                // the vertical offsets alone can perturb edge coverage by 1/255.
                let width = 480 * Int(scale), height = 160 * Int(scale)
                let sheet = CGContext(data: nil, width: width, height: height * rows.count,
                    bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                    bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
                for (index, row) in rows.enumerated() {
                    let content = row.environment(\.displayScale, scale)
                        .environment(\.colorScheme, appearance)
                    let renderer = ImageRenderer(content: content)
                    renderer.scale = scale
                    let image = renderer.cgImage!
                    precondition(image.width == width && image.height == height)
                    let y = height * (rows.count - 1 - index)
                    sheet.draw(image, in: CGRect(x: 0, y: y, width: width, height: height))
                }
                let image = NSBitmapImageRep(cgImage: sheet.makeImage()!)
                return image.representation(using: .png, properties: [:])!
            }
            let light = try render(.light)
            let dark = try render(.dark)
            precondition(light == dark, "SwiftUI geometry changed between appearances")
            try light.write(to: out.appendingPathComponent("swiftui-\(Int(scale)).png"))
        }
        let metadata: [String: Any] = [
            "os": ProcessInfo.processInfo.operatingSystemVersionString,
            "input": "Offscreen ImageRenderer, prescribed layout samples without input",
            "appearances": ["light", "dark"],
            "samples": try JSONSerialization.jsonObject(with: JSONEncoder().encode(rows)),
        ]
        try JSONSerialization.data(withJSONObject: metadata, options: [.prettyPrinted, .sortedKeys])
            .write(to: out.appendingPathComponent("samples.json"))
    }
}
