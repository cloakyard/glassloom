import AppKit
import SwiftUI

private final class SliderModel: ObservableObject {
    var edits = [Int32]()
    @Published var disabled = false
    private let stepped: Bool
    @Published var value: Double {
        didSet {
            if stepped && oldValue != value { edits.append(Int32((value * 10000).rounded())) }
        }
    }
    init(stepped: Bool) {
        self.stepped = stepped
        value = stepped ? 0.6 : 0.5
    }
}

private struct SliderSpecimen: View {
    @ObservedObject var model: SliderModel
    let stepped: Bool
    var body: some View {
        ZStack {
            Color(red: 0.22, green: 0.56, blue: 0.64)
            Group {
                if stepped { Slider(value: $model.value, in: 0...1, step: 0.05) }
                else { Slider(value: $model.value, in: 0...1) }
            }
                .disabled(model.disabled)
                .accessibilityLabel("Distance")
                .frame(width: stepped ? 272 : 252)
        }
    }
}

private struct SliderGeometry: View {
    private let widths: [CGFloat] = [140, 280, 408]
    var body: some View {
        HStack(spacing: 24) {
            ForEach(widths, id: \.self) { width in
                VStack(spacing: 0) {
                    ForEach(0..<10, id: \.self) { index in
                        let value = Binding.constant(Double(index % 5) / 4)
                        Group {
                            if index < 5 {
                                Slider(value: value, in: 0...1)
                            } else {
                                Slider(value: value, in: 0...1, step: 0.05)
                            }
                        }
                        .frame(width: width, height: 44)
                    }
                }
            }
        }
        .padding(16)
        .background(Color(red: 0.22, green: 0.56, blue: 0.64))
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
        let stepped = CommandLine.arguments.contains("--stepped")
            || ProcessInfo.processInfo.environment["GLASS_SLIDER_STEPPED"] == "1"
        let model = SliderModel(stepped: stepped)
        let geometry = ProcessInfo.processInfo.environment["GLASS_SLIDER_GEOMETRY"] == "1"
        let size = geometry ? CGSize(width: 908, height: 472) : CGSize(width: 360, height: 340)
        let window = SliderWindow(contentRect: CGRect(origin: .zero, size: size),
                                  styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        if geometry {
            window.contentView = NSHostingView(rootView: SliderGeometry())
        } else {
            window.contentView = NSHostingView(rootView: SliderSpecimen(model: model, stepped: stepped))
        }
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        startSliderReplay(window: window, directory: URL(fileURLWithPath: CommandLine.arguments[1]), stepped: stepped) { op in
            if op == 2 || op == 3 { model.disabled = op == 2 }
            if stepped && op == 5 { return Int32(model.edits.count) }
            if stepped && op >= 100 { return model.edits[Int(op - 100)] }
            return Int32((model.value * 10000).rounded())
        }
        app.run()
    }
}
