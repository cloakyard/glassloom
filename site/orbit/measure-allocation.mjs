// Compare WebGL allocation requests at equal CSS size. The failed draw is
// synthetic. These byte counts exclude driver alignment and live residency.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {pathToFileURL} from "node:url";
import {chromium} from "playwright";

const flags = process.argv.slice(3);
if (!process.argv[2] || flags.some(flag=>!["--apple-gpu","--verify"].includes(flag)))
  throw Error("Use node site/orbit/measure-allocation.mjs Orbit.html [--apple-gpu] [--verify]");
const html = process.argv[2];
const apple = flags.includes("--apple-gpu");
const browser = await chromium.launch({args:apple ? ["--enable-gpu"] : ["--use-angle=swiftshader","--enable-unsafe-swiftshader"]});

async function launch(scale, fail, rejectCopy=false) {
  const page = await browser.newPage({offline:true,viewport:{width:820,height:1180},deviceScaleFactor:scale,
    isMobile:true,hasTouch:true});
  try {
    await page.addInitScript(({fail,rejectCopy})=>{
      Object.defineProperty(navigator,"gpu",{value:{requestAdapter:async()=>null}});
      const proto = WebGL2RenderingContext.prototype;
      const {texStorage2D,texImage2D,drawArrays,getError,blitFramebuffer} = proto;
      let rejected = false;
      const calls = window.attempts = [];
      function attempt(gl) {
        const {width,height} = gl.canvas;
        const last = calls.at(-1);
        if (last && last.width===width && last.height===height) return last;
        const next = {width,height,draws:0,textures:[]};
        calls.push(next);
        return next;
      }
      function pending(gl) {
        return gl.canvas.id==="glass" && !document.querySelector("#player[data-gl-live]");
      }
      proto.texStorage2D = function(target,levels,format,width,height) {
        if (pending(this)) {
          if (format!==this.RGBA8) throw Error("Unexpected texture format");
          attempt(this).textures.push({width,height,levels});
        }
        return texStorage2D.apply(this,arguments);
      };
      proto.texImage2D = function(target,level,format,layout,type,image) {
        if (pending(this)) {
          if (level || format!==this.RGBA || type!==this.UNSIGNED_BYTE || !image.width)
            throw Error("Unexpected foreground allocation");
          attempt(this).textures.push({width:image.width,height:image.height,levels:1,foreground:true});
        }
        return texImage2D.apply(this,arguments);
      };
      proto.drawArrays = function(...args) {
        if (pending(this)) attempt(this).draws++;
        return drawArrays.apply(this,args);
      };
      // Fail only the first flipped read from the system framebuffer
      // on recovery. A normal presentation flips the destination.
      if (rejectCopy) proto.blitFramebuffer = function(...args) {
        if (pending(this) && calls.length===2 && args[1]>args[3] && !this.getParameter(this.READ_FRAMEBUFFER_BINDING)) {
          proto.blitFramebuffer = blitFramebuffer;
          calls[1].rejected = rejected = true;
          return;
        }
        return blitFramebuffer.apply(this,args);
      };
      proto.getError = function() {
        const code = getError.call(this);
        if (!code && rejected && pending(this)) {
          rejected = false;
          return this.INVALID_OPERATION;
        }
        if (fail && !code && pending(this) && calls.at(-1)?.draws) {
          fail = false;
          calls.at(-1).injected = true;
          return this.OUT_OF_MEMORY;
        }
        return code;
      };
    },{fail,rejectCopy});
    await page.goto(pathToFileURL(html).href,{waitUntil:"domcontentloaded"});
    await page.waitForFunction(()=>document.querySelector("#player[data-gl-live]") &&
      document.querySelector("#renderer").textContent==="WebGL 2");
    const {attempts,renderer} = await page.evaluate(()=>{
      const gl = document.querySelector("#glass").getContext("webgl2");
      const debug = gl.getExtension("WEBGL_debug_renderer_info");
      return {attempts:window.attempts,renderer:debug && gl.getParameter(debug.UNMASKED_RENDERER_WEBGL)};
    });
    assert.match(renderer,apple ? /ANGLE Metal Renderer: Apple M\d/ : /SwiftShader/);
    for (const attempt of attempts) {
      let bytes = 0;
      for (const {width,height,levels} of attempt.textures)
        for (let i=0;i<levels;i++) bytes += Math.max(width>>i,1)*Math.max(height>>i,1)*4;
      attempt.requestedTextureBytes = bytes;
      assert(bytes>0 && attempt.draws>0);
    }
    assert.equal(attempts.length,fail ? 2 : 1);
    assert.equal(Boolean(attempts[0].injected),fail);
    assert.equal(Boolean(attempts.at(-1).rejected),rejectCopy);
    if (fail) {
      // Compare the whole composition at rest, under a sustained touch
      // and after release. The injected error belongs to startup only.
      const sha256 = attempts.at(-1).screenshots = {};
      async function capture(state) {
        assert(await page.locator("#player[data-gl-live]").isVisible());
        await page.evaluate(async ()=>{
          const gl = document.querySelector("#glass").getContext("webgl2");
          gl.finish();
          if (gl.isContextLost() || gl.getError()) throw Error("Live glass failed");
          await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
        });
        sha256[state] = createHash("sha256").update(await page.screenshot()).digest("hex");
      }
      await page.waitForTimeout(450);
      await capture("initial");
      const thumb = await page.locator("#thumb").boundingBox();
      // A busy GPU can present different intermediate thumb shapes on
      // two real-time holds. Feed the same 60 frame times to each spring,
      // retaining browser touch dispatch, frame scheduling and painting.
      await page.evaluate(()=>{
        const raf = requestAnimationFrame.bind(window);
        let time;
        for (const type of ["pointerdown","pointerup"]) addEventListener(type,e=>{
          const start = time = Math.max(time ?? 0,e.timeStamp);
          let n = 0;
          const tick = ()=>{
            time = start + ++n*1000/60;
            if (n<60) raf(tick);
            else window.poseReady = type;
          };
          raf(tick);
        },{capture:true,once:true});
        window.requestAnimationFrame = fn=>raf(stamp=>fn(time ?? stamp));
      });
      const session = await page.context().newCDPSession(page);
      await session.send("Input.dispatchTouchEvent",{type:"touchStart",
        touchPoints:[{x:thumb.x+thumb.width/2,y:thumb.y+thumb.height/2}]});
      await page.waitForFunction(()=>window.poseReady==="pointerdown");
      assert(await page.locator('#thumb[data-lift="1"][data-gl-live]').isVisible());
      await capture("held");
      await session.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
      await page.waitForFunction(()=>window.poseReady==="pointerup");
      assert(await page.locator("#thumb:not([data-lift])").isVisible());
      assert.equal(await page.locator("#thumb").evaluate(el=>el.style.transform),"");
      await capture("settled");
      assert.notEqual(sha256.initial,sha256.held);
      assert.equal(sha256.initial,sha256.settled,"The stationary touch left a visible mark");
    }
    return {attempts,renderer};
  } finally { await page.close(); }
}

