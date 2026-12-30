// Replay SwiftUI switch contacts independently of Search. Measure the
// transformed face before clipping. Hardware draws have a separate test.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,readFile,readdir,rm,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {tmpdir} from "node:os";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const source=new URL("../../evidence/interaction/convergence/desktop/ordinary/taps.json",import.meta.url);
const traces=JSON.parse(await readFile(source,"utf8"));
const independent=JSON.parse(await readFile(new URL("independent.json",source),"utf8"));
assert.equal(traces.length,12);
assert.equal(independent.length,12);
assert.equal(new Set([...traces,...independent].map(t=>t.capture)).size,8);
assert.equal(traces.flatMap(t=>t.release).filter(f=>f.width!=null && f.center!=null).length,243);

async function replay([{targets,from,to,down,up,release},options]) {
  const {mountTabDock,tabDockLayers}=await import("/index.mjs");
  const {mirror,catchAt,skip,spring,cancel,jitter,change}=options??{};
  const bar=document.querySelector("nav");
  const section=bar.appendChild(document.createElement("div"));
  section.dataset.glSection="views";
  section.role="tablist";
  const [[left,top,,height]]=targets.map(t=>t.rect);
  const [right,,width]=targets.at(-1).rect;
  const edge=mirror ? innerWidth-right-width : left;
  bar.dir=mirror ? "rtl" : "ltr";
  bar.style.cssText="position:fixed;box-sizing:border-box;padding-inline:4px;--gl-tab-height:44px;left:"+
    (edge-4)+"px;top:"+(top+(height-44)/2-4)+"px;width:"+(right+width-left+8)+"px";
  const tabs=targets.map(({label,rect})=>{
    const tab=section.appendChild(document.createElement("button"));
    tab.style.flex="0 0 "+rect[2]+"px";
    tab.id=tab.textContent=label;
    tab.setAttribute("role","tab");
    const panel=document.body.appendChild(document.createElement("section"));
    panel.id=label+"-panel";
    tab.setAttribute("aria-controls",panel.id);
    return tab;
  });
  const changes=[];
  const adaptive={spring};
  let reduced;
  if (options?.restoreMotion) {
    const media=window.matchMedia.bind(window);
    reduced=Object.assign(new EventTarget(),{matches:true});
    window.matchMedia=query=>query==="(prefers-reduced-motion: reduce)" ? reduced : media(query);
  }
  // Queue a surface like mountSurface. A press on the current tab has
  // no placement change to wake the renderer on its behalf.
  let watching=false,queued=0;
  const paints=[];
  if (options?.wake) adaptive.invalidate=()=>{
    if (watching && options.unmount) {
      watching=false;
      dock.destroy();
      return;
    }
    if (watching && !queued) queued=requestAnimationFrame(()=>{
      queued=0;
      paints.push([now,dock.lift,marker.getBoundingClientRect().left]);
    });
  };
  const dock=mountTabDock(bar,{selection:targets[from].label,adaptive,onChange:key=>changes.push(key)});
  const marker=dock.indicator,face=marker.firstElementChild;
  const [plate,lens]=tabDockLayers(dock);
  const bounds=bar.getBoundingClientRect();
  const mapX=x=>mirror ? innerWidth-x : x;
  let now=1000,id=0,animation,start;
  const frames=new Map();
  Object.defineProperty(performance,"now",{value:()=>now});
  // Keep the wrapper alive. If WebKit recreates it, the native clock
  // can make contacts look older than the last simulated paint.
  const timeline=document.timeline;
  Object.defineProperty(timeline,"currentTime",{get:()=>now});
  window.requestAnimationFrame=f=>{frames.set(++id,f);return id;};
  window.cancelAnimationFrame=n=>frames.delete(n);
  function tick(time) {
    now=1000+time;
    if (document.timeline!==timeline || timeline.currentTime!==now) throw Error("Lost tab timeline");
    const glide=marker.getAnimations()[0];
    if (glide) {
      if (glide!==animation) {
        glide.pause();
        start=now-(glide.currentTime??0);
        animation=glide;
      }
      const duration=glide.effect.getTiming().duration;
      glide.currentTime=Math.min(duration,now-start);
      if (now-start>=duration) glide.onfinish?.();
    }
    for (const key of [...frames.keys()]) {
      const cb=frames.get(key);
      frames.delete(key);
      cb?.(now);
    }
    plate.material(bounds,2,matchMedia("(prefers-color-scheme:dark)").matches);
    const rect=face.getBoundingClientRect();
    return [mapX(rect.x+rect.width/2),rect.width];
  }
  function contact(type,point,pointerType=options?.first ?? "touch",pointerId=1) {
    const e=new PointerEvent(type,{bubbles:true,pointerType,pointerId,isPrimary:true,
      button:type==="pointermove"?-1:0,buttons:+(type==="pointerdown"||type==="pointermove"),clientX:mapX(point.x),clientY:point.y});
    Object.defineProperty(e,"timeStamp",{value:1000+point.seconds*1000});
    tabs[to].dispatchEvent(e);
  }
  try {
    for (const [i,tab] of tabs.entries()) {
      const r=tab.getBoundingClientRect(),[x,,w]=targets[i].rect;
      if (Math.abs(mapX(r.x+r.width/2)-(x+w/2))>.1 || Math.abs(r.width-w)>.1)
        throw Error("Bad slot "+tab.id+" "+JSON.stringify(r));
    }
    const at=up.delivered*1000;
    if (options?.collect) await window.collectBeforeTouch();
    tick(down.delivered*1000);
    if (document.elementFromPoint(mapX(down.x),down.y)!==tabs[to]) throw Error("Missed target");
    if (options?.wake) {
      const box=tabs[from].getBoundingClientRect();
      const point={pointerType:options.wake,button:0,bubbles:true,isPrimary:true,pointerId:4,
        clientX:box.x+box.width/2,clientY:box.y+box.height/2};
      const start=now;
      watching=true;
      const send=(type,buttons)=>{
        const e=new PointerEvent(type,{...point,buttons});
        Object.defineProperty(e,"timeStamp",{value:now});
        tabs[from].dispatchEvent(e);
      };
      send("pointerdown",1);
      if (options.unmount) return {mounted:marker.isConnected,pending:frames.size,
        pressed:bar.hasAttribute("data-gl-pressed"),highlight:!!bar.querySelector("[data-gl-highlight]")};
      if (reduced) {
        if (frames.size) throw Error("Reduced motion started a spring");
        reduced.matches=false;
        reduced.dispatchEvent(new Event("change"));
      }
      for (const dt of [16,32,1000,1016]) tick(start-1000+dt);
      const heldIdle=frames.size;
      if (options.resume) {
        // The first small step starts a trail without moving the marker
        // synchronously. Pause until idle, then reverse the same way.
        const strokes=[];
        for (const dx of [7,-7]) {
          const first=paints.length, at=now;
          const left=marker.getBoundingClientRect().left;
          point.clientX+=mirror ? -dx : dx;
          send("pointermove",1);
          for (const dt of [16,32,1000,1016]) tick(at-1000+dt);
          const [t,,x]=paints[first] ?? [];
          strokes.push({delay:Math.round(t-at),moved:(x-left)*(mirror ? -dx : dx)>0,idle:frames.size});
        }
        send("pointercancel",0);
        return {strokes,heldIdle,changes};
      }
      send("pointercancel",0);
      for (const dt of [1032,2000,2016]) tick(start-1000+dt);
      return {paints:paints.map(([t,lift])=>[Math.round(t-start),lift]),changes,heldIdle,idle:frames.size};
    }
    contact("pointerdown",down);
    tick(down.delivered*1000);
    if (options?.turn) {
      // Start in the first slot, pass through the middle, then return
      // to it. Drop intermediate paints without dropping input packets.
      const slot=targets[0].rect[2],path=[];
      const move=(time,dx)=>{
        now=1000+time;
        contact("pointermove",{x:down.x+dx,y:down.y,seconds:time/1000});
        if (!skip) tick(time);
        if (changes.length || dock.value!==targets[from].label) throw Error("Committed before lift");
      };
      tick(300);
      for (let i=1;i<=20;i++) move(300+16*i,slot*i/10);
      path.push(tick(700),tick(820));
      for (let i=1;i<=10;i++) move(820+16*i,slot*(2-i/10));
      path.push(tick(980),tick(1110));
      contact(cancel?"pointercancel":"pointerup",{x:down.x+slot,y:down.y,seconds:1.11});
      path.push(tick(1110),tick(1140));
      const rest=tick(3200);
      return {changes,selected:dock.value,rest,idle:frames.size,path};
    }
    if (options?.pickup!==undefined) {
      const {pickup}=options;
      for (let i=1;i*1000/120<pickup;i++) tick(i*1000/120);
      const path=[tick(pickup)];
      // Same two-slot stroke every time. Compare equal offsets from
      // pickup, with the start of the drag shifted by just one ms.
      for (let i=0;i<=36;i++) {
        const time=pickup+300*i/36;
        now=1000+time;
        contact("pointermove",{x:down.x+8+154*i/36,y:down.y,seconds:time/1000});
        path.push(tick(time));
        if (changes.length || dock.value!==targets[from].label) throw Error("Committed during pickup");
      }
      tick(pickup+350);
      contact(cancel?"pointercancel":"pointerup",{x:down.x+162,y:down.y,seconds:(pickup+350)/1000});
      tick(pickup+350);
      const rest=tick(pickup+2500);
      return {changes,selected:dock.value,rest,idle:frames.size,path};
    }
    const held=options?.times?.map(tick);
    let tracking;
    if (jitter) {
      const mid=1000*(down.delivered+up.delivered)/2;
      tick(mid);
      contact("pointermove",{x:down.x+jitter,y:down.y,seconds:mid/1000});
      tracking=bar.hasAttribute("data-gl-tracking");
    }
    // Vary only which paints the renderer saw between down and up.
    // No extra paint at up in the cadence runs. Keep event, delivery
    // and document times fixed across all four schedules.
    const hz=options?.hz;
    if (hz===undefined) tick(at);
    else {
      if (hz) for (let t=down.delivered*1000+1000/hz;t<at;t+=1000/hz) tick(t);
      now=1000+at;
    }
    contact(cancel?"pointercancel":"pointerup",up);
    tick(at);
    const samples=[];
    let caught,updated;
    if (change) {
      const before=tick(at+340);
      if (change==="disable") tabs[to].disabled=true;
      if (change==="key") tabs[to].dispatchEvent(new KeyboardEvent("keydown",{key:"ArrowLeft",bubbles:true}));
      if (change==="dir") bar.dir="rtl";
      if (change==="noop") tabs[from].disabled=true;
      await Promise.resolve(); // Deliver attribute mutations.
      const after=tick(at+340);
      updated={before,after,transform:face.style.transform,pending:frames.size};
    } else if (catchAt) {
      if (!skip) for (let t=1000/120;t<catchAt;t+=1000/120) tick(at+t);
      const time=at+catchAt,point={...down,seconds:time/1000};
      const before=tick(time);
      const second=options?.second,contactId=second?2:1;
      if (second && !face.style.transform) throw Error("Lens already settled before the second press");
      const pose=()=>[face.getBoundingClientRect().height,dock.plateLift];
      const start=pose();
      contact("pointerdown",point,second,contactId);
      const after=tick(time);
      const end=pose();
      const interrupted=tick(time+48);
      const cancelAt=time+(second ? 1000 : 48);
      if (second) tick(cancelAt);
      const heldPlate=dock.plateLift;
      contact("pointercancel",{...point,seconds:cancelAt/1000},second,contactId);
      tick(cancelAt); // Capture the return animation at cancellation.
      caught={before,after,interrupted};
      if (second) {
        // After the springs settle, a fresh press must use its own
        // dimensions and plate response rather than the caught profile.
        tick(time+2200);
        contact("pointerdown",{...point,seconds:(time+2200)/1000},second,3);
        const fresh=tick(time+2500);
        caught.hybrid={start,end,fresh,heldPlate,plate:dock.plateLift};
        contact("pointercancel",{...point,seconds:(time+2500)/1000},second,3);
        tick(time+2500);
      }
    } else {
      for (const {elapsed} of release) samples.push(tick(at+elapsed*1000));
    }
    const rest=tick(at+(options?.second ? 4000 : 2000));
    return {changes,selected:dock.value,rest,idle:frames.size,held,samples,caught,tracking,updated};
  } finally { lens.destroy();plate.destroy();dock.destroy(); }
}
const round=v=>+v.toFixed(2);
function compare(pairs) {
  const stats={count:pairs.length};
  for (const [i,key] of ["center","width"].entries()) {
    const deltas=pairs.map(({frame,rect})=>Math.abs(frame[key]-rect[i]));
    const peak=Math.max(...deltas);
    const {trace,frame,rect}=pairs[deltas.indexOf(peak)];
    stats[key]={mean:round(deltas.reduce((a,b)=>a+b,0)/deltas.length),max:round(peak),
      worst:{capture:trace.capture,theme:trace.theme,gesture:trace.gesture,stamp:frame.stamp,
        ms:round(frame.elapsed*1000),native:round(frame[key]),web:round(rect[i])}};
  }
  return stats;
}
function close(a,b,phase) {
  assert(a.every((v,i)=>Math.abs(v-b[i])<.1),phase+" "+a+" vs "+b);
}
async function check(engine,folder,module,baseline) {
  const browser=await engine.launch();
  const result={engine:engine.name(),version:browser.version(),groups:{}};
  const groups={all:[],near:[],far:[],wide:[],early:[]};
  const extra={all:[],early:[],delayed:[],regular:[]};
  const cadence=[0,60,120].map(hz=>({hz,samples:0,center:0,width:0}));
  try {
    const page=await browser.newPage({viewport:{width:820,height:1180},deviceScaleFactor:2,
      hasTouch:true,isMobile:engine!==firefox});
    const errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    await page.exposeFunction("collectBeforeTouch",()=>page.requestGC());
    await page.route("http://localhost/**",route=>{
      const path=new URL(route.request().url()).pathname;
      if (path==="/") return route.fulfill({contentType:"text/html",body:'<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/layout.css"><link rel="stylesheet" href="/editor.css"><nav></nav>'});
      return route.fulfill({path:join(folder,module,path)});
    });
    async function run(trace,options) {
      await page.emulateMedia({colorScheme:trace.theme,reducedMotion:options?.reduce?"reduce":"no-preference"});
      await page.goto("http://localhost/");
      const r=await page.evaluate(replay,[trace,options]);
      const change=options?.change;
      const index=options?.cancel || change==="disable" ? trace.from :
        change==="key" ? trace.to-1 : options?.turn ? 1 : options?.pickup!==undefined ? 2 : trace.to;
      const {label,rect:[x,,w]}=trace.targets[index];
      if (change) {
        assert.equal(r.changes[0],trace.targets[trace.to].label);
        if (change==="noop") close(r.updated.before,r.updated.after,"unrelated mutation");
        else {
          assert.equal(r.updated.transform,"",change+" left a stale rim");
          assert.equal(r.updated.pending,0,change+" kept scheduling pressure");
        }
      } else assert.deepEqual(r.changes,options?.cancel || trace.from===trace.to ? [] : [label]);
      assert.equal(r.selected,label);
      assert.equal(r.idle,0);
      if (change==="dir") {
        const [left]=trace.targets[0].rect;
        const [right,,lastWidth]=trace.targets.at(-1).rect;
        close(r.rest,[left+right+lastWidth-x-w/2,w],"reversed slot");
      } else close(r.rest,[x+w/2,w],"final slot");
      return r;
    }
    result.pickup={};
    for (const wake of ["touch","pen","mouse"]) {
      if (!baseline) {
        await page.goto("http://localhost/");
        assert.deepEqual(await page.evaluate(replay,[traces[0],{wake,unmount:true}]),
          {mounted:false,pending:0,pressed:false,highlight:false});
        assert.deepEqual(errors,[]);
      }
      await page.goto("http://localhost/");
      const r=await page.evaluate(replay,[traces[0],{wake}]);
      result.pickup[wake]=r.paints[0]?.[0];
      if (!baseline) assert(r.paints[0]?.[0]===16 && r.paints[0][1]>0,wake+" late pickup "+JSON.stringify(r));
      if (!baseline) assert(r.paints.some(([t,lift])=>t===1032 && lift<1),wake+" late return "+JSON.stringify(r));
      assert.equal(r.paints.at(-1)?.[1],0);
      assert.deepEqual([r.heldIdle,r.idle,r.changes],[0,0,[]]);
    }
    result.travel=[];
    for (const mirror of [false,true]) {
      await page.goto("http://localhost/");
      const r=await page.evaluate(replay,[traces[0],{wake:"touch",resume:true,mirror}]);
      assert.deepEqual([r.heldIdle,r.changes],[0,[]]);
      result.travel.push({mirror,...r});
      if (!baseline) for (const stroke of r.strokes)
        assert.deepEqual(stroke,{delay:16,moved:true,idle:0},"Late glass after a held touch "+JSON.stringify(r));
    }
    await page.goto("http://localhost/");
    const restored=await page.evaluate(replay,[traces[0],{wake:"touch",restoreMotion:true}]);
    result.restoreMotion=restored.paints[0]?.[0];
    if (!baseline) assert(result.restoreMotion===16 && restored.paints[0][1]>0,"Late press after restoring motion");
    assert.deepEqual([restored.heldIdle,restored.idle,restored.changes],[0,0,[]]);
    for (const trace of [...traces,...independent]) {
      const {samples}=await run(trace);
      const validation=independent.includes(trace);
      const set=validation ? extra : groups;
      const route=trace.to===2?"far":trace.targets[trace.to].rect[2]>100?"wide":"near";
      // The first marker in one movie arrived over 300 ms after up.
      // Keep it in the overall score and report this gap separately.
      const bucket=validation ? (trace.release[0].elapsed>.1?"delayed":"regular") : route;
      for (const [i,frame] of trace.release.entries()) {
        if (frame.width==null || frame.center==null) continue;
        const item={trace,frame,rect:samples[i]};
        set[bucket].push(item);
        set.all.push(item);
        if (frame.elapsed<=.0667) set.early.push(item);
      }
      for (const record of cadence) {
        const other=await run(trace,{hz:record.hz});
        for (const [i,[x,w]] of samples.entries()) {
          if (!baseline && Math.max(Math.abs(other.samples[i][0]-x),Math.abs(other.samples[i][1]-w))>=.1)
            console.error(engine.name(),trace.capture,trace.gesture,record.hz,i,[x,w],other.samples[i]);
          record.center=Math.max(record.center,Math.abs(other.samples[i][0]-x));
          record.width=Math.max(record.width,Math.abs(other.samples[i][1]-w));
          record.samples++;
        }
      }
    }
    const scores=set=>Object.fromEntries(Object.entries(set).map(([key,rows])=>[key,compare(rows)]));
    result.groups=scores(groups);
    result.independent=scores(extra);
    result.cadence=cadence.map(({hz,samples,center,width})=>({hz,samples,center:round(center),width:round(width)}));
    console.log(engine.name(),JSON.stringify({original:result.groups.all,independent:result.independent.all,cadence:result.cadence}));
    // Use the same 49 → 81 pt transfer as the tablet Search return
    // on an ordinary four-tab bar. No Search handlers or GPU required.
    function press(slot,duration=.3) {
      const point={x:304.5,y:54};
      return {theme:"light",from:3,to:0,targets:["Guide","Route","Saved","Find"].map((label,i)=>
        ({label,rect:[point.x+slot*(i-.5),36,i===3 ? 49 : slot,36]})),
        down:{...point,seconds:0,delivered:0},up:{...point,seconds:duration,delivered:duration},
        release:[.05,.1,.15,.2,.35,.6].map(elapsed=>({elapsed}))};
    }
    // Catch the returning tab from another input at exactly the same
    // clock tick. A first mouse press lifts the current slot in place.
    result.handoffs=[];
    for (const [first,second] of [["touch","mouse"],["mouse","touch"],["pen","mouse"],["mouse","pen"]]) {
      const row={first,second,count:0,jumps:0,center:0,width:0,height:0,plate:0};
      for (const [slot,ms,catchAt] of [[128,45,1],[81,100,120],[49,300,70],[81,300,24]]) {
        const trace=press(slot,ms/1000);
        if (first==="mouse") trace.from=trace.to;
        for (const mirror of [false,true]) {
          const {caught:{before,after,hybrid:{start,end,fresh,heldPlate,plate}}}=await run(trace,
            {first,second,catchAt,mirror,skip:mirror});
          const name=[first,second,slot,ms,catchAt,mirror].join(" ");
          const a=[...before,...start],b=[...after,...end];
          const delta=a.map((v,i)=>Math.abs(v-b[i]));
          for (const [i,key] of ["center","width","height","plate"].entries())
            row[key]=Math.max(row[key],delta[i]);
          row.count++;
          if (Math.max(...delta.slice(0,3))>=.1 || delta[3]>=.001) row.jumps++;
          if (!baseline) {
            close(a,b,name+" center/width/height/plate");
            assert(delta[3]<.001,name+" plate jumped");
            const target=second==="mouse"?0:1;
            assert(Math.abs(heldPlate-target)<.01,name+" inherited plate pressure");
            assert(Math.abs(plate-target)<.01,name+" stale pressure");
            assert(second==="mouse"?Math.abs(fresh[1]-slot-6)<.1:fresh[1]>slot+14,name+" stale width "+fresh);
          }
        }
      }
      result.handoffs.push(row);
      console.log(engine.name(),JSON.stringify(row));
    }
    if (!baseline) {
      // The original WebKit variance reproduced when the document clock
      // was collected before this tap. Keep the regular cadence runs
      // independent of GC and compare all 23 release poses separately.
      const tap=independent.find(t=>t.capture==="uea8Dr" && t.theme==="light" && t.gesture===5);
      assert(tap);
      const control=await run(tap,{hz:120});
      const collected=await run(tap,{hz:120,collect:true});
      for (const [i,pose] of control.samples.entries())
        close(pose,collected.samples[i],"120 Hz after GC, sample "+i);
      const hold=press(81);
      for (const slot of [81,128]) {
        const trial=press(slot);
        const regular=await run(trial,{turn:true});
        const reflected=await run(trial,{turn:true,mirror:true,skip:true});
        const cancelled=await run(trial,{turn:true,cancel:true});
        const reduced=await run(trial,{turn:true,reduce:true});
        for (const [i,sample] of regular.path.entries()) {
          close(sample,reflected.path[i],"reverse after skipped paints");
          if (i<4) close(sample,cancelled.path[i],"reverse before cancellation");
          assert(Math.abs(reduced.path[i][1]-slot)<.1,"stretch under reduced motion");
        }
        const widths=regular.path.map(p=>p[1]);
        assert(widths[0]>widths[1]+3 && widths[3]>widths[2]+5,"lost delayed rebound "+widths);
        assert(Math.abs(widths[3]-widths[4])<.1,"rim jumped at lift");
      }
      const times=[45,80,113,130,163,180,195,215,247,280];
      const {held}=await run(hold,{times});
      const mirrored=await run(hold,{times,mirror:true});
      const sparse=await run(hold,{times:[80,180]});
      for (const [i,r] of held.entries()) close(r,mirrored.held[i],"mirrored hold");
      close(held[1],sparse.held[0],"skipped launch");
      close(held[5],sparse.held[1],"skipped arrival");
      // Compare with the first 300 ms iPad hold in repeats/one/lens.csv.
      // At 80 ms the grip is still travelling. By 180 ms it has arrived
      // and the free outline has expanded beyond the fully raised width.
      const widths=held.map(r=>r[1]);
      assert(Math.abs(held[1][0]-354.5)<6 && Math.abs(widths[1]-83)<3,"switch expanded too soon");
      assert(Math.abs(held[5][0]-304)<2 && Math.abs(widths[5]-114)<2,"held crest drift");
      assert(widths.indexOf(Math.max(...widths))===5 && widths.at(-1)<106,"held switch did not rebound");
      // At the same instant the trailing edge of a released lens and
      // a still-held lens are nearly aligned. Only the leading edge
      // retreats with the plate. Check this without the Search fixture.
      const extended=press(81,.6);
      const waits=[300,400,500,600];
      const long=await run(extended,{times:waits});
      const lifted=await run(hold,{times});
      const delayed=await run(hold,{hz:0,mirror:true});
      const stationary=await run(hold,{reduce:true});
      const custom=await run(hold,{spring:{releaseDuration:120}});
      const [heldX,heldWidth]=long.held[1];
      const [x,width]=lifted.samples[1];
      assert(Math.abs(heldWidth-84)<3 && Math.abs(long.held.at(-1)[1]-97)<3,"held contraction drift");
      assert(Math.abs(x-294.5)<3 && Math.abs(width-78)<4,"lost the recoil after lift");
      assert(Math.abs(heldX+heldWidth/2-x-width/2)<3 && x-width/2>heldX-heldWidth/2+4,"shoulders moved together");
      for (const [i,sample] of lifted.samples.entries()) {
        close(sample,delayed.samples[i],"mirrored lift without intermediate paints");
        close(stationary.samples[i],stationary.rest,"reduced held switch");
        if (hold.release[i].elapsed>.25) close(custom.samples[i],custom.rest,"fixed duration held switch");
      }
      // A captured rim can be more than 16 px narrower than the grip.
      // Check both sides of that limit, including sparse paints in RTL.
      for (const slot of [49,81,100,128,155]) for (const catchAt of [60,100,125,150,240]) {
        const {caught}=await run(press(slot),{catchAt});
        const mirrored=await run(press(slot),{catchAt,mirror:true,skip:true});
        close(caught.before,caught.after,"catch "+slot+" px rim at "+catchAt);
        close(caught.before,mirrored.caught.before,"mirror recovery");
        close(caught.after,mirrored.caught.after,"mirror catch");
      }
      // Straddle the beginning, middle and end of the pressure handoff.
      // A hard branch at 227.5 ms caused a 20 px shift on the same drag.
      for (const mirror of [false,true]) for (const pickup of [170,227,284]) {
        const a=await run(hold,{pickup,mirror});
        const b=await run(hold,{pickup:pickup+1,mirror});
        for (const [i,pose] of a.path.entries()) {
          assert(pose.every((v,k)=>Math.abs(v-b.path[i][k])<.5),
            "Discontinuous pickup at "+pickup+" ms, pose "+i);
        }
        if (pickup===227) for (const t of [pickup,pickup+1]) await run(hold,{pickup:t,mirror,cancel:true});
      }
      // Cap each route as well as the aggregate so an improvement to
      // short hops cannot hide a bad two-slot or variable-width landing.
      for (const [route,center,width,peak] of [
        ["all",1.4,3.1,10],["near",1,2.3,4.5],["far",1.5,3.5,10],["wide",1.8,3.6,6]
      ]) {
        const stats=result.groups[route];
        assert.equal(stats.count,route==="all"?243:81);
        assert(stats.center.mean<center && stats.width.mean<width,route+" mean error");
        assert(stats.center.max<peak && stats.width.max<12,route+" peak error");
      }
      assert(result.groups.early.center.mean<2.5,"early release drift");
      assert.equal(extra.all.length,227);
      assert.equal(extra.delayed.length,6);
      const {all,regular}=result.independent;
      assert(all.center.mean<1.8 && all.width.mean<4.2,"repeat trajectory drift");
      assert(regular.center.max<12 && regular.width.max<14.5,"repeat peak drift");
      for (const row of cadence)
        assert(row.center<.1 && row.width<.1,"release depends on last frame "+JSON.stringify(row));
      const trace=traces.find(t=>t.to===2);
      for (const catchAt of [115,350,480]) {
        const a=await run(trace,{catchAt});
        const b=await run(trace,{catchAt,skip:true,mirror:true});
        close(a.caught.before,a.caught.after,"re-grip at "+catchAt);
        for (const phase of ["before","after","interrupted"])
          close(a.caught[phase],b.caught[phase],"mirrored skipped frames "+phase);
      }
      const normal=await run(trace),mirror=await run(trace,{mirror:true});
      const reduced=await run(trace,{reduce:true});
      const fixed=await run(trace,{spring:{releaseDuration:120}});
      const cancelled=await run(trace,{cancel:true});
      for (const change of ["dir","key","disable","noop"]) await run(trace,{change});
      for (const jitter of [.1,-1,5]) {
        const tap=await run(trace,{jitter});
        assert.equal(tap.tracking,false);
        for (const [i,sample] of normal.samples.entries()) close(tap.samples[i],sample,"tap jitter");
      }
      assert.equal((await run(trace,{jitter:7})).tracking,true,"drag did not take over");
      for (const [i,{elapsed}] of trace.release.entries()) {
        close(normal.samples[i],mirror.samples[i],"mirrored switch");
        close(reduced.samples[i],reduced.rest,"reduced motion");
        if (elapsed>.25) {
          close(fixed.samples[i],fixed.rest,"custom release");
          const [x,w]=cancelled.samples[i];
          assert(Math.abs(x-cancelled.rest[0])<7 && Math.abs(w-cancelled.rest[1])<10,"cancelled switch");
        }
      }
    }
    assert.deepEqual(errors,[]);
    return result;
  } finally {await browser.close();}
}

if (process.argv.length!==2 && (process.argv[2]!=="--compare" || process.argv.length!==5))
  throw Error("Use test-tab-landing.mjs [--compare previous-web-folder results.json]");
const packagePath=process.env.GLASSLOOM_WEB_PACKAGE;
const scratch=packagePath?null:await mkdtemp(join(tmpdir(),"glassloom-switches-"));
async function study(folder,baseline) {
  const versions=(await readdir(folder)).filter(s=>/^glassloom-[a-f0-9]{16}$/.test(s));
  assert.equal(versions.length,1);
  const [module]=versions;
  const results=[];
  for (const engine of [chromium,webkit,firefox]) results.push(await check(engine,folder,module,baseline));
  return {module,results};
}
try {
  const folder=packagePath?resolve(packagePath):join(scratch,"web");
  if (!packagePath) execFileSync(process.execPath,[fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url)),folder]);
  const after=await study(folder,false);
  if (process.argv[2]==="--compare") {
    const before=await study(resolve(process.argv[3]),true);
    await writeFile(process.argv[4],JSON.stringify({before,after},null,2)+"\n");
  }
} finally {if (scratch) await rm(scratch,{recursive:true,force:true});}
