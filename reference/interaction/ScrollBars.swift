import AppKit
import SwiftUI

private let stages = ["start", "middle", "hard", "hidden", "soft", "end", "restored", "inspect", "dismiss"]

private final class Model: ObservableObject {
    @Published var stage = "start"
    @Published var inspector = false
    var geometry: [String: [Double]] = [:]
}

private struct Marker: ViewModifier {
    let name: String
    let model: Model
    func body(content: Content) -> some View {
        content.onGeometryChange(for: CGRect.self) { $0.frame(in: .global) } action: { r in
            model.geometry[name] = [r.minX, r.minY, r.width, r.height]
        }
    }
}

private struct Study: View {
    @ObservedObject var model: Model
    private func row(_ i: Int) -> some View {
        let colors = [0x217e92, 0xd87639, 0x6557a2, 0xc14e75, 0x328663, 0x4666aa]
        let c = colors[i % colors.count]
        return Color(.sRGB, red: Double(c >> 16)/255, green: Double(c >> 8 & 255)/255,
                     blue: Double(c & 255)/255)
            .frame(height: 40)
            .overlay(alignment: .leading) {
                Text("Sample \(i + 1)").font(.system(size: 14, weight: .medium))
                    .foregroundStyle(.white).padding(.leading, 24)
            }.modifier(Marker(name: String(i), model: model))
    }
    private func bar(_ top: Bool) -> some View {
        HStack(spacing: 0) {
            Circle().fill(top ? Color.cyan : Color.orange).frame(width: 10, height: 10)
                .padding(.leading, 16)
            Spacer()
            Button(top ? "Details" : "Top") {
                if top { model.inspector.toggle() } else { model.stage = "restored" }
            }.buttonStyle(.glass).controlSize(.large)
            Spacer()
            Color.clear.frame(width: 26)
        }.frame(height: top ? 56 : 44)
            .modifier(Marker(name: top ? "top" : "bottom", model: model))
    }
    var body: some View {
        ScrollViewReader { reader in
            ScrollView(.vertical, showsIndicators: false) {
                VStack(spacing: 0) {
                    ForEach(0..<48, id: \.self) { i in row(i) }
                }
            }
            // macOS 27 keeps an explicit style even when the same edge is
            // marked hidden. Clear it when comparing an unstyled bar.
            .scrollEdgeEffectStyle(model.stage == "hidden" ? nil :
                                   (model.stage == "hard" ? .hard : .soft), for: .vertical)
            .scrollEdgeEffectHidden(model.stage == "hidden", for: .vertical)
            .safeAreaBar(edge: .top, spacing: 0) { bar(true) }
            .safeAreaBar(edge: .bottom, spacing: 0) { bar(false) }
            .onChange(of: model.stage) { _, step in
                switch step {
                case "middle": reader.scrollTo(16, anchor: .center)
                case "end": reader.scrollTo(47, anchor: .bottom)
                case "restored": reader.scrollTo(0, anchor: .top)
                default: break
                }
            }
        }
        .frame(minWidth: 280, maxWidth: .infinity, maxHeight: .infinity)
        .modifier(Marker(name: "viewport", model: model))
        .inspector(isPresented: $model.inspector) {
            VStack {
                Text("Details").font(.headline)
                Button("Done") { model.inspector = false }
            }.frame(maxWidth: .infinity, maxHeight: .infinity)
                .modifier(Marker(name: "panel", model: model))
                .inspectorColumnWidth(min: 164, ideal: 200, max: 280)
        }
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum ScrollBars {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let model = Model()
        let window = StudyWindow(contentRect: NSRect(x: 0, y: 0, width: 720, height: 400),
                                 styleMask: [.borderless, .resizable], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        let view = NSHostingView(rootView: Study(model: model))
        view.sizingOptions = []
        window.contentView = view
        window.setContentSize(NSSize(width: 720, height: 400))
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        Task { @MainActor in
            do {
                let out = URL(fileURLWithPath: CommandLine.arguments[1])
                var rows = [[String: Any]]()
                let workspace = NSWorkspace.shared
                for step in stages {
                    model.stage = step
                    model.inspector = step == "inspect"
                    try await Task.sleep(for: .milliseconds(850))
                    guard NSApp.isActive && window.isKeyWindow else { throw ReplayError(message: "Inactive window") }
                    let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                    try await recorder.capture(to: out.appendingPathComponent(step + ".png"))
                    let frames = model.geometry.filter { ["top", "bottom", "viewport", "0", "16", "47"].contains($0.key)
                        || (model.inspector && $0.key == "panel") }
                    rows.append(["step": step, "frames": frames, "key": window.isKeyWindow,
                                 "scale": window.backingScaleFactor, "appearance": window.effectiveAppearance.name.rawValue,
                                 "os": ProcessInfo.processInfo.operatingSystemVersionString,
                                 "contrast": workspace.accessibilityDisplayShouldIncreaseContrast,
                                 "reduced": workspace.accessibilityDisplayShouldReduceTransparency,
                                 "motion": workspace.accessibilityDisplayShouldReduceMotion])
                }
                try JSONSerialization.data(withJSONObject: rows, options: [.prettyPrinted, .sortedKeys])
                    .write(to: out.appendingPathComponent("frames.json"))
                exit(0)
            } catch { print(error); exit(1) }
        }
        app.run()
    }
}
