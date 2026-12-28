// Capture the page's input and rendering state independently of the
// simulator movie. Mark the first possible page response outside the rail.
import WebKit

struct TurnPage: UIViewRepresentable {
    // A page call and its reply bracket the native sample. Use the
    // same monotonic source as DragObserver, never the wall clock.
    final class Clock: NSObject, WKScriptMessageHandlerWithReply {
        func userContentController(_ userContentController: WKUserContentController,
                                   didReceive message: WKScriptMessage,
                                   replyHandler: @escaping (Any?, String?) -> Void) {
            replyHandler(CACurrentMediaTime() * 1000, nil)
        }
    }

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
        #if PAGE_CLOCK
        content.addScriptMessageHandler(Clock(), contentWorld: .page, name: "clock")
        #endif
        content.addUserScript(WKUserScript(source: """
        (() => {
          const root = document.querySelector("#coast"), bar = root.querySelector(".bar");
          const selection = () => root.querySelector('[role=tab][aria-selected=true]')?.id;
          const events = [];
          const marker = document.createElement("div");
          marker.setAttribute("aria-hidden","true");
          marker.style.cssText = "position:fixed;left:300px;top:90px;width:80px;height:16px;z-index:9999;pointer-events:none;background:black";
          document.body.append(marker);
          const edges = [];
          // Sample only before the gesture and after the settling
          // window. No bridge calls in pointer or render callbacks.
          const clock = window.webkit.messageHandlers.clock;
          async function sampleClock() {
            const batch = [];
            for (let i=0; i<12; i++) {
              const sent = performance.now();
              const native = await clock.postMessage(null);
              batch.push([sent, native, performance.now()]);
            }
            return batch;
          }
          const before = clock && sampleClock();
          function contact(e) {
            const start = e.type === "pointerdown";
            if (start && !e.target.closest("#guide")) return;
            if (!start && !events.length) return;
            if (start || e.type === "pointerup") {
              const edge = {event:e.timeStamp,received:performance.now()};
              edges.push(edge);
              marker.style.background = start ? "white" : "black";
              requestAnimationFrame(time=>{
                edge.frame = time;
                edge.callback = performance.now();
              });
            }
            events.push([e.type,e.timeStamp,e.clientX,e.clientY,e.pointerType,selection(),
                         bar.dataset.glTabSearch,root.dataset.renderer]);
            if (e.type === "pointerup" || e.type === "pointercancel") setTimeout(async ()=>{
              const bridge = clock && [await before, await sampleClock()];
              window.webkit.messageHandlers.turn.postMessage(JSON.stringify({
                events,edges,bridge,selected:selection(),stage:bar.dataset.glTabSearch,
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
