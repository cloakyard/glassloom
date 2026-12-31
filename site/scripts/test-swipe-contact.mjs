// Replay paired WKWebView pointer timestamps and listener delivery times.
// Use --recorded-frames with a fresh capture to reproduce the frame
// callbacks between pointer packets instead of imposing 60 and 120 Hz.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {basename,join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const sweep = process.argv.includes("--sweep");
const folder = process.argv[2], baseline = process.argv.includes("--baseline");
assert(folder,"Pass a versioned Web module directory");
// Replay fresh check-swipe-motion output without mixing input schedules
// with the archived before/after comparison.
const option = process.argv.indexOf("--capture");
const capture = option<0 ? null : process.argv[option+1];
if (option>=0) assert(capture && !capture.startsWith("--") && !baseline,"Pass --capture DIR without --baseline");
const recorded = process.argv.includes("--recorded-frames");
if (recorded) assert(capture,"Recorded frames require --capture DIR");
// Compare another release curve on the same input and frame clock. Always
// replay the original capture first and check both against its live launch.
const compare = process.argv.indexOf("--compare");
const other = process.argv[compare+1];
if (compare>=0) assert(recorded && other && !other.startsWith("--") && basename(other)!==basename(folder),
  "Pass --compare OTHER_MODULE with --capture DIR --recorded-frames and distinct builds");
const holds = process.argv.includes("--holds");
if (holds) assert(capture && !sweep,"Use --holds with a fresh --contact-holds capture");
const study = new URL("../../evidence/verification/swipe-motion/contact/",import.meta.url);
const half = holds ? [50,100,150].map(ms=>[100,900,ms])
  : sweep ? [[100,900],[80,600],[100,1600],[120,1100],[76,1250],[128,2000]]
  : [[100,500],[100,900],[100,1600]];
const pulls = [...half,...half.toReversed()];
const read = async path=>JSON.parse(await readFile(capture ? join(capture,path) :
  new URL((sweep ? "sweep/" : "")+path,study),"utf8"));
const devices = await Promise.all(["iPhone-17","iPad-A16"].map(async model=>{
  const wk = await read((capture ? "web/" : "baseline/")+model+".json"), native = await read("swiftui/"+model+".json");
  if (capture) assert.equal(wk.module,basename(folder));
  assert.equal(wk.model,model);
  assert.equal(native.model,model);
  assert.equal(wk.runtime,native.runtime);
  assert.equal(wk.records.length,2*pulls.length);
  assert.equal(native.samples.length,wk.records.length);
  const origin = model==="iPhone-17" ? 16 : 20;
  return {model,width:sweep || capture ? (model==="iPhone-17" ? 402 : 820) : 360,trials:wk.records.map((row,index)=>{
    const {trusted,events,packets,ticks} = row;
    assert(trusted && events.length>=3);
    if (recorded) {
      assert(packets && ticks?.length && Number.isFinite(row.launch),"Missing contact clocks");
      assert(ticks.every(([count,t],j)=>Number.isInteger(count) && count>0 && count<events.length &&
        Number.isFinite(t) && (!j || (ticks[j-1][0]<=count && ticks[j-1][1]<=t))),"Invalid frame order");
    }
    for (const [i,points] of Object.entries(packets ?? {})) {
      assert(+i>0 && +i<events.length-1 && points.length && points.every(([t,x,y],j)=>
        [t,x,y].every(Number.isFinite) && (!j || points[j-1][0]<=t)),"Invalid move packet");
    }
    const gesture = native.samples[index], lift = gesture.events.at(-1)[1];
    // WKWebView and SwiftUI can dispatch different moves for the same pull.
    // Compare touch timestamps from down through lift only when counts agree.
    // Keep every trajectory in the grade, including unmatched input.
    const input = {webMoves:events.length-2,nativeMoves:gesture.events.length-2,
      maxInputSkewMs:events.length===gesture.events.length
        ? +Math.max(...events.map(([stamp],j)=>Math.abs(stamp-gesture.events[j][0]))).toFixed(3) : null};
    const frames = gesture.frames.map(([ms,x])=>[ms-lift,x-origin]);
    const i = frames.findIndex(([t])=>t>=0);
    assert(i>0 && frames.at(-1)[0]>=580);
    const [t,x] = frames[i-1], [u,y] = frames[i];
    const launch = x-t*(y-x)/(u-t);
    const opening = index%2===0;
    const [length,speed,pause] = pulls[Math.floor(index/2)];
    if (holds) for (const path of [events,gesture.events]) {
      const last = path.findLastIndex(point=>Math.abs(point[2]-path.at(-1)[2])>1);
      assert(last>=0 && Math.abs(path.at(-1)[0]-path[last+1][0]-pause)<=20,"Wrong pause before lift");
    }
    assert(Math.abs(events.at(-1)[2]-events[0][2]-(opening ? -length : length))<1);
    assert(events.every(([ms,at,x],j)=>[ms,at,x].every(Number.isFinite) && (!j || events[j-1][1]<=at)));
    return {input,events,packets,ticks,opening,launch,live:row.launch,before:frames.slice(0,i).map(f=>f[1]),
      frames:frames.filter(([ms])=>ms>0 && ms<=600),
      speed};
  })};
}));

