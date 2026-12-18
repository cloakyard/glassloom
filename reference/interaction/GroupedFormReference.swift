import AppKit
import SwiftUI

private struct Preferences: View {
    let state: String
    var narrow: Bool { state == "narrow" || state == "reverse" || state == "compact" }
    var pane: Bool { state.hasPrefix("marker-") }
    var reversed: Bool { state.hasPrefix("reverse") }

    private func row(_ width: CGFloat, _ height: CGFloat, _ control: CGFloat) -> some View {
        LabeledContent {
            Color(.sRGB, red: 0.15, green: 0.45, blue: 1).frame(width: control, height: 24)
        } label: {
            Color(.sRGB, red: 1, green: 0.25, blue: 0.25).frame(width: width, height: height)
        }
    }

    private var markers: some View {
        Form {
            Section {
                row(72, 12, 54)
                row(186, 16, 96)
            } header: { Text("Notifications") }
              footer: { Text("Unread alerts repeat once.") }
            Section("Sound") { row(92, 14, 120) }
        }
    }

    private var controls: some View {
        Form {
            Section {
                Toggle("Show notification previews on the lock screen", isOn: .constant(true))
                    .toggleStyle(.switch)
                Stepper("Repeat alerts", value: .constant(1), in: 0...5)
            } header: { Text("Notifications") }
              footer: { Text("Unread alerts repeat once.") }
            Section {
                Picker("Notification sound", selection: .constant(0)) {
                    Text("Bell").tag(0)
                    Text("Drop").tag(1)
                    Text("Ping").tag(2)
                }.pickerStyle(.segmented)
                VStack(alignment: .leading) {
                    Text("Alert volume")
                    Slider(value: .constant(0.5), in: 0...1, step: 0.1)
                }
            } header: { Text("Sound") }
              footer: { Text("Volume 50%") }
        }
    }

    var body: some View {
        Group {
            if state == "wide" || state == "compact" { controls }
            else { markers }
        }
        .formStyle(.grouped)
        .environment(\.layoutDirection, reversed ? .rightToLeft : .leftToRight)
        .frame(width: narrow ? 274 : 500, height: pane ? 192 : 472)
        .frame(height: 472, alignment: .top)
        .frame(width: 640, height: 536, alignment: .bottom)
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum GroupedFormReference {
    // Exercise the scroll view created by Form, including its own insets.
    @MainActor private static func scrollView(in view: NSView) -> NSScrollView? {
        if let scroll = view as? NSScrollView, scroll.documentView != nil {
            return scroll
        }
        for child in view.subviews {
            if let scroll = scrollView(in: child) { return scroll }
        }
        return nil
    }

    @MainActor static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: 640, height: 536),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: .aqua)
        let view = NSHostingView(rootView: Preferences(state: "wide"))
        window.contentView = view
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        Task { @MainActor in
            do {
                let out = URL(fileURLWithPath: CommandLine.arguments[1])
                // Wait for the borderless hosting window to appear in ScreenCaptureKit.
                try await Task.sleep(for: .milliseconds(500))
                let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                for name in ["wide", "compact", "markers", "narrow", "reverse", "reverse-wide", "forward", "marker-pane", "marker-end"] {
                    view.rootView = Preferences(state: name)
                    try await Task.sleep(for: .milliseconds(700))
                    if name == "marker-end" {
                        guard let scroll = scrollView(in: view), let document = scroll.documentView else {
                            throw ReplayError(message: "Missing grouped Form scroll view")
                        }
                        let clip = scroll.contentView
                        var bounds = clip.bounds
                        bounds.origin.y = document.isFlipped ? document.frame.maxY : document.frame.minY
                        clip.scroll(to: clip.constrainBoundsRect(bounds).origin)
                        scroll.reflectScrolledClipView(clip)
                        try await Task.sleep(for: .milliseconds(700))
                    }
                    guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Inactive preferences") }
                    try await recorder.capture(to: out.appendingPathComponent(name + ".png"))
                }
                let workspace = NSWorkspace.shared
                let details: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
                    "scale": window.backingScaleFactor, "appearance": window.effectiveAppearance.name.rawValue,
                    "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
                    "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
                    "keyWindow": window.isKeyWindow]
                try JSONSerialization.data(withJSONObject: details, options: [.prettyPrinted, .sortedKeys])
                    .write(to: out.appendingPathComponent("conditions.json"))
                exit(0)
            } catch { print(error); exit(1) }
        }
        app.run()
    }
}
