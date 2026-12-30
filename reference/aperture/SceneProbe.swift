import WebKit

final class SceneProbe: NSObject, WKScriptMessageHandler {
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let text = message.body as? String else { return }
        let path = URL.documentsDirectory.appendingPathComponent("scene.web")
        do { try Data(text.utf8).write(to: path, options: .atomic) }
        catch { assertionFailure("Cannot save scene geometry") }
    }

    static func attach(_ config: WKWebViewConfiguration) {
        let content = config.userContentController
        content.add(SceneProbe(), name:"scene")
        if Bundle.main.url(forResource: "Previous", withExtension: "html") != nil {
            // Count submissions on the page clock without reading pixels or
            // scheduling a second animation loop. Enabled only for paired builds.
            content.addUserScript(WKUserScript(source: """
            (() => {
              const frames = [];
              const previous = location.pathname.endsWith("/Previous.html");
              window.sceneWork = {previous, frames};
              document.addEventListener("pointerdown", () => {
                const gl = document.getElementById("lens").getContext("webgl2");
                if (!gl) return;
                const art = document.getElementById("art");
                const start = performance.now();
                window.sceneWork.size = [gl.drawingBufferWidth,gl.drawingBufferHeight];
                window.sceneWork.overlay = gl.getContextAttributes().alpha;
                let frame;
                function wrap(key,index) {
                  const original = gl[key];
                  gl[key] = function(...args) {
                    if (!frame || frame[0] !== document.timeline.currentTime) {
                      frame = [document.timeline.currentTime,0,0,0,0,0,0,0,0];
                      frames.push(frame);
                    }
                    frame[index]++;
                    if (index===5 && args.at(-1)===art) {
                      frame[7] += args.length===7 ? art.width*art.height : args[4]*args[5];
                      frame[8]++;
                    }
                    if (index===2) frame[3] += args[6]*args[7];
                    if (index===6) frame[3] += Math.abs((args[2]-args[0])*(args[3]-args[1]));
                    const result = original.apply(this,args);
                    if (index===1 && window.sceneWork.pending) {
                      window.sceneWork.pending.push(performance.now());
                      window.sceneWork.pending = null;
                    }
                    return result;
                  };
                }
                window.sceneWork.start = start;
                wrap("drawArrays",1);
                wrap("copyTexSubImage2D",2);
                wrap("generateMipmap",4);
                wrap("texSubImage2D",5);
                wrap("blitFramebuffer",6);
              }, {capture:true,once:true,passive:true});
            })();
            """, injectionTime:.atDocumentStart, forMainFrameOnly:true))
        }
        content.addUserScript(WKUserScript(source: """
        (() => {
          // A visible button can precede the first refracted frame.
          // An off-rail diagnostic label lets XCTest wait for real ink.
          const ready = () => {
            const plates = document.querySelectorAll("[data-gl-tab-ink][data-gl-live]");
            if (plates.length!==3) return requestAnimationFrame(ready);
            const status = document.createElement("span");
            status.style.cssText = "position:fixed;left:1px;top:60%;font-size:8px;pointer-events:none";
            status.textContent = "Scene glass ready";
            document.body.append(status);
          };
          ready();
          const rect = el => {
            const {x,y,width,height} = el.getBoundingClientRect();
            return [x,y,width,height];
          };
          const groups = () => ["film","finish","shapes"].map(id => {
            const group = document.getElementById(id);
            return {id,plate:rect(group),face:rect(group.querySelector(".gl-selection-face")),
              targets:Array.from(group.querySelectorAll("button"),rect)};
          });
          const events = [];
          let before;
          function record(e) {
            if (e.type==="pointerdown") before = groups();
            const work = window.sceneWork;
            if (work && before && e.type==="pointermove") {
              const slot = before[0].targets.findIndex(([x,,w])=>e.clientX>=x && e.clientX<x+w);
              if (slot>=0 && slot!==(work.slot ?? 0)) {
                work.slot = slot;
                work.pending = [slot,e.timeStamp,performance.now()];
                (work.crossings ??= []).push(work.pending);
              }
            }
            events.push([e.type, e.timeStamp, e.clientX, e.clientY, e.pointerType,
              document.querySelector('[role=tab][aria-selected=true]')?.id,
              document.querySelectorAll("[data-gl-tab-ink][data-gl-live]").length]);
            if (e.type==="pointerup" || e.type==="pointercancel") setTimeout(()=>{
              window.webkit.messageHandlers.scene.postMessage(JSON.stringify({
                work:window.sceneWork, before,after:groups(),events,viewport:[innerWidth,innerHeight,devicePixelRatio],
                backend:document.getElementById("aperture").dataset.renderer,
                selected:document.querySelector('[role=tab][aria-selected=true]')?.id,
                caption:document.querySelector("section:not([hidden]) h1")?.textContent,
              }));
            },750);
          }
          for (const type of ["pointerdown","pointermove","pointerup","pointercancel"])
            document.addEventListener(type,record,{capture:true,passive:true});
        })();
        """, injectionTime:.atDocumentEnd, forMainFrameOnly:true))
    }
}
