import AppKit
import SwiftUI

private final class Model: ObservableObject {
    var systemReduceMotion: Bool?
    @Published var gap: CGFloat = 48
    @Published var bare = true
    @Published var stripes = 0
    let tools: [String]
    var actions: [Int]

    init(trio: Bool) {
        tools = trio ? ["Decrease", "Reset", "Increase"] : ["Decrease", "Increase"]
        actions = Array(repeating: 0, count: tools.count)
    }
}

private struct Specimen: View {
    @ObservedObject var model: Model
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    let dark: Bool

    private func tool(_ index: Int, diameter: CGFloat) -> some View {
        Button {
            model.actions[index] += 1
        } label: {
            ZStack {
                Rectangle().fill(.white).frame(width: 8, height: model.tools[index] == "Reset" ? 8 : 4)
                if model.tools[index] == "Increase" { Rectangle().fill(.white).frame(width: 4, height: 8) }
            }
            .frame(width: diameter, height: diameter).contentShape(Circle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(model.tools[index])
        .glassEffect(.regular, in: Circle())
    }

    var body: some View {
        VStack(spacing: 0) {
            ForEach(0..<4) { row in
                let diameter: CGFloat = row == 3 ? 60 : 44
                let spacing: CGFloat = [0,16,32,32][row]
                ZStack {
                    (row == 3 ? Color(red: 0.64, green: 0.38, blue: 0.48) : Color(red: 0.22, green: 0.56, blue: 0.64))
                    if model.stripes > 0 {
                        HStack(spacing: 0) {
                            ForEach(0..<20) { i in
                                Rectangle().fill(i.isMultiple(of: 2) ? Color(red: 0.95, green: 0.62, blue: 0.15) :
                                                    Color(red: 0.18, green: 0.33, blue: 0.55))
                                    .frame(width: 16)
                            }
                        }.offset(x: model.stripes == 1 ? 0 : 8)
                    }
                    if !model.bare {
                        GlassEffectContainer(spacing: spacing) {
                            HStack(spacing: model.gap) {
                                ForEach(model.tools.indices, id: \.self) { index in
                                    tool(index, diameter: diameter)
                                }
                            }
                        }
                    }
                }
                .frame(width: 320, height: 80).clipped()
            }
        }
        .environment(\.colorScheme, dark ? .dark : .light)
        .onChange(of: reduceMotion, initial: true) { _, value in
            model.systemReduceMotion = value
        }
    }
}

private final class FixtureWindow: NSWindow {
    override var canBecomeKey: Bool { true }
    override var canBecomeMain: Bool { true }
}

@main private enum GroupReference {
    @MainActor static func main() {
        let args = CommandLine.arguments
        let directory = URL(fileURLWithPath: args[1])
        let dark = args[2] == "dark"
        let motion = args[3] == "--motion"
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let trio = args.contains("--three")
        let model = Model(trio: trio)
        if motion {
            model.gap = 32
            model.bare = false
        }
        let margin: CGFloat = trio ? 64 : 0
        let width = 320 + 2 * margin
        let window = FixtureWindow(contentRect: NSRect(x: 0, y: 0, width: width, height: 320),
                                   styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: dark ? .darkAqua : .aqua)
        window.contentView = NSHostingView(rootView: Specimen(model: model, dark: dark).frame(width: width))
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        if motion {
            startGroupMotion(window: window, directory: directory, preference: { model.systemReduceMotion }) { gap in
                let reduced = model.systemReduceMotion == true || appReducedMotion
                withAnimation(reduced ? nil : .smooth(duration: 0.35)) { model.gap = CGFloat(gap) }
            }
            app.run()
            return
        }
        let cases = try! String(contentsOfFile: args[3], encoding: .utf8).split(separator: "\n").dropFirst()
        Task { @MainActor in
            do {
                try await Task.sleep(for: .milliseconds(700))
                let recording = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                for entry in cases {
                    let fields = entry.split(separator: ",")
                    let name = String(fields[0])
                    model.gap = CGFloat(Int(fields[1])!)
                    model.stripes = Int(fields[2])!
                    model.bare = name == "backdrop"
                    try await Task.sleep(for: .milliseconds(360))
                    guard window.isKeyWindow else { throw ReplayError(message: "Glass group fixture lost focus") }
                    try await recording.capture(to: directory.appendingPathComponent(name + ".png"))
                }
                // Probe the row with 32 pt spacing and 44 pt tools. Its 8 pt gap is visibly joined.
                var clicks = [[Int]]()
                let positions: [CGFloat] = trio ? [108, 134, 160, 186, 212] : [134, 160, 186]
                for x in positions {
                    recording.mouse(.leftMouseDown, x + margin, 200)
                    recording.mouse(.leftMouseUp, x + margin, 200)
                    try await Task.sleep(for: .milliseconds(180))
                    clicks.append(model.actions)
                }
                let ws = NSWorkspace.shared
                let receipt: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
                    "scale": window.backingScaleFactor, "dark": dark, "key": window.isKeyWindow, "actions": clicks,
                    "reduceMotion":ws.accessibilityDisplayShouldReduceMotion,
                    "reduceTransparency":ws.accessibilityDisplayShouldReduceTransparency,
                    "increaseContrast":ws.accessibilityDisplayShouldIncreaseContrast]
                try JSONSerialization.data(withJSONObject: receipt, options: [.prettyPrinted,.sortedKeys])
                    .write(to: directory.appendingPathComponent("conditions.json"))
                app.terminate(nil)
            } catch { FileHandle.standardError.write(Data((error.localizedDescription + "\n").utf8)); exit(1) }
        }
        app.run()
    }
}
