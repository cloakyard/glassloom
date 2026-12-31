// Match the geometry and moving photograph in src/frame_study.rs.
// The browser exposes queue completion and animation callbacks, but
// neither tells us when a particular frame reached a physical display.
import assert from "node:assert/strict";

export async function measureFrames(page,{backend,overlay,frames,software,requireBackend=software,reverseLayouts=false,
  reportScene=scene=>console.log(JSON.stringify(scene))}) {
  await page.evaluate(installStudy,{backend,overlay,frames});
  for (const width of [1920,3840]) {
    const height = width*9/16;
    await page.setViewportSize({width:width/2,height:height/2});
    for (const count of [1,8,24]) {
      const layouts = backend === "Solid" ? ["opaque"] : count === 1 ? ["individual"] : ["individual","shared"];
      if (reverseLayouts) layouts.reverse();
      for (const layout of layouts) {
        const scene = {width,height,count,layout};
        const report = await page.evaluate(scene => window.measureScene(scene),scene).catch(error => {
          throw Error(backend+" "+width+"×"+height+" "+count+" "+layout,{cause:error});
        });
        reportScene({backend,width,height,count,layout,...report});
        if (report.unavailable && !requireBackend) return;
        assert(!report.unavailable,report.unavailable);
        assert.equal(report.paints,frames);
        assert.equal(report.submissions,backend === "Solid" ? 0 : frames);
        assert.equal(report.idleDraws,0);
        assert.equal(report.idlePaints,0);
      }
    }
  }
}

