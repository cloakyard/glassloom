import AppKit
import SwiftUI

private struct Address: View {
    @State private var name = ""
    @State private var city = ""

    func pair(_ layout: AnyLayout) -> some View {
        layout {
            TextField("Enter name", text: $name).frame(width: 168, height: 24)
            TextField("Enter city", text: $city).frame(width: 168, height: 24)
        }.textFieldStyle(.roundedBorder)
    }
    var body: some View {
        let retain = CommandLine.arguments.contains("--stable")
        let narrow = !name.isEmpty && city.isEmpty
        GeometryReader { root in
            GeometryReader { region in
                let wide = AnyLayout(HStackLayout(spacing: 12))
                let compact = AnyLayout(VStackLayout(spacing: 8))
                Group {
                    if retain {
                        // Keep one copy of each TextField while the layout changes.
                        pair(region.size.width >= 348 ? wide : compact)
                    } else {
                        ViewThatFits(in: .horizontal) {
                            pair(wide)
                            pair(compact)
                        }
                    }
                }.frame(width: region.size.width, height: region.size.height)
            }
            .frame(width: narrow ? 346 : 348, height: 96)
            .position(x: root.size.width / 2 + (narrow ? -20 : 0), y: root.size.height / 2 + (narrow ? -16 : 0))
        }
        .frame(width: 440, height: 312)
    }
}

private final class AdaptiveWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}
@main private enum AdaptiveEditors {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let window = AdaptiveWindow(contentRect: NSRect(x: 0, y: 0, width: 440, height: 312),
                                    styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: .aqua)
        window.contentView = NSHostingView(rootView: Address())
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        app.run()
    }
}
