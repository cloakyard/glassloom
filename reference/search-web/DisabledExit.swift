import SwiftUI
import WebKit

@main struct DisabledExit: App {
    var body: some Scene {
        WindowGroup { Coastline().ignoresSafeArea() }
    }
}

private struct Coastline: UIViewRepresentable {
    func makeUIView(context: Context) -> WKWebView {
        let config = WKWebViewConfiguration()
        config.userContentController.add(ExitTrace(), name: "exitTrace")
        config.userContentController.addUserScript(ExitTrace.script)
        let web = WKWebView(frame: .zero, configuration: config)
        web.scrollView.contentInsetAdjustmentBehavior = .never
        web.load(URLRequest(url: URL(string: "http://127.0.0.1:PORT/explore.html")!))
        return web
    }

    func updateUIView(_ web: WKWebView, context: Context) {}
}

// Only the disposable host changes the field's availability. Leave the
// packaged demo and its input, dismissal and routing code untouched.
private final class ExitTrace: NSObject, WKScriptMessageHandler {
    static let native = ProcessInfo.processInfo.arguments.contains("--native-disable")

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, let data = message.body as? String else { return }
        let file = URL.documentsDirectory.appendingPathComponent(Self.native ? "native-exit.json" : "exit.json")
        do { try Data(data.utf8).write(to: file, options: .atomic) }
        catch { assertionFailure("Cannot save exit trace: \(error)") }
    }

    static let script = WKUserScript(source: """
    (() => {
      const bar = document.querySelector(".bar"), input = document.querySelector("#coast-query");
      const tabs = bar.querySelector(".tabs"), route = bar.querySelector("#route");
      const native = \(native);
      const trace = {taps:[]};
      function snapshot() {
        return {
          stage:bar.dataset.glTabSearch, inert:tabs.inert, focused:document.activeElement===input,
          disabled:native ? input.disabled : input.getAttribute("aria-disabled")==="true", query:input.value,
          selected:tabs.querySelector("[aria-selected=true]")?.id,
          renderer:document.querySelector("#coast").dataset.renderer,
          live:bar.querySelectorAll("[data-gl-live]").length
        };
      }
      input.addEventListener("input",event=>{
        if (!event.isTrusted || input.value!=="77") return;
        if (native) {
          trace.editing = snapshot();
          input.addEventListener("focusout",e=>{
            trace.loss = {trusted:e.isTrusted, disabled:input.disabled, nullTarget:e.relatedTarget===null};
          },{once:true});
          input.disabled = true;
          return;
        }
        input.setAttribute("aria-disabled","true");
        trace.editing = snapshot();
      });
      window.addEventListener("pointerdown",event=>{
        if (!event.isTrusted || !event.isPrimary || event.pointerType!=="touch") return;
        const target = event.target;
        if (target.closest("[aria-label=Search]")) trace.taps.push("search");
        else if (target===input) trace.taps.push("field");
        else if (!bar.contains(target)) trace.taps.push("outside");
        else if (route.contains(target)) {
          trace.taps.push("route");
          trace.restored = snapshot();
        }
      },{capture:true,passive:true});
      const observer = new MutationObserver(()=>{
        if (!trace.restored || bar.dataset.glTabSearch!=="tabs" ||
            route.getAttribute("aria-selected")!=="true") return;
        observer.disconnect();
        trace.routed = snapshot();
        window.webkit.messageHandlers.exitTrace.postMessage(JSON.stringify(trace));
      });
      observer.observe(bar,{attributes:true,subtree:true,attributeFilter:["aria-selected","data-gl-tab-search"]});
    })();
    """, injectionTime: .atDocumentEnd, forMainFrameOnly: true)
}
