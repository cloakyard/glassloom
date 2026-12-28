// Hold only the first post-draw fence. Use real programs, textures, draws
// and sync objects, including the separate link fence on drivers without KHR.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,readdir,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {test} from "node:test";
import {fileURLToPath} from "node:url";
import {launch} from "./inspect/adapter.mjs";

async function mount({version,failures,fault,controls}) {
  const {mountSurface,loadShader}=await import("/"+version+"/index.mjs");
  const [art,canvas]=document.querySelectorAll("canvas");
  const target=document.querySelector("div");
  const trace=window.probe={hold:true,draws:0,blits:0,validated:0,unchecked:0,polls:0,blocking:0,
    deleted:0,refused:0,signalled:false,failures,injected:[],live:0,reason:null,last:null};
  const proto=WebGL2RenderingContext.prototype;
  const {drawArrays,blitFramebuffer,getError,fenceSync,clientWaitSync,deleteSync}=proto;
  let firstFence;
  proto.drawArrays=function(...args) {
    trace.draws++;
    return drawArrays.apply(this,args);
  };
  proto.blitFramebuffer=function(...args) {
    trace.blits++;
    return blitFramebuffer.apply(this,args);
  };
  proto.fenceSync=function(...args) {
    if (trace.draws && fault==="create") {
      trace.refused++;
      return null;
    }
    const sync=fenceSync.apply(this,args);
    if (trace.draws) firstFence ??= sync;
    return sync;
  };
  proto.clientWaitSync=function(sync,flags,timeout) {
    if (sync!==firstFence) return clientWaitSync.call(this,sync,flags,timeout);
    trace.polls++;
    if (flags!==0 || timeout!==0) trace.blocking++;
    if (trace.hold) return this.TIMEOUT_EXPIRED;
    if (fault==="wait") return this.WAIT_FAILED;
    const result=clientWaitSync.call(this,sync,flags,timeout);
    if (result===this.CONDITION_SATISFIED || result===this.ALREADY_SIGNALED) trace.signalled=true;
    return result;
  };
  proto.deleteSync=function(sync) {
    if (sync===firstFence) trace.deleted++;
    return deleteSync.call(this,sync);
  };
  let checked=0;
  proto.getError=function() {
    const real=getError.call(this);
    // Fail only the check after a new lens draw. Never replace a real
    // error or consume an injection in the setup or allocation checks.
    if (trace.draws!==checked && real===this.NO_ERROR) {
      checked=trace.draws;
      if (trace.failures.length) {
        const error=trace.failures.shift();
        trace.injected.push(error);
        return this[error];
      }
      trace.validated=checked;
    }
    return real;
  };
  const material=()=>({radius:14,strength:.5,role:controls ? "button" : undefined});
  window.surface=mountSurface({art,canvas,webgpu:false,overlay:true,shader:loadShader,
    preferStandalone:controls ? "controls" : false,
    layers:[{target,material,present({live}) {
      if (!live) return;
      trace.live++;
      if (!trace.validated || trace.validated!==trace.draws) trace.unchecked++;
    }}],
    backdropKey:()=>target.style.left,
    paintBackdrop(el) {
      const ctx=el.getContext("2d");
      ctx.fillStyle=target.style.left ? "#0033dd" : "#dd3300";
      ctx.fillRect(0,0,el.width,el.height);
    },
    onState({backend,reason}) {
      trace.reason=reason;
      if (!backend || trace.last?.draws===trace.draws) return;
      // Sample in the presentation callback. The default WebGL buffer
      // need not survive until the next animation frame.
      const ctx=document.createElement("canvas").getContext("2d");
      ctx.drawImage(canvas,0,0,160,64);
      const pixel=x=>Array.from(ctx.getImageData(x,32,1,1).data);
      trace.last={backend,hidden:canvas.hidden,width:canvas.width,draws:trace.draws,
        left:pixel(32),right:pixel(128)};
    }});
}

