import AppKit
import SwiftUI

private struct LayoutStudy: View {
    let values: [CGFloat]
    let hit: (String) -> Void
    @Environment(\.displayScale) var scale
    @Environment(\.colorScheme) var scheme
    let blue = Color(.sRGB, red: 0.15, green: 0.45, blue: 1)
    let mint = Color(.sRGB, red: 0.12, green: 0.8, blue: 0.5)
    let coral = Color(.sRGB, red: 1, green: 0.25, blue: 0.25)

    func options(_ axes: Axis.Set, _ id: String) -> some View {
        ViewThatFits(in: axes) {
            blue.frame(width: 240, height: 52).onTapGesture { hit(id + "-wide") }
            mint.frame(width: 144, height: 32).onTapGesture { hit(id + "-medium") }
            coral.frame(width: 72, height: 20).onTapGesture { hit(id + "-small") }
        }
    }

    var body: some View {
        let w = values[0], h = values[1]
        ZStack(alignment: .topLeading) {
            Color(white: scheme == .dark ? 0.16 : 0.94)
            options(.horizontal, "width").frame(width: w, height: 40).position(x: 292, y: 66)
            options(.vertical, "height").frame(width: 96, height: h).position(x: 152, y: 156)
            options([.horizontal, .vertical], "both").frame(width: w, height: h).position(x: 432, y: 156)
            ZStack(alignment: .topLeading) {
                Color(white: scheme == .dark ? 0.26 : 0.84)
                GeometryReader { proxy in
                    let local = proxy.frame(in: .local)
                    let stage = proxy.frame(in: .named("stage"))
                    let window = proxy.frame(in: .global)
                    ZStack(alignment: .topLeading) {
                        Color(white: scheme == .dark ? 0.34 : 0.76)
                        mint.frame(width: local.width / 2, height: 12).offset(x: local.minX + 12, y: local.minY + 12)
                        coral.frame(width: stage.minX, height: 12).offset(x: stage.minY, y: 32)
                        blue.frame(width: window.minX, height: 12).offset(x: window.minY / 4, y: 52)
                        Color.white.frame(width: proxy.size.width - 24, height: 1 / scale)
                            .offset(x: 12, y: proxy.size.height - 12)
                    }
                }.frame(width: values[4], height: 96).offset(x: values[2], y: values[3])
            }.frame(width: 520, height: 132).coordinateSpace(name: "stage").offset(x: 32, y: 208)
        }.frame(width: 584, height: 364)
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum AdaptiveReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: 584, height: 364),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        var hits = [String]()
        let hit: (String) -> Void = { hits.append($0) }
        let steps = try! String(contentsOfFile: CommandLine.arguments[3], encoding: .utf8)
            .split(separator: "\n").map { $0.split(separator: " ") }
        func scene(_ args: [Substring]) -> LayoutStudy {
            LayoutStudy(values: args.dropFirst().map { CGFloat(Int($0)!) }, hit: hit)
        }
        let view = NSHostingView(rootView: scene(steps[0]))
        window.contentView = view
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        Task { @MainActor in
            do {
                let out = URL(fileURLWithPath: CommandLine.arguments[1])
                try await Task.sleep(for: .milliseconds(400))
                let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                for args in steps {
                    let name = String(args[0])
                    view.rootView = scene(args)
                    try await Task.sleep(for: .milliseconds(360))
                    guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Inactive adaptive layout") }
                    try await recorder.capture(to: out.appendingPathComponent(name + ".png"))
                    for (x, y): (CGFloat, CGFloat) in [(292, 66), (152, 156), (432, 156), (396, 66)] {
                        recorder.mouse(.leftMouseDown, x, y)
                        try await Task.sleep(for: .milliseconds(45))
                        recorder.mouse(.leftMouseUp, x, y)
                        try await Task.sleep(for: .milliseconds(70))
                    }
                }
                try (hits.joined(separator: "\n") + "\n").write(
                    to: out.appendingPathComponent("hits.txt"), atomically: true, encoding: .utf8)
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
