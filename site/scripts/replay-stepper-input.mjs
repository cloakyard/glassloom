// Exercise Chromium's native scroll arbitration, which dispatchEvent cannot
// drive. Use real browser timers and publish the observed delivery times.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,readFile,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";

const root = fileURLToPath(new URL("../../",import.meta.url));
const archive = join(root,"evidence/interaction/apple-27/handoff/web/chromium.json");
// Dwell before the first move, then [dx,dy,wait] from the starting point
// in CSS pixels and milliseconds. Wait out a release to reveal stray edits.
const trials = [
  ["fast",50,[[0,-12,25],[0,-35,25],[0,-70,25],[0,-115,150]],[]],
  ["slow",80,[[0,-3,110],[0,-12,25],[0,-35,25],[0,-115,150]],[]],
  ["late",220,[[0,-48,25],[0,-115,25],[0,0,550]],[]],
  ["lift",590,[],[1]],
  ["hold",735,[],[1]],
  ["cross",220,[[-47,0,1040]],[-1,-2]],
  ["reverse",1350,[[-47,0,0]],[1,2,1,0,-1,-2]],
  ["cancel",220,[[0,-32,25]],[]],
  ["second",220,[],[]],
];

function verify(report) {
  const {samples} = report;
  assert.equal(samples.length,trials.length);
  for (const [i,[name,delay,,expected]] of trials.entries()) {
    const sample = samples[i];
    const {moves,changes,scroll,ended,stopped,upMs} = sample;
    assert.equal(sample.name,name);
    assert.equal(sample.requestedMs,delay);
    assert.equal(sample.trusted,true,name);
    assert.equal(sample.pressed,false,name);
    assert.equal(ended,["fast","cancel","second"].includes(name) ? "pointercancel" : "pointerup",name);
    if (ended==="pointerup") assert(Number.isFinite(upMs) && upMs>=delay-1,name);
    assert.deepEqual(changes.map(([,value])=>value),expected,name);
    assert.equal(sample.value,expected.at(-1) ?? 0,name);
    if (name==="fast") {
      assert(moves[0][0]<150 && scroll>0 && !stopped,name);
    } else {
      assert.equal(scroll,0,name);
      assert.equal(sample.peak,0,name);
      if (name==="slow") assert(moves[0][0]<150 && Math.abs(moves[0][2])<6,name);
      if (["slow","late","cross","reverse"].includes(name)) {
        const reach = moves.find(([,x,y])=>Math.max(Math.abs(x),Math.abs(y))>=10);
        assert(reach?.[0]>=150 && stopped,name);
      }
      if (name==="late") assert(Math.abs(moves.at(-1)[2])<6 && upMs>=652,name);
      if (name==="lift") assert(upMs>=550 && upMs<652 && changes[0][0]>=upMs,name);
      if (["hold","cross","reverse"].includes(name))
        assert(changes[0][0]>=640 && changes[0][0]<upMs,name);
      if (name==="reverse") {
        assert(changes[1][0]<moves[0][0] && moves[0][0]<changes[2][0],name);
        assert(changes[2][0]-moves[0][0]<502,"Crossing restarted the repeat clock");
        assert(changes[5][0]-changes[4][0]<250,"Missing acceleration after five edits");
      }
      if (name==="second") assert(sample.multi && !stopped,name);
    }
  }
}

