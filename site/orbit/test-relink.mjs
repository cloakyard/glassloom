// Cold WebGL context loss during the first dense frame. Reproduce iOS's
// INVALID_VALUE before the first full draw on the replacement context.
import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";
import {chromium} from "playwright";

function inject({cold,code,repeat}) {
  Object.defineProperty(navigator,"gpu",{value:undefined});
  const proto=WebGL2RenderingContext.prototype;
  const {getError,clientWaitSync,linkProgram,deleteProgram,texStorage2D}=proto;
  const trace=window.trace={restores:0,links:0,deleted:0,errors:0,storage:0};
  const glass=gl=>gl.canvas.id==="glass";
  let armed=false;
  proto.linkProgram=function(program) {
    if (glass(this)) {
      trace.links++;
      armed=true;
    }
    return linkProgram.call(this,program);
  };
  proto.deleteProgram=function(program) {
    if (glass(this) && program) trace.deleted++;
    return deleteProgram.call(this,program);
  };
  proto.texStorage2D=function(...args) {
    if (glass(this)) trace.storage++;
    return texStorage2D.apply(this,args);
  };
  proto.getError=function() {
    const error=getError.call(this);
    if (error || !glass(this) || !armed) return error;
    armed=false;
    if (cold || trace.restores) {
      if (trace.storage) throw Error("Unexpected frame storage before setup completed");
      if (repeat || !trace.errors) {
        trace.errors++;
        return this[code];
      }
    }
    return error;
  };
  if (!cold) proto.clientWaitSync=function(...args) {
    if (!glass(this) || !trace.storage) return clientWaitSync.apply(this,args);
    proto.clientWaitSync=clientWaitSync;
    const loss=this.getExtension("WEBGL_lose_context");
    this.canvas.addEventListener("webglcontextlost",()=>setTimeout(()=>loss.restoreContext(),50),{once:true});
    this.canvas.addEventListener("webglcontextrestored",()=>{
      trace.restores++;
      trace.links=trace.deleted=trace.storage=0;
    },{once:true});
    loss.loseContext();
    return this.WAIT_FAILED;
  };
}

async function check(browser,file,scenario) {
  const {cold,code,repeat}=scenario;
  const relink=!cold && code==="INVALID_VALUE", live=relink && !repeat;
  const page=await browser.newPage({viewport:{width:402,height:874},deviceScaleFactor:3,
    offline:true,isMobile:true,hasTouch:true});
  try {
    const errors=[],warnings=[];
    page.on("pageerror",e=>errors.push(e.message));
    page.on("console",message=>{
      if (message.text().startsWith("Glassloom rebuilding restored WebGL pipeline")) warnings.push(message.text());
    });
    await page.addInitScript(inject,scenario);
    await page.goto(file,{waitUntil:"domcontentloaded"});
    await page.waitForFunction(()=>trace.errors && (
      document.querySelector("#player[data-gl-live]") || !document.querySelector("#retry").hidden));
    const trace=await page.evaluate(()=>window.trace);
    assert.equal(trace.restores,Number(!cold));
    assert.equal(trace.errors,repeat ? 2 : 1);
    assert.equal(trace.links,relink ? 4 : 2);
    assert.equal(trace.deleted,trace.links-(live ? 2 : 0));
    assert.equal(!!trace.storage,live);
    assert.equal(warnings.length,Number(relink));
    assert.equal(await page.locator("#renderer").textContent(),live ? "WebGL 2" : "Solid");
    if (live) {
      assert.equal(await page.locator("#glass").evaluate(e=>e.width),402);
      // A successful relink cannot grant another automatic recovery.
      await page.evaluate(()=>{
        const el=document.querySelector("#glass");
        const loss=el.getContext("webgl2").getExtension("WEBGL_lose_context");
        el.addEventListener("webglcontextlost",()=>setTimeout(()=>loss.restoreContext(),50),{once:true});
        loss.loseContext();
      });
      await page.waitForFunction(()=>!document.querySelector("#retry").hidden);
      assert.match(await page.locator("#detail").textContent(),/lost again/);
      assert.equal(await page.evaluate(()=>window.trace.links),trace.links);
    }
    assert.deepEqual(errors,[]);
    console.log(scenario,trace);
  } finally { await page.close(); }
}

if (process.argv.length!==3) throw Error("Use node site/orbit/test-relink.mjs Orbit.html");
const browser=await chromium.launch({args:["--use-angle=swiftshader","--enable-unsafe-swiftshader"]});
try {
  for (const scenario of [
    {code:"INVALID_VALUE"},
    {code:"INVALID_VALUE",repeat:true},
    {code:"INVALID_VALUE",cold:true},
    {code:"INVALID_OPERATION"},
    {code:"OUT_OF_MEMORY"},
  ]) await check(browser,pathToFileURL(process.argv[2]).href,scenario);
} finally { await browser.close(); }
