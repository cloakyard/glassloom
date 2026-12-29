import AppKit
import SwiftUI

private struct Trip: View {
    let labels: [String]
    let narrowLimit: CGFloat?
    @State private var name = "Lake"
    @State private var route = "Bay"

    var body: some View {
        Form {
            LabeledContent {
                TextField("", text: $name).labelsHidden()
                    .accessibilityLabel(Text(verbatim: labels[0]))
                    .accessibilityHint(Text(verbatim: labels[1]))
            } label: {
                VStack(alignment: .trailing, spacing: 2) {
                    Text(verbatim: labels[0])
                    Text(verbatim: labels[1]).font(.caption).foregroundStyle(.secondary)
                }
                .multilineTextAlignment(.trailing)
                .frame(maxWidth: narrowLimit, alignment: .trailing)
            }
            LabeledContent {
                TextField("", text: $route).labelsHidden()
                    .accessibilityLabel(Text(verbatim: labels[2]))
            } label: {
                Text(verbatim: labels[2])
            }
            LabeledContent {
                Text(verbatim: "08:30").font(.title)
            } label: {
                Text(verbatim: labels[3])
            }
        }.formStyle(.columns)
    }
}

// Inspect SwiftUI in a hidden window. Preserve local state through both resizes.
@main private enum LabeledReference {
    @MainActor static func nodes(_ root: AnyObject) -> [AnyObject] {
        [root] + (root.accessibilityChildren?() ?? []).flatMap { nodes($0 as AnyObject) }
    }

    @MainActor static func main() throws {
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        app.finishLaunching()
        _ = AXUIElementSetAttributeValue(AXUIElementCreateApplication(getpid()),
            "AXEnhancedUserInterface" as CFString, true as CFBoolean)
        let out = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
        try FileManager.default.createDirectory(at: out, withIntermediateDirectories: false)
        let labels = [
            ("en", ["Place name", "Shown on the map", "Destination", "Arrival"]),
            ("de", ["Name des Ortes", "Wird auf der Karte angezeigt", "Reiseziel", "Ankunft"]),
            ("ar", ["اسم المكان", "يظهر على الخريطة", "الوجهة", "الوصول"])
        ]
        var reports = [[String: Any]]()
        for (lang, text) in labels {
            for dark in [false, true] {
                let height: CGFloat = 270
                func screen(_ width: CGFloat) -> some View {
                    Trip(labels: text, narrowLimit: width < 320 ? (width - 32) * 0.45 : nil)
                        .frame(width: width - 32, height: height - 32, alignment: .topLeading)
                        .padding(16)
                        .background(dark ? Color.black : Color.white)
                        .environment(\.locale, Locale(identifier: lang))
                        .environment(\.layoutDirection, lang == "ar" ? .rightToLeft : .leftToRight)
                        .environment(\.colorScheme, dark ? .dark : .light)
                }
                let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 472, height: height),
                    styleMask: [.borderless], backing: .buffered, defer: false)
                window.appearance = NSAppearance(named: dark ? .darkAqua : .aqua)
                let view = NSHostingView(rootView: screen(472))
                view.sizingOptions = []
                window.contentView = view
                for (step, width) in [CGFloat(472), 264, 472].enumerated() {
                    window.setContentSize(NSSize(width: width, height: height))
                    view.rootView = screen(width)
                    view.layoutSubtreeIfNeeded()
                    RunLoop.main.run(until: Date().addingTimeInterval(0.12))
                    precondition(!window.isVisible && !window.isKeyWindow)
                    let key = "\(lang)-\(dark ? "dark" : "light")-\(step)"
                    let image = view.bitmapImageRepForCachingDisplay(in: view.bounds)!
                    view.cacheDisplay(in: view.bounds, to: image)
                    try image.representation(using: .png, properties: [:])!
                        .write(to: out.appendingPathComponent(key + ".png"))
                    var items = [[String: Any]]()
                    let all = nodes(view)
                    for node in all {
                        guard let role = node.accessibilityRole?(), role == .staticText || role == .textField,
                              let frame = node.accessibilityFrame?() else { continue }
                        let selector = #selector(NSAccessibilityProtocol.accessibilityValue)
                        let value = node.perform(selector)?.takeUnretainedValue() as? String ?? ""
                        let box = window.convertFromScreen(frame)
                        items.append(["label": node.accessibilityLabel?() ?? "", "role": role.rawValue,
                            "help": node.accessibilityHelp?() ?? "", "value": value,
                            "frame": [box.minX, height - box.maxY, box.width, box.height]])
                    }
                    reports.append(["width": width, "height": height, "scale": window.backingScaleFactor,
                        "key": key, "dark": dark, "lang": lang, "items": items, "text": text])
                    if step < 2 {
                        let field = all.filter { $0.accessibilityRole?() == .textField }[step]
                        let setValue = #selector(NSAccessibilityProtocol.setAccessibilityValue(_:))
                        _ = field.perform(setValue, with: (step == 0 ? "Walk" : "Hill") as NSString)
                        RunLoop.main.run(until: Date().addingTimeInterval(0.06))
                    }
                }
            }
        }
        let report: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
            "contrast": NSWorkspace.shared.accessibilityDisplayShouldIncreaseContrast,
            "reduceTransparency": NSWorkspace.shared.accessibilityDisplayShouldReduceTransparency,
            "reduceMotion": NSWorkspace.shared.accessibilityDisplayShouldReduceMotion, "states": reports]
        let data = try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
        try data.write(to: out.appendingPathComponent("states.json"))
    }
}
