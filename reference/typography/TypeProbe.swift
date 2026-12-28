import SwiftUI
import WebKit

@main
struct TypeProbe: App {
    var body: some Scene {
        WindowGroup { Probe() }
    }
}

struct Probe: UIViewRepresentable {
    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeUIView(context: Context) -> WKWebView {
        let view = WKWebView()
        view.navigationDelegate = context.coordinator
        view.loadFileURL(Bundle.main.url(forResource: "index", withExtension: "html")!,
                         allowingReadAccessTo: Bundle.main.bundleURL)
        return view
    }

    func updateUIView(_ view: WKWebView, context: Context) {}

    final class Coordinator: NSObject, WKNavigationDelegate {
        func webView(_ view: WKWebView, didFinish navigation: WKNavigation!) {
            // Allow ResizeObserver and any following virtual row layout to settle.
            view.callAsyncJavaScript("""
                await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))
                return measure()
                """, arguments: [:], in: nil, in: .page) { result in
                guard case let .success(value) = result, var metrics = value as? [String: Any] else {
                    fatalError("Type probe failed \(result)")
                }
                let roles: [String: UIFont.TextStyle] = [
                    "body": .body, "headline": .headline, "subheadline": .subheadline,
                    "footnote": .footnote, "title": .title2, "title3": .title3,
                ]
                metrics["points"] = roles.mapValues { UIFont.preferredFont(forTextStyle: $0).pointSize }
                metrics["category"] = view.traitCollection.preferredContentSizeCategory.rawValue
                metrics["system"] = UIDevice.current.systemVersion
                let data = try! JSONSerialization.data(withJSONObject: metrics)
                try! data.write(to: URL.documentsDirectory.appending(path: "type.json"), options: .atomic)
            }
        }
    }
}
