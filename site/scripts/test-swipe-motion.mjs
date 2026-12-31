// Compare the visible row with SwiftUI at recorded frame times, then
// interrupt the actual browser animations without advancing a fake clock.
import {checkSwipeSpeed} from "./test-swipe-speed.mjs";
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const module = process.argv[2] || fileURLToPath(new URL("../../ports/web",import.meta.url));
const load = dir=>Promise.all(["iPhone-17","iPad-A16"].map(async model=>{
  const data = new URL("../../evidence/verification/swipe-motion/"+dir+"swiftui/"+model+".json",import.meta.url);
  return JSON.parse(await readFile(data,"utf8")).samples;
}));
const reference = await load("");
const travel = await load("travel/");

async function replay({reference,travel,dir,reduced,zero,baseline}) {
  const {mountSwipeActions} = await import("/swipe.mjs");
  document.body.dir = dir;
  document.body.innerHTML = '<div class="gl-swipe"><button style="width:100%;height:60px">Message</button></div>';
  const root = document.querySelector(".gl-swipe"), button = root.firstElementChild;
  const actions = [], leading = [];
  const row = mountSwipeActions(root,{button,leading,actionWidth:75.5,spring:zero ? {duration:0} : undefined,
    activate:()=>actions.push("read"),
    trailing:[{label:"Later",color:"blue",run:()=>actions.push("later")}]});
  const tray = root.querySelector(".gl-swipe-actions");
  const sign = dir==="rtl" ? 1 : -1;
  const check = (ok,name)=>{ if (!ok) throw Error(dir+" "+name); };
  const point = (type,d=0,hold=0,dy=0)=>{
    const event = new PointerEvent("pointer"+type,{
      pointerId:9,pointerType:"touch",bubbles:true,cancelable:true,isPrimary:true,
      clientX:190+sign*d,clientY:30+dy,buttons:type==="up"?0:1});
    if (hold) Object.defineProperty(event,"timeStamp",{value:event.timeStamp+hold});
    button.dispatchEvent(event);
  };
  const pull = (d,hold)=>{ point("down"); point("move",d); point("up",d,hold); };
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
  // Replay the longer touch sequence against the native lift clock,
  // including the stretch through each stop. No phase correction.
  let heldError = 0, heldSamples = 0, liftError = 0;
  const missed = [];
  const deltas = [-60,56,-24,-40,-50,-54,-58,-80,48,56,-120,104,-165,112,-83,80,-26,-30,-34,-36,30,36,40,80];
  check(travel.every(series=>series.length===deltas.length),"missing gesture");
  for (const [i,dx] of deltas.entries()) {
    pull(-dx,450);
    const opened = travel[0][2][0][1]-travel[0][i].at(-1)[1]>37;
    if (row.open!==opened) missed.push(i+1);
    for (const series of travel) {
      const base = series[2][0][1], trace = series[i];
      check(opened===(base-trace.at(-1)[1]>37),"native disagreement "+dx);
      if (instant) continue;
      const animations = effects();
      for (const [time,x] of trace) {
        for (const a of animations) { a.pause(); a.currentTime = time; }
        const error = Math.abs(base-x-position());
        if (time<1) liftError = Math.max(liftError,error);
        heldError = Math.max(heldError,error);
        heldSamples++;
      }
    }
    if (instant) idle();
    // Start each gesture at the native stop. One mismatch on an older
    // package must not change the starting state for later measurements.
    if (!instant || baseline) {
      if (opened) row.reveal("trailing");
      else row.close();
    }
    check(position()===(row.open ? 75.5 : 0) && !actions.length,"held stop "+dx);
  }
  const result = {dir,reduced,zero,samples,maxError,heldSamples,liftError,heldError,missed};
  if (baseline) {
    row.destroy();
    return result;
  }
  check(!missed.length,"missed stops "+missed);
  check(heldError<3 && liftError<.5,"held error "+heldError+" lift "+liftError);
  if (!instant) {
    // The second edge is actionable. Pull through the closed position,
    // catch the stretch twice, and ensure that edge never becomes live.
    leading.push({label:"Remove",color:"red",fullSwipe:true,run:()=>actions.push("remove")});
    for (const dy of [0,12]) {
      row.reveal("trailing");
      pull(-165,450);
      check(position() < -18 && tray.hidden && tray.inert && !row.open,"resisted close");
      point("down");
      point("up",0,0,dy);
      check(tray.hidden && tray.inert,"opposite action shown after catch");
      point("down");
      point("move",-120);
      check(position() < -18 && position()>-50 && tray.hidden,"opposite pull");
      point("up",-120);
      check(!actions.length && tray.hidden && tray.inert && !row.open,"opposite action armed");
      row.close();
    }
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
  if (!instant) {
    // Explicit timing wins even if the finger rested before release.
    const {menuTiming} = await import("/menu-motion.mjs");
    const spring = {duration:220,bounce:.25};
    const custom = mountSwipeActions(root,{button,spring,actionWidth:75.5,
      trailing:[{label:"Later",color:"blue",run:()=>actions.push("later")}]});
    pull(60,450);
    const [face] = button.getAnimations();
    check(face.effect.getTiming().duration===menuTiming(spring).duration,"custom return clock");
    // A first gesture can finish before the initial resize notification.
    // Neither that notification nor a taller line changes the tray's span.
    const painted = () => new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    const mid = pause(40);
    for (const height of [60,80]) {
      button.style.height = height+"px";
      await painted();
      check(effects().length===2 && Math.abs(position()-mid)<.1,"resize skipped release at "+height);
    }
    root.style.width = "320px";
    await painted();
    idle();
    check(custom.open && position()===75.5,"resize lost destination");
    custom.destroy();
    idle();
  }
  return result;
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
      const result = await page.evaluate(replay,{reference,travel,dir,reduced,zero:mode==="instant",
        baseline:process.argv[3]==="--baseline"});
      if (mode==="normal" && process.argv[3]!=="--baseline") {
        const previous = process.argv[3]==="--speed-baseline";
        result.speed = await checkSwipeSpeed(page,dir,previous);
        result.single = await checkSwipeSpeed(page,dir,previous,"narrow");
        result.wide = await checkSwipeSpeed(page,dir,previous,"wide");
      }
      console.log(JSON.stringify({engine:engine.name(),version:browser.version(),...result}));
    }
    assert.deepEqual(errors,[]);
  } finally { await browser.close(); }
}
