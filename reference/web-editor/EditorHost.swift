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
        let requested = ProcessInfo.processInfo.environment["GLASS_TEST_PAGE"] ?? ""
        let page = ["device", "aperture"].contains(requested) ? requested : "editor"
        web.load(URLRequest(url: URL(string: "http://127.0.0.1:PORT/\(page).html")!))
        return web
    }

    func updateUIView(_ web: WKWebView, context: Context) {}
}
