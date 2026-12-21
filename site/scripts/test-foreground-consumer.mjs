import assert from "node:assert/strict";

export async function checkForeground(page, src, backend) {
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
    const proto = gl ? WebGL2RenderingContext.prototype : GPUCommandEncoder.prototype;
    const method = gl ? "readPixels" : "copyTextureToBuffer";
    const original = proto[method];
    let copies = 0;
    proto[method] = function(...args) {
      const [w,h] = gl ? args.slice(2,4) : [args[2].width,args[2].height];
      copies += w*h;
      return original.apply(this,args);
    };
    const tick = () => new Promise(requestAnimationFrame);
    let surface, state, key = 0, enabled = false, strength = 0, opaque = false;
    const restored = () => north.style.color === "tomato" && north.style.getPropertyPriority("color") === "important" &&
      south.style.color === "";
    async function wait(test, phase) {
      const start = performance.now();
      while (!test()) {
        if (state?.reason || performance.now()-start > 10000) {
          throw Error([backend,phase,state?.mode,north.style.color,south.style.color,copies].join(" / "));
        }
        await tick();
      }
    }
    async function check(a,b,phase) {
      surface.invalidate();
      await tick();
      await wait(() => north.style.color === a && south.style.color === b,phase);
    }
    try {
      surface = mountSurface({art,canvas,pixelRatio:1.5,overlay:true,shader:loadShader,
        appearance:() => "light",opaque:() => opaque,
        layers:[shapeLayer(panel,() => ({strength}))],adaptiveForeground:() => enabled && [north,south],
        backdropKey:() => key,paintBackdrop(el) {
          const ctx = el.getContext("2d");
          ctx.fillStyle = key === 2 ? "red" : key ? "white" : "black";
          ctx.fillRect(0,0,el.width,el.height/2);
          ctx.fillStyle = key === 2 ? "blue" : key ? "black" : "white";
          ctx.fillRect(0,el.height/2,el.width,el.height/2);
        },onState:s => state = s});
      await wait(() => state?.backend === backend,"startup");
      if (!restored() || copies) throw Error("Read pixels or styled text while disabled");
      enabled = true;
      await check("white","black","opposite ends of one lens");
      const first = copies;
      for (let i=0;i<4;i++) { surface.invalidate(); await tick(); }
      const repeated = copies - first;
      // Change the lens over identical artwork. A raw image sample would
      // still choose white for North even though its face is now bright.
      strength = 1;
      await check("black","black","frosted");
      strength = 0; key++;
      await check("black","white","reversed artwork");
      north.style.top = "78px";
      await check("white","white","moved label");
      // An accidental BGRA/RGBA swap reverses these two choices.
      key = 2; north.style.top = "20px";
      await check("black","white","red and blue");
      opaque = true;
      surface.invalidate(); await tick();
      if (!restored()) throw Error("Replaced solid fallback colors");
      opaque = false;
      await check("black","white","return to glass");
      enabled = false;
      surface.invalidate(); await tick();
      if (!restored()) throw Error("Toggle did not restore author colors");
      enabled = true;
      surface.invalidate(); await tick();
      surface.setBackdrop(null);
      await tick(); await tick();
      if (!restored()) throw Error("Late contrast result escaped revocation");
      return {first,repeated};
    } finally {
      surface?.destroy();
      proto[method] = original;
      if (gl) delete navigator.gpu;
      host.remove();
    }
  }, {src,backend});
  assert.deepEqual(report,{first:10,repeated:0},backend+" sampled unchanged glass");
  return report;
}
