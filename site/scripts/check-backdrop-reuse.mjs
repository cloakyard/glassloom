import assert from "node:assert/strict";

// Opt in only on a diagnostic page. Synchronous probes change GPU timing.
// Stop probing at the first fault and give the renderer its original error
// on its next getError(), without consuming any later errors.
export function traceWebGLCopies() {
  const proto = WebGL2RenderingContext.prototype, rawError = proto.getError;
  const pending = new WeakMap(), ids = new WeakMap();
  let serial = 0, step = 0;
  function framebuffer(value) {
    if (!value) return "canvas";
    if (!ids.has(value)) ids.set(value,++serial);
    return "FBO "+ids.get(value);
  }
  const trace = window.webglCopies = {
    frame:() => "setup",
    check(gl,stage) {
      if (trace.first) return;
      const code = rawError.call(gl);
      if (code===gl.NO_ERROR) return;
      pending.set(gl,code);
      trace.first = "WebGL copy trace "+trace.frame()+" step "+step+" "+stage+" (0x"+code.toString(16)+")";
      console.error(trace.first);
    },
  };
  proto.getError = function() {
    if (!pending.has(this)) return rawError.call(this);
    const code = pending.get(this);
    pending.delete(this);
    return code;
  };
  for (const name of ["texImage2D","texSubImage2D","copyTexSubImage2D","blitFramebuffer","generateMipmap","drawArrays"]) {
    const call = proto[name];
    proto[name] = function(...args) {
      if (trace.first) return call.apply(this,args);
      step++;
      let detail = name;
      if (name==="blitFramebuffer") {
        const read = framebuffer(this.getParameter(this.READ_FRAMEBUFFER_BINDING));
        const draw = framebuffer(this.getParameter(this.DRAW_FRAMEBUFFER_BINDING));
        detail += " "+read+" to "+draw+" ["+args.slice(0,8).join(",")+"]";
      } else if (name==="texImage2D" || name==="texSubImage2D") {
        const source = args.at(-1);
        if (source?.width) detail += " "+source.width+"x"+source.height;
      }
      trace.check(this,"before "+detail);
      const result = call.apply(this,args);
      trace.check(this,"after "+detail);
      return result;
    };
  }
}

// Keep the real browser promises and deadlines. Report any stalled driver
// calls on a timeout instead of attributing every delay to the first draw.
export function traceSetup() {
  const pending = new Map();
  const completed = window.setupTimes = {};
  function watch(proto, name) {
    const start = proto[name];
    proto[name] = function(...args) {
      const request = start.apply(this,args);
      const stage = args[0]?.fragment?.entryPoint ?? name;
      pending.set(request, {stage, at:performance.now()});
      const done = () => {
        pending.delete(request);
        // Three pipelines compile concurrently. Retain the last completion
        // time, so their waits never get counted three times.
        if (window.sampleFrameMemory) completed[name] = performance.now();
      };
      request.then(done,done);
      return request;
    };
  }
  watch(navigator.gpu,"requestAdapter");
  watch(GPUAdapter.prototype,"requestDevice");
  watch(GPUDevice.prototype,"createRenderPipelineAsync");
  window.pendingSetup = () => Array.from(pending.values(), ({stage,at}) =>
    stage+" pending "+Math.round(performance.now()-at)+" ms").join(", ");
}

