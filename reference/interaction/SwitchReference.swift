import AppKit
import SwiftUI

private final class Model: ObservableObject {
    @Published var selection = false { didSet { if selection != oldValue { changes += 1 } } }
    @Published var disabled = false
    @Published var removed = false
    @Published var alternate = false
    var changes = 0
}

private struct Specimen: View {
    @ObservedObject var model: Model
    var body: some View {
        ZStack {
            (model.alternate ? Color(red: 0.64, green: 0.38, blue: 0.48) : Color(red: 0.22, green: 0.56, blue: 0.64))
            if !model.removed {
                Toggle("Soundings", isOn: $model.selection)
                    .labelsHidden().toggleStyle(.switch).disabled(model.disabled)
            }
        }
    }
}

private final class FixtureWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

@main private enum SwitchReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let model = Model()
        let window = FixtureWindow(contentRect: CGRect(x: 0, y: 0, width: 360, height: 340),
                                   styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        window.contentView = NSHostingView(rootView: Specimen(model: model))
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        startSwitchReplay(window: window, directory: URL(fileURLWithPath: CommandLine.arguments[1])) { op in
            switch op {
            case 1:
                // Focus the mounted public AppKit control without changing desktop Keyboard Navigation.
                @MainActor func toggle(in view: NSView) -> NSSwitch? {
                    if let control = view as? NSSwitch { return control }
                    return view.subviews.lazy.compactMap { toggle(in: $0) }.first
                }
                guard let control = toggle(in: window.contentView!),
                      window.makeFirstResponder(control) else { return -1 }
            case 2: model.disabled = true
            case 3: model.disabled = false; model.alternate = true
            case 4: model.removed = true
            case 7: model.disabled = false; model.removed = false
            case 8: model.selection = false
            case 5: return Int32(model.changes)
            case 14: return -1 // Only GPUI counts root view evaluations.
            default: break
            }
            return model.selection ? 1 : 0
        }
        app.run()
    }
}
