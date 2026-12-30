// Replay both clean 300 ms holds through the same instrumentation as
// the quick taps. Then interrupt a real browser drag without seeking time.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,readFile,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium} from "playwright";
import {installAdapterProbe,launch,verifyAdapter} from "./inspect/adapter.mjs";
import {withTouch} from "./inspect/contact.mjs";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const path=name=>fileURLToPath(new URL(name,import.meta.url));
const round=n=>Number(n.toFixed(2));
// Match the same 20 pt spacing as scripts/check-tablet-repeats.py.
const positions=[450,430,410,390,370,350,330,310];
const captures=["one","two"];
const hardware=process.argv[2]==="--hardware";
const [output,...extra]=process.argv.slice(hardware ? 3 : 2);
if (extra.length || output?.startsWith("-")) throw Error("Usage: test-search-hold.mjs [--hardware] [report.json]");

// The tablet runner expects two flights. Remap only the take numbers
// and preserve every undecodable pose so the browser clock still ticks.
async function holds(file) {
  const header="take,frame,ms,left,right,center,width";
  const lines=[header],references=[];
  for (const [i,name] of captures.entries()) {
    const csv=path("../../evidence/interaction/convergence/search-web/tablet/repeats/"+name+"/lens.csv");
    const [first,...rows]=(await readFile(csv,"utf8")).trim().split(/\r?\n/);
    assert.equal(first,header);
    const held=rows.filter(r=>r.startsWith("3,"));
    for (const row of held) lines.push((i+1)+row.slice(1));
    const poses=held.slice(1).map(line=>{
      const [,,ms,,,x,w]=line.split(",");
      return {ms:Number(ms),x:x ? Number(x) : null,width:w ? Number(w) : null};
    });
    assert(poses[0].ms < -270 && poses[0].ms > -320);
    references.push(poses);
  }
  await writeFile(file,lines.join("\n")+"\n");
  return references;
}

// Width at the first crossing avoids equating capture time to touch
// delivery. Only interpolate across two adjacent, resolved contours.
function shape(held) {
  const widths=positions.map(target=>{
    const i=held.findIndex(p=>p.x!=null && p.x<=target);
    const a=held[i-1],b=held[i];
    assert(a?.x>target && a.width>0 && b.width>0,"Unresolved crossing at "+target);
    return round(a.width+(b.width-a.width)*(a.x-target)/(a.x-b.x));
  });
  const peak=held.reduce((a,b)=>b.width>a.width ? b : a);
  return {widths,peakAfterDownMs:round(peak.ms-held[0].ms),peakWidth:peak.width,
    liftCenter:held.at(-1).x,liftWidth:held.at(-1).width};
}

function compare(run,native) {
  assert.deepEqual(run.samples.map(r=>r[0]),native.map(p=>p.ms));
  const web=run.samples.filter(r=>r[0]<=0).map(([ms,x,width,alpha,plate,span,fill])=>{
    if (hardware && (alpha===null || fill>alpha)) return {ms,x:plate,width:span};
    return {ms,x,width};
  });
  assert(web.every(p=>p.x>0 && p.width>0));
  assert.equal(web.at(-1).ms,0);
  const held=native.slice(0,web.length);
  const reference=shape(held),replay=shape(web);
  const gaps=replay.widths.map((w,i)=>Math.abs(w-reference.widths[i]));
  // The CSS silhouette now uses the same projection as the live lens.
  // Apply identical tolerances at each crossing and at peak lift.
  assert(Math.max(...gaps)<3,"Held stretch drift "+gaps);
  assert(Math.abs(reference.peakWidth-replay.peakWidth)<2,"Missing peak");
  assert(Math.abs(reference.liftCenter-replay.liftCenter)<5,"Wrong held slot");
  assert(Math.abs(reference.peakAfterDownMs-replay.peakAfterDownMs)<17,"Peak timing drift");
  assert(replay.peakWidth>replay.liftWidth+4,"Missing contraction before release");
  assert(run.landing.count>=27 && run.landing.center.mae<1 && run.landing.width.mae<2.6);
  assert.deepEqual(run.rest,[304.5,81]);
  return {capture:captures[run.take-1],liftMs:run.lift,reference,replay,
    matchedWidthMAE:round(gaps.reduce((a,b)=>a+b)/gaps.length),landing:run.landing};
}

