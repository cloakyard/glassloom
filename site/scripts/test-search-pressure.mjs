// Check the packaged Coastline dock. Synthetic contact and a controlled clock
// make the first millisecond of the transition directly observable.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

function trace(rtl) {
  document.documentElement.dir=rtl ? "rtl" : "ltr";
  const bar=document.querySelector("[data-gl-tab-search]");
  const field=bar.querySelector("[data-gl-search-field]");
  const button=field.querySelector("button"), face=button.firstElementChild;
  const frames=new Map();
  let now=performance.now(), id=0;
  window.requestAnimationFrame=cb=>{frames.set(++id,cb);return id;};
  window.cancelAnimationFrame=key=>frames.delete(key);
  Object.defineProperty(performance,"now",{configurable:true,value:()=>now});
  function tick(delta) {
    now+=delta;
    const pending=[...frames.keys()];
    for (const key of pending) {
      const cb=frames.get(key);
      frames.delete(key);
      cb?.(now);
    }
  }
  function touch(type,target=button) {
    const box=target.getBoundingClientRect();
    const event=new PointerEvent(type,{pointerId:4,pointerType:"touch",isPrimary:true,
      button:0,buttons:+(type==="pointerdown"),detail:+(type==="click"),bubbles:true,cancelable:true,
      clientX:box.x+box.width/2,clientY:box.y+box.height/2});
    Object.defineProperty(event,"timeStamp",{value:now});
    target.dispatchEvent(event);
  }
  function edges() {
    // The button face is visible until the outer field takes over the ink.
    const owner=bar.hasAttribute("data-gl-search-travel") ? field : face;
    const {left,right,top,bottom}=owner.getBoundingClientRect();
    return rtl ? [innerWidth-right,innerWidth-left,top,bottom] : [left,right,top,bottom];
  }
  function settle() {
    tick(1000);
    tick(16);
    return [bar.dataset.glTabSearch,bar.hasAttribute("data-gl-search-travel"),
      face.style.getPropertyValue("--gl-touch-pressure"),button.inert,...edges()];
  }
  touch("pointerdown");
  tick(220);
  touch("pointercancel");
  const cancelled=settle();
  touch("pointerdown");
  tick(220);
  const held=edges();
  touch("pointerup");
  touch("click");
  tick(0);
  const released=edges();
  tick(1);
  const first=edges();
  // The visual lift can extend into the gap. Keep the editor's target
  // at its unraised bounds until the actual field reaches that spot.
  const term=field.querySelector("input");
  const {left,right,top,bottom}=term.getBoundingClientRect();
  const input=rtl ? [innerWidth-right,innerWidth-left,top,bottom] : [left,right,top,bottom];
  const hits=[315,350].map(x=>document.elementFromPoint(rtl ? innerWidth-x : x,822)===term);
  tick(1000/120-1);
  const at120=edges();
  tick(1000/120);
  const at60=edges();
  const selected=settle();
  touch("click",bar.querySelector("[data-gl-search-back]"));
  return {cancelled,held,released,first,input,hits,at120,at60,selected,returned:settle()};
}

async function test(engine,folder) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({viewport:{width:402,height:874},hasTouch:true});
    page.setDefaultTimeout(5000);
    await page.addInitScript(disableGlassAPIs);
    await page.route("http://localhost/**",route=>route.fulfill({
      path:join(folder,new URL(route.request().url()).pathname)}));
    const load=async()=>{
      await page.goto("http://localhost/explore.html");
      await page.waitForSelector("[data-gl-tab-search]");
    };
    for (const rtl of [false,true]) {
      await load();
      const {cancelled,held,released,first,input,hits,at120,at60,selected,returned}=await page.evaluate(trace,rtl);
      const name=engine.name()+(rtl ? " RTL" : " LTR");
      const rest=["tabs",false,"",false,319,381,791,853];
      assert.deepEqual(cancelled,rest,name+" cancellation");
      assert.deepEqual(returned,rest,name+" return");
      assert.deepEqual(selected,["selected",true,"",true,88,374,798,846],name+" selection");
      assert(Math.abs(held[3]-held[2]-78)<1,name+" missing touch lift");
      for (const sample of [released,first])
        assert(sample.every((edge,i)=>Math.abs(edge-held[i])<1),
          name+" pressure discontinuity "+held+" -> "+sample);
      assert(input.every((edge,i)=>Math.abs(edge-rest[i+4])<.1),name+" editor hit bounds "+input);
      assert.deepEqual(hits,[false,true],name+" editor activation");
      // Keep at least half the 16 px lift through the first 60 Hz interval
      // while the field starts moving toward the tabs.
      for (const sample of [at120,at60])
        assert(sample[3]-sample[2]>70,name+" lost lift before 16.7 ms");
      assert(at60[0]<held[0],name+" field stalled after release");
    }
    // A navigation discards the controlled clock. Use browser keyboard activation.
    await page.emulateMedia({reducedMotion:"reduce"});
    await load();
    const bar=page.locator("[data-gl-tab-search]");
    await page.getByRole("button",{name:"Search",exact:true}).press("Enter");
    assert.equal(await bar.getAttribute("data-gl-tab-search"),"selected");
    assert.equal((await bar.locator("[data-gl-search-field]").boundingBox()).height,48);
    await page.keyboard.press("Escape");
    assert.equal(await bar.getAttribute("data-gl-tab-search"),"tabs");
    assert.deepEqual(await page.pageErrors(),[]);
    console.log(engine.name(),browser.version(),"touch handoff, cancellation, RTL and reduced keyboard passed");
  } finally { await browser.close(); }
}

const supplied=process.env.GLASSLOOM_WEB_PACKAGE;
const scratch=supplied ? null : await mkdtemp(join(tmpdir(),"glassloom-pressure-"));
try {
  const folder=supplied ? resolve(supplied) : join(scratch,"web");
  if (!supplied) execFileSync(process.execPath,[fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url)),folder]);
  const runs=await Promise.allSettled([chromium,firefox,webkit].map(engine=>test(engine,folder)));
  const failures=runs.filter(r=>r.status==="rejected").map(r=>r.reason);
  if (failures.length) throw new AggregateError(failures,"Search pressure checks failed");
} finally {
  if (scratch) await rm(scratch,{recursive:true,force:true});
}
