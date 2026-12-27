// Exercise the optional diagnostic on an isolated real WebGL context.
import assert from "node:assert/strict";
import {chromium} from "playwright";
import {traceWebGLCopies} from "./check-backdrop-reuse.mjs";

const browser = await chromium.launch({args:["--use-angle=swiftshader","--enable-unsafe-swiftshader"]});
try {
  for (const enabled of [false,true]) {
    const page = await browser.newPage();
    if (enabled) await page.evaluate(traceWebGLCopies);
    const result = await page.evaluate(() => {
      const trace = window.webglCopies;
      if (trace) trace.frame = () => "reference frame 7";
      const gl = document.createElement("canvas").getContext("webgl2",{antialias:false});
      const fbo = gl.createFramebuffer(), texture = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D,texture);
      gl.texStorage2D(gl.TEXTURE_2D,1,gl.RGBA8,4,4);
      gl.bindFramebuffer(gl.FRAMEBUFFER,fbo);
      gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,texture,0);
      gl.clearColor(1,0,0,1);
      gl.clear(gl.COLOR_BUFFER_BIT);
      const blit = () => gl.blitFramebuffer(0,0,4,4,0,0,4,4,gl.COLOR_BUFFER_BIT,gl.NEAREST);
      gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER,null);
      blit();
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER,null);
      const pixel = new Uint8Array(4);
      gl.readPixels(0,0,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel);
      const clean = gl.getError();
      // The same framebuffer on both sides must fail with or without
      // tracing. Keep an independent subsequent error visible as well.
      gl.bindFramebuffer(gl.FRAMEBUFFER,fbo);
      blit();
      const first = gl.getError();
      gl.enable(0xffff);
      const errors = [clean,first,gl.getError(),gl.getError()];
      gl.deleteFramebuffer(fbo);
      gl.deleteTexture(texture);
      return {pixel:[...pixel],errors,message:trace?.first};
    });
    assert.deepEqual(result.pixel,[255,0,0,255]);
    assert.deepEqual(result.errors,[0,0x502,0x500,0]);
    if (enabled) assert.match(result.message,/reference frame 7 step 2 after blitFramebuffer FBO 1 to FBO 1 .*\(0x502\)/);
    else assert.equal(result.message,undefined);
    await page.close();
  }
  console.log("WebGL copy trace preserved pixels and both errors in Chromium",browser.version());
} finally { await browser.close(); }
