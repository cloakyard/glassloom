import AppKit
import SwiftUI

private final class Model: ObservableObject {
    @Published var backdrop = Color(red: 0.22, green: 0.56, blue: 0.64)
    @Published var texture: (NSImage, CGFloat)?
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
            model.backdrop
            if let (image, shift) = model.texture {
                let bitmap = image.representations[0]
                Image(nsImage: image).resizable().interpolation(.high)
                    .frame(width: CGFloat(bitmap.pixelsWide)/2, height: CGFloat(bitmap.pixelsHigh)/2)
                    .offset(x: -shift)
                    .frame(width: 240, height: 180).clipped()
                    .offset(x: -148, y: 23)
            }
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
            case -2: return 1 // No GPUI display callback to await.
            case 0x02000000...0x02000003:
                let scene = Int(op - 0x02000000)
                let file = ["stripes", "stripes", "coffee", "page-" + CommandLine.arguments[2]][scene]
                model.texture = (NSImage(contentsOfFile: "reference/groups/\(file).png")!, scene == 1 ? 7 : 0)
            case 0x01000000...0x01ffffff:
                let channel = { (shift: Int) in Double((op >> shift) & 255) / 255 }
                model.backdrop = Color(.sRGB, red: channel(16), green: channel(8), blue: channel(0))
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