async function interrupt(browser,folder,backend,reducedMotion) {
  const page=await browser.newPage({viewport:{width:820,height:1180},deviceScaleFactor:2,
    isMobile:true,hasTouch:true,reducedMotion});
  page.setDefaultTimeout(10000);
  try {
    if (backend==="WebGPU") await installAdapterProbe(page,"hardware");
    else if (backend==="WebGL 2") await page.addInitScript(()=>Object.defineProperty(navigator,"gpu",{value:undefined}));
    else await page.addInitScript(disableGlassAPIs);
    await page.route("http://localhost/**",route=>route.fulfill({path:join(folder,new URL(route.request().url()).pathname)}));
    if (!hardware && reducedMotion!=="reduce") {
      // Expose only the test page's existing surface for host lifecycle events.
      const app=await readFile(join(folder,"explore.mjs"),"utf8");
      await page.route("http://localhost/explore.mjs",route=>route.fulfill({
        contentType:"text/javascript",
        body:app.replace("surface = mountSurface(","surface = window.holdSurface = mountSurface(")
      }));
    }
    await page.goto("http://localhost/explore.html");
    if (hardware) await page.waitForSelector('#coast[data-renderer="'+backend+'"]');
    await page.getByRole("button",{name:"Search",exact:true}).tap();
    await page.waitForFunction(()=>document.querySelector(".bar").style.getPropertyValue("--gl-search-fold")==="1");
    const points=await page.evaluate(()=>{
      const marker=document.querySelector(".gl-selection");
      const log=window.holdLog={contacts:[],movingOnDown:[],commits:[],stages:[]};
      const face=marker.firstElementChild;
      let incoming,stretch;
      for (const type of ["pointerdown","pointercancel","pointerup"]) {
        window.addEventListener(type,e=>{
          log.contacts.push([type,e.isTrusted,e.pointerType]);
          if (type==="pointerdown") {
            log.movingOnDown.push(!!marker.getAnimations().length);
            if (log.movingOnDown.length===2) {
              incoming=marker.getBoundingClientRect();
              stretch=face.getBoundingClientRect().width/incoming.width;
            }
          }
        },true);
      }
      // The new spring can have advanced by the time pointerdown bubbles.
      // Inspect its first keyframe without pausing the real animation.
      window.addEventListener("pointerdown",()=>{
        if (!incoming) return;
        const [animation]=marker.getAnimations();
        log.restarted=!!animation;
        if (!animation) return;
        const first=animation.effect.getKeyframes()[0];
        const dock=marker.parentElement;
        const left=dock.getBoundingClientRect().left+dock.clientLeft+new DOMMatrixReadOnly(first.transform).m41;
        const width=parseFloat(first.width ?? marker.style.width);
        const right=left+width;
        log.edgeDelta=Math.max(Math.abs(left-incoming.left),Math.abs(right-incoming.right));
        const scale=face.getBoundingClientRect().width/marker.getBoundingClientRect().width;
        log.widthDelta=Math.abs(stretch*incoming.width-scale*width);
      });
      new MutationObserver(records=>{
        for (const record of records) log.stages.push(record.oldValue);
      }).observe(document.querySelector(".bar"),{attributeFilter:["data-gl-tab-search"],attributeOldValue:true});
      marker.parentElement.addEventListener("click",e=>log.commits.push(e.target.closest("[role=tab]")?.id));
      return Object.fromEntries([...document.querySelectorAll("[role=tab]")].map(el=>{
        const r=el.getBoundingClientRect();
        return [el.id,[r.x+r.width/2,r.y+r.height/2]];
      }));
    });
    const reduce=reducedMotion==="reduce";
    const state=()=>page.evaluate(()=>{
      const dock=document.querySelector(".gl-destinations");
      const flag=name=>dock.hasAttribute("data-gl-"+name);
      const marker=dock.querySelector(".gl-selection");
      const rect=marker.firstElementChild.getBoundingClientRect();
      const active=document.activeElement;
      const slots=[...dock.querySelectorAll("[role=tab]")].map(tab=>{
        const r=tab.getBoundingClientRect(), x=r.x+r.width/2, y=r.y+r.height/2;
        return [tab.id,x,y,r.width,r.height,document.elementFromPoint(x,y)?.closest("[role=tab]")?.id];
      });
      const rail=dock.parentElement;
      const clear=[rail,dock,marker].every(node=>getComputedStyle(node).overflow==="visible");
      return {slots,clear,stage:document.querySelector(".bar").dataset.glTabSearch,
        selected:dock.querySelector("[aria-selected=true]").id,
        hidden:document.querySelector(".story").hidden,focus:active.id || active.ariaLabel,
        pressed:flag("pressed"),tracking:flag("tracking"),grip:flag("accessory-grip"),
        opacity:Number(getComputedStyle(marker).opacity),
        animating:!!marker.getAnimations().length,x:rect.x+rect.width/2,width:rect.width};
    });
    await withTouch(page,async touch=>{
      for (const finish of ["cancel","lift"]) {
        await touch.start(...points.guide);
        await page.waitForTimeout(300);
        for (const target of ["guide","saved","route"]) {
          if (target!=="guide") await touch.move(...points[target]);
          // A changed highlight alone cannot demonstrate a moving lens.
          // Require it to follow the drag and reverse before we interrupt.
          await page.waitForFunction(([id,x])=>{
            const r=document.querySelector(".gl-selection-face").getBoundingClientRect();
            return document.querySelector("#"+id+"[data-gl-highlight]") && Math.abs(r.x+r.width/2-x)<16;
          },[target,points[target][0]]);
          const s=await state();
          assert(s.clear,"A raised lens is clipped");
          for (const [id,x,y,w,h,hit] of s.slots)
            assert.deepEqual([x,y,w,h,hit],[...points[id],81,44,id],"Tab target changed during motion");
          assert(s.stage==="selected" && s.selected==="guide" && s.focus==="Back to tabs" && s.hidden);
          assert(s.pressed && s.tracking===(target!=="guide") && s.grip);
          if (reduce) assert.equal(s.opacity,1,"Reduced motion still needs a visible preview");
          if (reduce) assert(!s.animating && Math.abs(s.x-points[target][0])<.1 && Math.abs(s.width-81)<.1);
        }
        await touch[finish]();
        const s=await state();
        assert(!s.pressed && !s.tracking);
        if (finish==="cancel") {
          assert(s.stage==="selected" && s.selected==="guide" && s.focus==="Back to tabs" && s.hidden);
          if (reduce) {
            assert(!s.grip && !s.animating,"Cancel must return immediately to Search");
            assert.equal(s.opacity,0,"Cancel left a second selection in the row");
          } else assert(s.grip && s.animating,"Missed the return to Search");
        }
      }
    });
    await page.waitForFunction(()=>!document.querySelector("[data-gl-accessory-grip]") &&
      !document.querySelector(".gl-selection").getAnimations().length);
    const final=await state();
    assert(final.stage==="tabs" && final.selected==="route" && final.focus==="route" && !final.hidden);
    assert(Math.abs(final.x-points.route[0])<.1 && Math.abs(final.width-81)<.1);
    const log=await page.evaluate(()=>window.holdLog);
    assert.deepEqual(log.contacts,["pointerdown","pointercancel","pointerdown","pointerup"].map(e=>[e,true,"touch"]));
    assert.deepEqual(log.movingOnDown,[false,!reduce],"Re-grip must interrupt the return");
    assert.equal(log.restarted,!reduce);
    if (!reduce) {
      assert(log.edgeDelta<.05,"Re-grip moved a marker edge by "+log.edgeDelta);
      assert(log.widthDelta<.1,"Re-grip changed the stretched width by "+log.widthDelta);
    }
    assert.deepEqual(log.stages,["selected"]);
    assert.deepEqual(log.commits,["route"]);
    if (!hardware && !reduce) {
      const raised=()=>page.waitForFunction(()=>!!document.querySelector(".gl-selection-face").style.scale);
      const cleared=()=>page.evaluate(()=>{
        const {scale,translate}=document.querySelector(".gl-selection-face").style;
        return [scale,translate];
      });
      await withTouch(page,async touch=>{
        await touch.start(...points.route);
        await touch.move(...points.saved);
        await raised();
        await page.evaluate(()=>window.holdSurface.setSuspended(true));
        assert.deepEqual(await cleared(),["",""],"Sleeping surface kept the tab raised");
        await page.evaluate(()=>window.holdSurface.setSuspended(false));
        await raised();
        await page.evaluate(()=>window.holdSurface.setBackdrop(null));
        assert.deepEqual(await cleared(),["",""],"Revoked backdrop kept the tab raised");
        await touch.cancel();
      });
      assert.deepEqual(await cleared(),["",""]);
    }
    assert.deepEqual(await page.pageErrors(),[]);
    if (backend==="WebGPU") await verifyAdapter(page,"hardware");
    return {reducedMotion,cancel:"Search",movingOnRegrip:log.movingOnDown[1],commits:log.commits,focus:final.focus};
  } finally { await page.close(); }
}

