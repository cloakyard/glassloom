import AppKit
import SwiftUI

private final class Model: ObservableObject {
    var systemReduceMotion: Bool?
    @Published var gap: CGFloat = 48
    @Published var secondGap: CGFloat?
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
    let vertical: Bool
    let mixed: Bool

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
        let lanes = vertical ? AnyLayout(HStackLayout(spacing: 0)) : AnyLayout(VStackLayout(spacing: 0))
        let stripes = vertical ? AnyLayout(VStackLayout(spacing: 0)) : AnyLayout(HStackLayout(spacing: 0))
        let uniform = model.secondGap == nil ? model.gap : 0
        let buttons = vertical ? AnyLayout(VStackLayout(spacing: uniform)) : AnyLayout(HStackLayout(spacing: uniform))
        return lanes {
            ForEach(0..<4) { row in
                let diameter: CGFloat = row == 3 ? 60 : 44
                let sizes: [[CGFloat]] = [[44,44,44], [36,60,44], [60,36,52], [52,40,64]]
                let spacing: CGFloat = mixed ? 32 : [0,16,32,32][row]
                ZStack {
                    // A deeper teal keeps the dark face distinguishable from its backdrop.
                    if row == 3 {
                        Color(red: 0.64, green: 0.38, blue: 0.48)
                    } else if mixed {
                        Color(red: 0.12, green: 0.35, blue: 0.42)
                    } else {
                        Color(red: 0.22, green: 0.56, blue: 0.64)
                    }
                    if model.stripes > 0 {
                        stripes {
                            ForEach(0..<20) { i in
                                Rectangle().fill(i.isMultiple(of: 2) ? Color(red: 0.95, green: 0.62, blue: 0.15) :
                                                    Color(red: 0.18, green: 0.33, blue: 0.55))
                                    .frame(width: vertical ? nil : 16, height: vertical ? 16 : nil)
                            }
                        }.offset(x: !vertical && model.stripes == 2 ? 8 : 0, y: vertical && model.stripes == 2 ? 8 : 0)
                    }
                    if !model.bare {
                        GlassEffectContainer(spacing: spacing) {
                            buttons {
                                ForEach(model.tools.indices, id: \.self) { index in
                                    let d = mixed ? sizes[row][index] : diameter
                                    if let second = model.secondGap {
                                        tool(index, diameter: d)
                                            .padding(vertical ? .top : .leading, [0, model.gap, second][index])
                                    } else {
                                        tool(index, diameter: d)
                                    }
                                }
                            }
                        }
                    }
                }
                .frame(width: vertical ? 80 : 320, height: vertical ? 320 : 80).clipped()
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
        let vertical = args.contains("--vertical") || args.contains("--uneven-vertical")
        let mixed = vertical || args.contains("--mixed") || args.contains("--uneven")
        let trio = mixed || args.contains("--three")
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
        window.contentView = NSHostingView(rootView: Specimen(model: model, dark: dark, vertical: vertical, mixed: mixed).frame(width: width))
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
                var clicks = [[Int]]()
                let uneven = args.contains("--uneven") || args.contains("--uneven-vertical")
                let layout = uneven ? "uneven" : mixed ? "mixed" : trio ? "trio" : "pair"
                let pointerFile = URL(fileURLWithPath: args[3]).deletingLastPathComponent().appendingPathComponent("pointers.csv")
                let pointers = try String(contentsOf: pointerFile, encoding: .utf8).split(separator: "\n").dropFirst()
                    .map { $0.split(separator: ",") }.filter { $0[0] == layout }
                for entry in cases {
                    let fields = entry.split(separator: ",")
                    let name = String(fields[0])
                    model.gap = CGFloat(Int(fields[1])!)
                    model.stripes = Int(fields[2])!
                    model.secondGap = fields.count == 4 ? CGFloat(Int(fields[3])!) : nil
                    model.bare = name == "backdrop"
                    try await Task.sleep(for: .milliseconds(360))
                    guard window.isKeyWindow else { throw ReplayError(message: "Glass group fixture lost focus") }
                    try await recording.capture(to: directory.appendingPathComponent(name + ".png"))
                    for probe in pointers where probe[1] == name {
                        let cross = CGFloat(Int(probe[2])!)
                        let path = probe[3].split(separator: " ").map { CGFloat(Int($0)!) }
                        func send(_ event: NSEvent.EventType, _ position: CGFloat) {
                            let x = (vertical ? cross : position) + margin
                            recording.mouse(event, x, vertical ? position : cross)
                        }
                        send(.leftMouseDown, path[0])
                        for position in path.dropFirst() {
                            try await Task.sleep(for: .milliseconds(80))
                            send(.leftMouseDragged, position)
                        }
                        try await Task.sleep(for: .milliseconds(80))
                        send(.leftMouseUp, path.last!)
                        try await Task.sleep(for: .milliseconds(100))
                        clicks.append(model.actions)
                    }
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
