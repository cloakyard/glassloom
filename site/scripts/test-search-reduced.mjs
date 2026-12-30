// Check both the solid marker and the ink texture supplied to the glass renderer.
// Run node site/scripts/test-search-reduced.mjs with an optional GLASSLOOM_WEB_PACKAGE.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,readdir,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const html=`<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/layout.css"><link rel="stylesheet" href="/editor.css">
<style>body{margin:0}main{margin-top:18px}</style>
<section id="map-pane">Map</section><section id="trips-pane">Trips</section>
<main>
  <div data-gl-tab-rail><nav class="gl-destinations">
    <div data-gl-section="places" role="tablist">
      <button id="map" role="tab" aria-controls="map-pane">Map</button>
      <button id="trips" role="tab" aria-controls="trips-pane">Trips</button>
    </div>
  </nav></div>
  <div data-gl-search-field>
    <button id="find" type="button"><span>Search</span></button>
    <input type="search" aria-label="Search places" inert>
  </div>
  <button id="back" type="button" data-gl-search-back inert><span>Back</span></button>
  <button type="button" data-gl-search-close inert><span>Close</span></button>
</main>`;

async function mount(dir) {
  document.documentElement.dir=dir;
  const {mountTabDock,mountTabSearch}=await import("/index.mjs");
  const root=document.querySelector("main"), bar=document.querySelector("nav");
  const edits=[];
  const dock=mountTabDock(bar,{selection:"trips",adaptive:{container:root},onChange:id=>edits.push(id)});
  const view=mountTabSearch(root,dock);
  // A fresh WebKit query can report the new preference one frame
  // before the mounted controls receive it. Observe both transitions.
  const motion=matchMedia("(prefers-reduced-motion: reduce)");
  motion.addEventListener("change",event=>{window.reduced=event.matches});
  const box=id=>document.getElementById(id).getBoundingClientRect();
  // Dispatch where implicit touch capture would deliver the contact.
  window.contact=(type,id="map")=>{
    const r=box(id);
    document.getElementById("map").dispatchEvent(new PointerEvent(type,{
      pointerType:"touch",pointerId:72,isPrimary:true,bubbles:true,cancelable:true,
      button:0,buttons:+(type==="pointerdown" || type==="pointermove"),
      clientX:r.left+r.width/2,clientY:r.top+r.height/2,
    }));
  };
  window.read=()=>{
    const rail=bar.getBoundingClientRect(), marker=dock.indicator;
    const canvas=view.layers[0].material(rail,2,false).foreground;
    // Sample inside the selection wash, above the letterforms.
    const ctx=canvas.getContext("2d");
    const pixel=id=>{
      const b=box(id);
      const x=Math.round((b.x+b.width/2-rail.x)*canvas.width/rail.width);
      return [...ctx.getImageData(x,Math.round(canvas.height/4),1,1).data];
    };
    return {stage:view.stage,highlight:bar.querySelector("[data-gl-highlight]")?.id,
      opacity:+getComputedStyle(marker).opacity,left:marker.getBoundingClientRect().left,
      map:box("map").left,trips:box("trips").left,animations:marker.getAnimations().length,
      ink:["map","trips","back"].map(pixel),value:dock.value,focus:document.activeElement.id,edits};
  };
}

async function run(engine,folder) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({viewport:{width:820,height:1180},deviceScaleFactor:2,
      hasTouch:true,isMobile:engine!==firefox,colorScheme:"light"});
    page.setDefaultTimeout(5000);
    await page.route("http://localhost/**",route=>{
      const file=new URL(route.request().url()).pathname;
      return route.fulfill(file==="/"?{contentType:"text/html",body:html}:{path:join(folder,file)});
    });
    for (const dir of ["ltr","rtl"]) {
      await page.emulateMedia({reducedMotion:"reduce"});
      await page.goto("http://localhost/");
      await page.evaluate(mount,dir);
      await page.locator("#find").tap();
      await page.waitForFunction(()=>document.querySelector("main").dataset.glTabSearch==="selected");
      const initial=await page.evaluate(()=>window.read());
      const [plate,other,wash]=initial.ink;
      assert.deepEqual(plate,other);
      assert.notDeepEqual(plate,wash);
      const check=async (preview,committed=false)=>{
        const s=await page.evaluate(()=>window.read());
        assert.equal(s.stage,committed?"tabs":"selected");
        assert.equal(s.value,committed?"map":"trips");
        assert.equal(s.focus,committed?"map":"back");
        assert.deepEqual(s.edits,committed?["map"]:[]);
        assert.equal(s.animations,0);
        assert.equal(s.highlight,committed?undefined:preview);
        assert.equal(s.opacity,Number(!!preview));
        if (preview) assert(Math.abs(s.left-s[preview])<.15,JSON.stringify(s));
        assert.deepEqual(s.ink,["map","trips","back"].map(id=>id===(preview??"back")?wash:plate));
      };
      const contact=(type,id)=>page.evaluate(([type,id])=>window.contact(type,id),[type,id]);
      await check();
      await contact("pointerdown");
      await check("map");
      await contact("pointermove","trips");
      await check("trips");
      await contact("pointercancel","trips");
      await check();
      // Turn off motion while a finger is still on an uncommitted tab.
      // There has been no pointermove and thus no drag target yet.
      await page.emulateMedia({reducedMotion:"no-preference"});
      await page.waitForFunction(()=>window.reduced===false);
      assert.equal(await page.evaluate(()=>{
        window.contact("pointerdown");
        return document.querySelector(".gl-selection").getAnimations().length;
      }),1,"The press must start a glide before Reduce Motion interrupts it");
      await page.emulateMedia({reducedMotion:"reduce"});
      await page.waitForFunction(()=>window.reduced===true &&
        document.querySelector(".gl-selection").getAnimations().length===0);
      await check("map");
      await contact("pointerup");
      await check("map",true);
      // Leave ordinary mouse presses to the browser. A horizontal
      // drag must move both the solid marker and the glass wash.
      await page.locator("#find").tap();
      await page.waitForFunction(()=>document.querySelector("main").dataset.glTabSearch==="selected");
      const mouse=async preview=>{
        const s=await page.evaluate(()=>window.read());
        assert.equal(s.stage,"selected");
        assert.equal(s.value,"map");
        assert.equal(s.focus,"map","A mouse press leaves focus on the original tab");
        assert.equal(s.animations,0);
        assert.deepEqual(s.edits,["map"]);
        assert.equal(s.highlight,preview);
        assert.equal(s.opacity,Number(!!preview));
        if (preview) assert(Math.abs(s.left-s[preview])<.15,JSON.stringify(s));
        const picked=["map","trips","back"].indexOf(preview??"back");
        const rest=s.ink.filter((_,i)=>i!==picked);
        assert.deepEqual(rest[0],rest[1]);
        assert.notDeepEqual(s.ink[picked],rest[0]);
      };
      const start=await page.locator("#map").boundingBox();
      const end=await page.locator("#trips").boundingBox();
      const x=start.x+start.width/2, y=start.y+start.height/2, dest=end.x+end.width/2;
      await page.mouse.move(x,y);
      await page.mouse.down();
      await mouse();
      await page.mouse.move(x+Math.sign(dest-x)*12,y);
      await mouse("map");
      await page.mouse.move(dest,y);
      await mouse("trips");
      await page.mouse.move(dest,y+110);
      await page.mouse.up();
      await mouse();
      await page.locator("#trips").click();
      const click=await page.evaluate(()=>window.read());
      assert.equal(click.stage,"tabs");
      assert.equal(click.focus,"trips");
      assert.equal(click.value,"trips");
      assert.deepEqual(click.edits,["map","trips"]);
      console.log(engine.name(),browser.version(),dir,"Search preview, drag, cancel, preference change, commit and mouse click passed");
    }
    assert.deepEqual(await page.pageErrors(),[]);
  } finally {await browser.close();}
}

const supplied=process.env.GLASSLOOM_WEB_PACKAGE;
const scratch=supplied?null:await mkdtemp(join(tmpdir(),"glassloom-search-reduced-"));
try {
  const folder=supplied?resolve(supplied):join(scratch,"web");
  if (!supplied) execFileSync(process.execPath,[fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url)),folder]);
  const versions=(await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
  assert.equal(versions.length,1);
  for (const engine of [chromium,firefox,webkit]) await run(engine,join(folder,versions[0]));
} finally {
  if (scratch) await rm(scratch,{recursive:true,force:true});
}
