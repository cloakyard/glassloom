// Deliver a queued lift after a newer follower frame. Only the contact and
// frame timestamps are scripted. Read CSS transforms from the live component.
import assert from "node:assert/strict";
import {basename,join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
assert(folder,"Pass a versioned Web module directory");

async function replay({dir,hz}) {
  const {mountSwipeActions} = await import("/swipe.mjs");
  document.body.dir = dir;
  document.body.innerHTML = '<div class="gl-swipe" style="width:360px">'+
    '<button type="button" style="width:100%;height:60px">Message</button></div>';
  const root = document.querySelector(".gl-swipe"), button = root.firstElementChild;
  const native = window.requestAnimationFrame, cancel = window.cancelAnimationFrame;
  const pending = new Map();
  let next = 0;
  window.requestAnimationFrame = callback=>{ pending.set(++next,callback); return next; };
  window.cancelAnimationFrame = id=>pending.delete(id);
  function frame(time) {
    const work = [...pending.values()];
    pending.clear();
    for (const callback of work) callback(time);
  }
  const runs = [];
  const round = n=>+n.toFixed(3);
  try {
    for (const side of ["leading","trailing"]) for (const count of [1,2]) {
      const sign = (dir==="ltr")===(side==="leading") ? 1 : -1;
      const bounds = root.getBoundingClientRect();
      const start = sign>0 ? bounds.left+24 : bounds.right-24;
      const position = ()=>sign*(button.getBoundingClientRect().left-bounds.left);
      const width = count===1 ? 75.5 : 70.375;
      // A reversal backs out of an armed full swipe before the finger lifts.
      for (const [kind,points] of Object.entries({
        pull:[32,39,47,55,63,71,79,87,95],
        retreat:[35,52,80,106,120,108,90,66,52],
        commit:[38,65,92,119,146,173,200,227,254],
        disarm:[40,92,144,220,266,248,208,180,140],
      })) {
        const full = kind==="commit" || kind==="disarm", committed = kind==="commit";
        function trial(paint,up) {
          const actions = [];
          const commands = edge=>Array.from({length:count},(_,n)=>({
            label:n?"Flag":"Later",color:n?"orange":"blue",fullSwipe:full && !n,
            run:()=>actions.push(n?"flag":edge),
          }));
          const controller = mountSwipeActions(root,{button,actionWidth:width,
            activate:()=>actions.push("read"),leading:commands("leading"),trailing:commands("trailing")});
          const tray = root.lastElementChild;
          const send = (type,dx,time)=>{
            const event = new PointerEvent("pointer"+type,{pointerId:7,pointerType:"touch",
              bubbles:true,cancelable:true,isPrimary:true,buttons:type==="up"?0:1,
              clientX:start+sign*dx,clientY:bounds.top+30});
            Object.defineProperty(event,"timeStamp",{value:time});
            button.dispatchEvent(event);
          };
          try {
            send("down",0,0);
            let i = 0;
            for (let tick=1;tick<=hz/5;tick++) {
              const time = tick*1000/hz;
              while (i<points.length && 10+20*i<=time) {
                send("move",points[i],10+20*i);
                i++;
              }
              frame(time);
            }
            if (paint>200) {
              for (let tick=hz/5+1;tick*1000/hz<paint;tick++) frame(tick*1000/hz);
              frame(paint);
            }
            if (!pending.size || actions.length || !tray.inert) throw Error("Expected an active, uncommitted pull");
            const visible = position();
            send("up",points.at(-1),up);
            const effects = root.getAnimations({subtree:true});
            if (pending.size || effects.length!==2) throw Error("Expected only the row and its clipping animation");
            const at = time=>{
              for (const a of effects) { a.pause(); a.currentTime = time; }
              return position();
            };
            const launch = at(0), moving = at(48), end = at(effects[0].effect.getTiming().duration);
            if (controller.open===committed || tray.inert!==committed ||
                actions.join()!==(committed?side:"") || Math.abs(end-(committed?0:count*width))>.1)
              throw Error("Wrong action or destination "+JSON.stringify({side,count,kind,end,actions}));
            return {visible:round(visible),launch:round(launch),moving:round(moving),
              end:round(end),action:actions[0]??null};
          } finally {controller.destroy();}
        }
        const timely = trial(200,200), delayed = trial(200,170);
        // A genuine input newer than the paint must still advance the spring.
        const newer = trial(200,230), nextFrame = trial(230,230);
        // Compare the same visible frame with a flick, a partial pause and
        // a full hold. Only the input timestamp controls the return ramp.
        const late = 17*1000/60;
        const flick = trial(late,late-70), queued = trial(late,late-30), held = trial(late,late);
        const jump = round(Math.abs(delayed.launch-delayed.visible));
        const delta = (a,b)=>Math.max(Math.abs(a.launch-b.launch),Math.abs(a.moving-b.moving));
        const pass = jump<.1 && Math.abs(timely.launch-timely.visible)<.1 &&
          Math.abs(timely.visible-delayed.visible)<.1 && delta(timely,delayed)<.1 &&
          delta(newer,nextFrame)<.1 && Math.abs(newer.launch-newer.visible)>.5 &&
          Math.abs(queued.launch-queued.visible)<.1 && Math.abs(held.launch-held.visible)<.1 &&
          Math.abs(queued.visible-held.visible)<.1 && Math.abs(flick.launch-held.launch)<.1 &&
          Math.abs(flick.moving-held.moving)>1 &&
          (queued.moving-held.moving)*(flick.moving-queued.moving)>0;
        runs.push({side,count,kind,timely,delayed,newer,nextFrame,flick,queued,held,jump,pass});
      }
    }
  } finally {
    window.requestAnimationFrame = native;
    window.cancelAnimationFrame = cancel;
  }
  return runs;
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
