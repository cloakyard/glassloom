import AppKit
import SwiftUI

private struct Shapes: View {
    let state: String
    var motion = false
    var displacement: CGFloat = 0
    var firstAxis: Int = 0
    var horizontalSplit = false
    let hit: (String) -> Void
    @Environment(\.colorScheme) var scheme
    var tall: Bool { state == "tall" }
    var width: CGFloat { tall ? 64 : 128 }
    var height: CGFloat { tall ? 88 : 64 }

    private func tile<S: InsettableShape>(_ shape: S, _ name: String, _ x: CGFloat, _ y: CGFloat, _ color: Color) -> some View {
        Group {
            if state == "border" {
                shape.strokeBorder(color, lineWidth: 4)
            } else {
                shape.fill(color)
            }
        }
        .frame(width: width, height: height)
        .contentShape(shape)
        .onTapGesture { hit(name) }
        .environment(\.layoutDirection, tall ? .rightToLeft : .leftToRight)
        .position(x: x, y: y)
    }

    private var shift: CGFloat? {
        guard state.hasPrefix("shift-"), let index = Int(state.dropFirst(6)) else { return nil }
        return [-40, -20, 0, 20, 40, -40][index]
    }

    private func plate<S: Shape>(_ shape: S, _ col: Int, _ row: Int) -> some View {
        let solid = scheme == .dark ? Color(.sRGB, red: 48/255, green: 48/255, blue: 52/255)
                                    : Color(.sRGB, red: 229/255, green: 233/255, blue: 235/255)
        let lens = Group {
            if state == "mask" {
                shape.fill(.white)
            } else if row == 2 && shift == nil {
                shape.fill(solid)
            } else {
                Color.clear.glassEffect(.regular, in: shape)
            }
        }
        .frame(width: row == 1 ? 76 : 128, height: row == 1 ? 72 : 64)
        let center = CGFloat(100 + 160 * col)
        return Group {
            if motion && row == 0 {
                lens.frame(width: 104, alignment: .leading).clipped()
                    .position(x: center - 12, y: 64)
            } else {
                // Translate only the compact default lenses. Keep their
                // backdrops, the clipped top row and solid dividers fixed.
                let delta = row == 1 ? displacement : 0
                let axis = (col + firstAxis) % 3
                lens.position(x: center + (axis == 1 ? 0 : delta),
                              y: [64, 172, 288][row] + (axis == 0 ? 0 : delta))
            }
        }
    }

    private var curves: some View {
        let colors = [Color(.sRGB, white: 0.4),
                      Color(.sRGB, red: 146/255, green: 50/255, blue: 116/255),
                      Color(.sRGB, red: 226/255, green: 157/255, blue: 45/255)]
        return ZStack(alignment: .topLeading) {
            if let dx = shift {
                let left = [Color(.sRGB, white: 44/255), colors[1], Color(.sRGB, red: 31/255, green: 92/255, blue: 117/255)]
                let right = [Color(.sRGB, white: 178/255), colors[2], Color(.sRGB, red: 233/255, green: 223/255, blue: 207/255)]
                HStack(spacing: 0) {
                    ForEach(0..<3) { col in
                        VStack(spacing: 0) {
                            if horizontalSplit {
                                left[col].frame(height: 172)
                                right[col].frame(height: 52)
                            } else {
                                HStack(spacing: 0) {
                                    left[col].frame(width: (col == 0 ? 100 : 80) + dx)
                                    right[col]
                                }.frame(height: 224)
                            }
                            Color(.sRGB, white: [48.0, 153.0, 229.0][col] / 255)
                        }.frame(width: col == 1 ? 160 : 180)
                    }
                }
            } else {
                HStack(spacing: 0) {
                    ForEach(0..<3) { col in
                        (state == "mask" ? Color.black : colors[col]).frame(width: col == 1 ? 160 : 180)
                    }
                }
            }
            ForEach(0..<3) { col in
                plate(RoundedRectangle(cornerRadius: 16, style: .continuous), col, 0)
                plate(DefaultGlassEffectShape(), col, 1)
                plate(RoundedRectangle(cornerRadius: [16, 24, 32][col], style: .continuous), col, 2)
            }
            if motion {
                ForEach(0..<3) { col in
                    Color(.sRGB, red: 49/255, green: 145/255, blue: 93/255)
                        .frame(width: 112, height: 4).position(x: CGFloat(108 + 160 * col), y: 74)
                }
            }
        }.frame(width: 520, height: 352)
    }

