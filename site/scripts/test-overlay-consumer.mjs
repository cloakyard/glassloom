import assert from "node:assert/strict";

// A clipped upload must produce exactly the same composite as a full
// repaint, including the very first frame after reusing or leaving a region.
export async function checkOverlay(page, src, backend) {
  const result = await page.evaluate(async ({src,backend}) => {
    const {mountSurface,loadShader} = await import(src);
    const gl = backend === "WebGL 2";
    if (gl) Object.defineProperty(navigator,"gpu",{value:undefined,configurable:true});
    const shader = await loadShader();
    const canvas = () => document.createElement("canvas");
    const read = canvas().getContext("2d",{willReadFrequently:true});
    const icon = canvas(), symbol = icon.getContext("2d");
    symbol.fillStyle = "#fc09";
    symbol.fillRect(20,30,140,70);
    const proto = gl ? WebGL2RenderingContext.prototype : GPUQueue.prototype;
    const method = gl ? "texSubImage2D" : "copyExternalImageToTexture";
    const upload = proto[method];
    let pixels = 0, frames = 0, full, partial;
    proto[method] = function(...args) {
      if (!gl) pixels += args[2].width * args[2].height;
      else if (args.length === 7) pixels += args[6].width * args[6].height;
      else pixels += args[4]*args[5];
      return upload.apply(this,args);
    };
    const host = document.body.appendChild(document.createElement("div"));
    host.innerHTML = "<div></div><div></div>";
    const [first,second] = host.children;
    first.style.cssText = "position:fixed;left:97.5px;top:143px;width:90px;height:38px";
    second.style.cssText = "position:fixed;left:118px;top:160px;width:42px;height:32px";
    let strength = 0, pair = false, clip, foreground, revision = 0, enabled = true, keyed = true;
    function mount(overlay) {
      const art = canvas(), lens = canvas();
      host.append(art,lens);
      art.style.cssText = lens.style.cssText = "position:fixed;inset:0;width:333px;height:247px";
      let resolve, reject;
      const surface = mountSurface({art,canvas:lens,shader,overlay,
        layers:[{target:first,enabled:() => enabled,material:() => ({radius:18,strength,clip,foreground})},
          {target:second,enabled:() => pair,material:() => ({radius:16,strength:.7})}],
        backdropKey:() => overlay && keyed ? revision : undefined,
        paintBackdrop(el) {
          const ctx = el.getContext("2d");
          ctx.fillStyle = revision%2 ? "#eef2fa" : "#071234";
          ctx.fillRect(0,0,el.width,el.height);
          ctx.fillStyle = "#25a68f";
          for (let x=revision;x<el.width;x+=13) ctx.fillRect(x,0,5,el.height);
          ctx.fillStyle = "#dc591ccc";
          for (let y=revision;y<el.height;y+=11) ctx.fillRect(0,y,el.width,5);
        },
        onState(state) {
          if (!resolve) return;
          if (state.reason) return reject(Error(state.detail));
          if (!state.backend) return;
          if (state.backend !== backend) return reject(Error(state.mode));
          read.canvas.width = art.width;
          read.canvas.height = art.height;
          read.drawImage(art,0,0);
          if (!lens.hidden) read.drawImage(lens,0,0);
          resolve(read.getImageData(0,0,art.width,art.height).data);
          resolve = null;
        }});
      return {art,surface,draw:() => new Promise((ok,fail) => {
        const timer = setTimeout(() => fail(Error("No "+backend+" frame")),10000);
        resolve = data => { clearTimeout(timer); ok(data); };
        reject = fail;
        surface.invalidate();
      })};
    }
    const reference = mount(false), candidate = mount(true);
    async function compare() {
      const expected = await reference.draw();
      pixels = 0;
      const actual = await candidate.draw();
      const mismatch = actual.findIndex((value,i) => value !== expected[i]);
      if (mismatch >= 0 || actual.length !== expected.length) {
        throw Error(backend+" frame "+frames+" differs at "+mismatch+": "+actual[mismatch]+" vs "+expected[mismatch]);
      }
      frames++;
      return pixels;
    }
    try {
      await compare();
      for (let i=0;i<6;i++) {
        revision++;
        partial = await compare();
        full = reference.art.width*reference.art.height;
        if (!partial || partial >= full/2) throw Error("Unexpected small-lens upload "+partial);
      }
      if (await compare()) throw Error("Repeated a stationary upload");
      // Cross the uploaded edge once, then take seven more one-pixel
      // steps inside the new footprint without reading the photo again.
      let motionUploads = 0;
      for (let step=1;step<=8;step++) {
        first.style.left = (97.5+step)+"px";
        if (await compare()) motionUploads++;
      }
      if (motionUploads !== 1) throw Error("Small moves needed "+motionUploads+" uploads");
      clip = {x:0,y:0,width:0,height:0};
      if (await compare()) throw Error("Uploaded a fully clipped lens");
      clip = undefined;
      first.style.left = "97.5px";
      for (strength of [.5,1,0,.3]) await compare();
      // Same key, new sample footprint, a foreground and real layer overlap.
      for (const x of [-12,208.25,270,97.5]) { first.style.left = x+"px"; await compare(); }
      foreground = icon; await compare();
      clip = {x:109,y:148,width:40,height:30}; await compare();
      pair = true; await compare();
      clip = foreground = undefined;
      await compare(); await compare(); await compare();
      second.style.top = "8px"; await compare();
      enabled = pair = false;
      if (await compare()) throw Error("Uploaded artwork with all lenses hidden");
      enabled = true; await compare();
      keyed = false; revision++; await compare();
      for (const {art} of [reference,candidate]) art.style.width = "307px";
      await compare();
      candidate.surface.setBackdrop(null);
      if (candidate.art.width !== 1 || candidate.art.height !== 1) throw Error("Retained revoked art");
      return {frames,full,partial,motionUploads};
    } finally {
      reference.surface.destroy();
      candidate.surface.destroy();
      host.remove();
      proto[method] = upload;
    }
  },{src,backend});
  assert(result.partial < result.full/2);
  return result;
}
