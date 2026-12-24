import SwiftUI
import WebKit

// Test host only. The same HTML file goes to the offline browser suite.
@main
struct OrbitWeb: App {
    var body: some Scene {
        WindowGroup {
            if ProcessInfo.processInfo.arguments.contains("-opticsChart") {
                OpticsChart().ignoresSafeArea()
            } else if ProcessInfo.processInfo.arguments.contains("-nativeOrbit") {
                Orbit()
            } else {
                WebPlayer().ignoresSafeArea()
            }
        }
    }
}

// Neutral edges distinguish refraction from tint and video chroma subsampling.
// Leave an unfiltered band above and below each lens for registration.
private struct OpticsChart: View {
    var body: some View {
        ZStack {
            Canvas { context, size in
                for x in stride(from: CGFloat.zero, to: size.width, by: 32) {
                    context.fill(Path(CGRect(x: x, y: 0, width: 16, height: size.height)),
                                 with: .color(.black))
                }
            }.background(.white)
            VStack(spacing: 80) {
                Color.clear.frame(width: 248, height: 64).glassEffect(.clear, in: Capsule())
                Color.clear.frame(width: 248, height: 64).glassEffect(.regular, in: Capsule())
            }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityIdentifier("OpticsChart")
    }
}

private struct WebPlayer: UIViewRepresentable {
    final class Recorder: NSObject, WKScriptMessageHandler {
        func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
            if let phase = (message.body as? [String: String])?["menu"],
               phase == "portrait" || phase == "landscape" {
                let name = CFNotificationName(rawValue: "org.cloakyard.glass.menu.\(phase)" as CFString)
                CFNotificationCenterPostNotification(CFNotificationCenterGetDarwinNotifyCenter(),
                                                     name, nil, nil, true)
                return
            }
            guard let trace = message.body as? String else { return }
            do {
                let url = URL.documentsDirectory.appendingPathComponent("contact.json")
                try trace.write(to: url, atomically: true, encoding: .utf8)
            } catch { fatalError("Could not save WebKit trace: \(error)") }
        }
    }

    func makeUIView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        let url = Bundle.main.url(forResource: "observe", withExtension: "js")!
        let script = try! String(contentsOf: url, encoding: .utf8)
        config.userContentController.add(Recorder(), name: "contact")
        config.userContentController.addUserScript(WKUserScript(source: script,
            injectionTime: .atDocumentEnd, forMainFrameOnly: true))
        let web = WKWebView(frame: .zero, configuration: config)
        let page = Bundle.main.url(forResource: "Orbit", withExtension: "html")!
        web.loadFileURL(page, allowingReadAccessTo: page)
        return web
    }

    func updateUIView(_ web: WKWebView, context: Context) {}
}
