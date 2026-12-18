import AppKit
import SwiftUI

// Sample a native keyframe timeline directly. A loaded runner can miss a
// display tick without changing the position used for a comparison.
private struct Daybreak: View {
    let time: TimeInterval
    let motion = KeyframeTimeline(initialValue: 0.0) {
        CubicKeyframe(1.0, duration: 0.6, startVelocity: 0.0, endVelocity: 0.0)
        CubicKeyframe(2.0, duration: 0.6, startVelocity: 0.0, endVelocity: 0.0)
    }

    func color(_ hex: Int) -> Color {
        Color(.sRGB, red: Double(hex >> 16)/255, green: Double((hex >> 8) & 255)/255,
              blue: Double(hex & 255)/255)
    }

    var body: some View {
        let t = motion.value(time: time)
        let center = SIMD2<Float>(0.34 + 0.16 * Float(t), 0.36 + 0.22 * abs(Float(t) - 1))
        let points: [SIMD2<Float>] = [[0,0], [0.5,0], [1,0], [0,0.5], center, [1,0.5],
                                       [0,1], [0.5,1], [1,1]]
        let colors = [0x192955, 0x3979a3, 0x484984, 0xff907a, 0xffda8c, 0xe77382,
                      0xfcb161, 0xff906d, 0x755a92].map(color)
        ZStack(alignment: .topLeading) {
            MeshGradient(width: 3, height: 3, points: points, colors: colors,
                         smoothsColors: false, colorSpace: .perceptual)
            Circle().fill(color(0xfffbe1)).frame(width: 56, height: 56)
                .position(x: 112 + t * 240, y: 80 + abs(t - 1) * 78)
            Text(time < 0.45 ? "First light" : time < 0.9 - 0.0001 ? "High noon" : "Afterglow")
                .font(.system(size: 14)).frame(width: 146, height: 44)
                .glassEffect(.regular, in: .capsule).offset(x: 18, y: 18)
        }.frame(width: 704, height: 304)
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum DaybreakReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: 704, height: 304),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: .aqua)
        let view = NSHostingView(rootView: Daybreak(time: 0))
        window.contentView = view
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        Task { @MainActor in
            do {
                let out = URL(fileURLWithPath: CommandLine.arguments[1])
                try await Task.sleep(for: .milliseconds(400))
                let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                for (index, name) in ["dawn", "rising", "noon", "falling", "dusk"].enumerated() {
                    view.rootView = Daybreak(time: Double(index) * 0.3)
                    try await Task.sleep(for: .milliseconds(400))
                    guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Inactive Daybreak study") }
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
