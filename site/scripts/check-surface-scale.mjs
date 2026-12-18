import assert from "node:assert/strict";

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
  assert.deepEqual(draws,[125,200,300,100]);
  return draws;
}
