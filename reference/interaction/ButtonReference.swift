import SwiftUI
import AppKit

private final class StateModel: ObservableObject {
    var actions: Int32 = 0
    @Published var focus = false
    @Published var disabled = false
    @Published var alternate = false
    @Published var removed = false
}

private struct Specimen: View {
    @ObservedObject var model: StateModel
    @FocusState var focused: Bool
    var body: some View {
        ZStack {
            (model.alternate ? Color(red: 0.64, green: 0.38, blue: 0.48) : Color(red: 0.22, green: 0.56, blue: 0.64))
            if !model.removed {
                Button("Soundings") { model.actions += 1 }
                    .buttonStyle(.glass).controlSize(.large).focused($focused)
                    .disabled(model.disabled).offset(y: -80)
            }
        }
        .onChange(of: model.focus) { _, value in focused = value }
    }
}

private final class FixtureWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

@main private enum ButtonReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let model = StateModel()
        let window = FixtureWindow(contentRect: CGRect(x: 0, y: 0, width: 360, height: 340),
                                   styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        window.contentView = NSHostingView(rootView: Specimen(model: model))
        window.title = "SwiftUI glass button"
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        startButtonReplay(window: window, directory: URL(fileURLWithPath: CommandLine.arguments[1])) { op in
            switch op {
            case 1:
                model.focus = true
                window.makeFirstResponder(window.contentView)

            case 2: model.disabled = true
            case 3: model.disabled = false; model.alternate = true
            case 4: model.removed = true
            default: break
            }
            return model.actions
        }
        app.run()
    }
}
