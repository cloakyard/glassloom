import AppKit
import SwiftUI

// The first row has explicit first baselines. The second contributes a
// column width but takes its height from the other cells. A flexible rule
// may use the whole width without making the grid fill the proposal.
private struct Tiles: View {
    let inserted: Bool
    let overhang: Bool
    let bottom: Bool

    func paint(_ i: Int) -> Color {
        Color(.sRGB, red: Double(40 + 20 * i) / 255,
              green: 120 / 255, blue: Double(230 - 20 * i) / 255)
    }

    var body: some View {
        Grid(alignment: .leading, horizontalSpacing: 12, verticalSpacing: 8) {
            GridRow(alignment: .firstTextBaseline) {
                paint(0).frame(width: 80, height: 56)
                    .alignmentGuide(.firstTextBaseline) { _ in 36 }
                paint(1).frame(width: 60, height: 44)
                    .alignmentGuide(.firstTextBaseline) { _ in 28 }
                    .gridColumnAlignment(.trailing)
                paint(2).frame(width: 60, height: 64)
                    .alignmentGuide(.firstTextBaseline) { _ in overhang ? 10 : 40 }
            }
            GridRow {
                paint(3).frame(width: 66, height: 60)
                paint(4).frame(width: 100, height: 48)
                paint(5).frame(width: 88).gridCellUnsizedAxes(.vertical)
            }
            if inserted {
                GridRow {
                    paint(6).frame(width: 116, height: 44)
                    paint(7).frame(width: 132, height: 44)
                }
            }
            paint(8).frame(height: 2).gridCellUnsizedAxes(.horizontal)
            GridRow {
                paint(9).frame(height: 44).gridCellColumns(2).gridCellUnsizedAxes(.horizontal)
                paint(10).frame(width: 56, height: 44)
            }
        }
        .frame(width: 440, height: 312, alignment: bottom ? .bottom : .center)
        .background(Color(nsColor: .textBackgroundColor))
    }
}

private struct Fields: View {
    @State private var name = ""
    @State private var city = ""

    func row(_ label: String, _ value: Binding<String>) -> some View {
        GridRow {
            Text(label).frame(width: 80, alignment: .leading).accessibilityHidden(true)
            TextField("Enter " + label.lowercased(), text: value)
                .textFieldStyle(.roundedBorder).frame(width: 168, height: 24)
        }
    }

    var body: some View {
        Grid(alignment: .leading, horizontalSpacing: 12, verticalSpacing: 8) {
            row("Name", $name)
            if !name.isEmpty && city.isEmpty {
                GridRow { Text("Address").frame(width: 120, height: 40, alignment: .leading) }
            }
            row("City", $city)
        }.frame(width: 440, height: 312)
    }
}

private final class GridWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum GridReference {
    @MainActor static func main() throws {
        let app = NSApplication.shared
        if CommandLine.arguments.count == 2 {
            let out = URL(fileURLWithPath: CommandLine.arguments[1])
            for dark in [false, true] {
                for rtl in [false, true] {
                    for inserted in [false, true] {
                        for mode in ["center", "overhang", "centered-overhang"] {
                            let view = Tiles(inserted: inserted, overhang: mode != "center", bottom: mode == "overhang")
                                .environment(\.layoutDirection, rtl ? .rightToLeft : .leftToRight)
                                .environment(\.colorScheme, dark ? .dark : .light)
                                .environment(\.displayScale, 2)
                            let renderer = ImageRenderer(content: view)
                            renderer.scale = 2
                            let image = NSBitmapImageRep(cgImage: renderer.cgImage!)
                            let id = [dark ? "dark" : "light", rtl ? "rtl" : "ltr",
                                      inserted ? "inserted" : "initial", mode].joined(separator: "-")
                            try image.representation(using: .png, properties: [:])!
                                .write(to: out.appendingPathComponent(id + ".png"))
                        }
                    }
                }
            }
            return
        }
        app.setActivationPolicy(.regular)
        let window = GridWindow(contentRect: NSRect(x: 0, y: 0, width: 440, height: 312),
                                styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: .aqua)
        window.contentView = NSHostingView(rootView: Fields())
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        app.run()
    }
}
