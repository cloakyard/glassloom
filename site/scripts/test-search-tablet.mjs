// Older Apple recordings infer touch times from the first change or
// the last detached Search button. --timed-drag uses app receipts and
// the simulator's in-frame clock instead. Keep both sets for comparison.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,readFile,readdir,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {fileURLToPath} from "node:url";
import {join,resolve} from "node:path";
import {chromium,firefox,webkit} from "playwright";
import {installAdapterProbe,launch,verifyAdapter} from "./inspect/adapter.mjs";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

// Independent simulator recordings have their own timestamps and gaps.
// Only the measurement commands accept these extra, uncalibrated traces.
const reference=process.argv[2]==="--reference" ? process.argv[3] : null;
const tapClock=process.argv[2]==="--tap-clock";
const dwell=process.argv[2]==="--dwell";
const timed=dwell || process.argv[2]==="--timed-drag";
const drag=timed || process.argv[2]==="--drag";
const landing=drag || tapClock || !!reference || process.argv[2]==="--landing";
const round=n=>Number(n.toFixed(2));
const apple=new URL("../../evidence/interaction/convergence/search-apple/",import.meta.url);
async function trajectories(folder) {
  const csv=await readFile(reference ?? new URL("lens.csv",folder),"utf8");
  const gestures=drag && JSON.parse(await readFile(new URL("gestures.json",folder)));
  const [header,...rows]=csv.trim().split(/\r?\n/);
  assert.equal(header,"take,frame,ms,left,right,center,width");
  return [1,2].map(take=>{
    const samples=rows.map(line=>line.split(",")).filter(r=>Number(r[0])===take);
    // The final detached Search frame is more repeatable than the first
    // ink change for these multi-leg turns. Anchor both legs to that lift.
    const moves=drag && gestures.takes.find(t=>t.take===take).ms;
    const origin=drag ? -moves.at(-1) : Number(samples[1][2]);
    const poses=drag ? samples.filter(r=>Number(r[2])>origin) : samples.slice(2);
    const points=poses.filter(r=>landing || (r[5] && Number(r[2])<=66.7))
      .map(r=>({frame:Number(r[1]),time:round(Number(r[2])-origin),x:r[5] ? Number(r[5]) : null,width:r[6] ? Number(r[6]) : null}));
    assert.deepEqual(samples[0].slice(5),["531.5","49"]);
    if (reference || drag) {
      assert(origin<0 && points.at(-1).time+origin>=649.9);
      assert(points.every((p,i)=>p.time>(points[i-1]?.time ?? 0)));
    } else assert.equal(points.length,landing ? 49 : take===1 ? 11 : 10);
    assert(points.some(point=>point.time===-origin));
    return {take,lift:-origin,points,landing,moves,repeat:folder.pathname.endsWith("/repeat/")};
  });
}
async function recorded(repeat) {
  const file=new URL("drag/timed/"+(dwell ? "dwell-" : "")+(repeat ? "two" : "one")+"/replay.json",apple);
  const data=JSON.parse(await readFile(file,"utf8"));
  assert.deepEqual(data.map(t=>t.take),[1,2]);
  return data.map(({take,contacts,frames})=>{
    // The first and last contacts are down and up. Keep absolute slot
    // positions and irregular delivery intervals, even between paints.
    const lift=contacts.at(-1)[0];
    const peak=contacts.findIndex((p,i)=>contacts[i+1]?.[1]<p[1]);
    assert(contacts.length>4 && contacts[0][0]===0 && peak>1 && peak<contacts.length-2);
    assert(contacts.every(([time,x,y],i)=>time>(contacts[i-1]?.[0] ?? -1) && x>260 && x<510 && y===54));
    assert(contacts.slice(peak+1).every(([,x],i)=>x<=contacts[peak+i][1]));
    const moves=[1,peak,peak+1,contacts.length-2].map(i=>contacts[i][0]);
    const points=frames.map(([,time,x,width])=>({time,x,width}));
    assert(points.every((p,i)=>p.time>(points[i-1]?.time ?? 0)));
    assert(points.at(-1).time-lift>=600);
    return {take,lift,points,landing,moves,repeat,contacts};
  });
}
// Replay the same contours twice. Only change which clock supplies the
// down and up events. Keep the observed frame times for paired scoring.
async function taps(session) {
  const data=JSON.parse(await readFile(new URL("back/clock/"+session+"/replay.json",apple)));
  assert.deepEqual(data.map(t=>t.take),[1,2,3]);
  return data.flatMap(({take,lift,lastDetached,frames})=>{
    const first=frames[0][1];
    assert(first>0 && first<lift && frames[0][2]===null && Math.abs(lastDetached-lift)<50);
    assert(frames.every((p,i)=>!i || (p[0]===frames[i-1][0]+1 && p[1]>frames[i-1][1])));
    return ["visual","receipt"].map(clock=>{
      const origin=clock==="visual" ? first : 0;
      const points=frames.slice(clock==="visual" ? 1 : 0).map(([frame,ms,x,width])=>
        ({frame,time:ms-origin,x,width,ms}));
      return {session,take,clock,points,landing:true,lift:clock==="visual" ? lastDetached-origin : lift};
    });
  });
}
const flights=tapClock ? [...await taps("one"),...await taps("two")]
  : timed ? [...await recorded(false),...await recorded(true)]
  : drag ? [...await trajectories(new URL("drag/",apple)),...await trajectories(new URL("drag/repeat/",apple))]
  : await trajectories(new URL("back/pad/",apple));