async function fixture() {
  const {mountStepper} = await import("/index.mjs");
  const host = document.body.appendChild(document.createElement("div"));
  host.style.cssText = "position:fixed;top:0;left:0;width:340px;height:410px;overflow:auto";
  const content = host.appendChild(document.createElement("div"));
  content.style.cssText = "height:750px;padding-top:183px;padding-left:85px";
  const root = content.attachShadow({mode:"open"});
  root.innerHTML = '<input type="number" hidden value="0">'+
    '<span><button type="button">−</button><button type="button">+</button></span>';
  const [field,group] = root.children, [decrement,increment] = group.children;
  await new Promise((resolve,reject)=>{
    const css = root.appendChild(document.createElement("link"));
    css.rel = "stylesheet";
    css.onload = resolve;
    css.onerror = reject;
    css.href = "/layout.css";
  });
  const control = mountStepper(field,{decrement,increment,touchRepeat:true});
  let start, origin, trace;
  const elapsed = ()=>Math.round(performance.now()-start);
  for (const type of ["pointerdown","pointermove","pointerup","pointercancel"]) {
    document.addEventListener(type,event=>{
      if (!event.isPrimary || !trace) return;
      trace.trusted &&= event.isTrusted && event.pointerType==="touch";
      if (type==="pointerdown") start = performance.now();
      else if (type==="pointermove") trace.moves.push([elapsed(),
        Math.round(event.clientX-origin.x),Math.round(event.clientY-origin.y)]);
      else {
        trace.ended = type;
        if (type==="pointerup") trace.upMs = elapsed();
      }
    },true);
  }
  document.addEventListener("touchmove",event=>{
    trace.stopped ||= event.defaultPrevented;
    trace.multi ||= event.touches.length>1;
  },{passive:true});
  host.addEventListener("scroll",()=>{ trace.peak = Math.max(trace.peak,Math.abs(host.scrollTop)); });
  field.onchange = ()=>trace.changes.push([elapsed(),field.valueAsNumber]);
  return {
    reset() {
      host.scrollTop = 0;
      field.value = "0";
      control.refresh();
      trace = {trusted:true,stopped:false,multi:false,peak:0,moves:[],changes:[]};
      const b = increment.getBoundingClientRect();
      return origin = {x:b.x+b.width/2,y:b.y+b.height/2};
    },
    read:()=>({...trace,scroll:host.scrollTop,value:field.valueAsNumber,
      pressed:!!group.querySelector("[data-gl-stepping]")}),
  };
}

async function run() {
  const {chromium} = await import("playwright");
  const scratch = await mkdtemp(join(tmpdir(),"stepper-input-"));
  let browser;
  try {
    const web = join(scratch,"web");
    const version = execFileSync(process.execPath,["ports/web/build.mjs",web],{cwd:root,encoding:"utf8"}).trim();
    browser = await chromium.launch();
    const viewport = {width:820,height:720};
    const page = await browser.newPage({viewport,hasTouch:true,isMobile:true});
    await page.route("http://localhost/**",route=>{
      const path = new URL(route.request().url()).pathname;
      if (path==="/") return route.fulfill({contentType:"text/html",body:
        '<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><body></body>'});
      return route.fulfill({path:join(web,version,path)});
    });
    await page.goto("http://localhost/");
    const panel = await page.evaluateHandle(fixture);
    const session = await page.context().newCDPSession(page);
    const send = (type,...touchPoints)=>session.send("Input.dispatchTouchEvent",{type,touchPoints});
    const samples = [];
    for (const [name,requestedMs,moves] of trials) {
      const {x,y} = await panel.evaluate(p=>p.reset());
      await page.waitForTimeout(60);
      await send("touchStart",{x,y,id:1});
      await page.waitForTimeout(requestedMs);
      for (const [dx,dy,wait] of moves) {
        await send("touchMove",{x:x+dx,y:y+dy,id:1});
        await page.waitForTimeout(wait);
      }
      // End immediately after the first accelerated step. A fixed sleep
      // approaching the seventh tick is sensitive to input delivery lag.
      if (name==="reverse")
        await page.waitForFunction(p=>p.read().changes.length>=6,panel,{polling:10,timeout:3000});
      if (name==="second") {
        await send("touchStart",{x,y,id:1},{x:x+25,y,id:2});
        await send("touchMove",{x:x-15,y,id:1},{x:x+60,y,id:2});
      }
      await send(name==="cancel" ? "touchCancel" : "touchEnd");
      await page.waitForTimeout(name==="cancel" ? 700 : 180);
      samples.push({name,requestedMs,...await panel.evaluate(p=>p.read())});
    }
    assert.deepEqual(await page.pageErrors(),[]);
    return {version,chromium:browser.version(),platform:process.platform,
      os:process.platform==="darwin" ? execFileSync("sw_vers",["-productVersion"],{encoding:"utf8"}).trim() : undefined,
      input:"Chromium Input.dispatchTouchEvent",viewport,samples};
  } finally {
    await browser?.close();
    await rm(scratch,{recursive:true,force:true});
  }
}

if (process.argv[2]==="--check-recorded") {
  const report = JSON.parse(await readFile(process.argv[3] || archive,"utf8"));
  verify(report);
  console.log(report.version,report.samples.length,"trials passed");
} else {
  const report = await run();
  try { verify(report); }
  catch (error) { console.error(JSON.stringify(report.samples)); throw error; }
  console.log(JSON.stringify(report,null,2));
}
