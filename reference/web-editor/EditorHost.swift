import SwiftUI
import WebKit

@main struct EditorFixture: App {
    var body: some Scene {
        WindowGroup {
            Browser()
        }
    }
}

struct Browser: UIViewRepresentable {
    func makeUIView(context: Context) -> WKWebView {
        let web = WKWebView()
        web.load(URLRequest(url: URL(string: "http://127.0.0.1:PORT/editor.html")!))
        return web
    }

    func updateUIView(_ web: WKWebView, context: Context) {}
}
