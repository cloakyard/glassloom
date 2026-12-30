import assert from "node:assert/strict";
import {traceWebGLCopies} from "./check-backdrop-reuse.mjs";

// Drive resolution queries without resizing CSS boxes or the viewport. Zoom
// and display transitions often deliver both events, masking a stale canvas.
export async function checkSurfaceScale(page, src) {
  const draws = await page.evaluate(async src => {
    const {mountSurface} = await import(src);
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "position:fixed;inset:0 auto auto 0";
    const art = host.appendChild(document.createElement("canvas"));
    art.style.cssText = "width:100px;height:40px";
    const canvas = host.appendChild(document.createElement("canvas"));
    const original = Object.getOwnPropertyDescriptor(window,"devicePixelRatio");
    const match = window.matchMedia;
    let scale = 1, resolution;
    const samples = [];
    const frame = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    Object.defineProperty(window,"devicePixelRatio",{configurable:true,get:() => scale});
    window.matchMedia = query => query.startsWith("(resolution:")
      ? (resolution = new EventTarget()) : match.call(window,query);
    const surface = mountSurface({art,canvas,layers:[],opaque:() => true,
      paintBackdrop:() => {},onState:() => samples.push(art.width)});
    try {
      await frame();
      samples.length = 0;
      for (const next of [1.25,2,4,1]) {
        scale = next;
        resolution.dispatchEvent(new Event("change"));
        await frame();
      }
      // A temporary pixel ratio must ignore display changes. Returning
      // to automatic sizing must read the current scale and keep watching.
      surface.setLayout({pixelRatio:1.5});
      await frame();
      scale = 2;
      resolution.dispatchEvent(new Event("change"));
      await frame();
      try {
        surface.setLayout({maxBackdropPixels:0,pixelRatio:3});
        throw Error("Invalid resolution accepted");
      } catch (error) {
        if (!(error instanceof RangeError)) throw error;
      }
      surface.invalidate();
      await frame();
      surface.setLayout({pixelRatio:undefined});
      await frame();
      scale = 1.25;
      resolution.dispatchEvent(new Event("change"));
      await frame();
      surface.destroy();
      resolution.dispatchEvent(new Event("change"));
      await frame();
      return samples;
    } finally {
      surface.destroy();
      host.remove();
      window.matchMedia = match;
      if (original) Object.defineProperty(window,"devicePixelRatio",original);
      else delete window.devicePixelRatio;
    }
  },src);
  assert.deepEqual(draws,[125,200,300,100,150,150,200,125]);
  return draws;
}

// Use real pipelines with a smaller reported texture limit. Check both the
// final size and intermediate allocations while rotating a tall surface.
export async function checkSurfaceBudget(browser, url, src) {
  const report = {};
  for (const backend of ["WebGPU", "WebGL 2"]) {
    const page = await browser.newPage();
    // A failed draw can shrink the canvas to 1x1 before the size assertion.
    // Retain the original driver/renderer message, without another getError().
    const warnings = [];
    page.on("console",message => {
      if (["warning","error"].includes(message.type())) warnings.push(message.text());
    });
    page.on("pageerror",error => warnings.push(error.message));
    try {
      await page.route("**/budget.html", route => route.fulfill({contentType:"text/html", body:"<body></body>"}));
      await page.goto(new URL("budget.html", url).href);
      if (backend === "WebGL 2" && process.env.GLASSLOOM_TRACE_WEBGL === "1")
        await page.evaluate(traceWebGLCopies);
      const result = await page.evaluate(async ({src, backend}) => {
        const {mountSurface, loadShader} = await import(src);
        if (backend === "WebGPU") {
          Object.defineProperty(GPUSupportedLimits.prototype, "maxTextureDimension2D", {get: () => 256});
        } else {
          Object.defineProperty(navigator, "gpu", {value:undefined});
          const get = WebGL2RenderingContext.prototype.getParameter;
          WebGL2RenderingContext.prototype.getParameter = function(p) {
            return p === this.MAX_TEXTURE_SIZE ? 256 : get.call(this,p);
          };
        }
        document.body.innerHTML = "<canvas></canvas><canvas></canvas><div></div>";
        const [art, canvas, target] = document.body.children;
        for (const el of [art, canvas, target]) el.style.cssText = "position:absolute;left:0;top:0;width:32px;height:32px";
        const ctx = document.createElement("canvas").getContext("2d", {willReadFrequently:true});
        ctx.canvas.width = ctx.canvas.height = 1;
        let scale, done, peak = 0;
        for (const el of [art,canvas]) for (const prop of ["width","height"]) {
          const {get,set} = Object.getOwnPropertyDescriptor(HTMLCanvasElement.prototype,prop);
          Object.defineProperty(el,prop,{get, set(value) {
            set.call(this,value);
            peak = Math.max(peak,this.width*this.height);
          }});
        }
        const surface = mountSurface({art,canvas,target,shader:loadShader, pixelRatio:2, maxBackdropPixels:16384,
          backdropKey:() => 1, material:(_,s) => { scale = s; return {radius:12}; },
          paintBackdrop(el) {
            const c = el.getContext("2d");
            c.fillStyle = "#ca5424"; c.fillRect(0,0,el.width,el.height);
          },
          onState(state) {
            if (!done || (!state.reason && !state.backend)) return;
            done(state);
            done = null;
          },
        });
        // The first draw and the final scale restoration have identical
        // CSS dimensions. Keep the phase and pre-fallback size distinct.
        let step = 0;
        async function size(w,h) {
          const phase = `budget step ${++step}, ${w}×${h} CSS px`;
          const trace = window.webglCopies;
          if (trace) trace.frame = () => `${phase}, ${canvas.width}×${canvas.height} canvas, ${scale}×`;
          art.style.width = w+"px"; art.style.height = h+"px";
          surface.invalidate();
          return new Promise((resolve,reject) => {
            done = state => {
              try {
                if (state.reason) throw Error(`${phase}, ${canvas.width}×${canvas.height} canvas, ${state.reason}: ${state.detail}`);
                ctx.drawImage(canvas,canvas.width-1,canvas.height-1,1,1,0,0,1,1);
                resolve([state.backend, art.width,art.height,canvas.width,canvas.height,
                  scale, ...ctx.getImageData(0,0,1,1).data]);
              } catch (error) { reject(error); }
            };
          });
        }
        try {
          await size(64,64);
          peak = 0;
          const frames = [];
          for (const [w,h] of [[32,256],[256,32],[128,128],[64,64]]) frames.push(await size(w,h));
          return {frames,peak};
        } finally { surface.destroy(); }
      },{src,backend});
      assert.deepEqual(result.frames, [[32,256,1],[256,32,1],[128,128,1],[128,128,2]]
        .map(([w,h,s]) => [backend,w,h,w,h,s,202,84,36,255]));
      assert.equal(result.peak, 16384);
      report[backend] = {peakPixels:result.peak, restoredScale:result.frames.at(-1)[5]};
    } catch (error) {
      throw new Error([backend + " surface budget failed",error.message,...warnings.slice(-8)].join("\n"), {cause:error});
    } finally { await page.close(); }
  }
  return report;
}