async function replay({trials,dir,hz,width}) {
  const {mountSwipeActions} = await import("/swipe.mjs");
  document.body.dir = dir;
  document.body.innerHTML = '<div class="gl-swipe"><button style="width:100%;height:82px">Message</button></div>';
  const root = document.querySelector(".gl-swipe"), button = root.firstChild;
  root.style.width = width+"px";
  if (root.clientWidth!==width) throw Error("Unexpected swipe row width");
  const box = root.getBoundingClientRect(), mirror = dir==="rtl" ? -1 : 1;
  const x = ()=>mirror*(button.getBoundingClientRect().left-box.left);
  const round = n=>+n.toFixed(3);
  const pending = new Map();
  let id = 0;
  const native = window.requestAnimationFrame, cancel = window.cancelAnimationFrame;
  window.requestAnimationFrame = callback=>{ pending.set(++id,callback); return id; };
  window.cancelAnimationFrame = key=>pending.delete(key);
  try {
    return trials.map(({events,packets,ticks,opening,launch,live,before,frames,speed},index)=>{
      const calls = [];
      const row = mountSwipeActions(root,{button,actionWidth:70.375,activate:()=>calls.push("read"),
        trailing:["Later","Flag"].map(label=>({label,color:"blue",run:()=>calls.push(label)}))});
      try {
        if (!opening) row.reveal("trailing");
        const direction = opening ? -1 : 1;
        const backward = values=>round(Math.max(0,...values.slice(1).map((v,i)=>direction*(values[i]-v))));
        const path = [x()];
        const position = x=>mirror===1 ? box.left+x : box.right-x;
        let tick = 0;
        for (const [i,[stamp,delivery,clientX]] of events.entries()) {
          while (hz ? (tick+1)*1000/hz<delivery : ticks[tick]?.[0]===i) {
            const work = [...pending.values()];
            pending.clear();
            const time = hz ? (tick+1)*1000/hz : ticks[tick][1];
            for (const paint of work) paint(time);
            tick++;
            path.push(x());
          }
          const up = i===events.length-1;
          const event = new PointerEvent(i===0?"pointerdown":up?"pointerup":"pointermove",{
            bubbles:true,cancelable:true,isPrimary:true,pointerType:"touch",pointerId:7,buttons:up?0:1,
            clientX:position(clientX),clientY:box.top+40});
          Object.defineProperty(event,"timeStamp",{value:stamp});
          if (packets?.[i]) Object.defineProperty(event,"getCoalescedEvents",{value:()=>
            packets[i].map(([timeStamp,x,dy])=>({timeStamp,
              clientX:x===clientX ? event.clientX : position(x),clientY:event.clientY+dy}))});
          button.dispatchEvent(event);
        }
        const effects = root.getAnimations({subtree:true});
        if (calls.length || pending.size || row.open!==opening || root.lastChild.inert===opening || effects.length!==2)
          throw Error("Unexpected swipe outcome "+index);
        function seek(ms) {
          for (const effect of effects) { effect.pause(); effect.currentTime = ms; }
          return x();
        }
        const start = seek(0);
        path.push(start);
        const early = [], late = [];
        for (const [ms,nativeX] of frames) {
          const value = seek(ms);
          path.push(value);
          (ms<=100 ? early : late).push(Math.abs(value-nativeX));
        }
        const end = seek(effects[0].effect.getTiming().duration);
        if (Math.abs(end-(opening?-140.75:0))>.1 || !early.length || !late.length)
          throw Error("Missing samples or wrong landing "+index);
        path.push(end);
        const mean = values=>round(values.reduce((a,b)=>a+b,0)/values.length);
        return {index,speed,opening,start:round(start),nativeStart:round(launch),launchError:round(Math.abs(start-launch)),
          ...(packets && {liveStart:live,replayError:round(Math.abs(start-live))}),
          early:early.length,earlyError:mean(early),late:late.length,lateError:mean(late),
          peakError:round(Math.max(Math.abs(start-launch),...early,...late)),
          backward:backward(path),nativeBackward:backward([...before,launch,...frames.map(f=>f[1])])};
      } finally { row.destroy(); }
    });
  } finally {
    window.requestAnimationFrame = native;
    window.cancelAnimationFrame = cancel;
  }
}