test("packaged WebGL 2 first-frame validation at automatic 2×",async t=>{
  const supplied=process.env.GLASSLOOM_WEB_PACKAGE;
  const scratch=supplied ? null : await mkdtemp(join(tmpdir(),"glassloom-validate-"));
  const folder=supplied ? resolve(supplied) : join(scratch,"web");
  if (scratch) {
    t.after(()=>rm(scratch,{recursive:true,force:true}));
    execFileSync(process.execPath,[fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url)),folder]);
  }
  const versions=(await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
  assert.equal(versions.length,1);
  const browser=await launch();
  t.after(()=>browser.close());
  t.diagnostic(versions[0]+" on Chromium "+browser.version());
  for (const {name,failures=[],interrupt,move,loss,fault,controls,fatal} of [
    {name:"a moving button shows current geometry and artwork during confirmation",move:true,controls:true},
    {name:"replays an unsupported direct pass as a full overlay",failures:["INVALID_OPERATION"],controls:true},
    {name:"stops after one unsupported replay",failures:["INVALID_OPERATION","INVALID_OPERATION"],fatal:"webgl-draw"},
    {name:"recovers at 1× after a late allocation failure",failures:["OUT_OF_MEMORY"]},
    {name:"stops if the 1× draw also runs out of memory",failures:["OUT_OF_MEMORY","OUT_OF_MEMORY"],fatal:"webgl-memory"},
    {name:"a refused fence still requires a valid draw",fault:"create"},
    {name:"a failed wait still requires a valid draw",fault:"wait"},
    {name:"restores an unconfirmed context at 1×",loss:"before"},
    {name:"keeps 2× when restoring a confirmed button",loss:"after",controls:true},
    {name:"a draw failure retires an outstanding confirmation",interrupt:"failure",fatal:"webgl-draw"},
    ...["revoke","suspend","destroy"].map(interrupt=>({name:interrupt+" retires a pending frame",interrupt}))
  ]) await t.test(name,async t=>{
    const page=await browser.newPage({deviceScaleFactor:2});
    t.after(()=>page.close());
    page.setDefaultTimeout(12000);
    const errors=[];
    page.on("pageerror",error=>errors.push(error.message));
    await page.route("**/*",route=>{
      const {origin,pathname}=new URL(route.request().url());
      if (origin!=="http://localhost") return route.abort();
      if (pathname==="/") return route.fulfill({contentType:"text/html",body:`<!doctype html>
        <style>canvas,div{position:fixed;inset:0;width:160px;height:64px}
        div{left:8px;top:8px;width:48px;height:48px}</style>
        <canvas></canvas><canvas hidden></canvas><div></div>`});
      if (!/^\/glassloom-[a-f0-9]{16}\/[\w.-]+\.(mjs|wgsl)$/.test(pathname)) return route.abort();
      return route.fulfill({path:join(folder,pathname)});
    });
    await page.goto("http://localhost/");
    await page.evaluate(mount,{version:versions[0],failures,fault,controls});
    // A failed draw may be replaced before a fence can even be issued.
    const heldFence=!failures.length && fault!=="create";
    if (heldFence) {
      await page.waitForFunction(()=>probe.polls>=2 || probe.reason);
      const held=await page.evaluate(()=>({...probe,hidden:document.querySelectorAll("canvas")[1].hidden}));
      assert.equal(held.reason,null);
      assert.equal(held.draws,1);
      assert.equal(held.deleted,0);
      assert.equal(held.hidden,!held.validated);
      assert.equal(!!held.last,!!held.validated);
      await page.evaluate(async ({move,interrupt})=>{
        if (move) {
          document.querySelector("div").style.left="104px";
          surface.invalidate();
        }
        if (interrupt==="failure") {
          probe.failures.push("INVALID_ENUM");
          surface.invalidate();
        }
        if (interrupt==="revoke") surface.setBackdrop(null);
        if (interrupt==="suspend") surface.setSuspended(true);
        if (interrupt==="destroy") surface.destroy();
        probe.atInterrupt=probe.polls;
        await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      },{move,interrupt});
    }
    if (loss==="after") {
      await page.evaluate(()=>{probe.hold=false;});
      await page.waitForFunction(()=>probe.signalled);
    }
    if (loss) {
      await page.evaluate(()=>{
        const canvas=document.querySelectorAll("canvas")[1];
        window.loss=canvas.getContext("webgl2").getExtension("WEBGL_lose_context");
        window.loss.loseContext();
      });
      await page.waitForFunction(()=>probe.reason==="webgl-lost");
      assert.equal(await page.evaluate(()=>document.querySelectorAll("canvas")[1].hidden),true);
      await page.evaluate(()=>window.loss.restoreContext());
    }
    await page.evaluate(()=>{probe.hold=false;});
    if (fatal) await page.waitForFunction(()=>probe.reason);
    else if (!interrupt) await page.waitForFunction(({loss,move,heldFence})=>
      probe.last && (!(loss || move) || probe.last.draws>1) && (!heldFence || probe.deleted),
      {loss,move,heldFence});
    const end=await page.evaluate(async ()=>{
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      const [art,canvas]=document.querySelectorAll("canvas");
      const state={...probe,hidden:canvas.hidden,widths:[art.width,canvas.width]};
      surface.destroy();
      return state;
    });
    assert.deepEqual(errors,[]);
    assert.equal(end.blocking,0);
    assert.equal(end.unchecked,0,"a layer presented an unvalidated draw");
    if (heldFence) assert.equal(end.deleted,1);
    if (fault==="create") {
      assert.equal(end.refused,1);
      assert.equal(end.polls,0);
      assert.equal(end.deleted,0);
    }
    assert.deepEqual(end.injected,interrupt==="failure" ? ["INVALID_ENUM"] : failures);
    if (fatal) {
      assert.equal(end.reason,fatal);
      assert.equal(end.hidden,true);
      if (!interrupt) {
        assert.equal(end.live,0);
        assert.equal(end.draws,2);
      }
      return;
    }
    if (interrupt) {
      assert.equal(end.polls,end.atInterrupt);
      assert.deepEqual(end.widths,[1,1]);
      assert.equal(end.hidden,true);
      return;
    }
    if (heldFence) assert.equal(end.signalled,!fault && loss!=="before");
    assert.equal(end.reason,null);
    assert.equal(end.last.backend,"WebGL 2");
    assert.equal(end.last.hidden,false);
    assert.equal(end.last.width,failures[0]==="OUT_OF_MEMORY" || loss==="before" ? 160 : 320);
    if (failures[0]==="INVALID_OPERATION") assert.ok(end.blits>0,"missing full-overlay copy");
    const [red,,blue,alpha]=end.last[move ? "right" : "left"];
    assert.ok(alpha>0,"visible lens is empty");
    assert.ok(move ? blue>red : red>blue,"stale artwork");
    assert.equal(end.last[move ? "left" : "right"][3],0,"stale lens remains");
  });
});
