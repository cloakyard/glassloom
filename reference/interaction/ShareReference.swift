import AppKit
import SwiftUI

private struct Postcard: View {
    let link: Bool
    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Spacer()
                if link {
                    ShareLink(item: URL(string: "https://example.org/trails?bay=west&stop=jetty#sunset")!) {
                        Text("Share")
                    }
                } else {
                    ShareLink(item: "Meet at the jetty at 7 • bring tea & a map.") {
                        Text("Share")
                    }
                }
            }
            .buttonStyle(.glassProminent)
            .controlSize(.large)
            .frame(height: 76)
            .padding(.horizontal, 28)
            Spacer()
        }
        .frame(width: 640, height: 480)
    }
}

@main
enum Reference {
    static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        let content = Postcard(link: CommandLine.arguments.contains("--link"))
        let window = NSWindow(contentViewController: NSHostingController(rootView: content))
        window.title = "Postcard"
        window.setContentSize(NSSize(width: 640, height: 480))
        window.center()
        window.makeKeyAndOrderFront(nil)
        app.activate(ignoringOtherApps: true)
        app.run()
    }
}
