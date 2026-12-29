// Compare the visible row with SwiftUI at recorded frame times, then
// interrupt the actual browser animations without advancing a fake clock.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const module = process.argv[2] || fileURLToPath(new URL("../../ports/web",import.meta.url));
const reference = await Promise.all(["iPhone-17","iPad-A16"].map(async model=>{
  const data = new URL("../../evidence/verification/swipe-motion/swiftui/"+model+".json",import.meta.url);
  return JSON.parse(await readFile(data,"utf8")).samples;
}));

async function replay({reference,dir,reduced,zero}) {
  const {mountSwipeActions} = await import("/swipe.mjs");
  document.body.dir = dir;
  document.body.innerHTML = '<div class="gl-swipe"><button style="width:100%;height:60px">Message</button></div>';
  const root = document.querySelector(".gl-swipe"), button = root.firstElementChild;
  const actions = [];
  const row = mountSwipeActions(root,{button,actionWidth:75.5,spring:zero ? {duration:0} : undefined,
    activate:()=>actions.push("read"),
    trailing:[{label:"Later",color:"blue",run:()=>actions.push("later")}]});
  const tray = root.querySelector(".gl-swipe-actions");
  const sign = dir==="rtl" ? 1 : -1;
  const check = (ok,name)=>{ if (!ok) throw Error(dir+" "+name); };
  const point = (type,d=0)=>button.dispatchEvent(new PointerEvent("pointer"+type,{
    pointerId:9,pointerType:"touch",bubbles:true,cancelable:true,isPrimary:true,
    clientX:190+sign*d,clientY:30,buttons:type==="up"?0:1}));
  const pull = d=>{ point("down"); point("move",d); point("up",d); };
  const position = ()=>sign*(button.getBoundingClientRect().left-root.getBoundingClientRect().left);
  const effects = ()=>root.getAnimations({subtree:true});
  const idle = ()=>check(!effects().length,"extra motion");
  const pause = t=>{
    const pair = effects();
    check(pair.length===2,"missing row or clip animation");
    for (const a of pair) { a.pause(); a.currentTime = t; }
    return position();
  };
  const instant = reduced || zero;
  let maxError = 0, samples = 0;
  for (const [i,delta] of [60,-56,-24].entries()) {
    pull(delta);
    check(row.open===(i===0) && tray.inert===!row.open,"action availability");
    if (instant || i===2) {
      idle();
      check(position()===(i===0 ? 75.5 : 0),"rest");
    } else {
      for (const series of reference) {
        const base = series[2][0][1];
        for (const [time,x] of series[i]) {
          // Compare the shape from the first animation frame. Live
          // WKWebView input-to-motion differences are reported separately.
          const tx = pause(Math.max(0,time-1000/30));
          maxError = Math.max(maxError,Math.abs(base-x-tx));
          samples++;
        }
      }
      check(maxError<=1.5,"curve error "+maxError);
      const mid = pause(83);
      if (i===0) {
        const edge = sign>0 ? root.getBoundingClientRect().left : root.getBoundingClientRect().right;
        check(tray.contains(document.elementFromPoint(edge+sign*(mid-2),30)),"tray clipped inside");
        check(document.elementFromPoint(edge+sign*(mid+2),30)===button,"tray intercepted face");
      }
      for (const a of effects()) a.finish();
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      idle();
    }
  }
  check(tray.hidden && !actions.length,"unintended action");
  if (!instant) {
    for (const closing of [false,true]) {
      if (closing) row.reveal("trailing");
      pull(closing?-56:60);
      const from = pause(95);
      point("down");
      idle();
      check(Math.abs(position()-from)<.1,"jump on catch");
      point("move",9);
      check(Math.abs(position()-from-9)<.1,"second pickup");
      point("cancel",9);
      check(row.open!==closing && position()===(closing?0:75.5),"cancel did not restore");
      row.close();
    }
    pull(60);
    pause(80);
    const action = tray.firstChild;
    action.focus();
    idle();
    check(position()===75.5 && document.activeElement===action,"keyboard handoff");
    row.close();
    action.click();
    check(!actions.length,"detached action fired");
    pull(60);
    pause(82);
  }
  row.destroy();
  idle();
  check(!button.style.transform && !button.hasAttribute("aria-expanded") && !tray.isConnected,"destroy");
  return {dir,reduced,zero,samples,maxError};
}

for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width:390,height:844}});
    const errors = [];
    page.on("pageerror",e=>errors.push(e.message));
    await page.route("http://localhost/**",route=>{
      const path = new URL(route.request().url()).pathname;
      return path==="/" ? route.fulfill({contentType:"text/html",body:
        '<!doctype html><link rel="stylesheet" href="/presentation.css"><body>'}) :
        route.fulfill({path:join(module,path)});
    });
    await page.goto("http://localhost/");
    for (const dir of ["ltr","rtl"]) for (const mode of ["normal","instant","reduce"]) {
      const reduced = mode==="reduce";
      await page.emulateMedia({reducedMotion:reduced?"reduce":"no-preference"});
      const result = await page.evaluate(replay,{reference,dir,reduced,zero:mode==="instant"});
      console.log(JSON.stringify({engine:engine.name(),version:browser.version(),...result}));
    }
    assert.deepEqual(errors,[]);
  } finally { await browser.close(); }
}
