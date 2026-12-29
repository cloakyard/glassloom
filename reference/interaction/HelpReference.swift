import AppKit
import SwiftUI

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
                        Button("Done") { open = false }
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