    var body: some View {
        if state == "curves" || state == "mask" || shift != nil {
            curves
        } else {
            board
        }
    }

    private var board: some View {
        let coral = Color(.sRGB, red: 1, green: 0.25, blue: 0.25)
        let mint = Color(.sRGB, red: 0.12, green: 0.8, blue: 0.5)
        let blue = Color(.sRGB, red: 0.15, green: 0.45, blue: 1)
        return ZStack(alignment: .topLeading) {
            (scheme == .dark ? Color(white: 0.16) : Color(white: 0.94))
                .onTapGesture { hit("background") }
            tile(Rectangle(), "rectangle", 100, 64, coral)
            tile(RoundedRectangle(cornerRadius: 22, style: .circular), "rounded", 260, 64, mint)
            tile(UnevenRoundedRectangle(topLeadingRadius: 30, bottomLeadingRadius: 0,
                 bottomTrailingRadius: 14, topTrailingRadius: 4, style: .circular), "uneven", 420, 64, blue)
            tile(Circle(), "circle", 100, 164, blue)
            tile(Ellipse(), "ellipse", 260, 164, coral)
            tile(Capsule(style: .circular), "capsule", 420, 164, mint)
            Color(.sRGB, red: 0.12, green: 0.36, blue: 0.46)
                .frame(width: 520, height: 128).offset(y: 224)
            Color.clear.frame(width: width, height: height)
                .glassEffect().position(x: 100, y: 288)
            Color.clear.frame(width: width, height: height)
                .glassEffect(.regular, in: Capsule(style: .circular)).position(x: 260, y: 288)
            Color.clear.frame(width: width, height: height)
                .glassEffect(.regular, in: Circle()).position(x: 420, y: 288)
        }.frame(width: 520, height: 352)
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum ShapeReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: 520, height: 352),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        var hits = [String]()
        let hit: (String) -> Void = { hits.append($0) }
        let view = NSHostingView(rootView: Shapes(state: "wide", hit: hit))
        window.contentView = view
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        if CommandLine.arguments.contains("--inspect-accessibility") {
            app.run()
            return
        }
        if CommandLine.arguments[3] == "--motion" {
            view.rootView = Shapes(state: "shift-0", motion: true, hit: hit)
            let monitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { event in
                guard let text = event.charactersIgnoringModifiers, let step = Int(text),
                      (0...4).contains(step) else { return event }
                view.rootView = Shapes(state: "shift-" + text, motion: true, hit: hit)
                return nil
            }
            withExtendedLifetime(monitor) {
                startShapeMotion(window: window, directory: URL(fileURLWithPath: CommandLine.arguments[1]))
                app.run()
            }
            return
        }
        Task { @MainActor in
            do {
                let out = URL(fileURLWithPath: CommandLine.arguments[1])
                if CommandLine.arguments[3] == "--fractional" {
                    let horizontal = CommandLine.arguments.contains("--horizontal-split")
                    view.rootView = Shapes(state: "shift-2", motion: true, horizontalSplit: horizontal, hit: hit)
                    try await ControlRecording.prepareWindow(window, control: "Default glass")
                    let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                    guard window.backingScaleFactor == 2, recorder.config.width == 1040, recorder.config.height == 704
                    else { throw ReplayError(message: "Expected a 520 × 352 pt shape board at 2×") }
                    let steps = Array(0...8) + Array((-8...7).reversed()) + Array(-7...0)
                    // An idle wait alone left changes of up to two RGB levels
                    // in the fixed rows. Warm up with a complete outward and return leg.
                    let args = CommandLine.arguments
                    let first = args.contains("--first-y") ? 1 : (args.contains("--first-xy") ? 2 : 0)
                    let axes = (0..<3).map { ["x", "y", "xy"][($0 + first) % 3] }
                    let warmup = steps.prefix(17)
                    for step in warmup {
                        view.rootView = Shapes(state: "shift-2", motion: true, displacement: CGFloat(step) / 4, firstAxis: first, horizontalSplit: horizontal, hit: hit)
                        try await Task.sleep(for: .milliseconds(400))
                    }
                    for (index, step) in steps.enumerated() {
                        view.rootView = Shapes(state: "shift-2", motion: true, displacement: CGFloat(step) / 4, firstAxis: first, horizontalSplit: horizontal, hit: hit)
                        try await Task.sleep(for: .milliseconds(400))
                        try ControlRecording.checkWindow(window, control: "Default glass", phase: "before step \(index)")
                        guard app.isActive else { throw ReplayError(message: "Inactive shape reference") }
                        try await recorder.capture(to: out.appendingPathComponent("step-\(index).png"))
                        try ControlRecording.checkWindow(window, control: "Default glass", phase: "after step \(index)")
                    }
                    try conditions(window, out, extra: ["input": "scripted", "quarterSteps": steps,
                                                        "axes": axes, "horizontalSplit": horizontal,
                                                        "warmupQuarterSteps": Array(warmup), "settleMs": 400])
                    exit(0)
                }
                try await Task.sleep(for: .milliseconds(400))
                let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                let shifts = (0..<6).map { "shift-" + String($0) }
                for name in ["wide", "tall", "border", "curves", "mask"] + shifts + ["restored"] {
                    view.rootView = Shapes(state: name, hit: hit)
                    try await Task.sleep(for: .milliseconds(700))
                    guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Inactive shape reference") }
                    try await recorder.capture(to: out.appendingPathComponent(name + ".png"))
                }
                let points = try String(contentsOfFile: CommandLine.arguments[3], encoding: .utf8)
                for line in points.split(separator: "\n") {
                    let point = line.split(separator: " ").map { CGFloat(Int($0)!) }
                    let (x, y) = (point[0], point[1])
                    recorder.mouse(.leftMouseDown, x, y)
                    try await Task.sleep(for: .milliseconds(70))
                    recorder.mouse(.leftMouseUp, x, y)
                    try await Task.sleep(for: .milliseconds(85))
                }
                try (hits.joined(separator: "\n") + "\n").write(
                    to: out.appendingPathComponent("hits.txt"), atomically: true, encoding: .utf8)
                let paths = [(128,64), (64,88)].map { width, height in
                    let rect = CGRect(x: 0, y: 0, width: width, height: height)
                    let shape = DefaultGlassEffectShape().path(in: rect)
                    return ["continuous": shape == Capsule(style: .continuous).path(in: rect),
                            "circular": shape == Capsule(style: .circular).path(in: rect)]
                }
                try JSONSerialization.data(withJSONObject: paths, options: [.prettyPrinted, .sortedKeys])
                    .write(to: out.appendingPathComponent("paths.json"))
                try conditions(window, out)
                exit(0)
            } catch { print(error); exit(1) }
        }
        app.run()
    }

    @MainActor static func conditions(_ window: NSWindow, _ out: URL, extra: [String: Any] = [:]) throws {
        let workspace = NSWorkspace.shared
        let details: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
            "scale": window.backingScaleFactor, "appearance": window.effectiveAppearance.name.rawValue,
            "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
            "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
            "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion, "keyWindow": window.isKeyWindow]
        try JSONSerialization.data(withJSONObject: details.merging(extra) { current, _ in current },
                                   options: [.prettyPrinted, .sortedKeys])
            .write(to: out.appendingPathComponent("conditions.json"))
    }
}
