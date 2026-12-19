import assert from "node:assert/strict";

// Draw the same sequence through two independent surfaces and read each
// presented frame before the browser discards the drawing buffer.
export async function checkBackdropReuse(browser, url, src) {
  const report = {};
  for (const backend of ["WebGPU", "WebGL 2"]) {
    const page = await browser.newPage();
    try {
      await page.route("**/reuse.html", route => route.fulfill({contentType:"text/html",body:"<body></body>"}));
      await page.goto(new URL("reuse.html", url).href);
      const result = await page.evaluate(async ({backend, src}) => {
        const {mountSurface, loadShader} = await import(src);
        const gl = backend === "WebGL 2";
        if (gl) Object.defineProperty(navigator, "gpu", {value:undefined});
        let work, restoredPixels = 0;
        function count(proto, method, key, enabled = () => true) {
          const original = proto[method];
          proto[method] = function (...args) {
            if (work && enabled(...args)) work[key]++;
            return original.apply(this, args);
          };
        }
        if (gl) {
          count(WebGL2RenderingContext.prototype, "texSubImage2D", "uploads");
          count(WebGL2RenderingContext.prototype, "generateMipmap", "filters");
          const proto = WebGL2RenderingContext.prototype, blit = proto.blitFramebuffer;
          proto.blitFramebuffer = function (...args) {
            // The final screen blit flips Y. Only count restores into the working texture.
            if (work && args[5] < args[7]) restoredPixels += (args[2]-args[0]) * (args[3]-args[1]);
            return blit.apply(this, args);
          };
        } else {
          count(GPUQueue.prototype, "copyExternalImageToTexture", "uploads");
          count(GPUCommandEncoder.prototype, "beginRenderPass", "filters",
            pass => pass.colorAttachments[0].loadOp === "clear");
        }
        const reference = [];
        const read = document.createElement("canvas").getContext("2d", {willReadFrequently:true});
        const errors = [];
        async function run(cached) {
          const host = document.createElement("div");
          host.innerHTML = "<canvas></canvas><canvas></canvas><div></div><div></div>";
          document.body.append(host);
          const [art, canvas, first, second] = host.children;
          art.style.cssText = "position:fixed;inset:0;width:393px;height:157px";
          for (const el of [first,second]) el.style.cssText = "position:fixed;left:31px;top:37px;width:110px;height:58px";
          let strength = .5, key = 0, visible = true, pair = false, dark = false, resolve, reject;
          const surface = mountSurface({art, canvas, shader:loadShader,
            layers:[{target:first, enabled:() => visible, material:() => ({radius:26,strength})},
              {target:second, enabled:() => pair, material:() => ({radius:16,strength:1})}],
            appearance:() => dark ? "dark" : "light",
            backdropKey:cached ? () => key : undefined,
            paintBackdrop(el, dark) {
              if (work) work.paints++;
              const ctx = el.getContext("2d");
              ctx.fillStyle = dark ? "#241643" : "#4b90ce";
              ctx.fillRect(0,0,el.width,el.height);
              ctx.fillStyle = key ? "#ffffff" : "#ffb82f";
              for (let i=0;i<el.width;i+=17) ctx.fillRect(i,0,6,el.height);
            },
            onState(state) {
              if (state.reason) reject(new Error(state.detail));
              if (!state.backend) return;
              if (state.backend !== backend) return reject(new Error(state.mode));
              read.canvas.width = canvas.width;
              read.canvas.height = canvas.height;
              read.drawImage(canvas,0,0);
              resolve(read.getImageData(0,0,canvas.width,canvas.height).data);
            },
          });
          let frame = 0;
          async function draw() {
            const pixels = await new Promise((ok, fail) => {
              resolve = ok; reject = fail;
              surface.invalidate();
            });
            if (!cached) reference.push(pixels);
            else if (pixels.length !== reference[frame].length || pixels.some((v,i) => v !== reference[frame][i])) {
              errors.push(frame);
            }
            frame++;
          }
          await draw();
          // Warm the deepest filter, so every subsequent smaller footprint fits.
          strength = 1;
          await draw();
          work = {paints:0,uploads:0,filters:0};
          for (const value of [0,.25,.5,.75,1,0,.5,1]) { strength = value; await draw(); }
          const sweep = work;
          work = null;
          first.style.left = "249px"; await draw();
          key++; await draw();
          dark = true; await draw();
          art.style.width = "419px"; await draw();
          pair = true; await draw();
          second.style.left = "270px"; await draw();
          pair = false; await draw();
          visible = false; await draw();
          visible = true; await draw();
          key = undefined; await draw();
          key = 0; await draw();
          surface.destroy();
          host.remove();
          return sweep;
        }
        const baseline = await run(false), reused = await run(true);
        if (!reference[1].some((v,i) => v !== reference[2][i])) throw new Error("Clear and Frosted were identical");
        return {frames:reference.length,errors,baseline,reused,
          ...(gl ? {restoredPixels, fullRestorePixels:8*reference[1].length/4} : {})};
      }, {backend, src});
      assert.deepEqual(result.errors, [], backend + " differed from a full repaint");
      assert(result.baseline.filters > 0 && result.baseline.uploads === 8 && result.baseline.paints === 8);
      assert.deepEqual(result.reused, {paints:0,uploads:0,filters:0}, backend + " repeated static artwork work");
      if (backend === "WebGL 2") assert(result.restoredPixels > 0 && result.restoredPixels < result.fullRestorePixels);
      report[backend] = result;
    } finally { await page.close(); }
  }
  return report;
}
