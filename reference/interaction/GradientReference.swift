import AppKit
import SwiftUI

private struct GradientStudy: View {
    let state: String
    @Environment(\.colorScheme) var scheme
    var shifted: Bool { state == "shifted" }
    var faded: Bool { state == "translucent" }
    func color(_ hex: Int, _ alpha: Double = 1) -> Color {
        Color(.sRGB, red: Double(hex >> 16)/255, green: Double((hex >> 8) & 255)/255,
              blue: Double(hex & 255)/255, opacity: alpha)
    }
    var body: some View {
        let dark = scheme == .dark
        let first = color(0x2454ed, faded ? 0.2 : 1)
        let middle = color(dark ? 0x35d699 : 0x17beb7, faded ? 0.85 : 1)
        let last = color(0xff6040, faded ? 0.45 : 1)
        let gradient = Gradient(stops: [
            .init(color: first, location: 0),
            .init(color: middle, location: shifted ? 0.68 : 0.36),
            .init(color: last, location: 1)
        ])
        let center = shifted ? UnitPoint(x: 0.25, y: 0.75) : .center
        ZStack(alignment: .topLeading) {
            color(dark ? 0x192336 : 0xeef1f8)
            LinearGradient(gradient: gradient, startPoint: shifted ? .trailing : .leading,
                           endPoint: shifted ? .leading : .trailing)
                .frame(width: 160, height: 112).offset(x: 24, y: 40)
            RadialGradient(gradient: gradient, center: center, startRadius: 0, endRadius: 76)
                .frame(width: 160, height: 112).offset(x: 200, y: 40)
            AngularGradient(gradient: gradient, center: center, angle: .degrees(shifted ? -45 : 0))
                .frame(width: 160, height: 112).offset(x: 376, y: 40)
            LinearGradient(gradient: gradient, startPoint: UnitPoint(x: 0.15, y: 0.75),
                           endPoint: UnitPoint(x: 0.85, y: 0.25))
                .frame(width: 160, height: 112).offset(x: 24, y: 168)
            RadialGradient(gradient: gradient, center: center, startRadius: 20, endRadius: 54)
                .frame(width: 160, height: 112).offset(x: 200, y: 168)
            AngularGradient(gradient: gradient, center: center, startAngle: .degrees(45), endAngle: .degrees(285))
                .frame(width: 160, height: 112).offset(x: 376, y: 168)
            first.frame(width: 160, height: 32).offset(x: 24, y: 296)
            middle.opacity(0.5).frame(width: 160, height: 32).offset(x: 200, y: 296)
            last.frame(width: 160, height: 32).offset(x: 376, y: 296)
        }.frame(width: 560, height: 360)
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum GradientReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: 560, height: 360),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        let view = NSHostingView(rootView: GradientStudy(state: "standard"))
        window.contentView = view
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        if CommandLine.arguments.contains("--inspect-accessibility") {
            app.run()
            return
        }
        Task { @MainActor in
            do {
                let out = URL(fileURLWithPath: CommandLine.arguments[1])
                try await Task.sleep(for: .milliseconds(400))
                let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                for name in ["standard", "shifted", "translucent", "restored"] {
                    view.rootView = GradientStudy(state: name)
                    try await Task.sleep(for: .milliseconds(400))
                    guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Inactive gradient study") }
                    try await recorder.capture(to: out.appendingPathComponent(name + ".png"))
                }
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
