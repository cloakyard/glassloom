import AppKit
import SwiftUI

private struct Shapes: View {
    let state: String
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

    var body: some View {
        let coral = Color(.sRGB, red: 1, green: 0.25, blue: 0.25)
        let mint = Color(.sRGB, red: 0.12, green: 0.8, blue: 0.5)
        let blue = Color(.sRGB, red: 0.15, green: 0.45, blue: 1)
        ZStack(alignment: .topLeading) {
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
        Task { @MainActor in
            do {
                let out = URL(fileURLWithPath: CommandLine.arguments[1])
                try await Task.sleep(for: .milliseconds(400))
                let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                for name in ["wide", "tall", "border", "restored"] {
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
                let workspace = NSWorkspace.shared
                let details: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
                    "scale": window.backingScaleFactor, "appearance": window.effectiveAppearance.name.rawValue,
                    "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
                    "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
                    "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion, "keyWindow": window.isKeyWindow]
                try JSONSerialization.data(withJSONObject: details, options: [.prettyPrinted, .sortedKeys])
                    .write(to: out.appendingPathComponent("conditions.json"))
                exit(0)
            } catch { print(error); exit(1) }
        }
        app.run()
    }
}
