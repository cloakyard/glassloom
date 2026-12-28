// The two top patches are solid at the sampled row. The bottom half
// leaves both refractive layers visible. Reverse them and clip the new
// top in place, then make sure the complete original frame returns.
export async function checkOrder({src,backend,api,root=document.body,portable=false}) {
  const {mountSurface,loadShader} = api ?? await import(src);
  root.innerHTML = "<canvas></canvas><canvas></canvas><div></div><div></div>";
  const [art,canvas,left,right] = root.children;
  art.style.cssText = canvas.style.cssText = "position:absolute;top:0;left:0;width:168px;height:96px";
  left.style.cssText = right.style.cssText = "position:absolute;top:16px;width:88px;height:64px";
  left.style.left = "16px";
  right.style.left = "64px";
  const read = document.createElement("canvas").getContext("2d",{willReadFrequently:true});
  let clip, pending, draws=0;
  function layer(target,color,strength) {
    const foreground = document.createElement("canvas");
    const ctx = foreground.getContext("2d");
    ctx.fillStyle = color;
    ctx.fillRect(0,0,foreground.width,foreground.height/2);
    return {target,material:()=>({radius:16,strength,foreground,foregroundKey:1,clip:target===left ? clip : undefined})};
  }
  const a = layer(left,"red",.3), b = layer(right,"blue",.8);
  const surface = mountSurface({art,canvas,shader:loadShader,webgpu:backend==="WebGPU",webgl:backend==="WebGL 2",layers:[a,b],backdropKey:()=>1,
    paintBackdrop(el) {
      const ctx = el.getContext("2d");
      ctx.fillStyle = "#488";
      ctx.fillRect(0,0,el.width,el.height);
      ctx.fillStyle = "#deb";
      for (let x=0;x<el.width;x+=21) ctx.fillRect(x,0,9,el.height);
    },
    onState(state) {
      if (state.backend) draws++;
      if (!pending || !state.backend && !state.reason) return;
      if (state.backend!==backend) return pending.fail(new Error(state.detail || state.mode));
      read.canvas.width = canvas.width;
      read.canvas.height = canvas.height;
      read.drawImage(canvas,0,0);
      pending.ok(read.getImageData(0,0,canvas.width,canvas.height).data);
      pending = null;
    }});
  async function draw(pixelRatio,layers,expected) {
    const scale = pixelRatio ?? Math.min(3,devicePixelRatio);
    const pixels = await new Promise((resolve,reject) => {
      const timer = setTimeout(()=>reject(new Error("Waiting for overlap paint")),10000);
      pending = {ok:buffer=>{ clearTimeout(timer); resolve(buffer); },
        fail:error=>{ clearTimeout(timer); reject(error); }};
      surface.setLayout({pixelRatio,layers});
      surface.invalidate();
    });
    if (canvas.width!==Math.round(168*scale) || canvas.height!==Math.round(96*scale)) throw Error("Wrong device scale");
    const colors = [36,84,132].map(x => {
      const i = 4*(Math.round(32*scale)*canvas.width+Math.round(x*scale));
      return { "255,0,0,255":"R", "0,0,255,255":"B" }[pixels.slice(i,i+4).join(",")] ?? "?";
    }).join("");
    if (colors!==expected) throw Error(backend+" "+scale+"× "+colors+" instead of "+expected);
    return pixels;
  }
  const cases = [];
  try {
    for (const ratio of [undefined,1,1.25,1.5,2,undefined]) {
      const initial = await draw(ratio,[a,b],"RBB");
      const reversed = await draw(ratio,[b,a],"RRB");
      clip = {x:16,y:16,width:48,height:64};
      await draw(ratio,[b,a],"RBB");
      clip = undefined;
      const restored = await draw(ratio,[a,b],"RBB");
      if (initial.some((v,i)=>v!==restored[i])) throw Error("Stale pixels after layer reversal");
      const first = 4*canvas.width*Math.ceil(canvas.height/2);
      let changed = 0;
      for (let i=first;i<initial.length;i+=4) {
        if (initial[i]!==reversed[i] || initial[i+1]!==reversed[i+1] || initial[i+2]!==reversed[i+2]) changed++;
      }
      if (changed<100) throw Error("No visible refraction change after layer reversal");
      cases.push({ratio:ratio??"auto",width:canvas.width,height:canvas.height,changed});
    }
    const result = {devicePixelRatio,cases};
    if (portable) {
      const gpu = backend==="WebGPU";
      const device = gpu && canvas.getContext("webgpu").getConfiguration()?.device;
      const gl = !gpu && canvas.getContext("webgl2");
      if (device?.adapterInfo) {
        const {vendor,architecture,isFallbackAdapter} = device.adapterInfo;
        result.adapter = {vendor,architecture,isFallbackAdapter};
      } else if (gl) {
        const ext = gl.getExtension("WEBGL_debug_renderer_info");
        result.renderer = gl.getParameter(ext?.UNMASKED_RENDERER_WEBGL ?? gl.RENDERER);
      }
      async function deadline(promise) {
        let timeout;
        try {
          return await Promise.race([promise,new Promise((_,reject)=>{
            timeout = setTimeout(()=>reject(Error("Timed out waiting for graphics recovery")),10000);
          })]);
        } finally { clearTimeout(timeout); }
      }
      const tick = ()=>new Promise(resolve=>requestAnimationFrame(resolve));
      const same = (a,b)=>a.length===b.length && a.every((v,i)=>v===b[i]);
      const base = await draw(2,[a,b],"RBB");
      surface.setSuspended(true);
      if (!canvas.hidden || canvas.width!==1 || art.width!==1) throw Error("Suspended buffers retained");
      surface.setSuspended(false);
      if (!same(base,await draw(2,[a,b],"RBB"))) throw Error("Stale image after resume");
      result.resume = true;
      // Recreate only the device or context owned by this test page.
      if (device) {
        device.destroy();
        // A lost context or adapter must not strand the rest of the report.
        await deadline(device.lost);
      } else if (gl) {
        const loss = gl.getExtension("WEBGL_lose_context");
        if (loss) {
          const event = name=>deadline(new Promise(done=>canvas.addEventListener(name,done,{once:true})));
          const lost = event("webglcontextlost");
          loss.loseContext();
          await lost;
          await tick();
          const restored = event("webglcontextrestored");
          loss.restoreContext();
          await restored;
        } else result.loss = "Unavailable";
      } else result.loss = "Unavailable";
      if (!result.loss) {
        if (!same(base,await draw(2,[a,b],"RBB"))) throw Error("Stale image after device recovery");
        if (device && canvas.getContext("webgpu").getConfiguration()?.device===device)
          throw Error("Missing replacement device");
        result.loss = "Restored";
      }
      const times = [], start = draws;
      for (let i=0;i<30;i++) {
        const before = performance.now();
        await draw(2,i%2 ? [a,b] : [b,a],i%2 ? "RBB" : "RRB");
        times.push(Math.round((performance.now()-before)*100)/100);
      }
      if (draws!==start+30) throw Error("Unexpected submissions during reversal");
      result.readbackMs = times;
      const last = draws;
      for (let i=0;i<12;i++) await tick();
      result.idleDraws = draws-last;
      if (result.idleDraws) throw Error("Unexpected idle work");
    }
    return result;
  } finally { surface.destroy(); root.replaceChildren(); }
}