// Draw the same sequence through two independent surfaces and read each
// presented frame before the browser discards the drawing buffer.
export async function checkBackdropReuse(browser, url, src, cycles = 12, instrument, backends = ["WebGPU","WebGL 2"]) {
  const report = {};
  const failures = [];
  for (const backend of backends) {
    const page = await browser.newPage();
    // The public surface reason is deliberately broad. Keep the driver
    // message with this run so a failed draw can be traced to its pass.
    const driverWarnings = new Set();
    let rendererWarning;
    const validation = message => ["warning","error"].includes(message.type()) &&
      /INVALID_(?:VALUE|ENUM|OPERATION|FRAMEBUFFER)|WebGL:.*error/i.test(message.text());
    page.on("console", message => {
      if (validation(message)) driverWarnings.add(message.text());
      if (message.type() === "warning" && message.text().startsWith("Glassloom switched to an opaque surface"))
        rendererWarning = message.text();
    });
    try {
      // Both independent surfaces and every resumed device must work from
      // the first verified response, even if the shader origin disappears.
      let shaderRequests = 0;
      await page.route("**/*.wgsl", route => ++shaderRequests === 1 ? route.continue() : route.abort());
      await page.route("**/reuse.html", route => route.fulfill({contentType:"text/html",body:"<body></body>"}));
      await page.goto(new URL("reuse.html", url).href);
      if (backend === "WebGPU") await page.evaluate(traceSetup);
      else if (process.env.GLASSLOOM_TRACE_WEBGL==="1") await page.evaluate(traceWebGLCopies);
      await instrument?.(page, backend);
      const result = await page.evaluate(async ({backend, src, cycles}) => {
        const {mountSurface, scrollEdgeLayer, loadShader} = await import(src);
        const gl = backend === "WebGL 2";
        const trace = window.webglCopies;
        if (gl) Object.defineProperty(navigator, "gpu", {value:undefined});
        let work, blits = 0, opaque = false, resumes = 0, tabRestores = 0, pageRestores = 0, rotations = 0;
        // Count explicitly owned resources, excluding the browser's
        // swapchain. Keep the original handles until release to detect
        // missing cleanup even when garbage collection would mask it.
        const live = new Map();
        const measure = window.sampleFrameMemory;
        const deadlineMs = 5000;
        const lateRestores = [];
        const textures = () => [...live.values()].filter(type => type === "Texture").length;
        // A warm renderer can keep linked programs. Textures, uniform
        // buffers and framebuffer attachments belong to the visible frame.
        const hasFrameData = () => [...live.values()].some(type => type !== "Program");
        function track(type, resource) {
          const device = gl ? WebGL2RenderingContext.prototype : GPUDevice.prototype;
          const create = device["create"+type];
          device["create"+type] = function (...args) {
            const value = create.apply(this,args);
            if (value) live.set(value,type);
            return value;
          };
          const proto = gl ? device : resource.prototype;
          const name = gl ? "delete"+type : "destroy";
          const release = proto[name];
          proto[name] = function (...args) {
            live.delete(gl ? args[0] : this);
            return release.apply(this,args);
          };
        }
        track("Texture", !gl && GPUTexture);
        track("Buffer", !gl && GPUBuffer);
        if (gl) { track("Framebuffer"); track("Program"); }
        function count(proto, method, key, enabled = () => true) {
          const original = proto[method];
          proto[method] = function (...args) {
            if (work && key in work && enabled(...args)) work[key]++;
            return original.apply(this, args);
          };
        }
        if (gl) {
          count(WebGL2RenderingContext.prototype, "createProgram", "compiles");
          count(WebGL2RenderingContext.prototype, "bufferSubData", "writes");
          count(WebGL2RenderingContext.prototype, "bindBufferRange", "ranges");
          count(WebGL2RenderingContext.prototype, "texSubImage2D", "uploads");
          count(WebGL2RenderingContext.prototype, "texImage2D", "uploads");
          count(WebGL2RenderingContext.prototype, "texImage2D", "definitions");
          count(WebGL2RenderingContext.prototype, "generateMipmap", "filters");
          const proto = WebGL2RenderingContext.prototype, blit = proto.blitFramebuffer;
          // Direct frames have a full-canvas presentation, scissored lenses
          // and artwork, and small copies into the snapshot. Track the work
          // separately without adding synchronous binding queries.
          const clipped = new WeakSet(), offscreen = new WeakSet();
          const bind = proto.bindFramebuffer;
          proto.bindFramebuffer = function(target,fb) {
            if (target !== this.READ_FRAMEBUFFER) {
              if (fb) offscreen.add(this);
              else offscreen.delete(this);
            }
            return bind.call(this,target,fb);
          };
          for (const op of ["enable","disable"]) {
            const original = proto[op];
            proto[op] = function(cap) {
              if (cap===this.SCISSOR_TEST) {
                if (op==="enable") clipped.add(this);
                else clipped.delete(this);
              }
              return original.call(this,cap);
            };
          }
          const draw = proto.drawArrays;
          proto.drawArrays = function(...args) {
            if (work && "draws" in work) {
              if (offscreen.has(this)) work.tileDraws = (work.tileDraws ?? 0) + 1;
              else if (clipped.has(this)) work.draws++;
              else work.presentations = (work.presentations ?? 0)+1;
            }
            return draw.apply(this,args);
          };
          proto.blitFramebuffer = function (...args) {
            blits++;
            // The final screen blit flips Y. Only count restores into the working texture.
            if (work && "restoredPixels" in work && args[5] < args[7]) {
              work.restoredPixels += (args[2]-args[0]) * (args[3]-args[1]);
            }
            return blit.apply(this, args);
          };
        } else {
          count(GPUDevice.prototype, "createRenderPipelineAsync", "compiles");
          count(GPUQueue.prototype, "writeBuffer", "writes");
          count(GPUQueue.prototype, "copyExternalImageToTexture", "uploads");
          count(GPUDevice.prototype, "createTexture", "definitions");
          count(GPURenderPassEncoder.prototype, "draw", "draws");
          count(GPUCommandEncoder.prototype, "beginRenderPass", "filters",
            pass => pass.colorAttachments[0].loadOp === "clear");
        }
        // Measure immutable backing allocations independently from the
        // number of levels that happen to be filtered in a particular draw.
        let allocations;
        const owner = gl ? WebGL2RenderingContext.prototype : GPUDevice.prototype;
        const allocate = gl ? "texStorage2D" : "createTexture";
        const create = owner[allocate];
        owner[allocate] = function(...args) {
          if (allocations) allocations.push(gl ? args[1] : args[0].mipLevelCount);
          if (gl && work?.storage) work.storage.push(args.slice(1));
          return create.apply(this, args);
        };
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
          let strength = .5, key = 0, visible = true, pair = false, dark = false, resolve, reject, frame = 0;
          if (trace) trace.frame = () => (cached ? "cached" : "reference")+" frame "+frame;
          let top = 1, clip, foreground, overlay, revision, lost, fault, increased = false;
          const presented = [];
          const layers = [
            {target:first, enabled:() => visible, present:state => presented[0] = state.contrast,
              material:() => ({radius:26,strength,clip,foreground,
              foregroundKey:cached ? revision : undefined})},
            {target:second, enabled:() => pair, present:state => presented[1] = state.contrast,
              material:() => ({radius:16,strength:top,foreground:overlay,
              foregroundKey:cached ? revision : undefined})},
          ];
          // Compare every optimized frame and page restore with a fresh
          // draw through the unrestricted shader.
          const surface = mountSurface({art, canvas, shader:loadShader,preferStandalone:cached,
            layers, opaque:() => opaque,
            increaseContrast:() => increased,
            appearance:() => dark ? "dark" : "light",
            backdropKey:cached ? () => {
              if (fault === "key") throw Error("Private key");
              return fault ?? key;
            } : undefined,
            paintBackdrop(el, dark) {
              if (work) work.paints++;
              const ctx = el.getContext("2d");
              ctx.fillStyle = dark ? "#241643" : "#4b90ce";
              ctx.fillRect(0,0,el.width,el.height);
              if (fault) ctx.drawImage(fault,0,0);
              ctx.fillStyle = key ? "#ffffff" : "#ffb82f";
              for (let i=0;i<el.width;i+=17) ctx.fillRect(i,0,6,el.height);
              if (!layers.length) {
                // Distinct end rows catch a shared flip, half-pixel shift
                // or stale mip even if both rendering paths agree.
                ctx.fillStyle = "#ff2255";
                ctx.fillRect(0,0,el.width,1);
                ctx.fillStyle = "#00eeaa";
                ctx.fillRect(0,el.height-1,el.width,1);
              }
            },
            onState(state) {
              if (state.reason === "backdrop-lost" || state.reason === "backdrop-error") { lost = state; return; }
              if (state.reason) reject(new Error(backend+" "+(cached?"cached":"reference")+
                " frame "+frame+" ("+state.reason+") "+state.detail+(trace?.first ? " "+trace.first : "")));
              if (!state.backend) return;
              if (state.backend !== backend) return reject(new Error(state.mode));
              const ready = measure && performance.now();
              read.canvas.width = canvas.width;
              read.canvas.height = canvas.height;
              read.drawImage(canvas,0,0);
              const copied = measure && performance.now();
              const pixels = read.getImageData(0,0,canvas.width,canvas.height).data;
              trace?.check(canvas.getContext("webgl2"),"after canvas readback");
              if (trace?.first) return reject(new Error(trace.first));
              resolve(pixels,ready,copied);
            },
          });
          const sample = () => new Promise((ok, fail) => {
            resolve = ok; reject = fail;
            surface.invalidate();
          });
          function checkBare(pixels,markers = false) {
            // Two paths may agree on a stale frame. Compare directly to
            // the source even if no layer is currently drawing the glass.
            const source = art.getContext("2d").getImageData(0,0,art.width,art.height).data;
            if ((markers && (source[0] !== 255 || source[1] !== 34 || source.at(-4) !== 0 || source.at(-3) !== 238)) ||
                source.length !== pixels.length || source.some((v,i) => v !== pixels[i]))
              throw Error(backend + " presentation changed the bare backdrop at frame " + (frame-1));
          }
          async function draw() {
            const pixels = await sample();
            if (!cached) reference.push(pixels);
            else if (pixels.length !== reference[frame].length || pixels.some((v,i) => v !== reference[frame][i])) {
              errors.push(frame);
            }
            frame++;
            return pixels;
          }
          // Model a canvas transfer leaving one side of the blit bound to
          // the snapshot. Exercise real GL bindings and pixels, without
          // mocking getError or relying on the driver's intermittent fault.
          async function disturbUpload(source, binding, expected) {
            const frames = [...live].filter(([,type]) => type === "Framebuffer");
            // With no overlaps the direct path can present without a
            // framebuffer. Attach the uploaded snapshot just for this fault.
            const inject = source === art;
            if (frames.length !== (inject ? 0 : 1)) throw Error("Unexpected snapshot framebuffer count");
            const upload = owner.texSubImage2D;
            let disturbed = 0, context, snapshot = frames[0]?.[0];
            owner.texSubImage2D = function(...args) {
              upload.apply(this,args);
              if (args.at(-1) === source) {
                context = this;
                if (inject) snapshot = this.createFramebuffer();
                this.bindFramebuffer(this[binding],snapshot);
                if (inject) this.framebufferTexture2D(this[binding],this.COLOR_ATTACHMENT0,
                  this.TEXTURE_2D,this.getParameter(this.TEXTURE_BINDING_2D),0);
                disturbed++;
              }
            };
            let pixels;
            try {
              pixels = await sample();
              if (disturbed !== 1 || !live.has(snapshot))
                throw Error("Expected one transfer and no snapshot replacement on "+binding);
            } finally {
              owner.texSubImage2D = upload;
              if (inject) context?.deleteFramebuffer(snapshot);
            }
            if (pixels.length !== expected.length || pixels.some((v,i) => v !== expected[i]))
              throw Error("Incorrect pixels after restoring "+binding);
          }
          // Prime the reference at full depth. The keyed surface starts
          // at Clear and grows one level at a time on the same artwork.
          if (!cached) { strength = 1; await sample(); }
          allocations = [];
          work = {paints:0,uploads:0};
          for (const value of [0,.05,.2,.5,1]) { strength = value; await draw(); }
          const growth = {...work, levels:allocations};
          allocations = undefined;
          const values = [0,.25,.5,.75,1,0,.5,1];
          work = {paints:0,uploads:0,filters:0,restoredPixels:0};
          for (const value of values) { strength = value; await draw(); }
          const {restoredPixels, ...sweep} = work;
          const fullRestorePixels = values.length * canvas.width * canvas.height;
          work = null;
          first.style.left = "249px"; await draw();
          key++; await draw();
          if (cached && gl) {
            key--;
            await disturbUpload(art,"DRAW_FRAMEBUFFER",reference[frame-2]);
            key++;
          }
          dark = true; await draw();
          art.style.width = "419px"; await draw();
          pair = true; await draw();
          // Place the first lens beyond the second lens's sampling footprint.
          // Both can now share a single immutable backdrop.
          if (cached) {
            first.style.left = "295px";
            const standard = await sample();
            work = {paints:0, uploads:0};
            for (const value of [true,false]) {
              increased = value;
              const pixels = await sample();
              if (presented[0] !== value || presented[1] !== value || work.paints || work.uploads) {
                throw new Error(backend + " incorrect contrast state or redundant artwork " +
                  JSON.stringify({value, presented, work}));
              }
              for (const right of [false,true]) {
                const changed = pixels.some((v,i) => v !== standard[i] &&
                  ((i >> 2) % canvas.width >= canvas.width / 2) === right);
                if (changed !== value) throw new Error(backend + " failed to switch or restore both lenses");
              }
            }
            work = null;
            first.style.left = "249px";
          }
          second.style.left = "270px"; await draw();
          pair = false; await draw();
          visible = false; checkBare(await draw());
          visible = true; await draw();
          key = undefined; await draw();
          key = 0; await draw();

          // A steady drag grows the sample footprint even at a fixed finish.
          // Start warm, cross a filter boundary, then reverse on the same art.
          const drag = work = {paints:0,uploads:0,filters:0};
          for (let i = 1; i <= 8; i++) {
            first.style.left = (249 - i * 4) + "px";
            await draw();
          }
          work = null;
          first.style.left = "181px"; await draw();
          first.style.left = "249px"; await draw();

          // A smaller, more heavily blurred lens can reuse the shallow
          // levels of a wider one. Change the art to force a cold start.
          key++;
          first.style.left = "0px";
          first.style.width = "419px";
          strength = .5;
          await draw();
          first.style.left = "249px";
          first.style.width = "110px";
          strength = 1;
          const deeper = work = {paints:0,uploads:0,filters:0};
          await draw();
          work = null;

          // The first move after painting a new pair must already be able
          // to sample the stationary panel, with no second warmup.
          first.style.cssText += ";left:63px;width:289px;height:105px;top:22px";
          second.style.left = "150px";
          pair = true;
          strength = .5;
          await draw();
          const overlap = work = {paints:0,uploads:0,draws:0};
          for (const [x,value] of [[152,0],[161,.25],[172,.5],[179,.75],[184,1],[180,.5],[162,0],[150,1]]) {
            second.style.left = x+"px";
            top = value;
            await draw();
          }
          work = null;
          // A scissor is independent of the shader parameters. Mutating a
          // lower canvas in place must also be visible to the lens above it.
          clip = {x:63,y:22,width:148,height:105};
          await draw(); await draw(); await draw();
          clip.width = 210;
          await draw(); await draw(); await draw();
          strength = 0;
          await draw(); await draw(); await draw();
          // WebGL compiles the artwork program on the first foreground.
          // Only the image textures must disappear before teardown.
          const withoutArt = textures();
          foreground = document.createElement("canvas");
          const ink = foreground.getContext("2d");
          for (const color of ["red","lime","blue"]) {
            ink.fillStyle = color;
            ink.fillRect(0,0,foreground.width,foreground.height);
            await draw();
            if (cached && gl && color === "lime") {
              ink.fillStyle = "red";
              ink.fillRect(0,0,foreground.width,foreground.height);
              await disturbUpload(foreground,"READ_FRAMEBUFFER",reference[frame-2]);
            }
          }
          // Each control has its own artwork, even with the same revision.
          // The upper lens must still refract the lower artwork as it moves.
          revision = 0;
          overlay = document.createElement("canvas");
          const symbol = overlay.getContext("2d");
          symbol.fillStyle = "white";
          symbol.fillRect(110,40,80,70);
          await draw(); await draw();
          const artwork = work = {uploads:0,paints:0,draws:0,filters:0};
          for (const x of [155,166,177,186,179,161,148,150]) {
            second.style.left = x+"px";
            await draw();
          }
          work = null;
          // Resizing the backdrop invalidates the stored composition,
          // but neither layer's local coordinates or symbols changed.
          const resize = work = {paints:0,uploads:0,writes:0};
          for (const width of [420,421,422,423,422,421,420,419]) {
            art.style.width = width+"px";
            await draw();
          }
          work = null;
          // Change both backing dimensions while keeping the two drawing
          // sources, their revision and the overlap intact. Use the fresh
          // renderer for both references, including the first portrait paint.
          function orient(portrait) {
            art.style.width = portrait ? "157px" : "419px";
            art.style.height = portrait ? "419px" : "157px";
            first.style.left = portrait ? "8px" : "63px";
            second.style.left = portrait ? "34px" : "150px";
            clip.x = portrait ? 8 : 63;
            surface.invalidate();
          }
          orient(true); await draw();
          const portrait = cached && window.frameBudget?.(live,"portrait");
          orient(false); await draw();
          if (cached) {
            const landscape = window.frameBudget?.(live,"landscape");
            // Keep both keyed images and the lower composition live. Alternate
            // a zero-sized panel with a forced solid finish on the same device.
            const expected = reference[frame-1];
            const active = live.size;
            if (measure) await measure("active",live);
            const restoreTimes = measure ? [] : null;
            const tick = () => new Promise(requestAnimationFrame);
            const singlePixel = el => el.width === 1 && el.height === 1;
            const restored = (phase, target = expected, check = landscape) => new Promise((ok,fail) => {
              const start = performance.now();
              const timeout = setTimeout(() => fail(new Error(backend + " did not resume after " + phase +
                " (" + (window.pendingSetup?.() || "waiting for first frame") + ")")), deadlineMs);
              resolve = (pixels,ready,copied) => {
                // Synchronous canvas readback can block the timeout itself.
                // Record late frames before checking their pixels and finish
                // collecting the memory samples before failing the run.
                const end = performance.now(), elapsed = end - start;
                if (elapsed > deadlineMs) lateRestores.push(phase + " (" + Math.round(elapsed) + " ms)");
                restoreTimes?.push({phase,start,ready,copied,end,late:elapsed > deadlineMs,...window.setupTimes});
                clearTimeout(timeout);
                if (canvas.hidden || live.size !== active || pixels.length !== target.length ||
                    pixels.some((v,j) => v !== target[j])) return fail(new Error(backend + " stale first frame after " + phase));
                ok();
              };
              reject = fail;
            }).then(() => check?.(phase));
            for (let i = 0; i < cycles; i++) {
              work = {paints:0,uploads:0,compiles:0};
              orient(true);
              await restored("portrait " + i, reference[frame-2], portrait);
              orient(false);
              await restored("landscape " + i);
              if (work.paints !== 2 || work.uploads !== 2 || work.compiles) {
                throw Error(backend + " redundant artwork or setup on rotation " + JSON.stringify(work));
              }
              rotations++;
            }
            if (measure) await measure("rotated",live,restoreTimes.splice(0));
            for (let i = 0; i < cycles; i++) {
              work = {compiles:0,draws:0,uploads:0};
              opaque = i % 2 === 0;
              if (!opaque) art.style.width = "0px";
              surface.invalidate();
              await tick(); await tick();
              if (!canvas.hidden || hasFrameData() || work.draws || work.presentations || work.uploads) {
                throw new Error(backend + " kept " + [...live.values()].join(", ") + " or drew while hidden");
              }
              const backdropPixels = opaque ? expected.length / 4 : 1;
              if (!singlePixel(canvas) || art.width * art.height !== backdropPixels) {
                throw new Error(backend + " wrong backing stores while " + (opaque ? "opaque" : "collapsed"));
              }
              opaque = false;
              art.style.width = "419px";
              surface.invalidate();
              await restored((i % 2 === 0 ? "opaque" : "collapse") + " cycle " + (i+1));
              if (work.compiles) throw new Error(backend + " recompiled on resume " + i);
              resumes++;
            }
            if (measure) await measure("panel-restored",live,restoreTimes.splice(0));
            // Headless documents stay visible. Simulate the visibility signal
            // and keep rAF running so unwanted work cannot hide behind throttling.
            function visibility(hidden) {
              if (hidden) Object.defineProperty(document,"hidden",{value:true,configurable:true});
              else delete document.hidden;
              document.dispatchEvent(new Event("visibilitychange"));
            }
            for (let i = 0; i < cycles; i++) {
              work = {paints:0,compiles:0,draws:0,uploads:0,writes:0};
              surface.invalidate();
              const tabFirst = i % 2 === 0;
              if (tabFirst) visibility(true);
              else {
                canvas.hidden = true;
                surface.setSuspended(true);
              }
              if (!canvas.hidden || !singlePixel(canvas) || !singlePixel(art) || hasFrameData()) {
                throw Error(backend + " retained hidden frame data " + i);
              }
              if (measure && i === cycles-1) await measure("suspended",live);
              // Clearing either pause alone must not wake the other.
              if (tabFirst) {
                surface.setSuspended(true);
                visibility(false);
              } else {
                visibility(true);
                surface.setSuspended(false);
              }
              surface.invalidate();
              await tick();
              if (Object.values(work).some(Boolean)) throw Error(backend + " resumed too early " + i);
              if (tabFirst) surface.setSuspended(false);
              else visibility(false);
              await restored("tab restore " + (i+1));
              if (work.compiles || work.paints !== 1) throw Error(backend + " repeated setup or paint " + i);
              tabRestores++;
            }
            if (measure) await measure("tab-restored",live,restoreTimes.splice(0));
            // A page entering the back/forward cache must free pipelines
            // as well as images. Queue work immediately before and during
            // suspension and keep the artwork key unchanged on return.
            for (let i = 0; i < cycles; i++) {
              work = {paints:0,uploads:0,draws:0};
              surface.invalidate();
              window.dispatchEvent(new PageTransitionEvent("pagehide", {persisted:true}));
              document.dispatchEvent(new Event("freeze"));
              if (i%2) document.dispatchEvent(new Event("resume"));
              else window.dispatchEvent(new PageTransitionEvent("pageshow", {persisted:true}));
              surface.invalidate();
              await tick();
              if (!canvas.hidden || !singlePixel(canvas) || !singlePixel(art) || live.size ||
                  Object.values(work).some(Boolean)) throw new Error(backend + " retained work on pagehide " + i);
              if (i%2) window.dispatchEvent(new PageTransitionEvent("pageshow", {persisted:true}));
              else document.dispatchEvent(new Event("resume"));
              await restored("page restore " + (i+1));
              pageRestores++;
            }
            // Let the final ResizeObserver callback run, then check quiescence.
            await tick(); await tick();
            work = {compiles:0,draws:0,uploads:0,paints:0,writes:0};
            for (let i=0; i<6; i++) await tick();
            if (Object.values(work).some(Boolean)) throw new Error(backend + " kept working after settling");
            work = null;
            if (measure) await measure("page-restored",live,restoreTimes.splice(0));
          }
          ink.fillStyle = "orange";
          ink.fillRect(0,0,foreground.width,foreground.height);
          revision++;
          await draw(); await draw(); await draw();
          // Replacing a source or resizing it in place invalidates the
          // lower composition even when the key is unchanged.
          [foreground,overlay] = [overlay,foreground];
          await draw(); await draw(); await draw();
          foreground.width = 168;
          symbol.fillStyle = "lime";
          symbol.fillRect(0,0,140,90);
          await draw(); await draw(); await draw();
          overlay = undefined;
          await draw();
          revision = undefined;
          symbol.clearRect(0,0,168,90);
          await draw();
          foreground = clip = undefined;
          await draw(); await draw();
          if (textures() !== withoutArt) throw new Error(backend + " retained removed artwork");

          // A symbol used twice has one source and two different transforms.
          // Its red upper half catches a vertically inverted screen pass,
          // even when both the fresh and cached paths have the same bug.
          foreground = overlay = symbol.canvas;
          revision = 1;
          key++;
          symbol.fillStyle = "red";
          symbol.fillRect(0,0,foreground.width,foreground.height/2);
          work = {paints:0,uploads:0};
          const shared = await draw();
          const at = 4 * (canvas.width * 50 + 205);
          if (shared[at] !== 255 || shared[at+1] || shared[at+2]) throw Error(backend + " flipped symbol");
          const sharedUploads = work.uploads;
          if (cached && (textures() !== withoutArt + 1 || sharedUploads !== 2)) {
            throw Error(backend + " duplicated the shared symbol or backdrop");
          }
          work = null;
          symbol.fillStyle = "blue";
          symbol.fillRect(0,0,foreground.width,foreground.height);
          revision++;
          await draw();
          foreground = undefined;
          await draw();
          if (textures() !== withoutArt + 1) throw Error(backend + " lost a visible symbol");
          overlay = undefined;
          await draw();
          if (textures() !== withoutArt) throw Error(backend + " retained the last shared symbol");
          // Two unkeyed lenses can share a *single frame* of the same
          // animated canvas. Compare to independent canvases with identical
          // pixels, including a resize and changes on every frame.
          revision = undefined;
          foreground = symbol.canvas;
          overlay = cached ? foreground : document.createElement("canvas");
          const stream = work = {paints:0, uploads:0, definitions:0};
          for (let i = 0; i < 8; i++) {
            if (i === 4) foreground.width += 1;
            symbol.fillStyle = i % 2 ? "#f75317" : "#216acc";
            symbol.fillRect(0,0,foreground.width,foreground.height);
            if (!cached) {
              overlay.width = foreground.width;
              overlay.height = foreground.height;
              overlay.getContext("2d").drawImage(foreground,0,0);
            }
            await draw();
            if (cached && textures() !== withoutArt + 1) throw Error(backend + " duplicated live artwork");
          }
          work = null;
          foreground = overlay = undefined;
          await draw();
          if (textures() !== withoutArt) throw Error(backend + " retained live artwork");
          layers.reverse(); await draw(); await draw(); await draw();
          key++; await draw(); await draw(); await draw();
          pair = false; await draw();
          // The cached source must include every lower write, even when
          // the upper lens moves beyond its original filter footprint.
          const third = host.appendChild(document.createElement("div"));
          third.style.cssText = "position:fixed;left:34px;top:58px;width:68px;height:44px";
          layers.push({target:third, material:() => ({radius:19,strength:top})});
          second.style.left = "86px";
          pair = true;
          top = 0;
          await draw(); await draw(); await draw();
          third.style.left = "312px"; top = 1;
          await draw(); await draw();
          // Change paint order while keeping the upper lens, number
          // of underlying lenses and backdrop identity unchanged.
          [layers[0],layers[1]] = [layers[1],layers[0]];
          await draw(); await draw(); await draw();
          first.style.left = "57.5px";
          await draw(); await draw(); await draw();
          art.style.width = "383px"; await draw();
          dark = false; await draw();
          if (cached) {
            // Simulate loss of the source canvas while the GPU is healthy.
            // Keep the same artwork key so a stale cache cannot hide a lost paint.
            work = {paints:0,uploads:0,filters:0,draws:0};
            surface.invalidate();
            art.dispatchEvent(new Event("contextlost"));
            art.getContext("2d").clearRect(0,0,art.width,art.height);
            for (let i=0;i<3;i++) {
              surface.invalidate();
              await new Promise(requestAnimationFrame);
            }
            if (!canvas.hidden || hasFrameData() || !lost || lost.backend || lost.available || Object.values(work).some(Boolean)) {
              throw new Error(backend + " submitted work or left glass visible without a backdrop");
            }
            const pixels = await new Promise((ok,fail) => {
              const timeout = setTimeout(() => fail(new Error("Missing redraw after source restoration")),5000);
              resolve = value => { clearTimeout(timeout); ok(value); };
              reject = fail;
              art.dispatchEvent(new Event("contextrestored"));
            });
            const expected = reference[frame-1];
            if (canvas.hidden || work.paints !== 1 || !work.uploads || pixels.length !== expected.length ||
                pixels.some((v,i) => v !== expected[i])) throw new Error(backend + " stale frame after backdrop loss");
            // The host can retire an image between a frame request and paint.
            // Recover the original key without rebuilding the device.
            const closed = await createImageBitmap(art);
            closed.close();
            for (fault of [closed,"key"]) {
              lost = undefined;
              work = {paints:0,uploads:0,draws:0,compiles:0};
              surface.invalidate();
              await new Promise(requestAnimationFrame);
              if (!canvas.hidden || art.width !== 1 || canvas.width !== 1 || hasFrameData() ||
                  lost?.reason !== "backdrop-error" || lost.backend || lost.available || lost.canRetry ||
                  lost.detail.includes("Private") || work.uploads || work.draws || work.paints !== (fault === closed ? 1 : 0))
                throw Error(backend + " retained a failed backdrop");
              fault = undefined;
              const recovered = await sample();
              if (canvas.hidden || !work.uploads || work.compiles || recovered.length !== expected.length ||
                  recovered.some((v,i) => v !== expected[i])) throw Error(backend + " failed to recover the original key");
            }
            work = null;
          }
          key = undefined; await draw();
          layers.length = 0;
          allocations = [];
          checkBare(await draw(),true);
          const bare = {textures:textures(), levels:allocations};
          allocations = undefined;
          if ([...live.values()].includes("Buffer")) throw Error(backend + " retained uniforms without layers");
          // Grow a retained composite immediately after its first paint.
          art.style.width = "407px";
          key = 1;
          top = 0;
          layers.push(
            {target:first, material:() => ({radius:26,strength:0})},
            {target:second, material:() => ({radius:16,strength:top})},
          );
          await draw();
          work = {paints:0,uploads:0,draws:0,filters:0};
          top = 1; await draw();
          // WebGPU submits a draw per mip. WebGL generates them internally.
          const panels = gl ? work.draws : work.draws - work.filters;
          if (cached && (work.paints || work.uploads || panels !== 1 || (gl && work.presentations !== 1) ||
              work.filters !== (gl ? 1 : 4))) {
            throw new Error(backend + " unexpected work growing a cached panel " + JSON.stringify(work));
          }
          work = null;
          key++; await draw();

          // Scrub a lens over a stationary fade, then a live hard edge.
          // Both should keep the artwork even though the glass changes.
          const viewport = host.appendChild(document.createElement("div"));
          viewport.style.cssText = "position:fixed;width:160px;height:60px;overflow:hidden";
          viewport.innerHTML = '<div style="width:600px;height:300px"></div>';
          viewport.scrollTop = 32;
          const settings = {style:"soft"};
          const edge = scrollEdgeLayer(first,viewport,{edge:"start",profile:() => settings});
          layers[0] = edge;
          const edges = {paints:0,uploads:0};
          for (const style of ["soft","hard"]) {
            settings.style = style;
            top = 1; await draw();
            work = edges;
            for (const value of [0,.25,.5,1]) { top = value; await draw(); }
            work = null;
          }
          // Every change below must match a new base plus fresh edge paints.
          settings.style = "soft"; await draw();
          viewport.scrollTop = 12; await draw();
          settings.strength = 1; await draw();
          first.style.top = "23.5px"; await draw();
          layers.unshift(scrollEdgeLayer(third,viewport,{edge:"end",axis:"horizontal"}));
          await draw();
          viewport.dir = "rtl"; await draw();
          settings.opaque = true; await draw();
          settings.style = "hidden"; await draw();
          layers.shift(); await draw();
          // An arbitrary hook has no cache contract. It can paint new
          // pixels on each call and must always start with clean artwork.
          let color = "blue";
          edge.backdrop = el => {
            const ctx = el.getContext("2d");
            ctx.fillStyle = color;
            ctx.fillRect(10,10,24,24);
          };
          await draw();
          color = "rgba(255,0,0,.5)"; await draw();
          layers.shift(); await draw();
          surface.destroy();
          if (live.size) throw new Error(backend + " leaked " + live.size + " GPU resources");
          if (measure && cached) await measure("destroyed",live);
          host.remove();
          return {growth,sweep,drag,deeper,overlap,artwork,edges,resize,restoredPixels,fullRestorePixels,sharedUploads,stream,bare};
        }
        const fresh = await run(false), cached = await run(true);
        if (lateRestores.length) throw Error(backend + " exceeded " + deadlineMs + " ms on " + lateRestores.join(", "));
        if (gl) {
          // Reusing the stock source must never authorize different bytes.
          const {openWebGLRenderer} = await import(new URL("./webgl.mjs",new URL(src,location.href)));
          const changed = await openWebGLRenderer(document.createElement("canvas"), await loadShader() + "\n");
          if (changed.reason !== "webgl-source") throw Error("Accepted a changed shader after WebGL restore");

          // Independently compare the lower canvas to the actual snapshot.
          // A fresh-vs-cached comparison alone can miss a shared row flip,
          // stale edge texels or loss of alpha on a host-supplied context.
          for (const alpha of [false,true]) {
            const canvas = document.createElement("canvas");
            const ctx = canvas.getContext("webgl2",{alpha,antialias:false});
            const {renderer} = await openWebGLRenderer(canvas,loadShader,undefined,false,ctx);
            const source = document.createElement("canvas"), image = document.createElement("canvas");
            const w = source.width = image.width = 259, h = source.height = image.height = 131;
            source.getContext("2d").clearRect(0,0,w,h);
            const ink = image.getContext("2d");
            const gradient = ink.createLinearGradient(0,0,w,h);
            gradient.addColorStop(0,"#ff000040");
            gradient.addColorStop(1,"#0000ffc0");
            ink.fillStyle = gradient;
            ink.fillRect(0,0,w,h);
            const lower = {x:0,y:0,width:w,height:h,radius:8,foreground:image,foregroundOnly:true,foregroundKey:1};
            const upper = {x:75,y:43,width:130,height:56,radius:20};
            const read = () => {
              const pixels = new Uint8Array(w*h*4);
              ctx.readPixels(0,0,w,h,ctx.RGBA,ctx.UNSIGNED_BYTE,pixels);
              return pixels;
            };
            renderer.draw(source,[lower]);
            const expected = read(), single = textures();
            if ([...live.values()].includes("Buffer")) throw Error("Ink alone allocated glass uniforms");
            if (expected[0] === expected.at(-4) || (expected[3] < 255) !== alpha)
              throw Error("Missing edge or alpha contrast in the tile fixture");
            work = {draws:0,storage:[],ranges:0,writes:0};
            renderer.draw(source,[lower,upper],1);
            const alignment = ctx.getParameter(ctx.UNIFORM_BUFFER_OFFSET_ALIGNMENT);
            const strideBytes = Math.ceil(28*4/alignment)*alignment;
            if (work.ranges !== 1 || work.writes !== 1 ||
                ctx.getBufferParameter(ctx.UNIFORM_BUFFER,ctx.BUFFER_SIZE) !== strideBytes)
              throw Error("Expected one glass uniform slot for an ink rail and thumb");
            const frames = [...live].filter(([,type]) => type === "Framebuffer");
            if (frames.length !== 1 || textures() !== single + 1 || work.tileDraws !== 6)
              throw Error("Expected six bounded copies through one reusable texture");
            const storage = work.storage.filter(([levels,format,w,h]) =>
              levels === 1 && format === (alpha ? ctx.RGBA8 : ctx.RGB8) && w === 128 && h === 128);
            if (storage.length !== 1) throw Error("Unexpected copy tile storage");
            work = null;
            ctx.bindFramebuffer(ctx.READ_FRAMEBUFFER,frames[0][0]);
            const actual = read();
            ctx.bindFramebuffer(ctx.READ_FRAMEBUFFER,null);
            if (ctx.getError()) throw Error("Failed to read tiled snapshot");
            const stride = w * 4;
            for (let y = 0; y < h; y++) {
              const row = actual.subarray(y*stride,(y+1)*stride);
              const start = (h-1-y)*stride;
              if (row.some((v,i) => v !== expected[start+i]))
                throw Error("Incorrect snapshot at row "+y+", alpha="+alpha);
            }
            // Reusing the rail must advance the material cursor by zero.
            // Compare a moved thumb to an unkeyed redraw at the same point.
            const moved = {...upper,x:upper.x+9};
            work = {draws:0,ranges:0,writes:0};
            renderer.draw(source,[lower,moved],1);
            if (work.draws !== 1 || work.tileDraws || work.ranges || work.writes !== 1)
              throw Error("Rebound or recopied a stationary rail");
            work = null;
            const cached = read();
            renderer.draw(source,[lower,moved]);
            if (read().some((v,i) => v !== cached[i])) throw Error("Stale thumb after rail reuse");

            // Paint identical ink directly on the lower panel and then as
            // a separate rail. Either way, copy the covered pixels once.
            const panel = {...lower,foregroundOnly:false};
            renderer.draw(source,[panel,upper]);
            const combined = read();
            work = {draws:0,writes:0};
            renderer.draw(source,[{...panel,foreground:undefined},lower,upper]);
            if (work.tileDraws !== 6 || work.writes || read().some((v,i) => v !== combined[i]))
              throw Error("Split rail changed the output or repeated covered work");
            work = null;
            renderer.draw(source,[lower]);
            if (textures() !== single) throw Error("Retained a copy tile without overlap");
            renderer.destroy();
            if (live.size) throw Error("Leaked tile fixture resources");
          }
          if (blits) throw Error("Unexpected framebuffer blit on a direct WebGL surface");
          // A cold plate and a revised symbol should upload before drawing.
          // Live ink between two keyed layers still uses the scratch texture.
          // Exercise the direct overlay and the retry after a rejected copy.
          for (const retry of [false,true]) {
            const canvas = document.createElement("canvas");
            const ctx = canvas.getContext("webgl2",{alpha:true,antialias:false});
            const {renderer} = await openWebGLRenderer(canvas,loadShader,undefined,true,ctx,false,{lowMemory:retry});
            const w = 160, h = 80;
            function paint(el,color) {
              const ink = el.getContext("2d");
              ink.fillStyle = color;
              ink.fillRect(0,0,w,h);
              return el;
            }
            function image(id,color) {
              const el = document.createElement("canvas");
              el.id = id; el.width = w; el.height = h;
              return paint(el,color);
            }
            const source = image("source","navy"), plate = image("plate","orange");
            const symbol = image("symbol","lime"), stream = image("stream","red"), badge = image("badge","blue");
            const rail = (x,foreground,foregroundKey) =>
              ({x,y:30,width:20,height:20,radius:0,foregroundOnly:true,foreground,foregroundKey});
            const layers = [
              {x:4,y:4,width:152,height:72,radius:12,foreground:plate,foregroundKey:1},
              {x:10,y:12,width:140,height:56,radius:18},
              rail(20,symbol,1),rail(50,stream),rail(80,badge,1),rail(110,symbol,1),
            ];
            const read = () => {
              const pixels = new Uint8Array(w*h*4);
              ctx.readPixels(0,0,w,h,ctx.RGBA,ctx.UNSIGNED_BYTE,pixels);
              if (ctx.getError()) throw Error("Cannot read keyed overlay");
              return pixels;
            };
            let draws = 0, uploads = [], rejected = false;
            const draw = ctx.drawArrays;
            ctx.drawArrays = function(...args) {
              draws++;
              return draw.apply(this,args);
            };
            for (const name of ["texImage2D","texSubImage2D"]) {
              const transfer = ctx[name];
              ctx[name] = function(...args) {
                uploads.push(args.at(-1).id+"@"+draws);
                return transfer.apply(this,args);
              };
            }
            if (retry) {
              // Inject only after the real canvas-to-snapshot copy. Preserve
              // any earlier error and let WebGL replay on its full overlay.
              let flipped = false;
              const blit = ctx.blitFramebuffer, error = ctx.getError;
              ctx.blitFramebuffer = function(...args) {
                const result = blit.apply(this,args);
                if (args[1]>args[3]) flipped = true;
                return result;
              };
              ctx.getError = function() {
                const code = error.call(this);
                if (code!==this.NO_ERROR || !flipped || rejected) return code;
                rejected = true;
                return this.INVALID_OPERATION;
              };
            }
            renderer.draw(source,layers,1);
            if (rejected!==retry) throw Error("Did not exercise the requested WebGL copy path");
            if (!retry && uploads.sort().join()!=="badge@0,plate@0,source@0,stream@4,symbol@0")
              throw Error("Cold artwork uploads and preceding draw counts "+uploads);
            const cold = read();
            paint(symbol,"magenta");
            layers[2].foregroundKey = layers[5].foregroundKey = 2;
            paint(stream,"cyan");
            draws = 0; uploads = [];
            renderer.draw(source,layers,1);
            if (uploads.join()!=="symbol@0,stream@2" || draws!==5)
              throw Error("Unexpected work over retained plate "+JSON.stringify({uploads,draws}));
            const revised = read();
            if (!revised.some((v,i)=>v!==cold[i])) throw Error("Missing foreground edits");
            // Compare both states against a full repaint with no cache keys.
            const uncached = layers.map(layer=>({...layer,foregroundKey:undefined}));
            renderer.draw(source,uncached);
            if (read().some((v,i)=>v!==revised[i])) throw Error("Stale ink over retained plate, retry="+retry);
            paint(symbol,"lime");
            paint(stream,"red");
            renderer.draw(source,uncached);
            if (read().some((v,i)=>v!==cold[i])) throw Error("Incorrect initial artwork, retry="+retry);
            // A clear tab reads the rail directly. Only the neighbouring
            // field needs filtered pixels. Move it into sampling range
            // after the first draw to catch stale retained levels.
            const bar = {x:5,y:10,width:60,height:50,radius:10,strength:.5,foreground:plate,foregroundKey:1};
            const tab = {...bar,x:8,width:20,strength:0,foreground:undefined};
            const field = {...tab,x:134,strength:.5};
            const row = [bar,tab,field];
            work = {filters:0};
            renderer.draw(source,row,2);
            if (work.filters !== 1) throw Error("Refiltered a distant field");
            field.x = 67;
            renderer.draw(source,row,2);
            const moved = read();
            work = {filters:0};
            renderer.draw(source,row);
            if (work.filters !== 2 || read().some((v,i)=>v!==moved[i]))
              throw Error("Stale blur beside a glass rail");
            // A following lens needs the new rail and tab. Moving the
            // distant field ahead of the tab must give the same pixels.
            const tip = {...field,x:12};
            for (const x of [134,72]) {
              field.x = x;
              renderer.draw(source,[bar,field,tab,tip]);
              const expected = read();
              work = {filters:0};
              renderer.draw(source,[bar,tab,field,tip]);
              if (read().some((v,i)=>v!==expected[i])) throw Error("Stale intermediate glass");
              if (work.filters !== (x===134 ? 2 : 3)) throw Error("Intermediate filters "+work.filters+" at "+x);
            }
            work = null;
            renderer.destroy();
            if (live.size) throw Error("Leaked keyed overlay resources");
          }
        }
        if (!reference[0].some((v,i) => v !== reference[4][i])) throw new Error("Clear and Frosted were identical");
        return {frames:reference.length,errors,resumes,tabRestores,pageRestores,rotations,growth:cached.growth,baseline:fresh.sweep,reused:cached.sweep,
          drag:{baseline:fresh.drag,reused:cached.drag},
          deeper:{baseline:fresh.deeper,reused:cached.deeper},
          overlap:{baseline:fresh.overlap,reused:cached.overlap},
          artwork:{baseline:fresh.artwork,reused:cached.artwork},
          edges:{baseline:fresh.edges,reused:cached.edges},
          sharedUploads:{live:fresh.sharedUploads,keyed:cached.sharedUploads},
          stream:{independent:fresh.stream, shared:cached.stream},
          bare:cached.bare,
          resize:{baseline:fresh.resize,reused:cached.resize},
          ...(gl ? {restoredPixels:cached.restoredPixels, fullRestorePixels:cached.fullRestorePixels} : {})};
      }, {backend, src, cycles});
      assert.equal(result.resumes, cycles);
      assert.equal(result.tabRestores, cycles);
      assert.equal(result.pageRestores, cycles);
      assert.equal(result.rotations, cycles);
      assert.equal(shaderRequests, 1);
      assert.deepEqual(result.errors, [], backend + " differed from a full repaint");
      assert(result.baseline.filters > 0 && result.baseline.uploads === 8 && result.baseline.paints === 8);
      assert.deepEqual(result.reused, {paints:0,uploads:0,filters:0}, backend + " repeated static artwork work");
      const gpu = backend === "WebGPU";
      assert.deepEqual(result.growth, {paints:1,uploads:1,levels:[1,2,3,4,5]});
      assert.deepEqual(result.sharedUploads, {live:2,keyed:2});
      assert.deepEqual(result.stream.independent, {paints:8, uploads:24, definitions:gpu ? 4 : 2});
      assert.deepEqual(result.stream.shared, {paints:0, uploads:16, definitions:2}, backend + " repeated live uploads or storage");
      assert.deepEqual(result.bare, gpu ? {textures:0,levels:[]} : {textures:1,levels:[1]});
      assert.equal(result.drag.baseline.filters, gpu ? 32 : 8);
      assert.deepEqual(result.drag.reused, {paints:0,uploads:0,filters:gpu ? 4 : 0}, backend + " refiltered the drag");
      assert.equal(result.deeper.baseline.filters, gpu ? 4 : 1);
      assert.deepEqual(result.deeper.reused, {paints:0,uploads:0,filters:1}, backend + " failed to extend the blur");
      assert.equal(result.overlap.baseline.uploads, 8);
      assert(result.overlap.baseline.draws >= 16);
      if (!gpu) {
        assert.equal(result.overlap.baseline.draws,16);
        assert.equal(result.overlap.baseline.tileDraws,24);
        assert.equal(result.artwork.baseline.draws,32);
        assert.equal(result.artwork.baseline.tileDraws,16);
      }
      const presentations = gpu ? {} : {presentations:8};
      assert.deepEqual(result.overlap.reused, {paints:0,uploads:0,draws:8,...presentations}, backend + " repeated lower layers");
      assert.equal(result.artwork.baseline.uploads, 24);
      assert.deepEqual(result.edges, {baseline:{paints:8,uploads:8},reused:{paints:0,uploads:0}},
        backend + " repeated unchanged scroll-edge artwork");
      assert.equal(result.resize.baseline.uploads,24);
      assert.deepEqual(result.resize.reused, {paints:8,uploads:8,writes:0}, backend + " uploaded unchanged layers on resize");
      assert.deepEqual(result.artwork.reused, {paints:0,uploads:0,draws:16,filters:0,...presentations},
        backend + " repeated static foreground or panel work");
      if (!gpu) assert.equal(result.restoredPixels,0,"Ordinary lenses should not restore an intermediate texture");
      report[backend] = {...result,shaderRequests};
      if (cycles === 100) console.log(backend, result.rotations, "rotations,", result.resumes, "panel,", result.tabRestores, "tab and", result.pageRestores, "page restores passed");
    } catch (error) {
      // Chromium can dispatch the validation warning after the rejected
      // evaluation. Give the console a turn before destroying the page.
      if (backend === "WebGL 2" && !driverWarnings.size)
        await page.waitForEvent("console",{predicate:validation,timeout:250}).catch(() => {});
      for (const warning of driverWarnings) console.error(warning);
      if (rendererWarning) console.error(rendererWarning);
      // A stalled driver must not prevent collecting the other backend's
      // measurements. The ordinary consumer test still fails immediately.
      if (!instrument) throw error;
      failures.push(error);
    } finally { await page.close(); }
  }
  if (failures.length) throw new AggregateError(failures,"Recovery measurements failed");
  return report;
}