const reference = baseline || capture ? null : (await readFile(new URL(sweep ? "sweep/before.jsonl" : "replay/before.jsonl",study),"utf8"))
  .trim().split("\n").map(line=>JSON.parse(line));
for (const engine of [chromium,firefox,webkit]) for (const source of compare<0 ? [folder] : [folder,other]) {
  const browser = await engine.launch();
  try {
    const observed = [];
    const page = await browser.newPage({viewport:{width:820,height:700},reducedMotion:"no-preference"});
    await page.route("http://localhost/**",route=>{
      const path = new URL(route.request().url()).pathname;
      return path==="/" ? route.fulfill({contentType:"text/html",
        body:'<!doctype html><link rel="stylesheet" href="/presentation.css"><body>'}) :
        route.fulfill({path:join(source,path)});
    });
    await page.goto("http://localhost/");
    const rates = recorded ? [null] : [60,120];
    for (const {model,width,trials} of devices) for (const dir of ["ltr","rtl"]) for (const hz of rates) {
      const rows = await page.evaluate(replay,{trials,dir,hz,width});
      for (const row of rows) {
        const result = {module:basename(source),engine:engine.name(),version:browser.version(),model,dir,hz,
          ...trials[row.index].input,...row};
        if (compare>=0) result.captureModule = basename(folder);
        if (holds) result.holdMs = pulls[Math.floor(row.index/2)][2];
        if (sweep) {
          result.width = width;
          result.travel = pulls[Math.floor(row.index/2)][0];
        }
        observed.push(row);
        console.log(JSON.stringify(result));
        // A clock replay must recover the measured live pickup to the
        // same subpixel tolerance as the settled edge. Synthetic rates
        // can legitimately paint a different frame before release.
        if (recorded) assert(row.replayError<=.1,"Launch differs from WKWebView: "+JSON.stringify(result));
        if (!baseline) assert(row.backward<=.5,JSON.stringify(result));
      }
    }
    assert.equal(observed.length,8*rates.length*pulls.length);
    if (reference) {
      const previous = reference.filter(row=>row.engine===engine.name());
      assert.equal(previous.length,observed.length);
      for (const field of ["launchError","earlyError","lateError"]) {
        const mean = rows=>rows.reduce((sum,r)=>sum+r[field],0)/rows.length;
        assert(mean(observed)<=mean(previous),engine.name()+" regressed on mean "+field);
      }
    }
    assert.deepEqual(await page.pageErrors(),[]);
  } finally {await browser.close();}
}
