import AppKit
import SwiftUI

// Exactly two, three or four whole cells across. Keep the last track ragged.
private struct AdaptiveTiles: View {
    let horizontal: Bool
    let lanes: Int
    let fields: Bool
    @State private var name = ""
    @State private var city = ""

    private var breadth: CGFloat { CGFloat(fields && !name.isEmpty ? 2 : lanes) * 96 - 8 }
    private var tracks: [GridItem] { [GridItem(.adaptive(minimum: 88), spacing: 8)] }
    private var cells: some View {
        ForEach(0..<15, id: \.self) { i in
            Group {
                if fields && (i == 12 || i == 13) {
                    TextField(i == 12 ? "Name" : "City", text: i == 12 ? $name : $city)
                        .textFieldStyle(.roundedBorder)
                        .frame(width: horizontal ? 44 : 88)
                } else {
                    Color(.sRGB, red: Double(30 + 12*i)/255, green: 120/255, blue: Double(220 - 11*i)/255)
                }
            }.frame(width: horizontal ? 44 : 88, height: horizontal ? 88 : 44)
                .id("tile / \(i)")
        }
    }
    @ViewBuilder private var tiles: some View {
        if horizontal {
            LazyHGrid(rows: tracks, spacing: 8) { cells }.frame(height: breadth)
        } else {
            LazyVGrid(columns: tracks, spacing: 8) { cells }.frame(width: breadth)
        }
    }
    var body: some View {
        if fields {
            ScrollViewReader { proxy in
                ScrollView(horizontal ? .horizontal : .vertical, showsIndicators: false) { tiles }
                    .frame(width: horizontal ? 200 : breadth, height: horizontal ? breadth : 200)
                    .onChange(of: name.isEmpty) { _, _ in proxy.scrollTo("tile / 12") }
            }.frame(width: 376, height: 376, alignment: .topLeading)
        } else {
            tiles.frame(width: horizontal ? 408 : 376, height: horizontal ? 376 : 408, alignment: .topLeading)
                .background(Color(nsColor: .textBackgroundColor))
        }
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum Study {
    @MainActor static func main() throws {
        let app = NSApplication.shared
        let mode = CommandLine.arguments[1]
        if mode != "horizontal" && mode != "vertical" {
            let out = URL(fileURLWithPath: mode)
            for horizontal in [false, true] {
                for lanes in 2...4 {
                    for rtl in [false,true] {
                        for dark in [false,true] {
                            let view = AdaptiveTiles(horizontal: horizontal, lanes: lanes, fields: false)
                                .environment(\.layoutDirection, rtl ? .rightToLeft : .leftToRight)
                                .environment(\.colorScheme, dark ? .dark : .light)
                                .environment(\.displayScale, 2)
                            let renderer = ImageRenderer(content: view)
                            renderer.scale = 2
                            let image = NSBitmapImageRep(cgImage: renderer.cgImage!)
                            let id = [horizontal ? "horizontal" : "vertical", String(lanes),
                                      rtl ? "rtl" : "ltr", dark ? "dark" : "light"].joined(separator: "-")
                            try image.representation(using: .png, properties: [:])!
                                .write(to: out.appendingPathComponent(id + ".png"))
                        }
                    }
                }
            }
            return
        }
        app.setActivationPolicy(.regular)
        let window = StudyWindow(contentRect: NSRect(x: 0, y: 0, width: 376, height: 376),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: .aqua)
        window.contentView = NSHostingView(rootView: AdaptiveTiles(horizontal: mode == "horizontal", lanes: 4, fields: true))
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        app.run()
    }
}
