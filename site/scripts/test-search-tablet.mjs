// The Apple recordings do not expose contact timestamps. Use the first
// frame with changed ink as touch-down and the last frame with the extra
// Search button as lift. Compare only the flight to the Listen/Guide slot.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,readFile,readdir,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {fileURLToPath} from "node:url";
import {join,resolve} from "node:path";
import {chromium,firefox,webkit} from "playwright";
import {installAdapterProbe,launch,verifyAdapter} from "./inspect/adapter.mjs";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const round=n=>Number(n.toFixed(2));
const src=new URL("../../evidence/interaction/convergence/search-apple/back/pad/lens.csv",import.meta.url);
const [header,...rows]=(await readFile(src,"utf8")).trim().split(/\r?\n/);
assert.equal(header,"take,frame,ms,left,right,center,width");
const flights=[1,2].map(take=>{
  const samples=rows.map(line=>line.split(",")).filter(r=>Number(r[0])===take);
  const origin=Number(samples[1][2]);
  const points=samples.slice(2).filter(r=>r[5] && Number(r[2])<=66.7)
    .map(r=>({time:round(Number(r[2])-origin),x:Number(r[5]),width:Number(r[6])}));
  assert.deepEqual(samples[0].slice(5),["531.5","49"]);
  assert.equal(points.length,take===1 ? 11 : 10);
  assert(points.some(point=>point.time===-origin));
  return {take,lift:-origin,points};
});

// Optional hardware check. Rebuild each 28-float glass uniform from
// prefix writes. Follow it to the pass that actually draws the tab bevel.
function observeLenses() {
  const groups=new WeakMap(),passes=new WeakMap(),blocks=new WeakMap();
  let draws=[], submissions=[];
  const bind=GPUDevice.prototype.createBindGroup;
  GPUDevice.prototype.createBindGroup=function(descriptor) {
    const group=bind.call(this,descriptor);
    groups.set(group,descriptor.entries.find(e=>e.binding===2)?.resource.buffer);
    return group;
  };
  const write=GPUQueue.prototype.writeBuffer;
  GPUQueue.prototype.writeBuffer=function(buffer,offset,data,start=0,count=data.length) {
    if (data instanceof Float32Array && data.length===28) {
      const block=blocks.get(buffer) ?? new Float32Array(28);
      block.set(data.subarray(start,start+count),offset/4);
      blocks.set(buffer,block);
    }
    return write.apply(this,arguments);
  };
  const set=GPURenderPassEncoder.prototype.setBindGroup;
  GPURenderPassEncoder.prototype.setBindGroup=function(index,group) {
    if (!index) passes.set(this,groups.get(group));
    return set.apply(this,arguments);
  };
  const draw=GPURenderPassEncoder.prototype.draw;
  GPURenderPassEncoder.prototype.draw=function(...args) {
    const u=blocks.get(passes.get(this));
    if (u && (u[19]&16)) draws.push({x:u[0]/u[5],width:2*u[2]/u[5],opacity:1-u[17]});
    return draw.apply(this,args);
  };
  const submit=GPUQueue.prototype.submit;
  GPUQueue.prototype.submit=function(...args) {
    submit.apply(this,args);
    submissions.push(draws);
    draws=[];
  };
  window.takeSubmissions=()=>submissions.splice(0);
}

// Playwright delivers both trusted events to the packaged example.
// Seek the browser's real Web Animation and step its pressure callbacks
// together. Each replay uses a disposable page and a fresh clock.
function install({lift,points}) {
  const marker=document.querySelector(".gl-selection");
  const face=marker.querySelector(".gl-selection-face");
  const frames=new Map(), readings=[];
  let now=performance.now()+1000,id=0;
  const origin=now;
  Object.defineProperty(performance,"now",{value:()=>now});
  Object.defineProperty(document.timeline,"currentTime",{get:()=>now});
  window.requestAnimationFrame=f=>{frames.set(++id,f);return id;};
  window.cancelAnimationFrame=n=>frames.delete(n);
  function step(time) {
    now=origin+time;
    const animation=marker.getAnimations()[0];
    if (animation) {
      animation.playbackRate=0; animation.play();
      animation.currentTime=time;
    }
    window.takeSubmissions?.();
    const names=[];
    for(const key of [...frames.keys()]) {
      const paint=frames.get(key);
      frames.delete(key);
      paint?.(now);
      names.push([paint?.name,face.getBoundingClientRect().width,marker.getAnimations()[0]?.currentTime]);
    }
    const {left,width}=face.getBoundingClientRect();
    const visible=face.checkVisibility({opacityProperty:true,visibilityProperty:true});
    const opacity=visible ? Number(getComputedStyle(marker).opacity) : 0;
    readings.push({time,x:left+width/2,width,opacity,animation:!!animation,names,submissions:window.takeSubmissions?.()});
  }
  const events=[];
  for(const name of ["pointerdown","pointerup"]) window.addEventListener(name,event=>{
    events.push([event.pointerType,event.isTrusted,event.target.closest("button")?.id]);
    if (name==="pointerup") {
      step(0);
      for(const p of points) if(p.time<=lift) step(p.time);
    }
    Object.defineProperty(event,"timeStamp",{value:now});
  },{capture:true,once:true});
  // Prevent a slow automation host from advancing the compositor
  // between the down and up events.
  window.addEventListener("pointerdown",()=>marker.getAnimations()[0]?.pause(),{once:true});
  window.report=()=>{
    for(const p of points) if(p.time>lift) step(p.time);
    return {events,readings,stage:document.querySelector(".bar").dataset.glTabSearch};
  };
}

