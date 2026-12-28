import AppKit
import SwiftUI

private final class Model: ObservableObject {
    @Published var selection = 0 { didSet { if selection != oldValue { changes += 1 } } }
    @Published var disabled = false
    @Published var alternate = false
    var changes = 0
}

private struct Specimen: View {
    @ObservedObject var model: Model
    var body: some View {
        ZStack {
            (model.alternate ? Color(red: 0.64, green: 0.38, blue: 0.48) : Color(red: 0.22, green: 0.56, blue: 0.64))
            Picker("Range", selection: $model.selection) {
                Text("Near").tag(0)
                Text("Mid").tag(1)
                Text("Far").tag(2)
            }
            .labelsHidden().pickerStyle(.segmented).disabled(model.disabled)
        }
    }
}

private final class FixtureWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

@main private enum PickerReference {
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
        startPickerReplay(window: window, directory: URL(fileURLWithPath: CommandLine.arguments[1])) { op in
            switch op {
            case 1, 10, 11:
                // A disabled Text still exposes an enabled AX segment on macOS 27.3.1.
                // Target the public segmented control mounted by the SwiftUI picker.
                @MainActor func segmented(in view: NSView) -> NSSegmentedControl? {
                    if let control = view as? NSSegmentedControl { return control }
                    return view.subviews.lazy.compactMap { segmented(in: $0) }.first
                }
                guard let control = segmented(in: window.contentView!) else { fatalError("Missing segmented control") }
                if op == 1 {
                    guard window.makeFirstResponder(control) else { fatalError("Cannot focus segmented control") }
                } else {
                    control.setEnabled(op == 11, forSegment: 1)
                }
            case 2: model.disabled = true
            case 3: model.disabled = false; model.alternate = true
            case 5: return Int32(model.changes)
            default: break
            }
            return Int32(model.selection)
        }
        app.run()
    }
}
