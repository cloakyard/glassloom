import AppKit
import SwiftUI

private let palette = [0x34538b, 0xdc8d62, 0x408982, 0xf1ce81, 0x84456f,
                       0x63acc1, 0xb85053, 0x88a85d, 0x645789, 0xe4bca5]
private func color(_ index: Int) -> Color {
    let n = palette[index]
    return Color(.sRGB, red: Double(n >> 16)/255, green: Double((n >> 8) & 255)/255, blue: Double(n & 255)/255)
}

private struct ScrollGlass: View {
    let widths: [CGFloat] = [47, 78, 52, 63, 42, 87, 59, 77, 43, 52]
    let heights: [CGFloat] = [31, 44, 24, 49, 37, 33, 38]
    private let capsule = Capsule(style: .circular)

    @ViewBuilder func lens(_ index: Int) -> some View {
        if index == 2 {
            Color.clear.background { capsule.fill(.thickMaterial).opacity(0.7) }.glassEffect(.regular, in: capsule)
        } else {
            Color.clear.glassEffect(index == 0 ? .clear : .regular, in: capsule)
        }
    }
    var body: some View {
        VStack(spacing: 0) {
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 0) {
                    ForEach(widths.indices, id: \.self) { i in color(i).frame(width: widths[i], height: 176) }
                }
            }.frame(width: 520, height: 176)
            ScrollView(.vertical, showsIndicators: false) {
                VStack(spacing: 0) {
                    ForEach(heights.indices, id: \.self) { i in color(i).frame(width: 520, height: heights[i]) }
                }
            }.frame(width: 520, height: 176)
        }
        .overlay {
            ZStack {
                ForEach(0..<6) { i in
                    lens(i % 3).frame(width: 128, height: 64)
                        .position(x: CGFloat(100 + (i % 3) * 160), y: i < 3 ? 88 : 264)
                }
            }.allowsHitTesting(false)
        }
    }
}

private final class StudyWindow: NSWindow { override var canBecomeKey: Bool { true } }
@main private enum Study {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: 520, height: 352),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        window.contentView = NSHostingView(rootView: ScrollGlass())
        window.center()
        startScrollGlass(window: window, directory: URL(fileURLWithPath: CommandLine.arguments[1]))
        app.run()
    }
}
