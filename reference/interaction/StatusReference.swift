import AppKit
import SwiftUI

private struct CapturePanel: View {
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        VStack(spacing: 9) {
            Text("Capture source").font(.headline)
            HStack {
                Button("Next device") {}
                Spacer()
                Button("Done") { dismiss() }
            }
        }
        .padding(.horizontal, 18)
        .frame(width: 288, height: 162)
    }
}

// Keep the comparison entirely between two disposable test applications.
@main
enum Reference {
    static func main() {
        guard CommandLine.arguments.contains("peer") else {
            if CommandLine.arguments.contains("panel") { PanelReference.main() }
            else { MenuReference.main() }
            return
        }
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let window = NSWindow(contentRect: NSRect(x: 80, y: 160, width: 220, height: 160),
                              styleMask: [.titled, .closable], backing: .buffered, defer: false)
        window.title = "Reference"
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        app.run()
    }
}

private struct MenuReference: App {
    var body: some Scene {
        MenuBarExtra("Capture") {
            Button("Take Photo") {}.disabled(true)
            Button("Scan Document") {
                print("Scan Document")
                fflush(stdout)
            }
            Button("Add Sketch") {}.disabled(true)
        }
    }
}

private struct PanelReference: App {
    var body: some Scene {
        MenuBarExtra("Capture") { CapturePanel() }.menuBarExtraStyle(.window)
    }
}
