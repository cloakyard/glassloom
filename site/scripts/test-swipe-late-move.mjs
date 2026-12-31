// A move queued behind a paint may change the target, but cannot change
// the position or velocity the row already had at that paint.
import assert from "node:assert/strict";
import {basename,join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
assert(folder,"Pass a versioned Web module directory");

async function replay({dir,hz}) {
  const {mountSwipeActions} = await import("/swipe.mjs");
  document.body.dir = dir;
  document.body.innerHTML = '<div class="gl-swipe" style="width:360px">'+
    '<button style="width:100%;height:60px">Message</button></div>';
  const root = document.querySelector(".gl-swipe"), button = root.firstElementChild;
  const box = root.getBoundingClientRect();
  const native = window.requestAnimationFrame, cancel = window.cancelAnimationFrame;
  const pending = new Map(), cases = [];
  let next = 0;
  window.requestAnimationFrame = callback=>{ pending.set(++next,callback); return next; };
  window.cancelAnimationFrame = id=>pending.delete(id);
  function frame(time) {
    const work = [...pending.values()];
    pending.clear();
    for (const callback of work) callback(time);
  }
  const round = x=>+x.toFixed(3);
  try {
    for (const side of ["leading","trailing"]) for (const count of [1,2]) {
      const sign = (dir==="ltr")===(side==="leading") ? 1 : -1;
      const start = sign>0 ? box.left+24 : box.right-24;
      const position = ()=>round(sign*(button.getBoundingClientRect().left-box.left));
      const width = count===1 ? 75.5 : 70.375;
      for (const [gesture,points] of Object.entries({
        pull:[117], reverse:[37], commit:[239], disarm:[239,225,84],
      })) {
        const commit = gesture==="commit", full = commit || gesture==="disarm";
        function trial(late,advance,hold=false,delay=0) {
          const calls = [];
          const commands = edge=>Array.from({length:count},(_,i)=>({
            label:i?"Flag":"Later",color:i?"orange":"blue",fullSwipe:!i && full,
            run:()=>calls.push(i?"flag":edge)
          }));
          const row = mountSwipeActions(root,{button,actionWidth:width,activate:()=>calls.push("read"),
            leading:commands("leading"),trailing:commands("trailing")});
          const tray = root.lastElementChild;
          let readPacket = false;
          const point = (dx,timeStamp)=>({clientX:start+sign*dx,clientY:box.top+30,timeStamp});
          function send(type,p,packet) {
            const e = new PointerEvent("pointer"+type,{...p,pointerId:7,pointerType:"touch",
              bubbles:true,cancelable:true,isPrimary:true,buttons:type==="up"?0:1});
            Object.defineProperty(e,"timeStamp",{value:p.timeStamp});
            if (packet) Object.defineProperty(e,"getCoalescedEvents",{value:()=>{ readPacket=true; return packet; }});
            button.dispatchEvent(e);
          }
          try {
            send("down",point(0,0));
            const moves = [[32,10],[46,30],[59,50],[74,60]];
            for (let tick=1;tick<=hz/10;tick++) {
              const ms = tick*1000/hz;
              while (moves.length && moves[0][1]<=ms) send("move",point(...moves.shift()));
              frame(ms);
            }
            const painted = position();
            // The same last target arrives after 100 ms. Its original
            // samples can predate that frame, including a full-swipe reversal.
            const packet = points.map((dx,i)=>point(dx,late ? 70+10*i : 100));
            send("move",packet.at(-1),packet.length>1 ? packet : undefined);
            if (packet.length>1 && !readPacket) throw Error("Ignored the reversal packet");
            const moved = position();
            if (!pending.size || calls.length || !tray.inert) throw Error("Expected an active pull");
            const up = hold ? 195 : advance ? 100+1000/hz : 100;
            if (hold) {
              for (let tick=hz/10+1;tick*1000/hz<up;tick++) frame(tick*1000/hz);
              frame(up);
            } else if (advance) frame(up);
            const visible = position();
            send("up",point(points.at(-1),up-delay));
            const effects = root.getAnimations({subtree:true});
            if (pending.size || effects.length!==2) throw Error("Expected row and tray release animations");
            function sample(time) {
              for (const animation of effects) { animation.pause(); animation.currentTime = time; }
              return position();
            }
            const launch = sample(0), moving = sample(48), end = sample(effects[0].effect.getTiming().duration);
            if (calls.join()!==(commit?side:"") || row.open===commit || tray.inert!==commit ||
                Math.abs(end-(commit?0:count*width))>.1)
              throw Error("Wrong action or destination "+JSON.stringify({gesture,count,side,end,calls}));
            return {painted,moved,visible,launch,moving,end,action:calls[0]??null};
          } finally {row.destroy();}
        }
        const timely = trial(false,false), late = trial(true,false);
        const next = trial(false,true), lateNext = trial(true,true);
        // At 195 ms, the last input at 70 or 90 ms counts as held. At
        // 100 ms it is nearly held, or still a flick if the lift queued.
        const flick = trial(false,false,true,50), paused = trial(false,false,true), held = trial(true,false,true);
        const error = (a,b)=>round(Math.max(...["painted","moved","visible","launch","moving"].map(k=>Math.abs(a[k]-b[k]))));
        const jump = round(Math.abs(late.launch-late.painted));
        const change = round(Math.abs(late.moved-late.painted));
        const discrepancy = Math.max(error(timely,late),error(next,lateNext));
        const pass = jump<.1 && change<.1 && discrepancy<.1 &&
          Math.abs(held.launch-flick.launch)<.1 && Math.abs(held.moving-flick.moving)>1 &&
          Math.abs(held.launch-paused.launch)<.1 && Math.abs(held.moving-paused.moving)<1 &&
          [timely,late,next,lateNext].every(r=>Math.abs(r.visible-r.launch)<.1);
        cases.push({side,count,gesture,timely,late,next,lateNext,flick,paused,held,jump,change,discrepancy,pass});
      }
    }
  } finally {
    window.requestAnimationFrame = native;
    window.cancelAnimationFrame = cancel;
  }
  return cases;
}

for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width:820,height:700},reducedMotion:"no-preference"});
    await page.route("http://localhost/**",route=>{
      const path = new URL(route.request().url()).pathname;
      return path==="/" ? route.fulfill({contentType:"text/html",
        body:'<!doctype html><link rel="stylesheet" href="/presentation.css"><body>'}) :
        route.fulfill({path:join(folder,path)});
    });
    await page.goto("http://localhost/");
    for (const dir of ["ltr","rtl"]) for (const hz of [60,120]) {
      const rows = await page.evaluate(replay,{dir,hz});
      assert.equal(rows.length,16);
      for (const row of rows) {
        const result = {module:basename(folder),engine:engine.name(),version:browser.version(),dir,hz,...row};
        console.log(JSON.stringify(result));
        if (!baseline) assert(row.pass,JSON.stringify(result));
      }
    }
    assert.deepEqual(await page.pageErrors(),[]);
  } finally {await browser.close();}
}
