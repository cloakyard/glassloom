import AppKit
import SwiftUI

private let coral = Color(.sRGB, red: 1, green: 0.25, blue: 0.25)
private let mint = Color(.sRGB, red: 0.12, green: 0.8, blue: 0.5)
private let blue = Color(.sRGB, red: 0.15, green: 0.45, blue: 1)

private struct FormStudy: View {
    let state: String
    let hit: (String) -> Void
    @Environment(\.colorScheme) var scheme
    var compact: Bool { state == "compact" }
    var width: CGFloat { compact ? 256 : 472 }
    var rtl: Bool { state == "mirrored" }

    private func tile(_ color: Color, _ width: CGFloat, _ height: CGFloat, _ name: String) -> some View {
        color.frame(width: width, height: height).onTapGesture { hit(name) }
    }

    @State private var sounds = true

    private var settings: some View {
        ZStack {
            (scheme == .dark ? Color(white: 0.16) : Color(white: 0.94))
            GroupBox("Notifications") {
                Form {
                    LabeledContent("Delivery", value: "Immediately")
                    LabeledContent("Preview", value: "When unlocked")
                    LabeledContent("Play sounds") {
                        Toggle("Play sounds", isOn: $sounds).labelsHidden().toggleStyle(.switch)
                            .onChange(of: sounds) { _, value in hit("sounds-" + String(value)) }
                    }
                }
                .formStyle(.columns)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(12)
            }.frame(width: 360)
        }.frame(width: 520, height: 352)
    }

    var body: some View {
        if state == "settings" { settings } else { markers }
    }

    private var markers: some View {
        ZStack(alignment: .topLeading) {
            (scheme == .dark ? Color(white: 0.16) : Color(white: 0.94))
            GroupBox {
                GroupBox {
                    tile(blue, 56, 18, "nested").frame(maxWidth: .infinity, alignment: .leading)
                } label: { tile(mint, 48, 12, "inner") }
            } label: { tile(coral, 72, 14, "outer") }
            .frame(width: width)
            .environment(\.layoutDirection, rtl ? .rightToLeft : .leftToRight)
            .offset(x: 24, y: 16)

            HStack(spacing: 6) {
                Group {
                    tile(coral, 34, 12, "group-a")
                    tile(mint, 46, 18, "group-b")
                }.padding(.horizontal, 4)
                tile(blue, 28, 14, "sibling")
            }.frame(width: width)
            .environment(\.layoutDirection, rtl ? .rightToLeft : .leftToRight)
            .offset(x: 24, y: 102)

            Form {
                Group {
                    LabeledContent {
                        tile(blue, 72, 24, "first")
                    } label: { tile(coral, 44, 12, "first-label") }
                    LabeledContent {
                        tile(blue, 40, 16, "second")
                    } label: { tile(mint, compact ? 68 : 96, 20, "second-label") }
                }
                LabeledContent {
                    tile(blue, 52, 20, "third")
                } label: { tile(coral, 64, 14, "third-label") }
            }.formStyle(.columns)
            .frame(width: width, height: 132, alignment: .topLeading)
            .environment(\.layoutDirection, rtl ? .rightToLeft : .leftToRight)
            .offset(x: 24, y: 142)

            LabeledContent {
                tile(mint, 60, 22, "value")
            } label: { tile(coral, 80, 14, "label") }
            .frame(width: width)
            .environment(\.layoutDirection, rtl ? .rightToLeft : .leftToRight)
            .offset(x: 24, y: 300)
        }.frame(width: 520, height: 352)
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum FormReference {
    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: 520, height: 352),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: CommandLine.arguments[2] == "dark" ? .darkAqua : .aqua)
        var hits = [String]()
        let hit: (String) -> Void = { hits.append($0) }
        let view = NSHostingView(rootView: FormStudy(state: "wide", hit: hit))
        window.contentView = view
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        Task { @MainActor in
            do {
                let out = URL(fileURLWithPath: CommandLine.arguments[1])
                try await Task.sleep(for: .milliseconds(400))
                let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                for name in ["wide", "compact", "mirrored", "settings", "silent", "enabled", "restored"] {
                    if name == "silent" || name == "enabled" {
                        recorder.mouse(.leftMouseDown, 204, 204)
                        try await Task.sleep(for: .milliseconds(75))
                        recorder.mouse(.leftMouseUp, 204, 204)
                    } else {
                        view.rootView = FormStudy(state: name, hit: hit)
                    }
                    try await Task.sleep(for: .milliseconds(700))
                    guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Inactive form reference") }
                    try await recorder.capture(to: out.appendingPathComponent(name + ".png"))
                }
                let points = try String(contentsOfFile: CommandLine.arguments[3], encoding: .utf8)
                for line in points.split(separator: "\n") {
                    let point = line.split(separator: " ").map { CGFloat(Int($0)!) }
                    let (x, y) = (point[0], point[1])
                    recorder.mouse(.leftMouseDown, x, y)
                    try await Task.sleep(for: .milliseconds(70))
                    recorder.mouse(.leftMouseUp, x, y)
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
