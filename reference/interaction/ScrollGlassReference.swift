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

private struct NestedScroll: View {
    let horizontalPage: Bool
    private func bands(_ lengths: [CGFloat], vertical: Bool, cross: CGFloat) -> some View {
        let layout = vertical ? AnyLayout(VStackLayout(spacing: 0)) : AnyLayout(HStackLayout(spacing: 0))
        return layout {
            ForEach(lengths.indices, id: \.self) { i in
                color(i).frame(width: vertical ? cross : lengths[i], height: vertical ? lengths[i] : cross)
            }
        }
    }

    var body: some View {
        ScrollView(horizontalPage ? .horizontal : .vertical, showsIndicators: false) {
            bands(horizontalPage ? [51,83,68,95,72,73,79,59] : [51,33,68,45,52,73,39,51],
                  vertical: !horizontalPage, cross: horizontalPage ? 352 : 520)
                .overlay(alignment: .topLeading) {
                    ScrollView(.vertical, showsIndicators: false) {
                        bands([31,44,24,49,37,39], vertical: true, cross: 180)
                    }.frame(width: 180, height: 144).offset(x: 24, y: 104)
                }
                .overlay(alignment: .topLeading) {
                    ScrollView(.horizontal, showsIndicators: false) {
                        bands([47,78,52,42,41], vertical: false, cross: 144)
                    }.frame(width: 180, height: 144).offset(x: 252, y: 104)
                }
        }
        .frame(width: 520, height: 352)
        .overlay {
            ZStack {
                ForEach([100, 330], id: \.self) { x in
                    Color.clear.frame(width: 112, height: 40)
                        .glassEffect(.regular, in: Capsule(style: .circular))
                        .position(x: CGFloat(x), y: 163)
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
        if ProcessInfo.processInfo.environment["GLASSLOOM_NESTED_SCROLL"] == "1" {
            window.contentView = NSHostingView(rootView: NestedScroll(horizontalPage: ProcessInfo.processInfo.environment["GLASSLOOM_NESTED_PAGE"] == "horizontal"))
        } else {
            window.contentView = NSHostingView(rootView: ScrollGlass())
        }
        window.center()
        startScrollGlass(window: window, directory: URL(fileURLWithPath: CommandLine.arguments[1]))
        app.run()
    }
}
