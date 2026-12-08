// Run with xcrun swift on a Mac with SwiftUI glass support.
// Check the fitted quadrant against native vector coordinates before rasterization.
import SwiftUI

@available(macOS 26, *)
func compare(_ shape: some Shape, width: CGFloat, radius r: CGFloat) -> CGFloat {
    let rect = CGRect(x: 0, y: 0, width: width, height: 64)
    var points = [CGPoint]()
    shape.path(in: rect).forEach { element in
        switch element {
        case let .line(to) where points.isEmpty:
            points.append(to)
        case let .curve(to, a, b):
            points += [a, b, to]
        default: break
        }
    }
    precondition(points.count == 37, "Expected an initial line and twelve cubic segments")
    // SwiftUI starts at the right edge and traces the bottom-right corner first.
    let x = min(0.528665, width / (2 * r) - 1)
    let y = min(0.528665, 32 / r - 1)
    let controls: [(CGFloat, CGFloat)] = [
        (1, -y), (1, 0.04 - 0.24307 * y), (1, 0.18 - 0.09154 * y),
        (0.925089, 0.368506), (0.83094, 0.627176), (0.627176, 0.83094),
        (0.368506, 0.925089), (0.18 - 0.09154 * x, 1), (0.04 - 0.24307 * x, 1), (-x, 1)
    ]
    return zip(points, controls).map { point, pair in
        hypot(point.x - (width - r + pair.0 * r), point.y - (64 - r + pair.1 * r))
    }.max()!
}

if #available(macOS 26, *) {
    let widths: [CGFloat] = [64, 65, 68, 72, 76, 80, 84, 88, 92, 96, 97, 98, 99, 102, 112, 128, 164, 285]
    let radii: [CGFloat] = [1, 8, 16, 20, 22, 24, 28, 32]
    let lenses = widths.map { compare(DefaultGlassEffectShape(), width: $0, radius: 32) }
    let panels = radii.map { compare(RoundedRectangle(cornerRadius: $0, style: .continuous), width: 128, radius: $0) }
    print("Maximum control point deviation in points for default glass and rounded rectangles", lenses.max()!, panels.max()!)
    precondition((lenses + panels).allSatisfy { $0 < 0.01 }, "Review the native corner fit")
} else {
    fatalError("SwiftUI glass requires macOS 26 or later")
}