async function installStudy({backend,overlay,frames}) {
  const {mountSurface,loadShader} = await import("/index.mjs");
  const photo = new Image();
  photo.src = "/coffee.png";
  await photo.decode();
  const solid = backend === "Solid", webgl = backend === "WebGL 2";
  if (webgl) Object.defineProperty(navigator,"gpu",{value:undefined});
  const tick = () => new Promise(resolve => requestAnimationFrame(resolve));
  const calls = {drawArrays:0,generateMipmap:0,blitFramebuffer:0,bindTexture:0,texParameteri:0};
  const methods = Object.keys(calls);
  let queue, submits = 0;
  const draws = () => webgl ? calls.drawArrays : submits;
  if (webgl && window.WebGL2RenderingContext) {
    const proto = WebGL2RenderingContext.prototype;
    for (const method of methods) {
      const original = proto[method];
      proto[method] = function(...args) {
        calls[method]++;
        return original.apply(this,args);
      };
    }
  } else if (!solid && window.GPUQueue) {
    const submit = GPUQueue.prototype.submit;
    GPUQueue.prototype.submit = function(...args) {
      queue = this;
      submits++;
      return submit.apply(this,args);
    };
  }
  // Poll without blocking the next update. The observed time also
  // includes the delay until JavaScript can service the notification.
  async function completion(gl) {
    if (!gl) await queue.onSubmittedWorkDone();
    else {
      const sync = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE,0);
      if (!sync) throw Error("Could not insert WebGL fence");
      try {
        gl.flush();
        const start = performance.now();
        for (;;) {
          await new Promise(resolve => setTimeout(resolve,0));
          const result = gl.clientWaitSync(sync,0,0);
          if (result === gl.ALREADY_SIGNALED || result === gl.CONDITION_SATISFIED) break;
          if (result === gl.WAIT_FAILED) throw Error("WebGL clientWaitSync failed, error " + gl.getError());
          if (performance.now()-start > 30000) throw Error("WebGL fence still pending after 30 seconds");
        }
      } finally { gl.deleteSync(sync); }
    }
    return performance.now();
  }
  window.measureScene = async ({width,height,count,layout}) => {
    const art = document.createElement("canvas"), canvas = document.createElement("canvas");
    document.body.replaceChildren(art,canvas);
    art.style.cssText = canvas.style.cssText = "position:fixed;inset:0;width:100%;height:100%";
    const layers = [], cols = Math.min(count,8), rows = count/cols;
    const shared = layout === "shared";
    for (let i=0;i<count;i++) {
      const left = (innerWidth-(56*cols-8))/2 + i%cols*56;
      const top = (innerHeight-(84*(rows-1)+48))/2 + Math.floor(i/cols)*84;
      const button = document.createElement("button");
      button.style.cssText = "position:fixed;width:48px;height:48px;border:none;border-radius:24px;" +
        "left:"+left+"px;top:"+top+"px;background:"+(solid ? "#eee" : "transparent");
      button.textContent = String(i+1);
      document.body.append(button);
      if (shared && i%cols) continue;
      const target = shared ? document.createElement("div") : button;
      if (shared) {
        target.style.cssText = button.style.cssText;
        target.style.width = (56*cols-8)+"px";
        target.style.pointerEvents = "none";
        document.body.append(target);
      }
      const group = shared ? {members:cols,spacing:32} : undefined;
      layers.push({target,material:() => ({radius:24,strength:.5,group})});
    }
    const ctx = art.getContext("2d");
    let offset = 0, state, sample, paints = 0, submissions = 0, gl;
    const surface = mountSurface({art,canvas,layers,overlay,shader:loadShader,opaque:()=>solid,
      backdropKey:()=>offset,
      paintBackdrop() {
        if (sample) sample.paint = performance.now();
        paints++;
        ctx.drawImage(photo,-2*offset,0,width+288,height);
        if (sample) sample.painted = performance.now();
      },
      onState(next) {
        state = next;
        if (next.backend) submissions++;
        if (!sample) return;
        sample.encoded = performance.now();
        if (next.backend) sample.done = completion(gl).catch(error => error);
      }});
    try {
      const deadline = performance.now()+30000;
      while (!state || !solid && !state.backend && !state.reason) {
        if (performance.now() > deadline) throw Error("Frame study startup timed out");
        await tick();
      }
      if (!solid && state.backend !== backend) return {unavailable:state.detail || state.mode};
      if (art.width !== width || art.height !== height) throw Error("Unexpected backdrop dimensions");
      if (webgl) gl = canvas.getContext("webgl2");
      await tick(); await tick();
      if (!solid) await completion(gl);
      const trace = [], maxPending = 3;
      async function complete(s) {
        s.completed = await s.done;
        if (!Number.isFinite(s.completed)) throw s.completed;
      }
      paints = submissions = 0;
      await tick();
      for (let i=1;i<=frames;i++) {
        // Keep the producer from outrunning a slow driver. Charge this
        // wait to the benchmark separately from the next scene update.
        const ready = performance.now();
        if (!solid && trace.length >= maxPending) await complete(trace[trace.length-maxPending]);
        offset = i;
        const before = draws(), prior = webgl && {...calls};
        sample = {ready,start:performance.now()};
        surface.invalidate();
        sample.animation = await tick();
        if (!sample.painted || !sample.encoded || !solid && (!sample.done || canvas.hidden)) throw Error("Missing frame " + i);
        const work = draws()-before;
        if (solid ? work !== 0 : webgl ? work < layers.length : work !== 1) {
          throw Error("Unexpected draw count " + work + " in frame " + i);
        }
        if (webgl) {
          sample.calls = {};
          for (const method of methods) sample.calls[method] = calls[method]-prior[method];
        }
        trace.push(sample);
        sample = null;
      }
      // rAF timestamps refer to the beginning of a callback group. The
      // interval after the last paint ends at the following callback.
      const end = await tick();
      for (const [index,s] of trace.entries()) {
        s.interval = (trace[index+1]?.animation ?? end) - s.animation;
        if (!solid && s.completed === undefined) await complete(s);
      }
      const lastDraw = draws(), lastPaint = paints;
      for (let i=0;i<32;i++) await tick();
      if (!solid && state.backend !== backend) throw Error(state.detail || state.mode);
      const stats = value => {
        const sorted = trace.map(value).sort((a,b) => a-b);
        const percentile = p => Number(sorted[Math.ceil(p*frames)-1].toFixed(2));
        return {median:percentile(.5),...(frames >= 20 && {p95:percentile(.95)})};
      };
      return {paints,submissions,idleDraws:draws()-lastDraw,idlePaints:paints-lastPaint,
        ...(webgl && {webglCallsPerFrame:Object.fromEntries(methods.map(m=>[m,stats(s=>s.calls[m])]))}),
        scheduleMs:stats(s => s.paint-s.start),paintMs:stats(s => s.painted-s.paint),
        encodeSubmitMs:stats(s => s.encoded-s.painted),intervalMs:stats(s => s.interval),
        ...(!solid && {maxPending,backpressureMs:stats(s => s.start-s.ready),
          completionDelayMs:stats(s => s.completed-s.encoded),
          updateToCompletionMs:stats(s => s.completed-s.start)})};
    } finally { surface.destroy(); queue = undefined; }
  };
}
