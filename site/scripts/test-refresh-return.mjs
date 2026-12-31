// Feed SwiftUI's measured recognized travel into the Web controller. Compare
// the return at native display timestamps separately from actual XCTest input.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

const baseline=process.argv.includes("--baseline");
const [moduleDir]=process.argv.slice(2).filter(s=>s!=="--baseline");
const root=moduleDir ? resolve(moduleDir) : fileURLToPath(new URL("../../ports/web",import.meta.url));
const {outputFiles}=await build({entryPoints:[join(root,"refresh.mjs")],
  bundle:true,write:false,format:"iife",globalName:"controls"});
const records=[];
for (const model of ["iPhone-17","iPad-A16"]) {
  const url=new URL("../../evidence/verification/refresh-handoff/return/swiftui/"+model+".json",import.meta.url);
  const rows=JSON.parse(await readFile(url,"utf8"));
  assert.equal(rows.length,19);
  records.push(...rows.slice(0,17));
}

function trial({records,baseline}) {
  // Drive the real callbacks on one monotonic clock, including delayed frames.
  let now=0,id=0;
  const queue=new Map();
  window.requestAnimationFrame=fn=>{queue.set(++id,fn);return id};
  window.cancelAnimationFrame=n=>queue.delete(n);
  Object.defineProperty(performance,"now",{value:()=>now});
  if (!("ontouchstart" in window)) Object.defineProperty(window,"ontouchstart",{value:null});
  function tick(ms) {
    now=ms;
    const callbacks=Array.from(queue.values());
    queue.clear();
    for (const fn of callbacks) fn(ms);
  }
  const pane=document.querySelector("main");
  let step,controller,paint=0,limit=0;
  const round=value=>+value.toFixed(3);
  const emit=(kind,dy,stamp=now)=>{
    const e=new Event("touch"+kind,{bubbles:true,cancelable:true});
    Object.defineProperty(e,"timeStamp",{value:stamp});
    const point={identifier:7,clientX:80,clientY:80+dy};
    Object.assign(e,{changedTouches:[point],touches:kind==="end"?[]:[point]});
    pane.firstElementChild.dispatchEvent(e);
  };
  function start(options={}) {
    controller?.destroy();
    step={count:0,distance:0};
    controller=controls.mountRefreshable(pane,{response:"elastic",...options,
      refresh(){step.count++},
      progress(value,travel) {
        ++paint;
        step.distance=travel;
        step.fraction=value;
        limit=Math.max(limit,queue.size);
      }});
    emit("start",0);
  }
  const deltas=[],raw=[];
  let active=0,decisions=0,reversed=0;
  for (const row of records) {
    now+=1000;
    start({pickup:10});
    const down=now;
    for (const [i,[dy]] of row.points.entries()) {
      now=down+row.time[i];
      emit(i===row.points.length-1?"end":"move",dy+10);
    }
    if (row.count===step.count) ++decisions;
    const lift=now,held=step.distance;
    if (held>0) ++active;
    let last=held;
    for (const [t,y] of row.frames) {
      tick(lift+t);
      if (step.distance>last+.001 || step.distance<0) ++reversed;
      last=step.distance;
      raw.push(Math.abs(step.distance-y));
      // Both start offsets are reported. SwiftUI moves its inset while
      // refreshing, so also isolate the decay independent of finger travel.
      deltas.push(Math.abs(step.distance-y*held/row.points.at(-1)[1]));
    }
    tick(lift+1250);
    if (step.distance!==0 || queue.size) throw Error("Return still active after rest");
  }
  const results={samples:raw.length,active,decisions,reversed,
    mean:round(raw.reduce((a,b)=>a+b)/raw.length),peak:round(Math.max(...raw)),
    fromSameHeight:active ? round(deltas.reduce((a,b)=>a+b)/deltas.length) : null};
  // The same stroke can arrive one sample at a time or all at once
  // after a busy frame. Compare from the first return frame in both.
  function release(queued) {
    now+=2000;
    start({pickup:10});
    const down=now;
    for (const [t,dy] of [[0,20],[100,70],[120,90]]) {
      now=down+(queued?120:t);
      emit(t===120?"end":"move",dy,down+t);
    }
    tick(now+16);
    tick(now+80);
    return step.distance;
  }
  results.queuedError=round(Math.abs(release(false)-release(true)));
  if (baseline) return results;
  const reduced=matchMedia("(prefers-reduced-motion: reduce)").matches;
  const checks=[];
  for (const action of ["cancel","destroy","resize","freeze","detach","retake","drop"]) {
    now+=2000;
    start();
    emit("move",17);now+=300;emit("move",110);emit("end",110);
    const lift=now;
    tick(lift+16);tick(lift+96);
    const previous=step.distance;
    if (reduced ? previous!==0 : !(previous>0 && previous<80)) throw Error("Mid-return "+action);
    if (action==="cancel") controller.cancel();
    if (action==="destroy") controller.destroy();
    if (action==="resize") window.dispatchEvent(new Event("resize"));
    if (action==="freeze") document.dispatchEvent(new Event("freeze"));
    if (action==="detach") pane.remove();
    if (action==="retake") {
      emit("start",0);
      tick(lift+176);
      if (Math.abs(step.distance-previous)>.001 || queue.size) throw Error("Stale return callback");
      emit("move",8);
      if (Math.abs(step.distance-previous)>.001) throw Error("Jump at pickup");
      emit("move",60);emit("end",60);
      tick(lift+192);
    }
    tick(lift+1500);
    if (step.distance!==0 || step.count!==1 || queue.size) throw Error("Unsettled "+action);
    const paints=paint;
    tick(lift+1600);
    if (paint!==paints) throw Error("Idle draw");
    if (action==="detach") document.body.appendChild(pane);
    checks.push(action);
  }
  // A shorter viewport side selects the touch policy. Explicit caller
  // thresholds continue to win, including when the first move is coalesced.
  const commands=[];
  for (const [path,options] of [
    [[7,11,15.5,100],{}],[[7,11,15.5,102],{}],[[100],{threshold:120}],
    [[65],{threshold:60}],[[100],{pickup:10}],[[3,7,10,12,100],{}]
  ]) {
    start(options);
    for (const dy of path) emit("move",dy);
    emit("end",path.at(-1));
    commands.push(step.count);
  }
  if (reduced) controller.destroy();
  else {
    // Change the live preference with the frame queue deliberately paused.
    if (!(release(true)>0 && queue.size===1)) throw Error("No return to interrupt");
    window.atRest=()=>step.distance===0 && !queue.size && !step.count;
  }
  return {...results,checks,commands,limit,reduced};
}
const reports=[];
for (const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    for (const reduced of [false,true]) {
      const page=await browser.newPage({viewport:{width:820,height:1180},
        reducedMotion:reduced?"reduce":"no-preference",deviceScaleFactor:2});
      const faults=[];
      page.on("pageerror",e=>faults.push(e.message));
      await page.setContent('<main style="width:320px;height:360px;overflow:auto"><article style="height:1400px">Items</article></main>');
      await page.addScriptTag({content:outputFiles[0].text});
      const data=await page.evaluate(trial,{records,baseline});
      assert.deepEqual(faults,[]);
      if (!baseline) {
        assert.equal(data.active,reduced ? 0 : 34);
        assert.equal(data.decisions,34);
        assert.equal(data.reversed,0);
        assert.equal(data.queuedError,0);
        assert.equal(data.limit,reduced ? 0 : 1);
        assert.deepEqual(data.commands,[0,1,0,1,1,1]);
        if (!reduced) {
          assert(data.mean<4 && data.fromSameHeight<2, JSON.stringify(data));
          await page.emulateMedia({reducedMotion:"reduce"});
          await page.waitForFunction(()=>atRest(),null,{polling:20,timeout:2500});
          assert.deepEqual(faults,[]);
        }
      }
      reports.push({browser:engine.name(),version:browser.version(),reduced,...data});
      await page.close();
    }
  } finally { await browser.close(); }
}
console.log(JSON.stringify(reports,null,2));
