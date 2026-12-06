import AppKit
import SwiftUI

private final class SliderModel: ObservableObject {
    @Published var value = 0.5
}

private struct SliderSpecimen: View {
    @ObservedObject var model: SliderModel
    var body: some View {
        ZStack {
            Color(red: 0.22, green: 0.56, blue: 0.64)
            Slider(value: $model.value, in: 0...1)
                .accessibilityLabel("Distance")
                .frame(width: 252)
        }
    }
}

private final class SliderWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

@main private enum SliderReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let model = SliderModel()
        let window = SliderWindow(contentRect: CGRect(x: 0, y: 0, width: 360, height: 340),
                                  styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        window.contentView = NSHostingView(rootView: SliderSpecimen(model: model))
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        startSliderReplay(window: window, directory: URL(fileURLWithPath: CommandLine.arguments[1])) { _ in
            Int32((model.value * 10000).rounded())
        }
        app.run()
    }
}