try {
  const {attempts:normal,renderer} = await launch(2,false);
  const {attempts:retry,renderer:retryRenderer} = await launch(2,true);
  const {attempts:single,renderer:singleRenderer} = await launch(1,false);
  assert.equal(retryRenderer,renderer);
  assert.equal(singleRenderer,renderer);
  assert.deepEqual(single.map(a=>[a.width,a.height]),[[820,1180]]);
  assert.deepEqual(retry.map(a=>[a.width,a.height]),[...normal,...single].map(a=>[a.width,a.height]));
  assert(normal[0].width>820 && normal[0].height>1180);
  const htmlSha256 = createHash("sha256").update(readFileSync(html)).digest("hex");
  const report = {htmlSha256,chromium:browser.version(),renderer,normal,retry,single};
  if (flags.includes("--verify")) {
    const {attempts:blocked,renderer:blockedRenderer} = await launch(2,true,true);
    assert.equal(blockedRenderer,renderer);
    const direct = retry[1], fallback = blocked[1];
    // Recovery validates the backdrop before uploading foreground ink.
    // Normal startup can preload it. Compare every request, including
    // duplicates, without changing the order recorded in the report.
    const allocations = list => list.toSorted((a,b) =>
      Number(!!a.foreground)-Number(!!b.foreground) ||
      a.width-b.width || a.height-b.height || a.levels-b.levels);
    assert.deepEqual(allocations(direct.textures),allocations(single[0].textures),
      "Automatic recovery changed the texture requests");
    const target = {width:direct.width,height:direct.height,levels:1};
    assert.deepEqual(allocations(fallback.textures),allocations([...direct.textures,target]),
      "Rejected copy must add exactly one full-size texture");
    assert.deepEqual(fallback.screenshots,direct.screenshots,"Offscreen retry changed the glass");
    assert.equal(fallback.requestedTextureBytes-direct.requestedTextureBytes,
      direct.width*direct.height*4,"Expected exactly one extra target when the copy is rejected");
    assert(fallback.draws>direct.draws,"Rejected copy was not replayed");
    report.blocked = blocked;
  }
  console.log(JSON.stringify(report,null,2));
} finally { await browser.close(); }
