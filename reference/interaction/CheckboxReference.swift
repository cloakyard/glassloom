import AppKit
import SwiftUI

private final class Model: ObservableObject {
    @Published var items = [false, false]
    @Published var disabled = false
    @Published var focusRequested = false
    @Published var backdrop = Color(red: 0.22, green: 0.56, blue: 0.64)
    var changedItems = 0

    var mask: Int32 { (items[0] ? 1 : 0) | (items[1] ? 2 : 0) }
    var sources: [Binding<Bool>] {
        items.indices.map { i in
            Binding(get: { self.items[i] }, set: { value in
                if self.items[i] != value { self.changedItems += 1 }
                self.items[i] = value
            })
        }
    }
}

private struct Specimen: View {
    @ObservedObject var model: Model
    @FocusState private var focused: Bool
    let button: Bool
    // Compare actions and toggles in the same regular-size host. An
    // action increments a counter and leaves both bindings untouched.
    @ViewBuilder private var action: some View {
        let control = Button("Soundings") { model.changedItems += 1 }
        switch ProcessInfo.processInfo.environment["GLASS_TRACK_ACTION"] {
        case "Glass": control.buttonStyle(.glass)
        case "Prominent": control.buttonStyle(.glassProminent)
        case "Plain": control.buttonStyle(.plain)
        case "Bordered": control.buttonStyle(.bordered)
        default: EmptyView()
        }
    }
    @ViewBuilder private var control: some View {
        let toggle = Toggle("Soundings", sources: model.sources, isOn: \.self)
        if ProcessInfo.processInfo.environment["GLASS_TRACK_ACTION"] != nil {
            action.controlSize(.regular)
        } else if button {
            toggle.toggleStyle(.button).buttonStyle(.glass)
        } else {
            toggle.labelsHidden().toggleStyle(.checkbox)
        }
    }
    var body: some View {
        ZStack {
            model.backdrop
            control.disabled(model.disabled)
                .focused($focused)
                .onChange(of: model.focusRequested) { _, request in focused = request }
        }
    }
}

private final class FixtureWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

@main private enum CheckboxReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let model = Model()
        let window = FixtureWindow(contentRect: CGRect(x: 0, y: 0, width: 360, height: 340),
                                   styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        window.contentView = NSHostingView(rootView: Specimen(model: model, button: buttonToggleStudy))
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        startCheckboxReplay(window: window, directory: URL(fileURLWithPath: CommandLine.arguments[1])) { op in
            switch op {
            case 1: model.focusRequested = true
            case 2: model.disabled = true
            case 3:
                model.disabled = false
                model.backdrop = Color(red: 0.64, green: 0.38, blue: 0.48)
            case 0x01000000...0x01ffffff:
                model.backdrop = Color(.sRGB, red: Double((op >> 16) & 255) / 255,
                                       green: Double((op >> 8) & 255) / 255,
                                       blue: Double(op & 255) / 255)
            case 5: return Int32(model.changedItems)
            case 10...13: model.items = [(op - 10) & 1 != 0, (op - 10) & 2 != 0]
            default: break
            }
            return model.mask
        }
        app.run()
    }
}
