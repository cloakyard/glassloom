import AppKit
import SwiftUI

// Match crates/glassloom/examples/stacks.rs, including both switches' labels.
private struct StackPanel: View {
    @State private var previews = true
    @State private var sounds = false
    @State private var name = ""
    @State private var city = ""
    private let editors = CommandLine.arguments.contains("--focus-study")

    private func row(_ name: String, value: Binding<Bool>, field: String, text: Binding<String>) -> some View {
        HStack(spacing: 8) {
            Text(editors ? field : name).accessibilityHidden(true)
            Spacer(minLength: 16)
            if editors {
                TextField("Enter " + field.lowercased(), text: text)
                    .textFieldStyle(.roundedBorder).frame(width: 168, height: 24)
            } else {
                Toggle(name, isOn: value).labelsHidden().toggleStyle(.switch).frame(width: 54, height: 24)
            }
        }
    }

    var body: some View {
        ZStack {
            Color(red: 32/255, green: 89/255, blue: 120/255)
            Circle().fill(Color(red: 52/255, green: 143/255, blue: 152/255))
                .frame(width: 330, height: 330).offset(x: -105, y: -71)
            ZStack {
                Color.clear.glassEffect(.regular, in: RoundedRectangle(cornerRadius: 24))
                VStack(spacing: 16) {
                    row("Show previews", value: $previews, field: "Name", text: $name)
                    Divider()
                    row("Play sounds", value: $sounds, field: "City", text: $city)
                }.frame(width: 288)
            }.frame(width: 336, height: 136)
        }.frame(width: 520, height: 352)
    }
}

private final class PanelWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum PanelReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let window = PanelWindow(contentRect: NSRect(x: 0, y: 0, width: 520, height: 352),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        window.contentView = NSHostingView(rootView: StackPanel())
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        app.run()
    }
}
