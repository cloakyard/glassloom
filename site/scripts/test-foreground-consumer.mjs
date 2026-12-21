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
    const tick = () => new Promise(requestAnimationFrame);
    let surface, state, key = 0, enabled = false, strength = 0, opaque = false, labels = [north,south];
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
        layers:[moving("below"),shapeLayer(panel,() => ({strength})),moving("above")],
        adaptiveForeground:() => enabled && labels,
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
      await check("white","white","moved label");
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
      order = undefined;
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
      return {first,repeated,crossing,away,moved,rejoined,throughPanel};
    } finally {
      surface?.destroy();
      proto[method] = original;
      if (gl) delete navigator.gpu;
      host.remove();
    }
  }, {src,backend});
  assert.deepEqual(report,{first:10,repeated:0,crossing:10,away:0,moved:5,rejoined:5,throughPanel:20},
    backend+" adaptive label samples");
  return report;
}
