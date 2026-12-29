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

#if DAYBREAK_OFFSCREEN
@main private enum DaybreakStudy {
    @MainActor static func main() throws {
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        app.finishLaunching()
        let output = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
        try FileManager.default.createDirectory(at: output, withIntermediateDirectories: false)
        for dark in [false, true] {
            for (index, name) in ["dawn", "rising", "noon", "falling", "dusk"].enumerated() {
                let view = Daybreak(time: Double(index) * 0.3)
                    .environment(\.colorScheme, dark ? .dark : .light)
                let renderer = ImageRenderer(content: view)
                renderer.scale = 2
                let image = NSBitmapImageRep(cgImage: renderer.cgImage!)
                let file = (dark ? "dark-" : "light-") + name + ".png"
                try image.representation(using: .png, properties: [:])!.write(to: output.appendingPathComponent(file))
            }
        }
        let motion = Daybreak(time: 0).motion
        let from = Date(timeIntervalSinceReferenceDate: 0)
        let schedule = PeriodicTimelineSchedule(from: from, by: 0.05)
        let ticks = schedule.entries(from: from, mode: .normal).prefix(25)
        let independent = KeyframeTimeline(initialValue: 0.0) {
            LinearKeyframe(1.0, duration: 0.3)
            LinearKeyframe(1.0, duration: 0.45)
            CubicKeyframe(-1.0, duration: 0.45, startVelocity: 0.0, endVelocity: 0.0)
        }
        let values: [[Double]] = (0...1200).map { ms in
            let time = Double(ms) / 1000
            return [motion.value(time: time), independent.value(time: time)]
        }
        let details: [String: Any] = [
            "os": ProcessInfo.processInfo.operatingSystemVersionString,
            "scale": 2,
            "reduceTransparency": NSWorkspace.shared.accessibilityDisplayShouldReduceTransparency,
            "increaseContrast": NSWorkspace.shared.accessibilityDisplayShouldIncreaseContrast,
            "reduceMotion": NSWorkspace.shared.accessibilityDisplayShouldReduceMotion,
            "ticks": ticks.map { Int(($0.timeIntervalSince(from) * 1000).rounded()) },
            "samples": values
        ]
        try JSONSerialization.data(withJSONObject: details, options: [.sortedKeys])
            .write(to: output.appendingPathComponent("motion.json"))
    }
}
#else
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
#endif
