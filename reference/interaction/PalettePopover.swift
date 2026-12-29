import AppKit
import SwiftUI

private final class Model: ObservableObject {
    @Published var open = false
    @Published var edge = Edge.bottom
    @Published var position = CGPoint(x: 380, y: 90)
    @Published var color = Color(.sRGB, red: 34/255, green: 126/255, blue: 146/255)
    weak var panel: NSView?
}

private struct Probe: NSViewRepresentable {
    let model: Model
    func makeNSView(context: Context) -> NSView {
        let view = NSView()
        model.panel = view
        return view
    }
    func updateNSView(_ view: NSView, context: Context) {}
}

private struct Palette: View {
    @ObservedObject var model: Model
    var body: some View {
        ZStack {
            HStack(spacing: 0) { Color.white; Color.black }
                .overlay(model.color).frame(width: 280, height: 140)
            ColorPicker("Tint", selection: $model.color, supportsOpacity: true)
                .labelsHidden().position(x: 100, y: 450)
            Button("Details") { model.open.toggle() }
                .buttonStyle(.glass).controlSize(.large)
                .frame(width: 88, height: 36)
                .popover(isPresented: $model.open, attachmentAnchor: .rect(.bounds), arrowEdge: model.edge) {
                    VStack(spacing: 12) {
                        Text("Tint").font(.headline)
                        model.color.frame(width: 208, height: 90).cornerRadius(8)
                        Button("Done") { model.open = false }
                    }
                    .frame(width: 264, height: 216)
                    .background(Probe(model: model))
                }
                .position(model.position)
        }
        .frame(width: 760, height: 540)
    }
}

#if PALETTE_OFFSCREEN
// Reuse the exact SwiftUI view at the physical backing scale without
// showing the system picker or changing the user's shared NSColorPanel.
@main private enum PaletteSwatches {
    @MainActor static func main() throws {
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        app.finishLaunching()
        let out = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
        try FileManager.default.createDirectory(at: out, withIntermediateDirectories: false)
        var rows = [[String: Any]]()
        for dark in [false, true] {
            let model = Model()
            let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 760, height: 540),
                styleMask: [.borderless], backing: .buffered, defer: false)
            window.appearance = NSAppearance(named: dark ? .darkAqua : .aqua)
            let view = NSHostingView(rootView: Palette(model: model).environment(\.colorScheme, dark ? .dark : .light))
            window.contentView = view
            for (name, red, alpha) in [("start", 34, 255), ("red", 255, 255), ("half", 255, 128), ("clear", 255, 0)] {
                model.color = Color(.sRGB, red: Double(red)/255, green: 126/255, blue: 146/255,
                    opacity: Double(alpha)/255)
                view.layoutSubtreeIfNeeded()
                RunLoop.main.run(until: Date().addingTimeInterval(0.15))
                precondition(!window.isVisible && !window.isKeyWindow)
                let key = (dark ? "dark-" : "light-") + name
                let bitmap = view.bitmapImageRepForCachingDisplay(in: view.bounds)!
                view.cacheDisplay(in: view.bounds, to: bitmap)
                let srgb = bitmap.converting(to: .sRGB, renderingIntent: .relativeColorimetric)!
                try srgb.representation(using: .png, properties: [:])!
                    .write(to: out.appendingPathComponent(key + ".png"))
                rows.append(["name": key, "scale": window.backingScaleFactor,
                    "rgba": [red,126,146,alpha], "appearance": window.effectiveAppearance.name.rawValue])
            }
        }
        let report: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
            "contrast": NSWorkspace.shared.accessibilityDisplayShouldIncreaseContrast,
            "reduceTransparency": NSWorkspace.shared.accessibilityDisplayShouldReduceTransparency,
            "reduceMotion": NSWorkspace.shared.accessibilityDisplayShouldReduceMotion, "states": rows]
        try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
            .write(to: out.appendingPathComponent("states.json"))
    }
}
#else
private final class PaletteWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum PalettePopover {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let model = Model()
        let out = URL(fileURLWithPath: CommandLine.arguments[1])
        let window = PaletteWindow(contentRect: NSRect(x: 0, y: 0, width: 760, height: 540),
                                   styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        window.contentView = NSHostingView(rootView: Palette(model: model))
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        Task { @MainActor in
            do {
                var rows = [[String: Any]]()
                @MainActor func pause(_ ms: Int = 520) async throws {
                    try await Task.sleep(for: .milliseconds(ms))
                }
                @MainActor func record(_ name: String) async throws {
                    try await pause()
                    let scale = window.backingScaleFactor
                    let host = try await ControlRecording(windowID: window.windowNumber, scale: scale)
                    try await host.capture(to: out.appendingPathComponent(name + ".png"))
                    let c = NSColor(model.color).usingColorSpace(.sRGB)!
                    var row: [String: Any] = [
                        "step": name, "scale": scale, "key": window.isKeyWindow,
                        "anchor": [model.position.x, model.position.y], "presented": model.open,
                        "rgba": [c.redComponent, c.greenComponent, c.blueComponent, c.alphaComponent],
                        "os": ProcessInfo.processInfo.operatingSystemVersionString,
                        "appearance": window.effectiveAppearance.name.rawValue,
                        "reduced": NSWorkspace.shared.accessibilityDisplayShouldReduceTransparency
                    ]
                    if model.open, let panel = model.panel, let child = panel.window {
                        let r = child.convertToScreen(panel.convert(panel.bounds, to: nil))
                        row["content"] = [r.minX-window.frame.minX, window.frame.maxY-r.maxY, r.width, r.height]
                        let pop = try await ControlRecording(windowID: child.windowNumber, scale: scale)
                        try await pop.capture(to: out.appendingPathComponent(name + "-panel.png"))
                    }
                    rows.append(row)
                    try JSONSerialization.data(withJSONObject: rows, options: [.prettyPrinted, .sortedKeys])
                        .write(to: out.appendingPathComponent("frames.json"))
                }
                try await record("start")
                let host = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                host.mouse(.leftMouseDown, 380, 90)
                host.mouse(.leftMouseUp, 380, 90)
                try await record("below")
                model.position.x += 90
                try await record("moved")
                model.open = false
                for (name, edge, x, y) in [("above", Edge.top, 380, 450), ("right", .trailing, 160, 270),
                                            ("left", .leading, 600, 270)] {
                    try await pause(330)
                    model.edge = edge
                    model.position = CGPoint(x: CGFloat(x), y: CGFloat(y))
                    try await pause(180)
                    model.open = true
                    try await record(name)
                    model.open = false
                }
                try await pause()
                model.position = CGPoint(x: 380, y: 90)
                model.edge = .bottom
                host.mouse(.leftMouseDown, 100, 450)
                host.mouse(.leftMouseUp, 100, 450)
                try await pause()
                let picker = NSColorPanel.shared
                let connected = picker.isVisible
                for (name, alpha) in [("red", 255), ("half", 128), ("clear", 0)] {
                    let value = NSColor(srgbRed: 1, green: 126/255, blue: 146/255, alpha: CGFloat(alpha)/255)
                    if connected {
                        picker.color = value
                        try await pause(240)
                    } else {
                        model.color = Color(nsColor: value)
                    }
                    try await record(name)
                }
                try JSONSerialization.data(withJSONObject: ["panel": connected, "opacity": picker.showsAlpha])
                    .write(to: out.appendingPathComponent("color.json"))
                picker.close()
                exit(0)
            } catch { print(error); exit(1) }
        }
        app.run()
    }
}
#endif
