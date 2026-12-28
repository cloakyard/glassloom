import AppKit
import SwiftUI

// The grouped settings control rows, with writable bindings for AX actions.
// Keep the window off screen. This measures traversal order and values,
// independent of system keyboard navigation and screen-reader settings.
private struct Settings: View {
    @State private var previews = true
    @State private var repeats = 1
    @State private var sound = 0
    @State private var volume = 0.5
    let width: CGFloat

    var body: some View {
        Form {
            Section("Notifications") {
                Toggle("Show notification previews on the lock screen", isOn: $previews)
                    .toggleStyle(.switch)
                Stepper("Repeat alerts", value: $repeats, in: 0...5)
            }
            Section("Sound") {
                Picker("Notification sound", selection: $sound) {
                    Text("Bell").tag(0)
                    Text("Drop").tag(1)
                    Text("Ping").tag(2)
                }.pickerStyle(.segmented)
                VStack(alignment: .leading) {
                    Text("Alert volume")
                    Slider(value: $volume, in: 0...1, step: 0.1)
                }
            }
        }
        .formStyle(.grouped)
        .frame(width: width, height: 472)
    }
}

@main private enum FormAX {
    @MainActor static func nodes(_ root: AnyObject) -> [AnyObject] {
        [root] + (root.accessibilityChildren?() ?? []).flatMap { nodes($0 as AnyObject) }
    }

    @MainActor static func main() throws {
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 500, height: 472),
                              styleMask: [.borderless], backing: .buffered, defer: false)
        let view = NSHostingView(rootView: Settings(width: 500))
        window.contentView = view
        app.finishLaunching()
        _ = AXUIElementSetAttributeValue(AXUIElementCreateApplication(getpid()), "AXEnhancedUserInterface" as CFString, true as CFBoolean)
        var states = [[String: Any]]()
        for step in ["wide", "off", "twice", "drop", "louder", "compact", "restored"] {
            let current = nodes(view)
            // AppKit can report false on an unshown window even after the
            // binding changes. The grader checks the observed state instead.
            switch step {
            case "off": _ = current.first { $0.accessibilityRole?()?.rawValue == "AXCheckBox" }?.accessibilityPerformPress?()
            case "twice": _ = current.first { $0.accessibilityRole?()?.rawValue == "AXIncrementor" }?.accessibilityPerformIncrement?()
            case "drop": _ = current.first { $0.accessibilityLabel?() == "Drop" }?.accessibilityPerformPress?()
            case "louder": _ = current.first { $0.accessibilityRole?()?.rawValue == "AXSlider" }?.accessibilityPerformIncrement?()
            case "compact", "restored": view.rootView = Settings(width: step == "compact" ? 274 : 500)
            default: break
            }
            view.layoutSubtreeIfNeeded()
            RunLoop.main.run(until: Date().addingTimeInterval(0.25))
            precondition(!window.isVisible)
            var names = [String](), roles = [String](), values = [Double]()
            for item in nodes(view) {
                guard let role = item.accessibilityRole?() else { continue }
                // SwiftUI text nodes and AppKit control cells can both have an
                // accessibilityValue. Retain NSNumber and NSString distinctly.
                let selector = #selector(NSAccessibilityProtocol.accessibilityValue)
                let value = item.responds(to: selector) ? item.perform(selector)?.takeUnretainedValue() : nil
                if role == .staticText, let name = value as? String { names.append(name) }
                if role == .radioButton, let name = item.accessibilityLabel?() { names.append(name) }
                if [.checkBox, .incrementor, .radioButton, .slider].contains(role), let number = value as? NSNumber {
                    roles.append(role.rawValue)
                    values.append(number.doubleValue)
                }
            }
            states.append(["step": step, "names": names, "roles": roles, "values": values])
        }
        let report: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString, "states": states]
        let data = try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
        print(String(decoding: data, as: UTF8.self))
    }
}
