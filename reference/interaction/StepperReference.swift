import AppKit
import SwiftUI

private final class StepperModel: ObservableObject {
    @Published var value = 10
    @Published var disabled = false
    @Published var alternate = false
    var actions = 0
}

private struct StepperSpecimen: View {
    @ObservedObject var model: StepperModel
    var body: some View {
        ZStack {
            (model.alternate ? Color(red: 0.64, green: 0.38, blue: 0.48)
                             : Color(red: 0.22, green: 0.56, blue: 0.64))
            Stepper("Quantity", value: Binding(get: { model.value }, set: {
                model.value = $0
                model.actions += 1
            }), in: 0...20, step: 2)
                .labelsHidden()
                .disabled(model.disabled)
        }
    }
}

private final class StepperWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

@main private enum StepperReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let model = StepperModel()
        let window = StepperWindow(contentRect: CGRect(x: 0, y: 0, width: 360, height: 340),
                                   styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        window.contentView = NSHostingView(rootView: StepperSpecimen(model: model))
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        startStepperReplay(window: window, directory: URL(fileURLWithPath: CommandLine.arguments[1])) { op in
            switch op {
            case 1: model.value = 10
            case 2: model.value = 0
            case 3: model.value = 20
            case 4: model.disabled = true
            case 5: return Int32(model.actions)
            case 6: model.disabled = false
            case 7:
                model.disabled = false
                model.alternate = true
            default: break
            }
            return Int32(model.value)
        }
        app.run()
    }
}
