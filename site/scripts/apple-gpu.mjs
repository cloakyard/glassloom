import assert from "node:assert/strict";

// Verify the adapters actually used to create the page’s devices and contexts.
export function trackAppleGPU(engine) {
  const observed = window.observed = {devices:0,contexts:0,bad:[]};
  const request = GPUAdapter.prototype.requestDevice;
  GPUAdapter.prototype.requestDevice = function(...args) {
    const {vendor,architecture,isFallbackAdapter} = this.info;
    const expected = engine==="webkit" ? architecture==="apple" : architecture.startsWith("metal-");
    if (vendor !== "apple" || !expected || isFallbackAdapter !== false)
      observed.bad.push({vendor,architecture,isFallbackAdapter});
    observed.devices++;
    observed.adapter = {vendor,architecture,isFallbackAdapter};
    return request.apply(this,args);
  };
  const seen = new WeakSet();
  const context = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function(...args) {
    const gl = context.apply(this,args);
    if (args[0]==="webgl2" && gl && !seen.has(gl)) {
      const ext = gl.getExtension("WEBGL_debug_renderer_info");
      observed.renderer = ext && gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
      const expected = engine==="webkit" ? /^Apple GPU$/ : /ANGLE Metal Renderer: Apple M\d/;
      if (!expected.test(observed.renderer)) observed.bad.push(observed.renderer);
      seen.add(gl);
      observed.contexts++;
    }
    return gl;
  };
}

export async function checkAppleGPU(page,backend,stage) {
  const result = await page.evaluate(() => window.observed);
  assert.deepEqual(result.bad,[]);
  assert.equal(result.devices>0,backend==="WebGPU",stage+" WebGPU");
  assert.equal(result.contexts>0,backend==="WebGL 2",stage+" WebGL 2");
  return result;
}
