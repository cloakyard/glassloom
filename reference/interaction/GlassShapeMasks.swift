// Capture filled contours without a window. ImageRenderer measures shape
// geometry only. The browser replay separately probes changing glass pixels.
import AppKit
import SwiftUI

private struct Sample: Codable {
    let width, height: CGFloat
    let corners: [CGFloat] // top leading clockwise in a left-to-right layout
    let continuous: Bool
    let margins: [CGFloat] // top, leading, bottom, trailing
    let parent, minimum: CGFloat
    let rtl: Bool

    init(_ w: CGFloat, _ h: CGFloat, _ corners: [CGFloat], _ continuous: Bool,
         _ margins: [CGFloat], _ parent: CGFloat, _ minimum: CGFloat = 0, rtl: Bool = false) {
        width = w
        height = h
        self.corners = corners
        self.continuous = continuous
        self.margins = margins
        self.parent = parent
        self.minimum = minimum
        self.rtl = rtl
    }

    var row: some View {
        let insets = EdgeInsets(top: margins[0], leading: margins[1], bottom: margins[2], trailing: margins[3])
        let direction: LayoutDirection = rtl ? .rightToLeft : .leftToRight
        return HStack(spacing: 0) {
            Ellipse().frame(width: width, height: height)
                .frame(width: 160, height: 160)
            UnevenRoundedRectangle(topLeadingRadius: corners[0], bottomLeadingRadius: corners[3],
                bottomTrailingRadius: corners[2], topTrailingRadius: corners[1],
                style: continuous ? .continuous : .circular)
                .frame(width: width, height: height)
                .environment(\.layoutDirection, direction)
                .frame(width: 160, height: 160)
            ConcentricRectangle(corners: .concentric(minimum: .fixed(minimum)))
                .padding(insets)
                .frame(width: 160, height: 160)
                .containerShape(RoundedRectangle(cornerRadius: parent, style: .circular))
                .environment(\.layoutDirection, direction)
        }.foregroundStyle(.white).background(.black)
    }
}

@main private enum GlassShapeMasks {
    @MainActor static func main() throws {
        let out = URL(fileURLWithPath: CommandLine.arguments[1])
        let start = Sample(128, 64, [30, 4, 14, 0], false, [8, 8, 8, 8], 38)
        var samples = [
            start,
            Sample(64, 88, [30, 4, 14, 0], false, [8, 22, 18, 5], 38, rtl: true),
            Sample(64, 88, [30, 4, 14, 0], false, [8, 22, 18, 5], 38),
            Sample(144, 12, [4, 2, 6, 0], false, [22, 22, 22, 22], 18, 12),
            Sample(12, 144, [2, 6, 3, 5], true, [14, 14, 14, 14], 14),
            Sample(120, 120, [90, 4, 65, 3], false, [10, 20, 4, 24], 48, 32),
            Sample(80, 80, [64, 40, 28, 56], false, [4, 18, 10, 24], 48),
            Sample(104, 72, [28, 14, 36, 12], true, [20, 12, 20, 12], 32, 20, rtl: true),
        ]
        for i in 0...6 {
            let d = CGFloat(i) * 4
            samples.append(Sample(96+d, 128-d, [6+d, 36-d, 44-d, d], true,
                                  [10+d, 10+d, 10+d, 10+d], 44, 16))
        }
        samples.append(start)
        for scale: CGFloat in [1, 2] {
            let view = VStack(spacing: 0) {
                ForEach(samples.indices, id: \.self) { i in samples[i].row }
            }.environment(\.displayScale, scale)
            let renderer = ImageRenderer(content: view)
            renderer.scale = scale
            let image = NSBitmapImageRep(cgImage: renderer.cgImage!)
            try image.representation(using: .png, properties: [:])!
                .write(to: out.appendingPathComponent("swiftui-\(Int(scale)).png"))
        }
        let input: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
            "samples": try JSONSerialization.jsonObject(with: JSONEncoder().encode(samples))]
        try JSONSerialization.data(withJSONObject: input, options: [.sortedKeys])
            .write(to: out.appendingPathComponent("samples.json"))
    }
}
