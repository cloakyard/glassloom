import assert from "node:assert/strict";

export async function checkForeground(page, src, backend) {
  const styles = await page.addStyleTag({url:src.replace("index.mjs","layout.css")});
  const report = await page.evaluate(async ({src,backend}) => {
    const {mountSurface, shapeLayer, loadShader} = await import(src);
    const gl = backend === "WebGL 2";
    if (gl) Object.defineProperty(navigator,"gpu",{value:undefined,configurable:true});
    const host = document.body.appendChild(document.createElement("div"));
    host.innerHTML = '<canvas></canvas><canvas hidden></canvas><div><span>North</span><span>South</span></div>';
    const [art,canvas,panel] = host.children;
    const [north,south] = panel.children;
    for (const el of host.children) el.style.cssText = "position:fixed;top:9px;left:12px;width:200px;height:120px";
    panel.style.borderRadius = "16px";
    north.style.cssText = "position:absolute;top:20px;left:80px;color:tomato!important";
    south.style.cssText = "position:absolute;top:80px;left:80px";
    const lens = panel.appendChild(document.createElement("i"));
    lens.style.cssText = "position:absolute;left:52px;top:10px;width:96px;height:36px;border-radius:18px";
    let order;
    const moving = side => ({...shapeLayer(lens,() => ({strength:1})),enabled:() => order === side});
    const proto = gl ? WebGL2RenderingContext.prototype : GPUCommandEncoder.prototype;
    const method = gl ? "readPixels" : "copyTextureToBuffer";
    const original = proto[method];
    let copies = 0;
    proto[method] = function(...args) {
      const [w,h] = gl ? args.slice(2,4) : [args[2].width,args[2].height];
      copies += w*h;
      return original.apply(this,args);
    };
    // Count only staging storage. WebGL also uses buffers for materials.
    const alloc = gl ? proto : GPUDevice.prototype, free = gl ? proto : GPUBuffer.prototype;
    const make = gl ? "bufferData" : "createBuffer", drop = gl ? "deleteBuffer" : "destroy";
    const create = alloc[make], release = free[drop], live = new Set();
    let allocations = 0, queue;
    alloc[make] = function(...args) {
      const result = create.apply(this,args);
      if (!gl) queue = this.queue;
      if (gl ? args[0] === this.PIXEL_PACK_BUFFER : args[0].usage & GPUBufferUsage.MAP_READ) {
        allocations++;
        live.add(gl ? this.getParameter(this.PIXEL_PACK_BUFFER_BINDING) : result);
      }
      return result;
    };
    free[drop] = function(...args) {
      live.delete(gl ? args[0] : this);
      return release.apply(this,args);
    };
    const tick = () => new Promise(requestAnimationFrame);
    let surface, state, key = 0, enabled = false, strength = 0, opaque = false, labels = [north,south];
    const adaptive = () => enabled && labels;
    const restored = () => north.style.color === "tomato" && north.style.getPropertyPriority("color") === "important" &&
      south.style.color === "";
    async function wait(test, phase) {
      const start = performance.now();
      // Let mountSurface report its own 15 s startup failure. Keep the
      // tighter limit for foreground updates after setup.
      const limit = phase === "startup" || phase === "first frame without labels" ? 20000 : 10000;
      while (!test()) {
        if (state?.reason || performance.now()-start > limit) {
          throw Error([backend,phase,state?.mode,north.style.color,south.style.color,copies].join(" / "));
        }
        await tick();
      }
    }
    async function check(a,b,phase,scroll = false) {
      if (scroll) host.dispatchEvent(new Event("scroll"));
      else surface.invalidate();
      await tick();
      await wait(() => north.style.color === a && south.style.color === b,phase);
    }
    const panelLayer = shapeLayer(panel,() => ({strength}));
    try {
      surface = mountSurface({art,canvas,pixelRatio:1.5,overlay:true,shader:loadShader,scrollSource:host,
        appearance:() => "light",opaque:() => opaque,
        layers:[moving("below"),panelLayer,moving("above")],
        adaptiveForeground:adaptive,
        backdropKey:() => key,paintBackdrop(el) {
          const ctx = el.getContext("2d");
          ctx.fillStyle = key === 2 ? "red" : key ? "white" : "black";
          ctx.fillRect(0,0,el.width,el.height/2);
          ctx.fillStyle = key === 2 ? "blue" : key ? "black" : "white";
          ctx.fillRect(0,el.height/2,el.width,el.height/2);
          if (key === 3) {
            ctx.fillStyle = "black";
            ctx.fillRect(0,0,el.width,el.height/2);
            // Three CSS pixels between the center and right point samples.
            ctx.fillStyle = "white";
            ctx.fillRect(Math.round(106*1.5),0,4,el.height/2);
          }
        },onState:s => state = s});
      await wait(() => state?.backend === backend,"startup");
      // onState reports submission. Finish the disabled reference draw
      // before timing a separate label read on a cold software driver.
      if (gl) {
        const context = canvas.getContext("webgl2");
        const fence = context.fenceSync(context.SYNC_GPU_COMMANDS_COMPLETE,0);
        if (!fence) throw Error("Missing WebGL reference fence");
        try {
          context.flush();
          await wait(() => {
            const status = context.clientWaitSync(fence,0,0);
            if (status===context.WAIT_FAILED) throw Error("WebGL reference draw failed");
            return status!==context.TIMEOUT_EXPIRED;
          },"first frame without labels");
        } finally { context.deleteSync(fence); }
      } else {
        let painted = false;
        queue.onSubmittedWorkDone().then(() => { painted = true; });
        await wait(() => painted,"first frame without labels");
      }
      if (!restored() || copies) throw Error("Read pixels or styled text while disabled");
      enabled = true;
      await check("white","black","opposite ends of one lens");
      const first = copies;
      for (let i=0;i<4;i++) { surface.invalidate(); await tick(); }
      const repeated = copies - first;
      // Crossing North in either direction changes only that label. An
      // independent drag between the labels should not read the GPU at all.
      const start = copies;
      order = "above";
      await check("black","black","lens over North");
      lens.style.top = "42px";
      await check("white","black","North uncovered");
      const crossing = copies - start;
      for (const left of [58,64,70,52]) {
        lens.style.left = left+"px";
        await check("white","black","passing between labels");
      }
      const away = copies - start - crossing;
      order = undefined;
      // Change the lens over identical artwork. A raw image sample would
      // still choose white for North even though its face is now bright.
      strength = 1;
      await check("black","black","frosted");
      strength = 0; key++;
      await check("black","white","reversed artwork");
      north.style.top = "78px";
      const beforeMove = copies;
      await check("white","white","moved label",true);
      const moved = copies - beforeMove;
      // An accidental BGRA/RGBA swap reverses these two choices.
      key = 2; north.style.top = "20px";
      await check("black","white","red and blue");
      const beforeList = copies;
      labels = [south,north];
      await check("black","white","reordered labels");
      labels = [south];
      await check("tomato","white","restore retired label");
      labels = [south,north];
      await check("black","white","returning label");
      const rejoined = copies - beforeList;
      // A change behind the full panel can reach both labels via the
      // panel's own refraction even though it misses every sample point.
      order = "below";
      const below = copies;
      await check("black","white","lower lens");
      lens.style.left = "66px";
      surface.invalidate();
      await wait(() => copies >= below+20,"lower lens dependency");
      const throughPanel = copies - below;
      const steadyAllocations = allocations;
      order = undefined;
      opaque = true;
      surface.invalidate(); await tick();
      if (!restored() || live.size) throw Error("Solid fallback retained label colors or storage");
      opaque = false;
      await check("black","white","return to glass");
      // Overlapping labels during a transition share one set of five pixels.
      // Spread them out before checking growth and subsequent shrinkage.
      const extra = Array.from({length:8},() => {
        const label = north.cloneNode(true);
        label.style.color = "";
        return panel.appendChild(label);
      });
      const beforeGrow = allocations;
      labels = [north,south,...extra];
      const beforeStack = copies;
      await check("black","white","stacked labels");
      await wait(() => extra.every(el => el.style.color === "black"), "larger readback");
      const stacked = copies-beforeStack;
      if (allocations !== beforeGrow) throw Error("Reallocated for coincident labels");
      extra.forEach((el,i) => el.style.left = (20+i*16)+"px");
      key = 0;
      await check("white","black","expanded labels");
      await wait(() => extra.every(el => el.style.color === "white"), "separate samples");
      if (allocations !== beforeGrow+1 || live.size !== 1) throw Error("Did not replace small label buffer");
      labels = [north,south];
      key = 2;
      await check("black","white","compact labels");
      if (!extra.every(el => !el.style.color)) throw Error("Retired labels kept adaptive colors");
      for (const label of extra) label.remove();
      if (allocations !== beforeGrow+2 || live.size !== 1) throw Error("Retained oversized label buffer");

      // This label spans white and black. A color alone cannot reach 4.5:1.
      north.style.width = "40px";
      north.style.height = "40px";
      north.style.top = "8px";
      key = 3;
      await check("white","white","thin stripe without backing");
      const initialCopies = copies;
      north.classList.add("gl-legible");
      surface.invalidate();
      await wait(() => north.dataset.glContrastBacking, "thin stripe between samples");
      if (copies - initialCopies !== 60*60) throw Error("Expected only the changed 60 × 60 text box");
      const afterStripe = copies;
      surface.invalidate(); await tick(); await tick();
      if (copies !== afterStripe) throw Error("Repeated unchanged text-box read");
      north.classList.remove("gl-legible");
      surface.invalidate();
      await wait(() => !north.dataset.glContrastBacking, "return to point sampling");
      if (copies - afterStripe !== 5) throw Error("Point sampling did not resume");
      north.classList.add("gl-legible");
      // At 1.5x, 240 pixels use a padded 1,024-byte row. Exactly 64
      // rows fit. A 65th row exceeds the budget even on WebGL 2.
      north.style.left = "20px";
      north.style.width = "160px";
      north.style.height = "42.5px";
      const boundary = copies;
      surface.invalidate();
      await wait(() => north.dataset.glContrastBacking, "64 KiB text box");
      if (copies - boundary !== 240*64) throw Error("Lost the last fitting row");
      north.style.height = "43px";
      const oversized = copies;
      surface.invalidate();
      await wait(() => !north.dataset.glContrastBacking, "oversized text box");
      if (copies - oversized !== 5) throw Error("Exceeded the per-label budget");
      north.style.left = "80px";
      north.style.width = north.style.height = "40px";
      north.style.top = "40px";
      const box = north.getBoundingClientRect();
      key = 0;
      surface.invalidate();
      await wait(() => north.dataset.glContrastBacking, "mixed photo");
      const face = north.style.color === "black" ? "rgb(255, 255, 255)" : "rgb(0, 0, 0)";
      const after = north.getBoundingClientRect();
      if (getComputedStyle(north).backgroundColor !== face || south.dataset.glContrastBacking ||
          box.width !== after.width || box.height !== after.height) throw Error("Incorrect contrast backing or changed layout");
      north.style.top = "8px";
      await check("white","black","single tone");
      await wait(() => !north.dataset.glContrastBacking, "unneeded backing");
      if (gl) {
        // A moving label changes on every active geometry check. Give the
        // previous WebGL read a non-blocking poll before moving it again.
        // The GPU need not have finished by then on a software driver.
        const waitSync = proto.clientWaitSync, before = copies;
        let steps = 0, polls = 0, polledBeforeMove = false;
        proto.clientWaitSync = function(fence, flags, timeout) {
          if (timeout !== 0) throw Error("Blocking foreground wait");
          polls++;
          return waitSync.call(this,fence,flags,timeout);
        };
        panelLayer.needsFrame = () => {
          if (steps === 1) polledBeforeMove = polls > 0;
          north.style.top = (68 + steps++) + "px";
          return steps < 2;
        };
        try {
          surface.invalidate();
          await wait(() => steps >= 2, "second active label position");
          if (copies === before || !polledBeforeMove) throw Error("Active label moved before its first fence poll");
          await wait(() => north.style.color === "black", "label at rest after motion");
        } finally {
          delete panelLayer.needsFrame;
          proto.clientWaitSync = waitSync;
        }
      }
      north.style.top = "40px";
      surface.invalidate();
      await wait(() => north.dataset.glContrastBacking, "second mixed photo");
      enabled = false;
      surface.invalidate(); await tick();
      if (!restored() || live.size || north.dataset.glContrastBacking) throw Error("Toggle retained label colors or storage");

      // Hold an actual GPU transfer across a photo change, then hold one
      // through the deadline. A blocked label must not take down the lens.
      north.style.top = "8px";
      const reader = gl ? proto : GPUBuffer.prototype;
      const read = gl ? "clientWaitSync" : "mapAsync";
      const originalRead = reader[read];
      let block = true, resume, polls = 0, stale = false;
      reader[read] = function(...args) {
        polls++;
        if (gl) return block ? this.TIMEOUT_EXPIRED : originalRead.apply(this,args);
        const ready = originalRead.apply(this,args);
        return block ? Promise.all([ready, new Promise(done => resume = done)]) : ready;
      };
      const changes = new MutationObserver(() => { if (north.style.color === "white") stale = true; });
      changes.observe(north,{attributes:true,attributeFilter:["style"]});
      try {
        enabled = true;
        surface.invalidate();
        await wait(() => gl ? polls : resume, "pending read");
        key = 1;
        surface.invalidate(); await tick();
        block = false;
        resume?.();
        await wait(() => north.style.color === "black" && south.style.color === "white", "replacement photo");
        if (stale) throw Error("An outdated read flashed white text on white artwork");

        surface.setLayout({foregroundTimeoutMs:250});
        const completed = polls;
        block = true;
        resume = null;
        key = 0;
        surface.invalidate();
        await wait(() => gl ? polls > completed : resume, "stalled transfer");
        await wait(() => restored() && !live.size, "restore CSS after timeout");
        const stopped = polls;
        await tick(); await tick(); await tick();
        if (polls !== stopped || canvas.hidden || state.backend !== backend) throw Error("Polling or renderer failure after timeout");
        block = false;
        surface.setLayout({foregroundTimeoutMs:undefined});
        key = 1;
        await check("black","white","new transfer after timeout");
        resume?.();
        await tick(); await tick();
        if (stale || north.style.color !== "black" || live.size !== 1) throw Error("Late read escaped timeout");

        // A framework can edit the inline caption while the pixels stay
        // keyed. Reuse the ink and remember the new color and priority.
        const cached = copies;
        north.style.setProperty("color","white","");
        surface.invalidate(); await tick();
        if (north.style.color !== "black" || north.style.getPropertyPriority("color") || copies !== cached) {
          throw Error("Host edit lost contrast, kept the old priority or resampled unchanged glass");
        }
        surface.setLayout({adaptiveForeground:false});
        if (north.style.color !== "white" || north.style.getPropertyPriority("color") || live.size) {
          throw Error("Opt-out lost the host's latest color");
        }
        surface.setLayout({adaptiveForeground:adaptive});
        await wait(() => north.style.color === "black", "reactivated label");

        // A host edit during a transfer belongs to the new host state,
        // even if the next adaptive color differs from the previous one.
        let observed = polls;
        block = true;
        resume = null;
        key = 0;
        surface.invalidate();
        await wait(() => gl ? polls > observed : resume, "host edit during read");
        north.style.setProperty("color","navy","important");
        block = false;
        resume?.();
        await wait(() => north.style.color === "white" && south.style.color === "black", "edited caption");
        if (north.style.getPropertyPriority("color") !== "important") throw Error("Lost new caption priority");

        // Opting out cancels even a read that already has a staging buffer.
        observed = polls;
        block = true;
        resume = null;
        key = 1;
        surface.invalidate();
        await wait(() => gl ? polls > observed : resume, "opt-out during read");
        surface.setLayout({adaptiveForeground:false});
        block = false;
        resume?.();
        await tick(); await tick();
        if (north.style.color !== "navy" || north.style.getPropertyPriority("color") !== "important" ||
            south.style.color || live.size) throw Error("Late transfer escaped opt-out or restored stale CSS");
        north.style.setProperty("color","tomato","important");
        surface.setLayout({adaptiveForeground:adaptive});
      } finally {
        changes.disconnect();
        reader[read] = originalRead;
      }
      // Revisit known photos before the latest GPU read is ready.
      // Reuse requires the same pixels, glass and authorization.
      surface.setLayout({foregroundHistory:true});
      key = 0;
      await check("white","black","first photo for contrast history");
      key = 1;
      await check("black","white","second photo for contrast history");
      const completed = copies;
      key = 0;
      surface.invalidate(); await tick();
      if (north.style.color !== "white" || south.style.color !== "black" || copies !== completed)
        throw Error("Expected an immediate contrast history hit");
      let unblock, blocked = false;
      reader[read] = function(...args) {
        blocked = true;
        if (gl) return this.TIMEOUT_EXPIRED;
        return Promise.all([originalRead.apply(this,args),new Promise(done=>unblock=done)]);
      };
      try {
        key = 2;
        surface.invalidate();
        await wait(()=>blocked,"pending transfer over a new key");
        const queued = copies;
        key = 1;
        surface.invalidate(); await tick();
        if (copies !== queued || north.style.color !== "black" || south.style.color !== "white")
          throw Error("An in-flight read blocked a known photo");
      } finally {
        reader[read] = originalRead;
        unblock?.();
      }
      await tick(); await tick();
      if (north.style.color !== "black" || south.style.color !== "white") throw Error("Late color overrode history");
      // Moving a label even on a previously sampled photo is a miss.
      const beforeHistoryMove = copies;
      key = 0;
      north.style.top = "75px";
      await check("black","black","same photo at new coordinates");
      if (copies === beforeHistoryMove) throw Error("Old label bounds reused");
      north.style.top = "8px";
      key = 1;
      strength = .1;
      const beforeMaterial = copies;
      await check("black","white","different material");
      if (copies === beforeMaterial) throw Error("Old glass material reused");
      strength = 0;
      surface.setLayout({foregroundHistory:false});
      if (!restored() || live.size) throw Error("History opt-out retained label styles or storage");
      await check("black","white","new read after history opt-out");
      // A layer used as its own label should share one measurement. The
      // independently positioned children above still moved across the art.
      labels = true;
      enabled = true;
      const measure = panel.getBoundingClientRect;
      let boundsReads = 0;
      panel.getBoundingClientRect = function() { boundsReads++; return measure.call(this); };
      surface.invalidate(); await tick();
      await wait(() => panel.style.color !== "", "whole layer label");
      boundsReads = 0;
      const sampled = copies;
      for (let i=0;i<4;i++) {
        host.dispatchEvent(new Event("scroll"));
        await tick();
      }
      const scrollBoundsReads = boundsReads;
      if (copies !== sampled) throw Error("Repeated label sampling on scroll");
      key++;
      surface.invalidate(); await tick();
      surface.setBackdrop(null);
      await tick(); await tick();
      if (!restored() || panel.style.color || live.size) throw Error("Late contrast result or storage escaped revocation");
      return {first,repeated,crossing,away,moved,rejoined,throughPanel,steadyAllocations,scrollBoundsReads,stacked};
    } finally {
      surface?.destroy();
      alloc[make] = create;
      free[drop] = release;
      proto[method] = original;
      if (gl) delete navigator.gpu;
      host.remove();
    }
  }, {src,backend});
  await styles.evaluate(el => el.remove());
  assert.deepEqual(report,{first:10,repeated:0,crossing:10,away:0,moved:5,rejoined:5,throughPanel:20,stacked:5,
    steadyAllocations:1,scrollBoundsReads:4},
    backend+" adaptive label samples");
  return report;
}
