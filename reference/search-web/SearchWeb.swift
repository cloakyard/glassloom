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
        #if SEARCH_STARTUP
        let config = WKWebViewConfiguration()
        config.userContentController.add(StartupTrace(), name: "startup")
        config.userContentController.addUserScript(StartupTrace.script)
        let web = WKWebView(frame: .zero, configuration: config)
        #else
        let web = WKWebView()
        #endif
        web.scrollView.contentInsetAdjustmentBehavior = .never
        var url = URL(string: "http://127.0.0.1:PORT/explore.html")!
        #if SPEED_SUITE
        let layout = ProcessInfo.processInfo.environment["SWIPE_LAYOUT"]
        url.append(queryItems: [URLQueryItem(name: "actions", value: layout)])
        #elseif WIDE_ACTION
        url.append(queryItems: [URLQueryItem(name: "actions", value: "wide")])
        #elseif TWO_ACTIONS
        url.append(queryItems: [URLQueryItem(name: "actions", value: "paired")])
        #endif
        web.load(URLRequest(url: url))
        return web
    }

    func updateUIView(_ web: WKWebView, context: Context) {}
}

#if SEARCH_STARTUP
// Profiling belongs to this disposable host. Keep the packaged HTML, modules,
// shader integrity checks and normal XCTest launches unchanged.
private final class StartupTrace: NSObject, WKScriptMessageHandler {
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, let text = message.body as? String,
              let test = ProcessInfo.processInfo.environment["SEARCH_STARTUP_TEST"],
              ["expansion", "submission"].contains(test) else { return }
        let path = URL.documentsDirectory.appendingPathComponent("\(test)-\(UUID().uuidString).trace")
        do { try Data(text.utf8).write(to: path, options: .atomic) }
        catch { assertionFailure("Cannot save startup trace: \(error)") }
    }

    static let script = WKUserScript(source: """
    (() => {
      const marks = {script:performance.now()}, callbacks = [], calls = {}, programs = [];
      let live, parallel;
      document.addEventListener("readystatechange", () => {
        if (document.readyState !== "interactive") return;
        const root = document.getElementById("coast"), bar = root.querySelector(".bar");
        const [art,canvas] = root.querySelectorAll("canvas");
        const button = bar.querySelector("[data-gl-search-field] button");
        if (bar.inert) marks.inertBar = performance.now();

        // Only wrap calls the page already makes. No extra driver queries,
        // readbacks, fences, layout reads or per-frame bridge messages.
        const restore = [];
        function watch(object, name, key = () => name, after) {
          const original = object[name];
          object[name] = function(...args) {
            const start = performance.now();
            const result = original.apply(this, args);
            const end = performance.now();
            const op = key(...args);
            const row = calls[op] ??= {first:start, count:0, busy:0};
            row.last = end;
            row.count++;
            row.busy += end-start;
            // Keep the setup check separate from validation after drawing.
            // Both calls can wait for earlier driver work.
            if (op === "getError") (row.samples ??= []).push([start,end,result]);
            // Attribute a slow first retry to time inside flush or to
            // delivery of the next poll, without scheduling a new timer.
            if (op === "flush") (row.samples ??= []).push([start,end]);
            after?.(args, result, start, end);
            return result;
          };
          restore.push(() => delete object[name]);
        }
        watch(art, "getContext", () => "artContext");
        watch(canvas, "getContext", type => type, ([type], gl) => {
          if (type !== "webgl2" || !gl) return;
          watch(gl, "getExtension", () => "getExtension", ([key], result) => {
            if (key === "KHR_parallel_shader_compile") parallel = !!result;
          });
          // Preserve link order without retaining WebGL objects in the trace.
          // The renderer polls programs in sequence. An immediate success on
          // a later program only gives an upper bound on its completion time.
          const linked = new WeakMap();
          watch(gl, "linkProgram", undefined, ([program], _, start, end) => {
            const row = {link:[start,end]};
            programs.push(row);
            linked.set(program,row);
          });
          watch(gl, "getProgramParameter", (_, key) => key === gl.LINK_STATUS ? "linkStatus" : "linkPoll",
            ([program,key], result, start, end) => {
              const row = linked.get(program);
              if (!row) return;
              if (key === gl.LINK_STATUS) {
                row.status = [start,end,result];
                return;
              }
              const poll = row.poll ??= {first:start,count:0,busy:0};
              poll.count++;
              if (poll.count === 2) poll.second = [start,end];
              poll.busy += end-start;
              if (result) poll.ready ??= [start,end];
              else poll.lastPending = [start,end];
            });
          for (const name of ["getParameter","compileShader","clientWaitSync","flush",
              "getUniformLocation","getActiveUniformBlockParameter","texSubImage2D",
              "generateMipmap","drawArrays","blitFramebuffer","getError","fenceSync"]) watch(gl, name);
        });
        const observer = new MutationObserver(() => {
          const stage = bar.dataset.glTabSearch;
          if (stage === "tabs" && !bar.inert && !button.inert) marks.interactive ??= performance.now();
          if (stage === "selected") marks.selected ??= performance.now();
          const renderer = root.dataset.renderer;
          if (renderer) marks.firstState ??= performance.now();
          if (!live && !canvas.hidden && (renderer === "WebGL 2" || renderer === "WebGPU")) {
            const targets = bar.querySelectorAll("[data-gl-live]").length;
            if (targets) {
              marks.live = performance.now();
              live = {renderer, targets};
              for (const undo of restore) undo();
            }
          }
          sendWhenReady();
        });
        observer.observe(root, {subtree:true, attributes:true,
          attributeFilter:["data-gl-tab-search","inert","data-renderer","data-gl-live","hidden"]});
        for (const event of ["pointerdown","pointerup"]) {
          button.addEventListener(event, e => {
            if (e.isTrusted && e.isPrimary && e.pointerType === "touch") marks[event] ??= performance.now();
          }, {capture:true, passive:true});
        }
        // Sample callback delivery while the driver starts. Stop after the
        // second callback requested after the observed live state.
        function sample() {
          callbacks.push(performance.now());
          if (!live) requestAnimationFrame(sample);
          else requestAnimationFrame(() => {
            marks.afterLive = performance.now();
            requestAnimationFrame(() => {
              marks.afterLive2 = performance.now();
              sendWhenReady();
            });
          });
        }
        requestAnimationFrame(sample);
        let sent = false;
        function sendWhenReady() {
          if (sent || marks.selected === undefined || marks.afterLive2 === undefined) return;
          sent = true;
          observer.disconnect();
          const resources = performance.getEntriesByType("resource");
          const interval = suffix => {
            const matches = resources.filter(r => r.name.endsWith(suffix));
            return matches.length === 1 ? [matches[0].startTime, matches[0].responseEnd] : null;
          };
          const shader = interval(".wgsl"), module = interval("/webgl.mjs"), glsl = interval("/glass-glsl.mjs");
          const origin = performance.timeOrigin;
          window.webkit.messageHandlers.startup.postMessage(JSON.stringify({
            origin, marks, callbacks, calls, programs, live, parallel, shader, module, glsl
          }));
        }
      });
    })();
    """, injectionTime: .atDocumentStart, forMainFrameOnly: true)
}
#endif
