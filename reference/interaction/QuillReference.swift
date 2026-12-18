import AppKit
import SwiftUI

private struct Note: View {
    @State var text: String

    var body: some View {
        TextEditor(text: $text)
            .font(.system(size: 14))
            .frame(width: 592, height: 216)
    }
}

private final class StudyWindow: NSWindow {
    override var canBecomeKey: Bool { true }
}

@main private enum QuillReference {
    @MainActor private static func editor(in view: NSView) -> NSTextView? {
        if let text = view as? NSTextView { return text }
        for child in view.subviews {
            if let text = editor(in: child) { return text }
        }
        return nil
    }

    @MainActor static func main() throws {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let sample = try String(contentsOfFile: CommandLine.arguments[2], encoding: .utf8)
        let window = StudyWindow(contentRect: CGRect(x: 0, y: 0, width: 592, height: 216),
                                 styleMask: [.borderless], backing: .buffered, defer: false)
        window.appearance = NSAppearance(named: .aqua)
        let view = NSHostingView(rootView: Note(text: sample))
        window.contentView = view
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        Task { @MainActor in
            do {
                let out = URL(fileURLWithPath: CommandLine.arguments[1])
                try await Task.sleep(for: .milliseconds(500))
                guard let text = editor(in: view), window.makeFirstResponder(text) else {
                    throw ReplayError(message: "Cannot focus the SwiftUI text editor")
                }
                let recorder = try await ControlRecording(windowID: window.windowNumber, scale: window.backingScaleFactor)
                var states = [String: Any]()
                // Drive the backing view directly so deletion never touches the system pasteboard.
                let samples: [(String, Int, Int, String?)] = [
                    ("start", 0, 0, nil), ("title", 0, 10, nil), ("lineend", 10, 0, nil),
                    ("newline", 10, 0, "\n"), ("typex", 11, 0, "x"), ("typexy", 12, 0, "y"),
                    ("two", 0, 13, nil), ("cut", 0, 13, "")]
                for (name, offset, length, replacement) in samples {
                    let range = NSRange(location: offset, length: length)
                    text.setSelectedRange(range)
                    if let value = replacement { text.insertText(value, replacementRange: range) }
                    text.scrollRangeToVisible(text.selectedRange())
                    try await Task.sleep(for: .milliseconds(300))
                    guard window.isKeyWindow && NSApp.isActive else { throw ReplayError(message: "Inactive Quill") }
                    try await recorder.capture(to: out.appendingPathComponent(name + ".png"))
                    let selection = text.selectedRange()
                    states[name] = ["text": text.string, "selection": [selection.location, NSMaxRange(selection)]]
                }
                let workspace = NSWorkspace.shared
                let details: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
                    "scale": window.backingScaleFactor, "appearance": window.effectiveAppearance.name.rawValue,
                    "reduceTransparency": workspace.accessibilityDisplayShouldReduceTransparency,
                    "increaseContrast": workspace.accessibilityDisplayShouldIncreaseContrast,
                    "reduceMotion": workspace.accessibilityDisplayShouldReduceMotion, "keyWindow": window.isKeyWindow,
                    "states": states]
                try JSONSerialization.data(withJSONObject: details, options: [.prettyPrinted, .sortedKeys])
                    .write(to: out.appendingPathComponent("conditions.json"))
                exit(0)
            } catch { print(error); exit(1) }
        }
        app.run()
    }
}
