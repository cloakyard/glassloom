import AppKit
import SwiftUI

private let coral = Color(.sRGB, red: 1, green: 0.25, blue: 0.25)
private let mint = Color(.sRGB, red: 0.12, green: 0.8, blue: 0.5)
private let blue = Color(.sRGB, red: 0.15, green: 0.45, blue: 1)

private struct LayoutStudy: View {
    let compact: Bool
    let hit: (String) -> Void
    @Environment(\.colorScheme) var scheme

    var body: some View {
        ZStack(alignment: .topLeading) {
            (scheme == .dark ? Color(white: 0.16) : Color(white: 0.94))
            HStack(spacing: 8) {
                coral.frame(width: 36, height: 16)
                Spacer(minLength: 12)
                mint.frame(width: 28, height: 28)
                Spacer(minLength: 24)
                blue.frame(width: 40, height: 20)
            }
            .frame(width: compact ? 172 : 320, height: 32)
            .environment(\.layoutDirection, compact ? .rightToLeft : .leftToRight)
            .offset(x: 24, y: 32)
            HStack(alignment: compact ? .top : .bottom, spacing: 10) {
                blue.frame(width: 24, height: 16)
                coral.frame(width: 40, height: 32)
                mint.frame(width: 32, height: 24)
            }
            .frame(width: 320, height: 40)
            .offset(x: 24, y: 80)
            HStack(spacing: 10) {
                coral.frame(width: 28, height: 24)
                Divider()
                blue.frame(width: 28, height: 24)
            }
            .frame(width: 320, height: 40)
            .offset(x: 24, y: 138)
            VStack(alignment: compact ? .leading : .trailing, spacing: 6) {
                mint.frame(width: 24, height: 20)
                Spacer(minLength: 8)
                coral.frame(width: 44, height: 16)
                Divider()
                blue.frame(width: 32, height: 18)
            }
            .frame(width: 112, height: 146)
            .offset(x: 384, y: 32)
            Color(.sRGB, red: 0.12, green: 0.36, blue: 0.46)
                .frame(width: 520, height: 156).offset(y: 196)
            ZStack {
                Color.clear.frame(width: 472, height: 116)
                    .glassEffect(.regular, in: RoundedRectangle(cornerRadius: 20))
                VStack(spacing: 0) {
                    Spacer(minLength: 0)
                    Divider()
                    Spacer(minLength: 0)
                }.frame(width: 416, height: 116)
                ZStack {
                    coral.frame(width: 104, height: 32).onTapGesture { hit("coral") }
                    blue.frame(width: 44, height: 88).onTapGesture { hit("blue") }
                    mint.frame(width: 20, height: 20).onTapGesture { hit("mint") }
                }
                .frame(width: 80, height: 72).clipped().contentShape(Rectangle())
            }.offset(x: 24, y: 212)
        }.frame(width: 520, height: 352)
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum StackReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: 520, height: 352),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        var hits = [String]()
        let hit: (String) -> Void = { hits.append($0) }
        let view = NSHostingView(rootView: LayoutStudy(compact: false, hit: hit))
        window.contentView = view
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        Task { @MainActor in
            do {
                let out = URL(fileURLWithPath: CommandLine.arguments[1])
                try await Task.sleep(for: .milliseconds(400))
                let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                for name in ["wide", "compact", "restored"] {
                    view.rootView = LayoutStudy(compact: name == "compact", hit: hit)
                    try await Task.sleep(for: .milliseconds(700))
                    guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Inactive stack reference") }
                    try await recorder.capture(to: out.appendingPathComponent(name + ".png"))
                }
                for x: CGFloat in [260, 244, 228, 214, 260] {
                    recorder.mouse(.leftMouseDown, x, 270)
                    try await Task.sleep(for: .milliseconds(70))
                    recorder.mouse(.leftMouseUp, x, 270)
                    try await Task.sleep(for: .milliseconds(150))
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
