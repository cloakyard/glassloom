import AppKit
import SwiftUI

private final class Model: ObservableObject {
    @Published var requestFocus = false
    var focused = false
    var selection = 0
    var actions = 0

    func select(_ index: Int) {
        selection = index
        actions += 1
    }
}

private struct MenuSpecimen: View {
    @ObservedObject var model: Model
    let tree: Bool
    @FocusState private var focused: Bool

    var body: some View {
        ZStack {
            Color(red: 0.22, green: 0.56, blue: 0.64)
            Menu("Layers") {
                Button("Depth contours") { model.select(1) }
                Button("Currents") { model.select(2) }.disabled(true)
                if tree {
                    Menu("Style") {
                        Button("No fill") { model.select(8) }.disabled(true)
                        Button("Ink") { model.select(5) }
                        Divider()
                        Menu("Weight") {
                            Button("Fine") { model.select(6) }
                            Button("Medium") { model.select(9) }.disabled(true)
                            Button("Heavy") { model.select(7) }
                        }
                    }
                    Button("Unavailable") { model.select(10) }.disabled(true)
                }
                Button("Soundings") { model.select(3) }
                Divider()
                Button("Reset view") { model.select(4) }
            }
            .menuStyle(.button)
            .buttonStyle(.glass)
            .fixedSize()
            .focused($focused)
            .onChange(of: model.requestFocus) { focused = model.requestFocus }
            .onChange(of: focused) { model.focused = focused }
            .offset(x: tree ? -178 : 0, y: -80)
        }
    }
}

private final class FixtureWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

@main private enum MenuReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let model = Model()
        let tree = ProcessInfo.processInfo.environment["GLASS_MENU_SUBMENUS"] == "1"
        let window = FixtureWindow(contentRect: NSRect(x: 0, y: 0, width: tree ? 640 : 360, height: 340),
                                   styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        window.contentView = NSHostingView(rootView: MenuSpecimen(model: model, tree: tree))
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        startMenuReplay(window: window, directory: URL(fileURLWithPath: CommandLine.arguments[1])) { op in
            switch op {
            case 1: model.requestFocus = true
            case 5: return Int32(model.actions)
            case 6: return model.focused ? 1 : 0
            default: break
            }
            return Int32(model.selection)
        }
        app.run()
    }
}
