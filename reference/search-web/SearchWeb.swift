import SwiftUI
import WebKit

@main struct SearchWeb: App {
    var body: some Scene {
        WindowGroup {
            Browser().ignoresSafeArea()
        }
    }
}

struct Browser: UIViewRepresentable {
    func makeUIView(context: Context) -> WKWebView {
        let web = WKWebView()
        web.scrollView.contentInsetAdjustmentBehavior = .never
        let url = URL(string: "http://127.0.0.1:PORT/explore.html")!
        web.load(URLRequest(url: url))
        return web
    }

    func updateUIView(_ web: WKWebView, context: Context) {}
}
