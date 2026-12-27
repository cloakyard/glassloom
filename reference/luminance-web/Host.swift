import SwiftUI
import WebKit

@main struct LuminanceWeb: App {
    var body: some Scene {
        WindowGroup { Browser().ignoresSafeArea() }
    }
}

struct Browser: UIViewRepresentable {
    func makeCoordinator() -> Replay { Replay() }
    func makeUIView(context: Context) -> WKWebView {
        let web = WKWebView()
        web.navigationDelegate = context.coordinator
        web.scrollView.contentInsetAdjustmentBehavior = .never
        let port = CommandLine.arguments[1]
        web.load(URLRequest(url: URL(string: "http://127.0.0.1:\(port)/?glass")!))
        return web
    }
    func updateUIView(_ web: WKWebView, context: Context) {}
}

@MainActor final class Replay: NSObject, WKNavigationDelegate {
    func webView(_ web: WKWebView, didFinish navigation: WKNavigation!) {
        Task {
            let folder = URL.documentsDirectory
            do {
                let script = try String(contentsOf: Bundle.main.url(forResource: "step", withExtension: "js")!,
                                        encoding: .utf8)
                for step in CommandLine.arguments.dropFirst(2) {
                    let result = try await web.callAsyncJavaScript(script, arguments: ["step": step],
                                                                  in: nil, contentWorld: .page)
                    let data = try JSONSerialization.data(withJSONObject: result as Any)
                    try data.write(to: folder.appending(path: step + ".json"), options: .atomic)
                    // Hold the live frame while simctl captures the composited screen.
                    let ack = folder.appending(path: step + ".ok")
                    while !FileManager.default.fileExists(atPath: ack.path) {
                        try await Task.sleep(for: .milliseconds(100))
                    }
                }
            } catch {
                try? String(describing: error).write(to: folder.appending(path: "error"), atomically: true,
                                                     encoding: .utf8)
            }
        }
    }
}
