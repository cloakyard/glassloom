import AppKit
import SwiftUI

private struct Placeholder: View {
    let text: [String]
    let recover: () -> Void
    var body: some View {
        ContentUnavailableView {
            Text(verbatim: text[0])
        } description: {
            Text(verbatim: text[1])
        } actions: {
            Button(action: recover) { Text(verbatim: text[2]) }
        }
    }
}

// Inspect real SwiftUI nodes without showing a window or taking focus.
@main private enum UnavailableReference {
    @MainActor static func nodes(_ root: AnyObject) -> [AnyObject] {
        [root] + (root.accessibilityChildren?() ?? []).flatMap { nodes($0 as AnyObject) }
    }

    @MainActor static func main() throws {
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        app.finishLaunching()
        _ = AXUIElementSetAttributeValue(AXUIElementCreateApplication(getpid()),
            "AXEnhancedUserInterface" as CFString, true as CFBoolean)
        let labels = [
            ("en", ["No waypoints", "Add a place to start the route.", "Add shore"]),
            ("de", ["Keine Orte für „Meer“", "Versuche eine andere Schreibweise oder lösche den Suchbegriff.", "Suche löschen"]),
            ("ar", ["لا نتائج للبحث عن «Lake»", "تحقق من التهجئة أو امسح البحث.", "مسح البحث"])
        ]
        var reports = [[String: Any]]()
        for (lang, text) in labels {
            for dark in [false, true] {
                for width: CGFloat in [320, 820] {
                    let size = NSSize(width: width, height: 376)
                    let window = NSWindow(contentRect: NSRect(origin: .zero, size: size),
                        styleMask: [.borderless], backing: .buffered, defer: false)
                    window.appearance = NSAppearance(named: dark ? .darkAqua : .aqua)
                    var calls = 0
                    let content = Placeholder(text: text) { calls += 1 }
                        .frame(width: size.width, height: size.height)
                        .environment(\.locale, Locale(identifier: lang))
                        .environment(\.layoutDirection, lang == "ar" ? .rightToLeft : .leftToRight)
                    let view = NSHostingView(rootView: content)
                    window.contentView = view
                    view.layoutSubtreeIfNeeded()
                    RunLoop.main.run(until: Date().addingTimeInterval(0.12))
                    precondition(!window.isVisible && !window.isKeyWindow)
                    var items = [[String: Any]]()
                    for node in nodes(view) {
                        guard let role = node.accessibilityRole?(), let frame = node.accessibilityFrame?() else { continue }
                        let selector = #selector(NSAccessibilityProtocol.accessibilityValue)
                        let value = node.responds(to: selector) ? node.perform(selector)?.takeUnretainedValue() : nil
                        let label = node.accessibilityLabel?() ?? (value as? String) ?? ""
                        let box = window.convertFromScreen(frame)
                        items.append(["label": label, "role": role.rawValue,
                            "frame": [box.minX, size.height - box.maxY, box.width, box.height]])
                        if role == .button { _ = node.accessibilityPerformPress?() }
                    }
                    reports.append(["width": width, "height": size.height, "scale": window.backingScaleFactor,
                        "dark": dark, "lang": lang, "items": items, "calls": calls, "text": text])
                }
            }
        }
        let report: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
            "contrast": NSWorkspace.shared.accessibilityDisplayShouldIncreaseContrast,
            "reduceTransparency": NSWorkspace.shared.accessibilityDisplayShouldReduceTransparency,
            "reduceMotion": NSWorkspace.shared.accessibilityDisplayShouldReduceMotion, "states": reports]
        let data = try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
        print(String(decoding: data, as: UTF8.self))
    }
}
