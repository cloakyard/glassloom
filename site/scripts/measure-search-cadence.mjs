// Observe the live, packaged dock on its own clock. This is a browser
// update and queue trace. GPU completion and scanout require other probes.
import assert from "node:assert/strict";
import {fileURLToPath} from "node:url";
import {readFile} from "node:fs/promises";
import {launch,openScene} from "./inspect/browser.mjs";
import {verifyAdapter} from "./inspect/adapter.mjs";
import {build,sources} from "./inspect/package.mjs";

function observe({traceFrames,tabReturn}) {
  const bar = document.querySelector(".bar");
  let active, idle;
  const submit = GPUQueue.prototype.submit;
  GPUQueue.prototype.submit = function(...args) {
    const value = submit.apply(this,args);
    if (active) active.submits.push(performance.now());
    if (idle) idle.count++;
    return value;
  };
  // Style mutations are batched until the end of the callback. Ignore
  // layout-only changes and avoid forcing style or geometry reads.
  const coordinates = ()=>["fold","edit","pull","recoil"].map(key=>
    parseFloat(bar.style.getPropertyValue("--gl-search-"+key) || "0"));
  let previous = coordinates();
  new MutationObserver(()=>{
    const next = coordinates();
    if (active && next.some((value,i)=>value!==previous[i])) active.updates.push(performance.now());
    previous = next;
  }).observe(bar,{attributes:true,attributeFilter:["style"]});
  const start = ()=>{
    active = {at:performance.now(),updates:[],submits:[]};
    // An independent witness distinguishes a late browser callback from
    // a pause between paints while the browser kept offering frames.
    if (traceFrames) {
      const run=active;
      run.frames=[];
      function sample() {
        if (active!==run) return;
        run.frames.push(performance.now());
        run.next=requestAnimationFrame(sample);
      }
      run.next=requestAnimationFrame(sample);
    }
  };
  if (tabReturn) {
    // A tab takes the lens on down, before the synthetic click that
    // commits it. Watch the inner face through its last visible scale.
    const face=bar.querySelector(".gl-selection-face");
    let transform=face.style.transform;
    new MutationObserver(()=>{
      const next=face.style.transform;
      if (next!==transform && active?.rim) active.rim.push(performance.now());
      transform=next;
    }).observe(face,{attributes:true,attributeFilter:["style"]});
    bar.addEventListener("pointerdown",event=>{
      if (!event.target.closest("#guide")) return;
      if (!event.isTrusted || event.pointerType!=="touch") throw Error("Expected touch");
      start();
      active.rim=[];
    },true);
    bar.addEventListener("pointerup",()=>{
      if (active?.rim) active.up=performance.now();
    },true);
  }
  bar.addEventListener("click",()=>{if (!active?.rim) start();},true);
  bar.addEventListener("keydown",e=>{if (e.key==="Escape") start();},true);
  return async stage=>{
    if (!active) throw Error("Missing activation");
    const until = async ms=>{
      const deadline = performance.now()+ms;
      while (performance.now()<deadline) await new Promise(requestAnimationFrame);
    };
    await until(1000);
    const run = active;
    active = null;
    if (traceFrames) cancelAnimationFrame(run.next);
    if (bar.dataset.glTabSearch!==stage || !run.updates.length || !run.submits.length ||
        !coordinates().every((v,i)=>v===[Number(stage!=="tabs"),Number(stage==="editing"),0,0][i]))
      throw Error("Incomplete "+stage+" transition");
    if (tabReturn && stage==="tabs" && (!(run.up>=run.at) || !run.rim?.length ||
        bar.querySelector("#guide").getAttribute("aria-selected")!=="true"))
      throw Error("Incomplete tab return");
    idle = {count:0};
    await until(250);
    const count = idle.count;
    idle = null;
    const relative = values=>values.map(t=>Math.round((t-run.at)*10)/10);
    return {updates:relative(run.updates),submits:relative(run.submits),idle:count,
      ...(run.rim && {up:relative([run.up])[0],rim:relative(run.rim)}),
      ...(traceFrames && {frames:relative(run.frames)})};
  };
}