const scratch=await mkdtemp(join(tmpdir(),"glassloom-hold-"));
try {
  const supplied=process.env.GLASSLOOM_WEB_PACKAGE;
  const folder=supplied ? resolve(supplied) : join(scratch,"web");
  if (!supplied) execFileSync(process.execPath,[path("../../ports/web/build.mjs"),folder]);
  const csv=join(scratch,"holds.csv"),raw=join(scratch,"tablet.json");
  const references=await holds(csv);
  const results=[];
  for (const backend of hardware ? ["WebGPU","WebGL 2"] : ["opaque"]) {
    const mode={"WebGPU":"hardware","WebGL 2":"webgl","opaque":"only"}[backend];
    execFileSync(process.execPath,[path("./test-search-tablet.mjs"),"--reference",csv,"--measure-"+mode,raw],
      {env:{...process.env,GLASSLOOM_WEB_PACKAGE:folder}});
    const report=JSON.parse(await readFile(raw,"utf8"));
    for (const browser of report.browsers) {
      assert.deepEqual(browser.runs.map(r=>r.take),[1,2]);
      browser.adapter=browser.runs[0].adapter;
      browser.runs=browser.runs.map((r,i)=>compare(r,references[i]));
      const errors=browser.runs.flatMap(r=>r.replay.widths.map((w,i)=>Math.abs(w-r.reference.widths[i])));
      browser.crossings={count:errors.length,mae:round(errors.reduce((a,b)=>a+b)/errors.length),
        max:round(Math.max(...errors))};
      console.log(backend,browser.engine,"width at matched positions",browser.crossings);
    }
    const browser=hardware ? await launch("hardware") : await chromium.launch();
    try {
      const interruptions=[];
      for (const motion of ["no-preference","reduce"]) interruptions.push(await interrupt(browser,folder,backend,motion));
      console.log(backend,"Chromium drag, reverse, cancel, re-grip and release passed");
      results.push({backend,package:report.package,browsers:report.browsers,interruptions});
    } finally { await browser.close(); }
  }
  if (output) await writeFile(output,JSON.stringify({positions,results},null,2)
    .replace(/\[[\d.,\s-]+\]/g,n=>n.replace(/\s/g,""))+"\n");
} finally { await rm(scratch,{recursive:true,force:true}); }
