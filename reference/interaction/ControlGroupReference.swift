import AppKit
import SwiftUI

// Read the command buttons from a live SwiftUI ControlGroup without making its
// window key. The visible press colors come from the paired GroupBox study.
@main private enum ControlGroupReference {
    @MainActor static func nodes(_ root: AnyObject) -> [AnyObject] {
        [root] + (root.accessibilityChildren?() ?? []).flatMap { nodes($0 as AnyObject) }
    }

    @MainActor static func main() throws {
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        app.finishLaunching()
        _ = AXUIElementSetAttributeValue(AXUIElementCreateApplication(getpid()),
            "AXEnhancedUserInterface" as CFString, true as CFBoolean)
        var states = [[String: Any]]()
        let rtl = app.userInterfaceLayoutDirection == .rightToLeft
        for dark in [false, true] {
            var calls = [String]()
            func content(_ width: CGFloat, edit: Bool) -> some View {
                ControlGroup {
                    Button("Save") { calls.append("Save") }
                    Button("Edit") { calls.append("Edit") }.disabled(!edit)
                    Button("Send") { calls.append("Send") }
                }
                .accessibilityLabel("Actions")
                .frame(width: width, alignment: .leading)
                .environment(\.layoutDirection, rtl ? .rightToLeft : .leftToRight)
                .padding(24)
                .frame(width: 640, height: 280, alignment: .topLeading)
                // Keep the host pane at the same physical origin in both directions.
                .environment(\.layoutDirection, .leftToRight)
                .environment(\.colorScheme, dark ? .dark : .light)
            }
            let window = NSWindow(contentRect: CGRect(x: 0, y: 0, width: 640, height: 280),
                styleMask: [.borderless], backing: .buffered, defer: false)
            window.appearance = NSAppearance(named: dark ? .darkAqua : .aqua)
            let view = NSHostingView(rootView: content(372, edit: false))
            view.sizingOptions = []
            window.contentView = view
            for (step, width, edit) in [("wide", CGFloat(372), false), ("compact", 214, false),
                                        ("restored", 372, false), ("enable", 372, true)] {
                view.rootView = content(width, edit: edit)
                view.layoutSubtreeIfNeeded()
                RunLoop.main.run(until: Date().addingTimeInterval(0.1))
                precondition(!window.isVisible && !window.isKeyWindow)
                var peers = [[String: Any]]()
                let buttons = nodes(view).filter { $0.accessibilityRole?() == .button }
                precondition(buttons.count == 3)
                for button in buttons {
                    let name = button.accessibilityLabel?() ?? ""
                    let box = window.convertFromScreen(button.accessibilityFrame!())
                    let enabled = button.isAccessibilityEnabled?() ?? false
                    if enabled {
                        // NSAccessibilitySegment can report false while dispatching
                        // the command. Compare the calls that actually arrived.
                        _ = button.accessibilityPerformPress?()
                    }
                    peers.append(["label": name, "enabled": enabled,
                        "frame": [box.minX, 280 - box.maxY, box.width, box.height]])
                }
                RunLoop.main.run(until: Date().addingTimeInterval(0.05))
                precondition(calls == (edit ? ["Save", "Edit", "Send"] : ["Save", "Send"]))
                states.append(["dark": dark, "rtl": rtl, "step": step, "width": width,
                    "peers": peers, "calls": calls, "scale": window.backingScaleFactor])
                calls.removeAll()
            }
        }
        let ws = NSWorkspace.shared
        let result: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
            "contrast": ws.accessibilityDisplayShouldIncreaseContrast,
            "reduceMotion": ws.accessibilityDisplayShouldReduceMotion,
            "reduceTransparency": ws.accessibilityDisplayShouldReduceTransparency,
            "states": states]
        let data = try JSONSerialization.data(withJSONObject: result, options: [.prettyPrinted, .sortedKeys])
        try data.write(to: URL(fileURLWithPath: CommandLine.arguments[1]))
    }
}
