import AppKit
import SwiftUI

private struct SessionHelp: View {
    @State private var open = false
    var body: some View {
        HelpLink {
            print("Session help")
            fflush(stdout)
            open = true
        }
        .accessibilityLabel("Session help")
        .popover(isPresented: $open) {
            VStack {
                Text("Select a session again to remove it.")
                Button("Back") { open = false }
            }
            .padding(18)
            .frame(width: 244, height: 132)
        }
    }
}

private struct HelpContent: View {
    @State private var open = false
    var body: some View {
        VStack {
            HStack {
                Spacer()
                HelpLink {
                    print("Calendar help")
                    fflush(stdout)
                    open = true
                }
                .accessibilityLabel("Calendar help")
                .popover(isPresented: $open, arrowEdge: .top) {
                    VStack {
                        Text("Plan your visit")
                        Text("Choose one arrival and any number of sessions. Faded dates are unavailable.")
                        Text("Move with arrows. Press Space to select. Page Up and Page Down change months.")
                        if CommandLine.arguments.contains("--nested-help") {
                            HStack {
                                SessionHelp()
                                Button("Done") { open = false }
                            }
                        } else {
                            Button("Done") { open = false }
                        }
                    }
                    .padding(18)
                    .frame(width: 306, height: 222)
                }
            }
            Spacer()
        }
        .padding(12)
        .frame(width: 688, height: 484)
    }
}

@main
enum Reference {
    static func main() {
        let app = NSApplication.shared
        if ProcessInfo.processInfo.environment["GLASS_HELP_REFERENCE_DARK"] == "1" {
            app.appearance = NSAppearance(named: .darkAqua)
        }
        app.setActivationPolicy(.regular)
        let window = NSWindow(contentViewController: NSHostingController(rootView: HelpContent()))
        window.title = "Almanac"
        window.setContentSize(NSSize(width: 688, height: 484))
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        app.run()
    }
}