// Never include the intentional gap between two separate gestures.
function intervals(phases,key) {
  const times=phases.map(p=>p[key]);
  const gaps=times.flatMap(t=>t.slice(1).map((n,i)=>Math.round((n-t[i])*10)/10)).sort((a,b)=>a-b);
  assert(gaps.length>0);
  const percentile=p=>gaps[Math.ceil(p*gaps.length)-1];
  return {events:times.reduce((total,t)=>total+t.length,0),p50:percentile(.5),p95:percentile(.95),
    max:percentile(1),over25:gaps.filter(n=>n>25).length};
}
function summarize(report) {
  for (const device of report.devices) {
    const {cycles}=device;
    device.summary={};
    for (const name of report.back || report.tabReturn ? ["selected","tabs"] : ["selected","editing","tabs"]) {
      const phases=cycles.map(c=>c[name]);
      device.summary[name]={updates:intervals(phases,"updates"),submits:intervals(phases,"submits"),
        idleSubmits:phases.reduce((n,p)=>n+p.idle,0)};
      if (report.tabReturn && name==="tabs") {
        for (const phase of phases) {
          assert(phase.up>=0 && phase.rim.length>1 && phase.rim.at(-1)>phase.up);
        }
        Object.assign(device.summary[name],{rim:intervals(phases,"rim"),
          afterLiftMs:phases.map(p=>Math.round((p.rim.at(-1)-p.up)*10)/10)});
      }
      if (report.traceFrames) {
        const gaps=[];
        for (const [cycle,{frames,updates,submits}] of phases.entries()) {
          assert(frames.length>1 && frames.every((ms,i)=>Number.isFinite(ms) && (!i || ms>=frames[i-1])));
          for (let i=1;i<submits.length;i++) {
            const start=submits[i-1],end=submits[i];
            if (end-start<=25) continue;
            // Report the raw interval. Callbacks at either end may belong
            // to the same rendering opportunity as that submission.
            const inside=times=>times.filter(ms=>ms>start && ms<end);
            gaps.push({cycle:cycle+1,start,end,frames:inside(frames),updates:inside(updates)});
          }
        }
        Object.assign(device.summary[name],{frames:intervals(phases,"frames"),gaps});
      }
    }
    console.error(device.viewport.width,JSON.stringify(device.summary));
  }
  // Keep each phase's raw samples on one line.
  console.log(JSON.stringify(report,null,2).replace(/\[\s+[\d.,\s]+\]/g,values=>values.replace(/\s/g,"")));
}
if (process.argv[2]==="--summarize") {
  summarize(JSON.parse(await readFile(process.argv[3],"utf8")));
} else {
  summarize(await measure());
}

async function measure() {
  const root = fileURLToPath(new URL("../../",import.meta.url));
  const bundle = await build(await sources(root));
  const browser = await launch("hardware");
  // Back has its own spring and never opens the keyboard. Keep the
  // original Close run and its saved timing files reproducible.
  const back = process.argv.includes("--back");
  const traceFrames = process.argv.includes("--frames");
  const tabReturn = process.argv.includes("--tab-return");
  assert(!(back && tabReturn),"Choose one return path");
  const steps = [["selected","[data-gl-search-field] button"]];
  if (tabReturn) steps.push(["tabs","#guide"]);
  else if (back) steps.push(["tabs","[data-gl-search-back]"]);
  else steps.push(["editing","#coast-query"],["tabs","[data-gl-search-close]"]);
  const report = {...(back && {back}),...(tabReturn && {tabReturn}),...(traceFrames && {traceFrames}),module:bundle.version,
    build:bundle.id,chromium:browser.version(),devices:[]};
  try {
    for (const [width,height,scale] of [[402,874,3],[820,1180,2]]) {
      if (tabReturn && width<700) continue;
      const viewport = {width,height};
      const host = await openScene(browser,{scene:"coast/search",scenario:"submit",viewport,scale,
        appearance:"light",adapter:"hardware",renderer:"webgpu"},bundle,bundle.id);
      const {page} = host;
      try {
        await page.waitForSelector('#coast[data-renderer="WebGPU"]');
        const adapter = await verifyAdapter(page,"hardware");
        const read = await page.evaluateHandle(observe,{traceFrames,tabReturn});
        const touch=tabReturn && await host.context.newCDPSession(page);
        const cycles = [];
        for (let i=0;i<4;i++) {
          const phases = {};
          for (const [stage,selector] of steps) {
            if (tabReturn && stage==="tabs") {
              const box=await page.locator(selector).boundingBox();
              const point={x:box.x+box.width/2,y:box.y+box.height/2};
              await touch.send("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});
              // The recorded button stayed separate for 63–67 ms. Log
              // actual delivery rather than assuming this requested wait.
              await new Promise(resolve=>setTimeout(resolve,65));
              await touch.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
            } else if (!back && width>=700 && stage==="tabs") await page.keyboard.press("Escape");
            else await page.locator(selector).tap();
            phases[stage] = await read.evaluate((finish,stage)=>finish(stage),stage);
            assert.equal(await page.locator("#coast").getAttribute("data-renderer"),"WebGPU");
          }
          if (i>0) cycles.push(phases);
        }
        assert.deepEqual(adapter,await verifyAdapter(page,"hardware"));
        assert.equal(host.errors+host.blocked,0);
        report.devices.push({viewport,scale,adapter,cycles});
      } finally { await host.context.close(); }
    }
  } finally { await browser.close(); }
  return report;
}