// Optional hardware check. Rebuild each 28-float glass uniform from
// prefix writes. Follow it to the pass that actually draws the tab bevel.
function observeLenses({webgl,landing}) {
  // An unraised selection is a filled capsule in the plate's canvas.
  // Follow it from the transformed 2D path through the cached texture
  // and its draw rectangle. A stationary frame retains the last draw.
  const views=new WeakMap(),images=new WeakMap(),ink=new WeakMap();
  let plate,foreground,painted=false;
  function artwork(texture,u) {
    if (!ink.has(texture)) return;
    painted=true;
    const {path,cols,rows,id}=ink.get(texture);
    foreground={cols,rows,id,drawWidth:2*u[2],drawHeight:2*u[3]};
    const width=2*u[2]/u[5];
    plate=path && {x:u[0]/u[5]+(path.x-.5)*width,width:path.width*width,opacity:path.opacity};
  }
  if (landing) {
    const paths=new WeakMap(),fills=new WeakMap();
    const ctx=CanvasRenderingContext2D.prototype;
    const {clearRect,roundRect,fill}=ctx;
    ctx.clearRect=function(...args) {
      paths.delete(this);
      fills.delete(this.canvas);
      return clearRect.apply(this,args);
    };
    ctx.roundRect=function(x,y,w) {
      // The canvas texture clips the low-opacity wash at the ends of
      // the plate. The separate raised lens can still extend beyond it.
      const m=this.getTransform();
      const left=Math.max(0,(x*m.a+m.e)/this.canvas.width);
      const right=Math.min(1,((x+w)*m.a+m.e)/this.canvas.width);
      paths.set(this,{x:(left+right)/2,width:right-left});
      return roundRect.apply(this,arguments);
    };
    ctx.fill=function(...args) {
      const path=paths.get(this);
      if (path && path.width>.08 && path.width<.6) fills.set(this.canvas,{...path,opacity:this.globalAlpha});
      return fill.apply(this,args);
    };
    let serial=0;
    // Count distinct ink textures through their first upload and actual
    // retirement. A return to a previously drawn width can reuse its ID.
    const live=new Set();
    const proto=webgl ? WebGL2RenderingContext.prototype : GPUTexture.prototype;
    const method=webgl ? "deleteTexture" : "destroy";
    const release=proto[method];
    proto[method]=function(texture) {
      live.delete(ink.get(webgl ? texture : this)?.id);
      return release.apply(this,arguments);
    };
    window.inkStorage=()=>({created:serial,live:[...live]});
    function capture(image,texture) {
      // 300 x 44 pt at 2x, with up to 10 pt of texture padding per side.
      if (image instanceof HTMLCanvasElement && image.width>=600 && image.width<=640 && image.height===88) {
        const id=ink.get(texture)?.id ?? ++serial;
        live.add(id);
        ink.set(texture,{path:fills.get(image),cols:image.width,rows:image.height,id});
      }
    }
    if (webgl) {
      const gl=WebGL2RenderingContext.prototype;
      let bound,box;
      const {bindTexture,uniform4fv,drawArrays}=gl;
      gl.bindTexture=function(target,texture) {
        if (target===this.TEXTURE_2D) bound=texture;
        return bindTexture.apply(this,arguments);
      };
      gl.uniform4fv=function(location,values) {
        box=[...values,0,devicePixelRatio];
        return uniform4fv.apply(this,arguments);
      };
      gl.drawArrays=function(...args) {
        if (box) artwork(bound,box);
        box=undefined;
        return drawArrays.apply(this,args);
      };
      for(const method of ["texImage2D","texSubImage2D"]) {
        const native=gl[method];
        gl[method]=function(...args) {
          capture(args.at(-1),bound);
          return native.apply(this,args);
        };
      }
    } else {
      const view=GPUTexture.prototype.createView;
      GPUTexture.prototype.createView=function(...args) {
        const result=view.apply(this,args);
        views.set(result,this);
        return result;
      };
      const copy=GPUQueue.prototype.copyExternalImageToTexture;
      GPUQueue.prototype.copyExternalImageToTexture=function(source,destination) {
        capture(source.source,destination.texture);
        return copy.apply(this,arguments);
      };
    }
    window.currentPlate=()=>plate;
    window.takeForeground=()=>{
      const current=foreground;
      foreground=undefined;
      return current;
    };
  }
  const draws=[], submissions=[];
  function record(u) {
    if (u && (u[19]&16)) draws.push({x:u[0]/u[5],y:u[1]/u[5],
      width:2*u[2]/u[5],height:2*u[3]/u[5],opacity:1-u[17]});
  }
  if (webgl) {
    Object.defineProperty(navigator,"gpu",{value:undefined});
    const gl=WebGL2RenderingContext.prototype, programs=new WeakSet(), slots=new Map();
    let active=false,range;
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
    if (landing) images.set(group,views.get(descriptor.entries.find(e=>e.binding===0)?.resource));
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
    if (!index) passes.set(this,group);
    return set.apply(this,arguments);
  };
  const draw=GPURenderPassEncoder.prototype.draw;
  GPURenderPassEncoder.prototype.draw=function(...args) {
    const group=passes.get(this),block=blocks.get(groups.get(group));
    if (landing && block) artwork(images.get(group),block);
    record(block);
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
function install({lift,points,landing,moves,contacts:receipts,regripMs}) {
  const marker=document.querySelector(".gl-selection");
  const face=marker.querySelector(".gl-selection-face");
  const frames=new Map(), readings=[];
  let now=performance.now()+1000,id=0;
  const origin=now;
  Object.defineProperty(performance,"now",{value:()=>now});
  // Retain the wrapper between the trusted down and up events. WebKit
  // can collect it along with its currentTime override.
  const timeline=document.timeline;
  Object.defineProperty(timeline,"currentTime",{get:()=>now});
  window.requestAnimationFrame=f=>{frames.set(++id,f);return id;};
  window.cancelAnimationFrame=n=>frames.delete(n);
  const end=Math.max(1200,lift+750,points.at(-1).time+17);
  function step(time) {
    now=origin+time;
    if (document.timeline!==timeline || timeline.currentTime!==now) throw Error("Lost Search timeline");
    const animation=marker.getAnimations()[0];
    if (animation) {
      // Keep playState running so the dock continues following the
      // moving marker, even though we explicitly set the time.
      animation.playbackRate=0;
      animation.play();
      // The second glide begins at release, even when its first
      // visible frame comes later. A stationary tap has only one glide.
      const start=moves && time>lift ? lift : 0;
      animation.currentTime=time-start;
      // A stopped timeline has no natural end event. Deliver the finish
      // at the first recorded tick past the browser's declared duration.
      if (landing && time-start>=animation.effect.getTiming().duration)
        animation.dispatchEvent(new Event("finish"));
    }
    window.takeSubmissions?.();
    window.takeForeground?.();
    const callbacks=[];
    for(const key of [...frames.keys()]) {
      const paint=frames.get(key);
      frames.delete(key);
      paint?.(now);
      if (paint) callbacks.push(paint.name);
    }
    const {left,top,width,height}=face.getBoundingClientRect();
    const visible=face.checkVisibility({opacityProperty:true,visibilityProperty:true});
    const opacity=visible ? Number(getComputedStyle(marker).opacity) : 0;
    readings.push({time,x:left+width/2,y:top+height/2,width,height,opacity,
      animation:!!animation,callbacks,plate:window.currentPlate?.(),
      ink:window.takeForeground?.(),returning:!!face.style.transform,
      submissions:window.takeSubmissions?.()});
  }
  if (moves) {
    // Replay the XCTest waypoints over the equivalent Coastline slots.
    // Event times are prescribed. Actual touch dispatch and cancellation
    // are covered independently in test-search-hold.mjs.
    const [a,b,c,d]=moves;
    const [first,middle,last]=["guide","route","saved"].map(id=>document.getElementById(id));
    const center=tab=>{const r=tab.getBoundingClientRect();return r.x+r.width/2;};
    const x=center(first),y=center(middle),z=center(last);
    if (x!==304.5 || y!==385.5 || z!==466.5) throw Error("Wrong tablet slot centers");
    const dock=marker.parentElement;
    const current=()=>dock.querySelector("[aria-selected=true]").id;
    const initial=current();
    const commits=[];
    dock.addEventListener("click",e=>commits.push(e.target.closest("[role=tab]")?.id));
    function contact(type,time,pos) {
      now=origin+time;
      const e=new PointerEvent(type,{bubbles:true,cancelable:true,pointerType:"touch",pointerId:1,isPrimary:true,
        button:type==="pointermove"?-1:0,buttons:+(type!=="pointerup"),clientX:pos,clientY:54});
      Object.defineProperty(e,"timeStamp",{value:now});
      first.dispatchEvent(e);
    }
    window.report=()=>{
      contact("pointerdown",0,receipts?.[0][1] ?? x);
      step(0);
      // Deliver finger samples even across a missing video frame. End
      // each sweep at its exact waypoint. The contact sampling rate is
      // a replay choice, independent of frame times in the recording.
      const contacts=receipts ? receipts.slice(1,-1) : [];
      if (!receipts) for(const [from,to,p,q] of [[a,b,x,z],[c,d,z,y]]) {
        const count=Math.ceil((to-from)*.12);
        for(let i=1;i<=count;i++) contacts.push([from+(to-from)*i/count,p+(q-p)*i/count]);
      }
      let next=0,released=false;
      const release=()=>{
        if (current()!==initial || commits.length) throw Error("Committed before lift");
        const bar=document.querySelector(".bar");
        if (bar.style.getPropertyValue("--gl-search-fold")!=="1") throw Error("Search cap left before lift");
        contact("pointerup",lift,receipts?.at(-1)[1] ?? y);
        if (bar.style.getPropertyValue("--gl-search-fold")!=="0" || bar.hasAttribute("data-gl-search-travel"))
          throw Error("Detached Search cap travelled after tab selection");
        released=true;
      };
      for(const {time} of points) {
        while (next<contacts.length && contacts[next][0]<=time) contact("pointermove",...contacts[next++]);
        if (!released && time>lift) release();
        step(time);
        if (time<=lift && (current()!==initial || commits.length)) throw Error("Committed before lift");
        if (time===lift) release();
      }
      if (next!==contacts.length || !released) throw Error("Incomplete contact replay");
      step(end);step(end+17);step(end+34);
      return {events:commits,readings,stage:document.querySelector(".bar").dataset.glTabSearch,
        selected:current(),
        active:dock.matches("[data-gl-pressed],[data-gl-tracking],[data-gl-accessory-grip]")};
    };
    return;
  }
  const events=[];
  for(const name of ["pointerdown","pointerup"]) window.addEventListener(name,event=>{
    events.push([event.pointerType,event.isTrusted,event.target.closest("button")?.id]);
    if (name==="pointerup") {
      step(0);
      for(const p of points) if(p.time<=lift) step(p.time);
      // A receipt can fall between two paints. Preserve its timestamp
      // without inventing an extra display tick at the release.
      now=origin+lift;
    }
    Object.defineProperty(event,"timeStamp",{value:now});
  },{capture:true,once:true});
  // Prevent a slow automation host from advancing the compositor
  // between the down and up events.
  window.addEventListener("pointerdown",()=>marker.getAnimations()[0]?.pause(),{once:true});
  const before=regripMs && window.inkStorage();
  window.report=()=>{
    // Keep the recorded down/up pair intact. A second contact and cancel
    // exercise the return before, during and after the last rim motion.
    if (regripMs) {
      const tab=document.getElementById("guide");
      for (let ms=5;ms<end-lift;ms+=5) {
        if (ms===regripMs || ms===regripMs+60) {
          now=origin+lift+ms;
          const down=ms===regripMs;
          const e=new PointerEvent(down ? "pointerdown" : "pointercancel",{
            bubbles:true,cancelable:true,pointerType:"touch",pointerId:7,isPrimary:true,
            button:0,buttons:+down,clientX:304.5,clientY:54});
          Object.defineProperty(e,"timeStamp",{value:now});
          tab.dispatchEvent(e);
          if (marker.parentElement.hasAttribute("data-gl-pressed")!==down) throw Error("Missed "+e.type);
        }
        step(lift+ms);
      }
    } else {
      for(const p of points) if(p.time>lift) step(p.time);
    }
    if (landing) {
      step(end);
      step(end+17);
      step(end+34);
    }
    return {events,readings,stage:document.querySelector(".bar").dataset.glTabSearch,
      storage:regripMs && {before,after:window.inkStorage()}};
  };
}

async function replay(browser,engine,flight,folder,solid=false) {
  const page=await browser.newPage({viewport:{width:820,height:1180},deviceScaleFactor:2,
    colorScheme:flight.colorScheme,hasTouch:true,isMobile:engine!==firefox});
  try {
    page.setDefaultTimeout(10000);
    if (solid) await page.addInitScript(()=>{
      const query=window.matchMedia.bind(window);
      window.matchMedia=media=>query(media.includes("prefers-reduced-transparency") ? "all" : media);
    });
    if (hardware && !webgl) await installAdapterProbe(page,"hardware");
    await page.addInitScript(hardware ? observeLenses : disableGlassAPIs,{webgl,landing});
    await page.route("http://localhost/**",route=>route.fulfill({path:join(folder,new URL(route.request().url()).pathname)}));
    await page.goto("http://localhost/explore.html");
    if (hardware) await page.waitForSelector('#coast[data-renderer="'+backend+'"]');
    await page.getByRole("button",{name:"Search",exact:true}).tap();
    await page.waitForFunction(()=>document.querySelector(".bar").style.getPropertyValue("--gl-search-fold")==="1");
    // Drain the selected Search paint before switching the animation clock.
    // A queued native RAF would otherwise retain the surface callback
    // through a whole simulated press on slower browser startups.
    await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
    const box=await page.locator("#guide").boundingBox();
    await page.evaluate(install,flight);
    if (!drag) await page.touchscreen.tap(box.x+box.width/2,box.y+box.height/2);
    const {events,stage,readings,selected,active,storage}=await page.evaluate(()=>window.report());
    assert.deepEqual(await page.pageErrors(),[]);
    if (drag) {
      assert.equal(selected,"route");
      assert.equal(active,false);
      assert.deepEqual(events,["route"]);
    } else assert.deepEqual(events,[["touch",true,"guide"],["touch",true,"guide"]]);
    assert.equal(stage,"tabs");
    if (storage) checkRegrip(flight,readings,storage);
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
    return {box,readings,solid};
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

// Identify the actual SwiftUI frame behind a peak, including its sign.
// Match by timestamp so a missing submission cannot shift every later pair.
function firstLeg(points,lift,visible) {
  const samples=new Map(visible.map(p=>[p.time,p]));
  if (!points.every(p=>samples.has(p.time))) return {center:null,width:null};
  function error(key) {
    const deltas=points.map(p=>samples.get(p.time)[key]-p[key]);
    const errors=deltas.map(Math.abs),max=Math.max(...errors);
    const index=errors.indexOf(max),point=points[index];
    const peak={frame:point.frame,fromDownMs:point.time,fromLiftMs:round(point.time-lift),
      native:point[key],web:round(samples.get(point.time)[key]),delta:round(deltas[index])};
    return {mae:round(errors.reduce((a,b)=>a+b)/points.length),max:round(max),peak};
  }
  return {center:error("x"),width:error("width")};
}

// Under reduced transparency the original solid highlight stays compact.
// With no renderer, the face should follow the submitted glass silhouette.
const projectedLaunch=!reference && !drag && !tapClock ?
  JSON.parse(await readFile(new URL("../search-web/tablet/landing/transit-hardware.json",apple))).browsers[0].runs : null;
function compare({take,points,lift},{box,readings,solid},measureOnly) {
  assert.equal(box.x+box.width/2,304.5);
  assert.equal(box.width,81);
  assert.deepEqual(readings.map(p=>p.time),[0,...points.map(p=>p.time)]);
  const visible=readings.filter(p=>p.opacity>=.99);
  const complete=visible.length===readings.length;
  const result={take,lift,nativeHalfway:halfway(points),webHalfway:halfway(visible),
    ...firstLeg(points,lift,complete ? visible : []),animated:readings.every(p=>p.animation),
    samples:readings.map(p=>[p.time,round(p.x),round(p.width),round(p.opacity)])};
  if (measureOnly) return result;
  assert(complete,"Selection lens hidden on the return from Search");
  assert(result.animated,"Missing selection animation");
  assert(Math.abs(readings[0].x-531.5)<.1 && Math.abs(readings[0].width-49)<.1,"Incorrect Search origin");
  assert(readings.every((p,i)=>!i || p.x<=readings[i-1].x+.1),"Lens reversed during flight");
  assert(result.webHalfway!==null && Math.abs(result.webHalfway-result.nativeHalfway)<16,"Late or early crossing");
  if (!solid) {
    const lens=projectedLaunch[take-1].samples;
    for (const [time,x,w] of result.samples) {
      const frame=lens.find(row=>row[0]===round(time-lift));
      const [,cx,cw,,px,pw]=frame;
      assert(Math.abs(x-(cx??px))<.1 && Math.abs(w-(cw??pw))<.1,
        "CSS and glass diverged at "+time+" ms");
    }
  }
  const [xMean,xMax,wMean,wMax]=solid ? (take===1 ? [13,29,8,26] : [19,53,11.5,27])
    : (take===1 ? [11,26,5,10] : [16,54,5,10]);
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
    ...firstLeg(points,lift,lenses.filter(p=>p.opacity>0)),
    widest:round(Math.max(...lenses.map(p=>p.width))),samples};
}

// Follow the actual foreground draw. A fully raised tab can reuse its
// cached image without drawing new ink. On release the plate can be at
// rest while the selection is still changing width inside that image.
function checkTapInk({session,take,clock,lift},readings) {
  const name=[backend,session,take,clock].join(" ");
  const draws=readings.filter(p=>p.ink);
  const rest=draws.at(-1)?.ink;
  assert(rest?.cols===600 && rest.rows===88,name+" missing 300 × 44 pt resting ink at 2×");
  // The draw width rounds to 600 on the way down as well as on recovery.
  // Only the final approach qualifies. A long hold can still have a raised
  // lens when the plate first rounds to its native grid.
  const compressed=draws.findLastIndex(p=>Math.round(p.ink.drawWidth)<rest.cols);
  const handoff=draws.findIndex(({ink,plate,submissions},i)=>i>compressed &&
    Math.round(ink.drawWidth)===rest.cols && ink.drawHeight===rest.rows &&
    plate?.opacity===1 && submissions[0]?.length===0);
  assert(compressed>=0 && draws[compressed].time>lift && handoff>compressed,name+" missing plate recovery");
  // At full pressure the lens can trail the recovering plate by one
  // sample. A longer gap leaves the letters on the enlarged grid.
  if (take===3) assert(handoff<=compressed+2,name+" held lens missed plate recovery");
  else assert(draws[handoff].ink.drawWidth<rest.cols,name+" no subpixel return before rest");
  assert(draws.every(({ink},i)=>ink.cols===(i<handoff ? 634 : rest.cols) && ink.rows===rest.rows),
    name+" expected a single return to native ink at +"+round(draws[handoff].time-lift)+" ms");
  let covered=false;
  for(const {time,ink,plate,submissions,returning} of draws) {
    if (time<=lift || submissions[0]?.length!==0 || plate?.opacity!==1 ||
        ink.drawWidth!==rest.cols || ink.drawHeight!==rest.rows) continue;
    assert(ink.cols===rest.cols && ink.rows===rest.rows,
      name+" at +"+round(time-lift)+" ms after lift drew "+ink.cols+"×"+ink.rows+" ink into 600×88");
    // The longer hold (take 3) can reach its final width before release
    // motion ends. Both quick taps must exercise a moving selection.
    covered ||= returning && (take===3 || Math.abs(plate.width-81)>.01);
  }
  assert(covered,name+" missing native-size ink before the rim settled");
  // One uninterrupted touch needs at most one expanded and one resting
  // texture. Count actual texture switches, including a return to a cache.
  const swaps=draws.filter((p,i)=>i && p.ink.id!==draws[i-1].ink.id);
  assert(swaps.length<=1,name+" changed ink textures "+swaps.length+" times");
}

// Probe the texel boundary separately from scoring the SwiftUI outlines.
// Changing the sampled cadence must not move the first handoff to the
// descending side of the rebound, even with a shifted first frame.
async function sampleGrid(browser,engine,folder,tap) {
  const samples=[];
  for (const [lift,phase] of [[67,0],[67,5],[79.911,0],[69.421,0],[300,0],[300,5]]) for (const hz of [60,120]) {
    const points=Array.from({length:hz},(_,i)=>({time:phase+(i+1)*1000/hz}));
    const flight={...tap,points,lift,take:lift===300 ? 3 : tap.take};
    const {readings}=await replay(browser,engine,flight,folder);
    if (!measureOnly) checkTapInk(flight,readings);
    const draws=readings.filter(p=>p.ink);
    const i=draws.findIndex(p=>p.ink.cols===600);
    assert(i>0 && draws[i-1].ink.cols===634,"Missing transition to the resting texture");
    const {time,ink}=draws[i];
    samples.push({hz,lift,phase,afterLiftMs:round(time-lift),drawWidthPx:ink.drawWidth});
  }
  return samples;
}

function checkRegrip({regripMs,colorScheme,lift},readings,{before,after}) {
  const name=[backend,colorScheme,"second contact at +"+regripMs+" ms"].join(" ");
  const held=readings.filter(p=>p.ink && p.time>=lift+regripMs && p.time<lift+regripMs+60);
  assert(held.length && held.every(p=>p.ink.cols===634),name+" resting ink during second press");
  const draws=readings.filter(p=>p.ink).map(p=>p.ink);
  const changes=draws.filter((p,i)=>!i || p.id!==draws[i-1].id);
  assert.deepEqual(changes.map(p=>p.cols),regripMs===310 ? [634,600] : [634,600,634,600],name);
  assert(draws.every(p=>p.rows===88),name);
  assert.equal(before.live.length,1,name);
  assert.deepEqual(after.live,before.live,name+" failed to return to the original texture");
  assert.equal(changes.at(-1).id,before.live[0],name);
  // By 700 ms the first gesture has settled and its spare must be gone.
  const added=after.created-before.created;
  assert.equal(added,regripMs===700 ? 2 : 1,name+" unexpected texture allocations");
  const rest=readings.at(-1);
  assert(!rest.returning && !rest.callbacks.length && !rest.submissions.length,name+" still moving");
  assert(rest.plate?.opacity===1 && Math.abs(rest.plate.x-304.5)<.1 && Math.abs(rest.plate.width-81)<.1,
    name+" missed the first slot after cancellation");
  console.log(name,"new textures",added,"idle",after.live.length);
}

function landingTrace(flight,frames) {
  const {take,points,lift}=flight, {adapter,readings}=frames;
  const end=Math.max(1200,lift+750,points.at(-1).time+17);
  assert.deepEqual(readings.map(p=>p.time),[0,...points.map(p=>p.time),end,end+17,end+34]);
  // Preserve the independent first-leg checks for both rendering modes.
  const early=points.filter(p=>p.time<=round(lift+66.7));
  const launch={...flight,points:early}, start={...frames,readings:readings.slice(0,early.length+1)};
  if (!reference && !drag && !tapClock) {
    if (hardware) submitted(launch,start);
    else compare(launch,start,measureOnly);
  }
  const samples=[],errors=[];
  let lens=null,maxDelta=0;
  for (const [i,row] of readings.entries()) {
    const {time,plate,submissions}=row;
    const ms=round(time-lift);
    if (hardware) {
      assert(submissions.length<=1 && (submissions[0]?.length ?? 0)<=1);
      if (submissions.length) lens=submissions[0][0] ?? null;
      if (lens) for(const key of ["x","y","width","height"])
        maxDelta=Math.max(maxDelta,Math.abs(lens[key]-row[key]));
    }
    // During a handoff the raised rim and the plate can coexist. Track
    // both and score the geometry with the larger opacity parameter.
    const visible=hardware ? (lens && (!plate || lens.opacity>=plate.opacity) ? lens : plate) : row;
    assert(visible?.opacity>0 && visible.width>0,"Missing selection at "+ms);
    if (i>points.length) continue;
    const pack=p=>p ? [round(p.x),round(p.width),round(p.opacity)] : [null,null,null];
    samples.push(hardware ? [ms,...pack(lens),...pack(plate),submissions.length] : [ms,...pack(row)]);
    const native=points[i-1];
    if (native?.x!=null) errors.push({ms,fromReceipt:native.ms,x:Math.abs(visible.x-native.x),
      width:Math.abs(visible.width-native.width)});
  }
  const last=readings.at(-1),rest=hardware ? last.plate : last;
  assert(!lens && !last.animation && !last.submissions?.length && !last.callbacks.length,"Still animating");
  assert(rest?.opacity===1 && Math.abs(rest.x-(drag ? 385.5 : 304.5))<.1 && Math.abs(rest.width-81)<.1,"Wrong resting selection");
  assert(maxDelta<.01,"Stale lens during landing, max delta "+maxDelta);
  function score(data) {
    const stats=key=>({mae:round(data.reduce((sum,p)=>sum+p[key],0)/data.length),
      max:round(Math.max(...data.map(p=>p[key])))});
    return {count:data.length,center:stats("x"),width:stats("width")};
  }
  const late=errors.filter(p=>p.ms>66.7);
  if (!reference && !drag && !tapClock) assert.equal(late.length,35);
  const result={take,lift,adapter,full:score(errors),landing:score(late),rest:[round(rest.x),round(rest.width)],samples};
  if (tapClock) {
    if (hardware && !measureOnly) checkTapInk(flight,readings);
    const first=errors.filter(p=>p.fromReceipt<=100);
    assert(first.length>=4 && late.length>=25,"Too few paired iPad poses");
    return {...result,session:flight.session,clock:flight.clock,first100:score(first)};
  }
  if (drag) {
    result.repeat=flight.repeat;
    const [a,,c]=flight.moves;
    const phase=(from,to)=>score(errors.filter(p=>lift+p.ms>from && lift+p.ms<=to));
    result.outward=phase(a,c);
    result.reverse=phase(c,lift);
    // The second timed fast sweep has seven complete outward contours.
    assert(result.outward.count>=(timed ? 7 : 10) && result.reverse.count>=10 && late.length>=40,
      "Incomplete native drag trace");
    if (timed) {
      result.launch=phase(0,a);
      result.receipts=flight.contacts.length;
      result.idle={callbacks:last.callbacks.length,submissions:last.submissions?.length ?? 0};
    }
    if (!measureOnly) {
      // Keep the two speeds separate. Score the projected CSS face
      // and the stronger submitted layer at the same timestamps.
      const check=(phase,x,w,peakX,peakW)=>{
        const {center,width}=result[phase];
        assert(center.mae<x && width.mae<w && center.max<peakX && width.max<peakW,
          "Tablet "+phase+" drift "+JSON.stringify(result[phase]));
      };
      if (timed) {
        // App receipt time and the detached button clock can differ
        // by several frames. Preserve the wider bounds on launch and
        // check both pause lengths independently of the older movies.
        check("launch",17,hardware ? 6 : 20,84,hardware ? 16 : 32);
        check("outward",13,hardware ? 5.5 : 21,dwell ? 38 : 33,hardware ? 13 : 33);
        check("reverse",dwell ? 15 : 10,hardware ? (dwell ? 5 : 3.5) : 23,
          dwell ? 33 : 21,hardware ? (dwell ? 10 : 8) : 31);
        check("landing",4,4,7,hardware ? 14 : 20);
      } else {
        check("outward",take===1 ? 7.5 : 8.5,hardware ? 5 : 20,take===1 ? 15 : 31,hardware ? 12 : 32);
        check("reverse",6.5,hardware ? 3 : 22,22,hardware ? 7 : 31);
        check("landing",4,3.5,7,14);
      }
    }
    console.log("out & back",result.outward,result.reverse);
    return result;
  }
  if (reference) {
    const first=errors.filter(p=>p.ms<=66.7);
    assert(first.length>=4 && late.length>=15,"Too few measurable native poses");
    result.early=score(first);
  }
  if (!measureOnly) {
    const {center,width}=result.landing;
    const [xMean,xMax,wMean,wMax]=hardware ? [1.4,6,1.7,10] : [2.4,12,5.5,20];
    assert(center.mae<xMean && center.max<xMax && width.mae<wMean && width.max<wMax,
      "Landing drift "+JSON.stringify(result.landing));
    // The largest expansion, deepest squeeze and recovery must occur
    // in sequence. Check against the nearest common native samples.
    const at=ms=>late.find(p=>p.ms===ms);
    assert(at(118.3).width < (hardware ? 6 : 20),"Missing expansion after arrival");
    assert(at(353.3).width<3 && at(353.3).x<3,"Missing squeeze");
    assert(at(501.7).width<3 && at(501.7).x<3,"Missing recovery");
    assert(late.at(-1).width<1 && late.at(-1).x<1,"Late return to rest");
  }
  return result;
}

const [option,output]=process.argv.slice(reference ? 4 : landing ? 3 : 2);
const supplied=process.env.GLASSLOOM_WEB_PACKAGE;
const webgl=option==="--webgl" || option==="--measure-webgl";
const hardware=webgl || option==="--hardware" || option==="--measure-hardware";
const backend=webgl ? "WebGL 2" : "WebGPU";
const measureOnly=option==="--measure-only" || option==="--measure-hardware" || option==="--measure-webgl";
if (reference && !measureOnly) throw new Error("--reference lens.csv requires a measurement command");
if (option && ((!hardware && !measureOnly && option!=="--trajectory") || !output || (measureOnly && !supplied)))
  throw new Error("Use optional --landing, --tap-clock, --drag, --timed-drag or --dwell followed by --trajectory, --hardware or --webgl with an output path. For --measure-only, --measure-hardware or --measure-webgl also set GLASSLOOM_WEB_PACKAGE.");
if (measureOnly) console.log("Measurement only. Calibrated error limits disabled.");
// Check each gesture independently so averages cannot hide a regression.
// One point is one pixel in the retained 1× SwiftUI contours. A smaller
// error always passes. Keep measurement-only mode for new experiments.
const tapBaseline=tapClock && !measureOnly ? JSON.parse(await readFile(new URL(
  "../search-web/tablet/clock/new-"+(webgl?"webgl":hardware?"hardware":"trajectory")+".json",apple))) : null;
const projectedTaps=tapBaseline && !hardware ?
  JSON.parse(await readFile(new URL("../search-web/tablet/clock/new-hardware.json",apple))).browsers[0].runs : null;
function checkTapScores(engine,result,solid=false) {
  const {session,take,clock}=result;
  const expected=tapBaseline.browsers.find(b=>b.engine===engine).runs.find(run=>
    run.session===session && run.take===take && run.clock===clock);
  assert(expected,"Missing reference for "+[engine,session,take,clock].join(" "));
  if (projectedTaps && !solid) {
    // Only one CSS silhouette is visible. During landing compare with
    // the moving rim, even where the GPU plate has the stronger opacity.
    const glass=projectedTaps.find(r=>r.session===session && r.take===take && r.clock===clock);
    assert.equal(result.samples.length,glass.samples.length);
    result.samples.forEach(([ms,x,w],i)=>{
      const [time,cx,cw,,px,pw]=glass.samples[i];
      assert.equal(ms,time);
      assert(Math.abs(x-(cx??px))<1.5 && Math.abs(w-(cw??pw))<1.5,
        [engine,session,take,clock,ms,"CSS face diverged from glass"].join(" "));
    });
    for (const span of ["first100","landing"]) {
      assert.equal(result[span].count,glass[span].count);
      for (const axis of ["center","width"]) {
        assert(result[span][axis].mae<=glass[span][axis].mae+.5);
        const reference=span==="landing" && axis==="width" ? expected : glass;
        assert(result[span][axis].max<=reference[span][axis].max+.1);
      }
    }
    return;
  }
  for (const span of ["first100","landing"]) {
    assert.equal(result[span].count,expected[span].count,"Different paired frames");
    for (const axis of ["center","width"]) for (const stat of ["mae","max"]) {
      const before=expected[span][axis][stat],after=result[span][axis][stat];
      assert(after<=before+1,[engine,session,take,clock,span,axis,stat,before,"→",after].join(" "));
    }
  }
}
const scratch=supplied ? null : await mkdtemp(join(tmpdir(),"glassloom-tablet-"));
try {
  const folder=supplied ? resolve(supplied) : join(scratch,"web");
  if (!supplied) execFileSync(process.execPath,[fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url)),folder]);
  const versions=(await readdir(folder)).filter(n=>/^glassloom-[a-f0-9]{16}$/.test(n));
  assert.equal(versions.length,1);
  console.log(versions[0]);
  const columns=hardware ? {time:"fromDownMs",face:["centerX","centerY","width","height"],lens:["centerX","centerY","width","height","opacity"]}
    : ["fromDownMs","center","width","opacity"];
  const landingColumns=hardware ? ["ms","lensX","lensWidth","lensAlpha","plateX","plateWidth","plateAlpha","draw"]
    : ["ms","center","width","opacity"];
  const report={package:versions[0],columns:landing ? landingColumns : columns,browsers:[]};
  for(const engine of hardware ? [chromium] : [chromium,firefox,webkit]) {
    const browser=hardware ? await launch("hardware") : await engine.launch();
    try {
      const runs=[];
      for(const flight of flights) {
        if (!hardware && !measureOnly && !drag) {
          const solid=await replay(browser,engine,flight,folder,true);
          if (!landing) compare(flight,solid,false);
          else {
            const result=landingTrace(flight,solid);
            if (tapClock) checkTapScores(engine.name(),result,true);
          }
        }
        const frames=await replay(browser,engine,flight,folder);
        if (landing) {
          const result=landingTrace(flight,frames);
          runs.push(result);
          if (tapBaseline) checkTapScores(engine.name(),result);
          if (tapClock) console.log(engine.name(),result.session,result.take,result.clock,result.first100);
          else console.log(engine.name(),result.take,result.landing);
          continue;
        }
        const result=hardware ? submitted(flight,frames) : compare(flight,frames,measureOnly);
        runs.push(result);
        console.log(engine.name(),flight.take,result.webHalfway,
          ...(hardware ? [result.adapter,result.widest,result.maxDelta] : []),result.center,result.width);
      }
      if (tapClock && hardware) {
        const tap=flights.find(p=>p.session==="one" && p.take===1 && p.clock==="receipt");
        report.grid=await sampleGrid(browser,engine,folder,tap);
        if (!measureOnly) {
          for(const colorScheme of ["light","dark"]) for(const regripMs of [310,555,700])
            await replay(browser,engine,{...tap,colorScheme,regripMs},folder);
        }
      }
      report.browsers.push({engine:engine.name(),version:browser.version(),runs});
    } finally { await browser.close(); }
  }
  if (output) await writeFile(output,JSON.stringify(report,null,2)
    .replace(/\[[\d.,\snul-]+\]/g,numbers=>numbers.replace(/\s/g,""))+"\n");
} finally {
  if (scratch) await rm(scratch,{recursive:true,force:true});
}
