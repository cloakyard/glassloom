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
function observeLenses(webgl) {
  const draws=[], submissions=[];
  function record(u) {
    if (u && (u[19]&16)) draws.push({x:u[0]/u[5],y:u[1]/u[5],
      width:2*u[2]/u[5],height:2*u[3]/u[5],opacity:1-u[17]});
  }
  if (webgl) {
    Object.defineProperty(navigator,"gpu",{value:undefined});
    const gl=WebGL2RenderingContext.prototype, programs=new WeakSet(), slots=new Map();
    let active=false,range,painted=false;
    const {getUniformBlockIndex,useProgram,bufferSubData,bindBufferRange,drawArrays}=gl;
    gl.getUniformBlockIndex=function(program,name) {
      if (name==="GlassParameters") programs.add(program);
      return getUniformBlockIndex.apply(this,arguments);
    };
    gl.useProgram=function(program) {
      active=programs.has(program);
      return useProgram.apply(this,arguments);
    };
    // Coastline has one glass context and one aligned material buffer.
    // Copy and artwork programs can draw without changing its binding.
    gl.bufferSubData=function(target,offset,data,start=0,count=data.length) {
      if (target===this.UNIFORM_BUFFER && data instanceof Float32Array && data.length===28) {
        const block=slots.get(offset) ?? new Float32Array(28);
        block.set(data.subarray(start,start+count));
        slots.set(offset,block);
      }
      return bufferSubData.apply(this,arguments);
    };
    gl.bindBufferRange=function(target,index,buffer,offset) {
      if (target===this.UNIFORM_BUFFER && index===0) range=offset;
      return bindBufferRange.apply(this,arguments);
    };
    gl.drawArrays=function(...args) {
      if (active) {
        painted=true;
        record(slots.get(range));
      }
      return drawArrays.apply(this,args);
    };
    window.takeSubmissions=()=>{
      if (!painted) return [];
      painted=false;
      return [draws.splice(0)];
    };
    return;
  }
  const groups=new WeakMap(),passes=new WeakMap(),blocks=new WeakMap();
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
    record(blocks.get(passes.get(this)));
    return draw.apply(this,args);
  };
  const submit=GPUQueue.prototype.submit;
  GPUQueue.prototype.submit=function(...args) {
    submit.apply(this,args);
    submissions.push(draws.splice(0));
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
      // Keep playState running so the dock continues following the
      // moving marker, even though we explicitly set the time.
      animation.playbackRate=0;
      animation.play();
      animation.currentTime=time;
    }
    window.takeSubmissions?.();
    const callbacks=[];
    for(const key of [...frames.keys()]) {
      const paint=frames.get(key);
      frames.delete(key);
      paint?.(now);
      if (paint && window.takeSubmissions) callbacks.push(paint.name);
    }
    const {left,top,width,height}=face.getBoundingClientRect();
    const visible=face.checkVisibility({opacityProperty:true,visibilityProperty:true});
    const opacity=visible ? Number(getComputedStyle(marker).opacity) : 0;
    readings.push({time,x:left+width/2,y:top+height/2,width,height,opacity,
      animation:!!animation,callbacks,submissions:window.takeSubmissions?.()});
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
    if (hardware && !webgl) await installAdapterProbe(page,"hardware");
    await page.addInitScript(hardware ? observeLenses : disableGlassAPIs,webgl);
    await page.route("http://localhost/**",route=>route.fulfill({path:join(folder,new URL(route.request().url()).pathname)}));
    await page.goto("http://localhost/explore.html");
    if (hardware) await page.waitForSelector('#coast[data-renderer="'+backend+'"]');
    await page.getByRole("button",{name:"Search",exact:true}).tap();
    await page.waitForFunction(()=>document.querySelector(".bar").style.getPropertyValue("--gl-search-fold")==="1");
    const box=await page.locator("#guide").boundingBox();
    await page.evaluate(install,flight);
    await page.touchscreen.tap(box.x+box.width/2,box.y+box.height/2);
    const {events,stage,readings}=await page.evaluate(()=>window.report());
    assert.deepEqual(await page.pageErrors(),[]);
    assert.deepEqual(events,[["touch",true,"guide"],["touch",true,"guide"]]);
    assert.equal(stage,"tabs");
    if (webgl) {
      const renderer=await page.evaluate(()=>{
        const gl=document.querySelector("#coast canvas+canvas").getContext("webgl2");
        gl.finish();
        if (gl.isContextLost() || gl.getError()!==gl.NO_ERROR) throw new Error("WebGL draw failed");
        const ext=gl.getExtension("WEBGL_debug_renderer_info");
        return ext && gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
      });
      assert(renderer && !/swiftshader|llvmpipe|lavapipe|warp|software/i.test(renderer),"Unconfirmed WebGL hardware");
      return {box,readings,adapter:{renderer}};
    }
    if (hardware) {
      await page.evaluate(()=>document.querySelector("#coast canvas+canvas").getContext("webgpu")
        .getConfiguration().device.queue.onSubmittedWorkDone());
      return {box,readings,adapter:await verifyAdapter(page,"hardware")};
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

// While the marker is still flat its selection is baked into the plate.
// Keep these samples, but assign no invented rectangle to a missing draw.
function submitted({take,points,lift},{box,readings,adapter}) {
  assert.equal(box.x+box.width/2,304.5);
  assert.deepEqual(readings.map(p=>p.time),[0,...points.map(p=>p.time)]);
  const lenses=[];
  let maxDelta=0;
  const samples=readings.map(({time,x,y,width,height,submissions,callbacks})=>{
    assert.equal(submissions.length,1,webgl ? "Missing WebGL glass draws" : "Expected one WebGPU submission per tick");
    assert(submissions[0].length<=1,"Multiple tab lenses in one submission");
    const [lens]=submissions[0];
    if (lens) {
      lenses.push({time,...lens});
      maxDelta=Math.max(maxDelta,Math.abs(lens.x-x),Math.abs(lens.y-y),
        Math.abs(lens.width-width),Math.abs(lens.height-height));
    }
    return {time,callbacks:callbacks.join(" "),face:[x,y,width,height].map(round),
      lens:lens ? [lens.x,lens.y,lens.width,lens.height,lens.opacity].map(round) : null};
  });
  assert(lenses.length>=points.length-1 && lenses[0].x>418 && lenses.at(-1).x<330,
    "Missing lens travel from Search to the first destination");
  assert(lenses.some(p=>p.opacity>=.99 && p.width>=90),"No raised tab bevel");
  if (!measureOnly) {
    assert(maxDelta<.01,"Stale "+backend+" tab geometry, max difference "+round(maxDelta));
    assert(points.every(p=>lenses.some(lens=>lens.time===p.time && lens.opacity>0)),
      "Missing tab bevel on an active pressure frame");
  }
  return {take,lift,adapter,maxDelta:round(maxDelta),nativeHalfway:halfway(points),webHalfway:halfway(lenses),
    widest:round(Math.max(...lenses.map(p=>p.width))),samples};
}

const [, ,option,output]=process.argv;
const supplied=process.env.GLASSLOOM_WEB_PACKAGE;
const webgl=option==="--webgl" || option==="--measure-webgl";
const hardware=webgl || option==="--hardware" || option==="--measure-hardware";
const backend=webgl ? "WebGL 2" : "WebGPU";
const measureOnly=option==="--measure-only" || option==="--measure-hardware" || option==="--measure-webgl";
if (option && ((!hardware && !measureOnly && option!=="--trajectory") || !output || (measureOnly && !supplied)))
  throw new Error("Use --trajectory, --hardware or --webgl with an output path. For --measure-only, --measure-hardware or --measure-webgl also set GLASSLOOM_WEB_PACKAGE.");
if (measureOnly) console.log("Measuring historical package only. Regression assertions disabled.");
const scratch=supplied ? null : await mkdtemp(join(tmpdir(),"glassloom-tablet-"));
try {
  const folder=supplied ? resolve(supplied) : join(scratch,"web");
  if (!supplied) execFileSync(process.execPath,[fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url)),folder]);
  const versions=(await readdir(folder)).filter(n=>/^glassloom-[a-f0-9]{16}$/.test(n));
  assert.equal(versions.length,1);
  console.log(versions[0]);
  const columns=hardware ? {time:"fromDownMs",face:["centerX","centerY","width","height"],lens:["centerX","centerY","width","height","opacity"]}
    : ["fromDownMs","center","width","opacity"];
  const report={package:versions[0],columns,browsers:[]};
  for(const engine of hardware ? [chromium] : [chromium,firefox,webkit]) {
    const browser=hardware ? await launch("hardware") : await engine.launch();
    try {
      const runs=[];
      for(const flight of flights) {
        const frames=await replay(browser,engine,flight,folder);
        const result=hardware ? submitted(flight,frames) : compare(flight,frames,measureOnly);
        runs.push(result);
        console.log(engine.name(),flight.take,result.webHalfway,
          ...(hardware ? [result.adapter,result.widest,result.maxDelta] : [result.center,result.width]));
      }
      report.browsers.push({engine:engine.name(),version:browser.version(),runs});
    } finally { await browser.close(); }
  }
  if (output) await writeFile(output,JSON.stringify(report,null,2)
    .replace(/\[[\d.,\s]+\]/g,numbers=>numbers.replace(/\s/g,""))+"\n");
} finally {
  if (scratch) await rm(scratch,{recursive:true,force:true});
}
