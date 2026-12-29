import AppKit
import SwiftUI

private struct Arrival: View {
    let images: [URL?]
    @State private var index = 0
    var body: some View {
        VStack(spacing: 8) {
            AsyncImage(url: images[index], scale: 2) { phase in
                switch phase {
                case .empty: Text("Waiting for content")
                case .failure: Text("Image unavailable")
                case .success(let image):
                    image.resizable().frame(width: 160, height: 80)
                        .accessibilityElement(children: .ignore).accessibilityAddTraits(.isImage)
                        .accessibilityLabel("Two tones")
                @unknown default: EmptyView()
                }
            }
            // Keep the same view when the URL becomes nil after success.
            // A new identity on returning to the start explicitly clears it.
            .id(index == 0)
            .frame(width: 160, height: 80)
            Button("Next image") { index = (index + 1) % images.count }
                .frame(width: 160, height: 44)
        }.frame(width: 208, height: 164)
    }
}

@main private enum AsyncImageReference {
    @MainActor static func nodes(_ root: AnyObject) -> [AnyObject] {
        [root] + (root.accessibilityChildren?() ?? []).flatMap { nodes($0 as AnyObject) }
    }
    @MainActor static func main() throws {
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        app.finishLaunching()
        _ = AXUIElementSetAttributeValue(AXUIElementCreateApplication(getpid()),
            "AXEnhancedUserInterface" as CFString, true as CFBoolean)
        let folder = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: false)
        let a = Data(repeating: 0, count: 160 * 3)
        let b = Data(repeating: 255, count: 160 * 3)
        func photo(_ name: String, _ row: Data) throws -> URL {
            let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: 320, pixelsHigh: 160,
                bitsPerSample: 8, samplesPerPixel: 3, hasAlpha: false, isPlanar: false,
                colorSpaceName: .deviceRGB, bytesPerRow: 320 * 3, bitsPerPixel: 24)!
            for y in 0..<160 {
                row.copyBytes(to: rep.bitmapData!.advanced(by: 960 * y), count: 960)
            }
            let bytes = rep.representation(using: .png, properties: [:])!
            try bytes.write(to: folder.appendingPathComponent(name + ".png"))
            return URL(string: "data:image/png;base64," + bytes.base64EncodedString())!
        }
        let invalid = URL(string: "data:image/png;base64,AA==")
        let images = [nil, invalid, try photo("first", a + b), try photo("second", b + a), nil, invalid]
        var reports = [[String: Any]]()
        for dark in [false, true] {
            let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 208, height: 164),
                styleMask: [.borderless], backing: .buffered, defer: false)
            window.appearance = NSAppearance(named: dark ? .darkAqua : .aqua)
            let view = NSHostingView(rootView: Arrival(images: images))
            window.contentView = view
            for name in ["empty", "failed", "first", "second", "nil", "failAgain", "clear"] {
                view.layoutSubtreeIfNeeded()
                RunLoop.main.run(until: Date().addingTimeInterval(0.2))
                precondition(!window.isVisible && !window.isKeyWindow)
                let tree = nodes(view)
                var items = [[String: Any]]()
                for node in tree {
                    guard let role = node.accessibilityRole?(), let frame = node.accessibilityFrame?() else { continue }
                    let box = window.convertFromScreen(frame)
                    let selector = #selector(NSAccessibilityProtocol.accessibilityValue)
                    let value = node.responds(to: selector) ? node.perform(selector)?.takeUnretainedValue() : nil
                    let label = node.accessibilityLabel?() ?? (value as? String) ?? ""
                    items.append(["role": role.rawValue, "label": label,
                                  "frame": [box.minX, 164 - box.maxY, box.width, box.height]])
                }
                reports.append(["name": name, "dark": dark, "items": items, "scale": window.backingScaleFactor])
                if items.contains(where: { $0["role"] as? String == "AXImage" }) {
                    let bounds = NSRect(x: 24, y: 16, width: 160, height: 80)
                    let rep = view.bitmapImageRepForCachingDisplay(in: bounds)!
                    view.cacheDisplay(in: bounds, to: rep)
                    let file = (dark ? "dark-" : "light-") + name + ".png"
                    try rep.representation(using: .png, properties: [:])!.write(to: folder.appendingPathComponent(file))
                }
                if name != "clear" {
                    let button = tree.first { $0.accessibilityRole?() == .button }!
                    precondition(button.accessibilityPerformPress?() == true)
                }
            }
        }
        let report: [String: Any] = ["os": ProcessInfo.processInfo.operatingSystemVersionString,
            "contrast": NSWorkspace.shared.accessibilityDisplayShouldIncreaseContrast,
            "reduceTransparency": NSWorkspace.shared.accessibilityDisplayShouldReduceTransparency,
            "reduceMotion": NSWorkspace.shared.accessibilityDisplayShouldReduceMotion, "states": reports]
        let data = try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
        try data.write(to: folder.appendingPathComponent("states.json"))
    }
}
