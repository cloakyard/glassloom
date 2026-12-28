// Capture the page's input and rendering state independently of the
// simulator movie. No work in animation frames or synthetic DOM input.
import WebKit

struct TurnPage: UIViewRepresentable {
    final class Receipt: NSObject, WKScriptMessageHandler {
        func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
            guard let text = message.body as? String else { return }
            let path = URL.documentsDirectory.appendingPathComponent(UUID().uuidString + ".web")
            do { try Data(text.utf8).write(to: path, options: .atomic) }
            catch { assertionFailure("Cannot save page receipt: \(error)") }
        }
    }

    func makeUIView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        let content = config.userContentController
        content.add(Receipt(), name: "turn")
        content.addUserScript(WKUserScript(source: """
        (() => {
          const root = document.querySelector("#coast"), bar = root.querySelector(".bar");
          const selection = () => root.querySelector('[role=tab][aria-selected=true]')?.id;
          const events = [];
          function contact(e) {
            const start = e.type === "pointerdown";
            if (start && !e.target.closest("#guide")) return;
            if (!start && !events.length) return;
            events.push([e.type,e.timeStamp,e.clientX,e.clientY,e.pointerType,selection(),
                         bar.dataset.glTabSearch,root.dataset.renderer]);
            if (e.type === "pointerup" || e.type === "pointercancel") setTimeout(()=>{
              window.webkit.messageHandlers.turn.postMessage(JSON.stringify({
                events,selected:selection(),stage:bar.dataset.glTabSearch,
                backend:root.dataset.renderer,live:!root.querySelector("canvas+canvas").hidden,
                viewport:[innerWidth,innerHeight,devicePixelRatio]
              }));
            },750);
          }
          for (const type of ["pointerdown","pointermove","pointerup","pointercancel"])
            document.addEventListener(type,contact,{capture:true,passive:true});
        })();
        """, injectionTime: .atDocumentEnd, forMainFrameOnly: true))
        let web = WKWebView(frame: .zero, configuration: config)
        web.scrollView.contentInsetAdjustmentBehavior = .never
        web.load(URLRequest(url: URL(string: "http://127.0.0.1:PORT/explore.html")!))
        return web
    }

    func updateUIView(_ web: WKWebView, context: Context) {}
}
