import AppKit
import SwiftUI

private final class IndicatorModel: ObservableObject {
    @Published var percent = 0
    @Published var waiting = false
    @Published var timer: (interval: ClosedRange<Date>, down: Bool)?
    @Published var tint = Color(red: 1, green: 0.7, blue: 0.2)
}

private struct Indicators: View {
    @ObservedObject var model: IndicatorModel
    @ViewBuilder private func indicator(_ value: Double?) -> some View {
        if let timer = model.timer {
            ProgressView(timerInterval: timer.interval, countsDown: timer.down) {
                EmptyView()
            } currentValueLabel: {
                EmptyView()
            }
        } else if ProcessInfo.processInfo.environment["GLASS_SWIFTUI_OPTIONAL"] == "1" {
            ProgressView(value: value)
        } else if let value {
            ProgressView(value: value)
        } else {
            ProgressView()
        }
    }

    var body: some View {
        let fraction = Double(model.percent) / 100
        let progress: Double? = model.waiting ? nil : fraction
        ZStack {
            Color(red: 56/255, green: 143/255, blue: 163/255)
            indicator(progress).accessibilityLabel("Download")
                .progressViewStyle(.linear).frame(width: 240).offset(y: -100)
            indicator(progress).accessibilityLabel("Sync")
                .progressViewStyle(.circular).offset(y: -40)
            Gauge(value: fraction) { EmptyView() }.accessibilityLabel("Capacity")
                .gaugeStyle(.linearCapacity).frame(width: 240).offset(y: 20)
            Gauge(value: fraction) { EmptyView() }.accessibilityLabel("Reserve")
                .gaugeStyle(.accessoryCircularCapacity).offset(y: 100)
        }
        .tint(model.tint)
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
            if op == 3 || op == 4 {
                let start = Date.now
                model.timer = (start...start.addingTimeInterval(2), op == 4)
            }
            if op == 1 { model.waiting = true }
            if op == 1 || op >= 100 { model.timer = nil }
            if (0x01000000...0x01ffffff).contains(op) {
                model.tint = Color(.sRGB, red: Double((op >> 16) & 255) / 255,
                                    green: Double((op >> 8) & 255) / 255,
                                    blue: Double(op & 255) / 255)
            } else if op >= 100 {
                model.waiting = false
                model.tint = op >= 300 ? Color(red: 0.94, green: 0.31, blue: 0.48)
                                       : Color(red: 1, green: 0.7, blue: 0.2)
                model.percent = Int(op) - (op >= 300 ? 300 : 100)
            }
            if let timer = model.timer { return timer.down ? -4 : -3 }
            return model.waiting ? -1 : Int32(model.percent)
        }
        app.run()
    }
}