async function replay(browser,engine,flight,folder) {
  const page=await browser.newPage({viewport:{width:820,height:1180},deviceScaleFactor:2,
    hasTouch:true,isMobile:engine!==firefox});
  try {
    page.setDefaultTimeout(10000);
    if (hardware) await installAdapterProbe(page,"hardware");
    await page.addInitScript(hardware ? observeLenses : disableGlassAPIs);
    await page.route("http://localhost/**",route=>route.fulfill({path:join(folder,new URL(route.request().url()).pathname)}));
    await page.goto("http://localhost/explore.html");
    if (hardware) await page.waitForSelector('#coast[data-renderer="WebGPU"]');
    await page.getByRole("button",{name:"Search",exact:true}).tap();
    await page.waitForFunction(()=>document.querySelector(".bar").style.getPropertyValue("--gl-search-fold")==="1");
    const box=await page.locator("#guide").boundingBox();
    await page.evaluate(install,flight);
    await page.touchscreen.tap(box.x+box.width/2,box.y+box.height/2);
    const {events,stage,readings}=await page.evaluate(()=>window.report());
    assert.deepEqual(await page.pageErrors(),[]);
    assert.deepEqual(events,[["touch",true,"guide"],["touch",true,"guide"]]);
    assert.equal(stage,"tabs");
    if (hardware) {
      await page.evaluate(()=>document.querySelector("#coast canvas+canvas").getContext("webgpu")
        .getConfiguration().device.queue.onSubmittedWorkDone());
      console.log(await verifyAdapter(page,"hardware"),JSON.stringify(readings));
    }
    return {box,readings};
  } finally { await page.close(); }
}

// Halfway between the centers of Search and Listen. Interpolate only
// across two measured samples straddling that location.
function halfway(points) {
  const i=points.findIndex(p=>p.x<=418);
  if (i<=0) return null;
  const a=points[i-1],b=points[i];
  return round(a.time+(b.time-a.time)*(a.x-418)/(a.x-b.x));
}

function compare({take,points,lift},{box,readings},measureOnly) {
  assert.equal(box.x+box.width/2,304.5);
  assert.equal(box.width,81);
  assert.deepEqual(readings.map(p=>p.time),[0,...points.map(p=>p.time)]);
  const visible=readings.filter(p=>p.opacity>=.99);
  const complete=visible.length===readings.length;
  function error(key) {
    if (!complete) return null;
    const errors=points.map((p,i)=>Math.abs(p[key]-readings[i+1][key]));
    return {mae:round(errors.reduce((a,b)=>a+b)/points.length),max:round(Math.max(...errors))};
  }
  const result={take,lift,nativeHalfway:halfway(points),webHalfway:halfway(visible),
    center:error("x"),width:error("width"),animated:readings.every(p=>p.animation),
    samples:readings.map(p=>[p.time,round(p.x),round(p.width),round(p.opacity)])};
  if (measureOnly) return result;
  assert(complete,"Selection lens hidden on the return from Search");
  assert(result.animated,"Missing selection animation");
  assert(Math.abs(readings[0].x-531.5)<.1 && Math.abs(readings[0].width-49)<.1,"Incorrect Search origin");
  assert(readings.every((p,i)=>!i || p.x<=readings[i-1].x+.1),"Lens reversed during flight");
  assert(result.webHalfway!==null && Math.abs(result.webHalfway-result.nativeHalfway)<16,"Late or early crossing");
  const [xMean,xMax,wMean,wMax]=take===1 ? [13,29,8,26] : [19,53,11.5,27];
  assert(result.center.mae<xMean && result.center.max<xMax && result.width.mae<wMean && result.width.max<wMax,
    "Tablet lens drift "+JSON.stringify(result));
  assert(Math.abs(readings.at(-1).x-304.5)<15 && readings.at(-1).width>=80,"Missed Listen slot");
  return result;
}

const [, ,option,output]=process.argv;
const supplied=process.env.GLASSLOOM_WEB_PACKAGE;
const hardware=option==="--hardware";
const measureOnly=option==="--measure-only";
if (!hardware && option && ((!measureOnly && option!=="--trajectory") || !output || (measureOnly && !supplied)))
  throw new Error("Use --trajectory report.json or set GLASSLOOM_WEB_PACKAGE and use --measure-only baseline.json");
if (measureOnly) console.log("Measuring historical package only. Flight assertions disabled.");
const scratch=supplied ? null : await mkdtemp(join(tmpdir(),"glassloom-tablet-"));
try {
  const folder=supplied ? resolve(supplied) : join(scratch,"web");
  if (!supplied) execFileSync(process.execPath,[fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url)),folder]);
  const versions=(await readdir(folder)).filter(n=>/^glassloom-[a-f0-9]{16}$/.test(n));
  assert.equal(versions.length,1);
  console.log(versions[0]);
  const report={package:versions[0],columns:["fromDownMs","center","width","opacity"],browsers:[]};
  for(const engine of hardware ? [chromium] : [chromium,firefox,webkit]) {
    const browser=hardware ? await launch("hardware") : await engine.launch();
    try {
      const runs=[];
      for(const flight of flights) {
        const result=compare(flight,await replay(browser,engine,flight,folder),measureOnly || hardware);
        runs.push(result);
        console.log(engine.name(),flight.take,result.webHalfway,result.center,result.width);
      }
      report.browsers.push({engine:engine.name(),version:browser.version(),runs});
    } finally { await browser.close(); }
  }
  if (output) await writeFile(output,JSON.stringify(report,null,2)
    .replace(/\[\s+([\d.]+),\s+([\d.]+),\s+([\d.]+),\s+([\d.]+)\s+\]/g,"[$1,$2,$3,$4]")+"\n");
} finally {
  if (scratch) await rm(scratch,{recursive:true,force:true});
}
