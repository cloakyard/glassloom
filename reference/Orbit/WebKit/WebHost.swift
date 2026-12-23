import SwiftUI
import WebKit

// Test host only. The same HTML file goes to the offline browser suite.
@main
struct OrbitWeb: App {
    var body: some Scene {
        WindowGroup { WebPlayer().ignoresSafeArea() }
    }
}

private struct WebPlayer: UIViewRepresentable {
    final class Recorder: NSObject, WKScriptMessageHandler {
        func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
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
