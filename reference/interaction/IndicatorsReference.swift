import AppKit
import SwiftUI

private final class IndicatorModel: ObservableObject {
    @Published var percent = 0
    @Published var rose = false
}

private struct Indicators: View {
    @ObservedObject var model: IndicatorModel
    var body: some View {
        let fraction = Double(model.percent) / 100
        ZStack {
            Color(red: 56/255, green: 143/255, blue: 163/255)
            ProgressView(value: fraction).accessibilityLabel("Download")
                .progressViewStyle(.linear).frame(width: 240).offset(y: -100)
            ProgressView(value: fraction).accessibilityLabel("Sync")
                .progressViewStyle(.circular).offset(y: -40)
            Gauge(value: fraction) { EmptyView() }.accessibilityLabel("Capacity")
                .gaugeStyle(.linearCapacity).frame(width: 240).offset(y: 20)
            Gauge(value: fraction) { EmptyView() }.accessibilityLabel("Reserve")
                .gaugeStyle(.accessoryCircularCapacity).offset(y: 100)
        }
        .tint(model.rose ? Color(red: 0.94, green: 0.31, blue: 0.48)
                                  : Color(red: 1, green: 0.7, blue: 0.2))
    }
}

private final class IndicatorsWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum IndicatorsReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let model = IndicatorModel()
        let window = IndicatorsWindow(contentRect: CGRect(x: 0, y: 0, width: 360, height: 340),
                              styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        window.contentView = NSHostingView(rootView: Indicators(model: model).ignoresSafeArea())
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        startIndicatorsReplay(window: window, directory: URL(fileURLWithPath: CommandLine.arguments[1])) { op in
            if op >= 100 {
                model.rose = op >= 300
                model.percent = Int(op) - (model.rose ? 300 : 100)
            }
            return Int32(model.percent)
        }
        app.run()
    }
}
