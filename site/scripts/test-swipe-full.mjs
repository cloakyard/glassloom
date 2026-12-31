// Measure actual CSS animation positions at each recorded SwiftUI frame.
// The live WKWebView checks separately verify trusted input and clock gaps.
import {chromium,firefox,webkit} from "playwright";
import {readFile} from "node:fs/promises";
import {basename,join} from "node:path";
import assert from "node:assert/strict";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
const paired = process.argv.includes("--paired");
const devices = await Promise.all(["iPhone-17","iPad-A16"].map(async model=>{
  const study = new URL("../../evidence/verification/swipe-motion/"+(paired?"paired/":"full/"),import.meta.url);
  const url = new URL("swiftui/"+model+".json",study);
  const report = JSON.parse(await readFile(url,"utf8"));
  assert.equal(report.model,model);
  assert.equal(report.samples.length,34);
  if (paired) {
    const {records} = JSON.parse(await readFile(new URL("baseline/"+model+".json",study),"utf8"));
    assert.equal(records.length,report.samples.length);
    for (const [i, row] of records.entries()) report.samples[i].touch = row;
  }
  return report;
}));

async function replay({devices,dir,baseline,reduced,paired}) {
  const {mountSwipeActions} = await import("/swipe.mjs");
  document.body.dir = dir;
  document.body.innerHTML = '<div class="gl-swipe"><button type="button" style="width:100%;height:60px">Message</button></div>';
  const root = document.querySelector(".gl-swipe"), button = root.firstChild;
  const actions = [];
  const sign = dir==="rtl" ? -1 : 1;
  const position = ()=>sign*(button.getBoundingClientRect().left-root.getBoundingClientRect().left);
  const run = label => ()=>actions.push(label);
  const first = {label:"Later",color:"blue",fullSwipe:true,run:run("leading")};
  const last = {label:"Later",color:"red",fullSwipe:true,run:run("trailing")};
  const leading = [first], trailing = [last];
  if (paired) {
    for (const side of [leading,trailing]) side.push({label:"Flag",color:"orange",run:run("flag")});
  }
  const mount = options=>mountSwipeActions(root,{button,actionWidth:paired ? 70.375 : 75.5,activate:run("read"),leading,trailing,...options});
  const check = (ok,name)=>{ if (!ok) throw Error(dir+" "+name); };
  let row = mount();
  let start;
  const send = (type,dx,t=0,kind="touch",packet)=>{
    const e = new PointerEvent("pointer"+type,{pointerId:47,pointerType:kind,bubbles:true,cancelable:true,
      isPrimary:true,clientX:start+sign*dx,clientY:36,buttons:type==="up"?0:1});
    Object.defineProperty(e,"timeStamp",{value:t});
    if (packet) Object.defineProperty(e,"getCoalescedEvents",{value:()=>packet.map(([timeStamp,d])=>({
      timeStamp,clientX:start+sign*d,clientY:36
    }))});
    button.dispatchEvent(e);
  };
  function begin(dx,kind) {
    const box = root.getBoundingClientRect();
    start = box.left+Math.floor((box.width-sign*dx)/2);
    send("down",0,0,kind);
  }
  function stop() {
    row.close();
    actions.length = 0;
  }
  const errors = [],misses = [];
  const flicks = [];
  let packets = 0;
  let positions = 0, lift = 0, caught = 0, gestures = 0, callbacks = 0;
  for (const {model,samples} of devices) {
    for (const [i,trial] of samples.entries()) {
      const {width,origin,touch} = trial;
      const dx = touch?.dx ?? trial.dx;
      root.style.width = width+"px";
      function drag(batch) {
        begin(dx);
        if (batch) {
          const [time,d] = touch.moves.at(-1);
          send("move",d,time,"touch",touch.moves);
        } else if (touch) {
          for (const [time,d] of touch.moves) send("move",d,time);
        } else send("move",dx,120);
        check(!actions.length,"early action");
        send("up",dx,touch?.up ?? 570);
      }
      drag(false);
      const pair = root.getAnimations({subtree:true});
      const tray = root.lastElementChild;
      const expected = trial.actions, open = Math.abs(trial.samples.at(-1)[1]-origin)>1;
      gestures++;
      callbacks+=actions.length;
      if (actions.join()!==expected.join() || row.open!==open || tray.inert===open)
        misses.push([model,dx,actions.join(),row.open]);
      if (reduced) {
        check(!pair.length,"motion in reduced mode");
      } else {
        const path = [];
        for (const [time,x] of trial.samples) {
          for (const a of pair) { a.pause(); a.currentTime=time; }
          const actual = position();
          path.push([time,actual]);
          const error = Math.abs(x-origin-actual);
          if (touch && i>=16) flicks.push(error);
          if (time<1) lift = Math.max(lift,error);
          positions++;
          errors.push(error);
        }
        if (expected.length && !baseline) {
          check(pair.length===2 && tray.inert,"missing inert return "+i);
          check(tray.childElementCount===1 && tray.firstChild.textContent==="Later","changed command during return");
          for (const a of pair) a.currentTime=52;
          const x = position();
          check(Math.abs(x)>90 && x*dx>0,"missing return frame");
          start = root.getBoundingClientRect().left+width/2+sign*x/2;
          send("down",0,635);
          check(!root.getAnimations({subtree:true}).length && Math.abs(position()-x)<.1,"jump on re-grip");
          const nudge = Math.sign(dx)*20;
          send("move",nudge,690);
          send("up",nudge,700);
          check(actions.join()===expected.join() && !row.open,"duplicate action on re-grip");
          caught++;
        }
        if (paired && !baseline) {
          stop();
          drag(true);
          const effects = root.getAnimations({subtree:true});
          check(row.open===open && actions.join()===expected.join(),"packet changed action "+i);
          for (const [time,visible] of path) {
            for (const a of effects) { a.pause(); a.currentTime=time; }
            check(Math.abs(position()-visible)<.1,"packet changed return "+i+" "+time);
          }
          packets++;
        }
      }
      stop();
    }
  }
  const mean = errors.length ? errors.reduce((a,b)=>a+b,0)/positions : 0;
  const peak = Math.max(0,...errors);
  const moving = flicks.length && {count:flicks.length,mean:flicks.reduce((a,b)=>a+b,0)/flicks.length,
    peak:Math.max(...flicks)};
  if (!baseline) {
    check(!misses.length,"wrong full swipe "+JSON.stringify(misses));
    if (!reduced) {
      check(caught===callbacks && caught>0,"missing catch");
      if (paired) check(moving.mean<3 && moving.peak<22 && mean<2 && peak<22 && packets===gestures,
        "paired motion "+[moving.mean,moving.peak,mean,peak,packets]);
      else check(mean<1 && peak<6 && lift<.75,"full swipe motion "+[mean,peak,lift]);
    }
  }

  if (paired) {
    row.destroy();
    return {gestures,callbacks,misses,positions,mean,peak,lift,caught,moving,packets};
  }

  // Keep a custom threshold, physical pointer defaults and the committed
  // action separate from the touch position comparisons.
  // Keep both edges of the 2x row inside the viewport for hit testing.
  root.style.marginInline = "auto";
  root.style.width = "360px";
  const probes = [];
  function probe(name,dx,expected,{edit,up=dx,kind="touch",cancel=false}={}) {
    begin(Math.abs(up)>Math.abs(dx) ? up : dx,kind);
    send("move",dx,30,kind);
    edit?.();
    send(cancel?"cancel":"up",up,480,kind);
    const value = actions.join() || (row.open ? "open" : "closed");
    if (!baseline) check(value===expected,name+" got "+value);
    probes.push([name,value]);
    stop();
  }
  probe("cancel",-280,"closed",{cancel:true});
  probe("pull-back",280,"open",{up:90});
  probe("unseen",-80,"open",{up:-285});
  probe("replacement",280,"closed",{edit:()=>leading[0]={...first,run:run("other")}});
  leading[0] = first;
  const original = last.run;
  probe("callback",-280,"closed",{edit:()=>last.run=run("new")});
  last.run = original;
  probe("fresh",280,"leading");
  for (const kind of ["pen","mouse"]) {
    probe(kind+"-short",220,"open",{kind});
    probe(kind+"-full",240,"leading",{kind});
  }
  // A scaled list must arm the same command at the same local travel.
  // Touch crosses at 25 + 189, while mouse and pen cross at 234.
  for (const scale of [.5,2]) {
    root.style.transform = "scaleX("+scale+")";
    for (const kind of ["touch","mouse","pen"]) {
      const trigger = kind==="touch" ? 214 : 234;
      probe(kind+"-short-"+scale,(trigger-2)*scale,"open",{kind});
      probe(kind+"-full-"+scale,-trigger*scale,"trailing",{kind});
    }
  }
  root.style.transform = "";
  // Once a row is open the visible label still describes the old command.
  // A host refresh must not silently change what a click or Return runs.
  const second = {label:"Flag",color:"orange",run:run("flag")};
  const next = {...second,label:"Delete",run:run("delete")};
  function exposed(name,index,edit,expected="",key) {
    leading.splice(0,leading.length,first,second);
    const original = leading[index].run;
    button.focus();
    row.reveal("leading");
    const item = root.lastElementChild.children[index];
    if (!key) item.focus();
    edit(item);
    if (key) button.dispatchEvent(new KeyboardEvent("keydown",{key,bubbles:true,cancelable:true}));
    else item.click();
    const value = actions.join();
    if (!baseline) check(value===expected,name+" got "+value);
    probes.push([name,value]);
    (index ? second : first).run = original;
    stop();
  }
  exposed("replace",1,()=>leading[1]=next);
  exposed("callback-edit",1,()=>second.run=next.run);
  exposed("removed",1,()=>leading.pop());
  exposed("focus-replace",1,()=>button.addEventListener("focus",()=>leading[1]=next,{once:true}));
  exposed("replace-enter",0,()=>leading[0]=next,"","Enter");
  exposed("disabled-space",0,item=>item.disabled=true,""," ");
  exposed("hidden",1,item=>item.hidden=true);
  exposed("fresh-second",1,()=>{},"flag");
  exposed("fresh-enter",0,()=>{},"leading","Enter");
  leading.splice(1);
  row.destroy();
  row = mount({fullThreshold:.75});
  probe("custom-short",-290,"open");
  probe("custom-full",-300,"trailing");
  row.destroy();
  return {gestures,callbacks,misses,positions,mean,peak,lift,caught,probes};
}
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width:820,height:700}});
    const errors = [];
    page.on("pageerror",e=>errors.push(e.message));
    await page.route("http://localhost/**",route=>{
      const path = new URL(route.request().url()).pathname;
      return path==="/" ? route.fulfill({contentType:"text/html",body:
        '<!doctype html><link rel="stylesheet" href="/presentation.css"><body>'}) :
        route.fulfill({path:join(folder,path)});
    });
    await page.goto("http://localhost/");
    for (const dir of ["ltr","rtl"]) for (const reduced of [false,true]) {
      await page.emulateMedia({reducedMotion:reduced?"reduce":"no-preference"});
      const result = await page.evaluate(replay,{devices,dir,baseline,reduced,paired});
      console.log(JSON.stringify({module:basename(folder),engine:engine.name(),version:browser.version(),dir,reduced,...result}));
      assert.deepEqual(errors,[]);
    }
  } finally { await browser.close(); }
}
