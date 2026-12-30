import AppKit
import SwiftUI

// Inspect the accessibility contract of the destination overload separately
// from the closure-based HelpLink in HelpReference.swift.
@main
enum GuideReference {
    static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let guide = HelpLink(destination: URL(string: "https://example.invalid/notes")!)
            .accessibilityLabel("Field notes")
            .environment(\.openURL, OpenURLAction { url in
                print("link opened \(url.absoluteString)")
                fflush(stdout)
                return .handled
            })
            .frame(width: 360, height: 340)
        let window = NSWindow(contentViewController: NSHostingController(rootView: guide))
        window.title = "Guide"
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        app.run()
    }
}
