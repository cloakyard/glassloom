// Compare face geometry only. Synthetic pointer events cannot test a
// browser's click synthesis, gesture arbitration or display latency.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,readFile,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

async function replay({gestures,groups,dwell,queued = false}) {
  const {mountGlassButton} = await import("/index.mjs");
  let now = 0, id = 0;
  const frames = new Map();
  Object.defineProperty(performance,"now",{configurable:true,value:()=>now});
  window.requestAnimationFrame = fn=>{ frames.set(++id,fn); return id; };
  window.cancelAnimationFrame = key=>frames.delete(key);
  function tick(time) {
    now = time;
    const batch = [...frames.values()];
    frames.clear();
    for (const fn of batch) fn(now);
  }
  const errors = dwell ? {} : groups ? {first:[],second:[],third:[],interrupted:[],settle:[]} : {press:[],held:[],dragged:[],release:[]};
  const sequences = [], samples = [];
  for (const [index,g] of (groups ?? gestures).entries()) {
    if (g.excluded) continue;
    const button = document.body.appendChild(document.createElement("button"));
    button.innerHTML = "<span>Go</span>";
    const face = button.firstChild;
    face.style.cssText = "width:"+g.rest+"px;height:50px";
    button.style.cssText = "position:fixed;left:50%;top:50%;transform:translate(-50%,-50%)";
    const controller = mountGlassButton(button);
    const box = button.getBoundingClientRect();
    let observed = false, predicted = false;
    function send(type,x=0,y=0,stamp=now) {
      const event = new PointerEvent("pointer"+type,{isPrimary:true,bubbles:true,
        pointerId:7,pointerType:"touch",buttons:type==="up"?0:1,
        clientX:box.left+box.width/2+x,clientY:box.top+box.height/2+y});
      Object.defineProperty(event,"timeStamp",{value:stamp});
      button.dispatchEvent(event);
    }
    // In the sparse run the whole up/down handoff may precede the same
    // frame. Deliver both at the next stamp with their original times.
    const pending = [];
    function contact(type,time) {
      if (queued) pending.push([type,time]);
      else { tick(time); send(type); }
    }
    function compare(phase,time,native) {
      now = time;
      for (const [type,stamp] of pending.splice(0)) send(type,0,0,stamp);
      tick(time);
      const width = face.getBoundingClientRect().width;
      if (groups) samples.push([width,+face.style.getPropertyValue("--gl-pressure"),frames.size]);
      (errors[phase] ??= []).push(Math.abs(width-native));
      // Use each recording's own resting width. Score both faces only
      // at common clock stamps, never at an interpolated peak.
      observed ||= native>g.rest+1;
      predicted ||= width>box.width+1;
      if (Math.abs(button.getBoundingClientRect().width-box.width)>.01)
        throw Error("Pressure changed the button's layout width");
    }
    now = 0;
    if (groups) {
      const duration = dwell && dwell[index%dwell.length];
      // One continuous clock per sequence. A new contact can take
      // ownership before the previous release reaches its first zero.
      for (const [i,tap] of g.taps.entries()) {
        contact("down",tap.down);
        const press = duration ? duration+"ms-press" : ["first","second","third"][i];
        for (const [ms,w] of tap.press) compare(press,tap.down+ms,w);
        contact("up",tap.up);
        const phase = duration ? duration+"ms-release" : i+1===g.taps.length ? "settle" : "interrupted";
        for (const [ms,w] of tap.release) compare(phase,tap.up+ms,w);
      }
      sequences.push({key:duration ? duration+"ms" : g.taps.length+"-tap",observed,predicted});
      tick(now+3000);
    } else {
      // Preserve the stamped press and release clocks. Compare the settled
      // endpoint of the separate drag without interpolating a finger path.
      send("down");
      for (const [ms,w] of g.press) compare("press",ms,w);
      compare("held",600,g.held);
      send("move",g.dx,g.dy);
      compare("dragged",1100,g.dragged);
      send("up",g.dx,g.dy);
      for (const [ms,w] of g.release) compare("release",1100+ms,w);
      tick(4100);
    }
    if (frames.size || Math.abs(face.getBoundingClientRect().width-box.width)>.05)
      throw Error("Unsettled release");
    // Independent regression. A re-grip cancelled while compressed
    // must not jump straight back to the stationary face width.
    const time = now;
    send("down");
    tick(time+600);
    send("up");
    tick(time+810);
    send("down");
    tick(time+811);
    const caught = face.getBoundingClientRect().width;
    send("cancel");
    tick(time+811);
    if (caught>=box.width || Math.abs(face.getBoundingClientRect().width-caught)>.01)
      throw Error("A cancelled re-grip snapped to rest");
    tick(time+2000);
    if (frames.size || Math.abs(face.getBoundingClientRect().width-box.width)>.05)
      throw Error("Re-grip never settled");
    controller.destroy();
    button.remove();
  }
  return {errors,sequences,samples};
}

// A contact may fit between video frames, and an interrupted return
// usually does. Count actions independently of the visible face stamps.
function checkGroups(groups,holds) {
  assert.deepEqual(groups.map(g=>g.taps.length),holds ? Array(18).fill(1) : [1,2,3,1,2,3,1,2,3]);
  let actions = 0;
  for (const {excluded,rest,taps} of groups) {
    assert(!excluded && Number.isFinite(rest) && rest>0,"Missing button sequence");
    assert.equal(taps[0].down,0);
    for (const [i,tap] of taps.entries()) {
      assert.equal(tap.actions,++actions,"Expected one SwiftUI action per tap");
      const next = taps[i+1]?.down ?? Infinity;
      assert(Number.isFinite(tap.down) && Number.isFinite(tap.up) &&
        tap.down<tap.up && tap.up<next,"Overlapping button contacts");
      for (const [readings,duration] of [[tap.press,tap.up-tap.down],[tap.release,next-tap.up]]) {
        assert(Array.isArray(readings),"Missing button readings");
        let previous = -1;
        for (const [ms,width] of readings) {
          assert(Number.isFinite(ms) && ms>=0 && ms>previous && ms<=duration &&
            Number.isFinite(width) && width>0,"Invalid reading or stamp outside the button phase");
          previous = ms;
        }
      }
    }
    assert(taps.at(-1).release.length,"No stamped final release");
  }
}

const root = new URL("../../",import.meta.url);
const builder = fileURLToPath(new URL("ports/web/build.mjs",root));
const repeated = process.argv.includes("--retaps");
const holds = process.argv.includes("--dwell");
assert(!(repeated && holds),"Choose --dwell or --retaps");
const recordings = process.argv.slice(2).find(arg=>arg!=="--retaps" && arg!=="--dwell");
const input = recordings ??
  fileURLToPath(new URL("evidence/interaction/apple-27/buttons"+(holds?"/dwell":repeated?"/retaps":""),root));
function report(label,errors,limit,tail) {
  const mean = errors.reduce((a,b)=>a+b,0)/errors.length;
  if (limit!==undefined) assert(mean<=limit,label+" mean width error "+mean+" pt");
  const p95 = errors.sort((a,b)=>a-b)[Math.ceil(.95*errors.length)-1];
  if (tail!==undefined) assert(p95<=tail,label+" p95 width error "+p95+" pt");
  return label+" n="+errors.length+" MAE="+mean.toFixed(3)+" p95="+p95.toFixed(3);
}
const scratch = await mkdtemp(join(tmpdir(),"glassloom-button-"));
try {
  const build = join(scratch,"web");
  const version = execFileSync(process.execPath,[builder,build],{encoding:"utf8"}).trim();
  console.log(version);
  for (const engine of [chromium,firefox,webkit]) {
    const browser = await engine.launch();
    try {
      const totals = {}, visibility = {}, devices = {phone:[],tablet:[]};
      let dwell;
      for (const family of ["phone","tablet"]) for (const colorScheme of ["light","dark"]) {
        const file = join(input,family+"-"+colorScheme+".json");
        const data = JSON.parse(await readFile(file));
        const {conditions,gestures,groups} = data;
        const {width,height,scale} = conditions;
        assert.equal(conditions.backdrop,colorScheme);
        if (holds || repeated) {
          assert.equal(conditions.fixture,holds ? "dwell" : "buttons");
          assert.equal(conditions.platform,family==="phone" ? "iOS" : "iPadOS");
          assert.equal(conditions.reduceMotion,false);
          checkGroups(groups,holds);
        }
        if (holds) {
          // Earlier recordings predate the requested-duration field.
          const requested = conditions.requestedDwellMs ?? [50,95,155,230,350,500];
          assert(Array.isArray(requested) && requested.length===6 && new Set(requested).size===6 &&
            requested.every(ms=>Number.isFinite(ms) && ms>0),"Expected six distinct hold durations");
          dwell ??= requested;
          assert.deepEqual(requested,dwell,"Mismatched hold order across recordings");
        } else if (!repeated) {
          assert.equal(gestures.length,24);
          assert(gestures.filter(g=>!g.excluded).length>=23,"Too many missing button drags");
        }
        const page = await browser.newPage({viewport:{width,height},colorScheme,deviceScaleFactor:scale,
          hasTouch:true,isMobile:engine!==firefox});
        await page.route("http://localhost/**",route=>{
          const path = new URL(route.request().url()).pathname;
          if (path==="/") return route.fulfill({contentType:"text/html",
            body:'<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="layout.css"><body></body>'});
          return route.fulfill({path:join(build,version,path)});
        });
        await page.goto("http://localhost/");
        const {errors,sequences,samples} = await page.evaluate(replay,{gestures,groups,dwell});
        if (groups) {
          const queued = await page.evaluate(replay,{groups,dwell,queued:true});
          assert.equal(queued.samples.length,samples.length);
          for (const [i,sample] of samples.entries())
            assert.deepEqual(queued.samples[i],sample,file+" changed width, tint or frame count on queued sample "+i);
        }
        assert.deepEqual(await page.pageErrors(),[]);
        await page.close();
        for (const [phase,values] of Object.entries(errors)) {
          if (phase==="interrupted" && !values.length) continue;
          assert(values.length && values.every(Number.isFinite));
          (totals[phase] ??= []).push(...values);
          if (dwell || repeated || phase==="press") devices[family].push(...values);
        }
        for (const {key,observed,predicted} of sequences) {
          const row = visibility[key] ??= {total:0,native:0,web:0,matched:0};
          row.total++;
          row.native += observed;
          row.web += predicted;
          row.matched += observed===predicted;
        }
      }
      if (dwell) for (const ms of dwell) {
        assert.equal(visibility[ms+"ms"]?.total,12);
        for (const phase of ["press","release"])
          assert(totals[ms+"ms-"+phase]?.length,"No "+phase+" samples for "+ms+" ms");
      }
      if (repeated || dwell) totals.combined = Object.values(totals).flat();
      if (repeated) {
        for (const count of [1,2,3]) assert.equal(visibility[count+"-tap"]?.total,12);
        totals.retap = [...totals.second,...totals.third];
      }
      const limits = {press:2,held:1,dragged:1,release:1.6}, tails = {};
      // Keep fixed sample counts and error bounds local to the archived
      // repeat. New recordings can have different frame coverage.
      if (repeated && recordings===undefined) {
        for (const [phase,count] of Object.entries({first:121,second:45,third:37,settle:785,combined:988}))
          assert.equal(totals[phase].length,count,"Changed "+phase+" coverage in repeat archive");
        Object.assign(limits,{second:2.3,third:5.05,retap:3.55,combined:.8});
        Object.assign(tails,{second:11,third:13.25,retap:12.55});
        const matched = Object.values(visibility).reduce((n,row)=>n+row.matched,0);
        assert.equal(visibility["1-tap"].matched,12,"Oversized short tap in repeat archive");
        assert(matched>=35,"Only "+matched+"/36 rapid sequences agreed on growth above 1 pt");
      }
      const summary = Object.entries(totals).map(([phase,errors])=>report(phase,errors,limits[phase],tails[phase]));
      console.log(engine.name(),browser.version(),summary.join("  "));
      console.log(engine.name(),repeated || dwell ? "combined" : "press",
        report("phone",devices.phone),report("tablet",devices.tablet));
      if (repeated || dwell) console.log(engine.name(),"growth >1 pt",JSON.stringify(visibility));
      if (repeated || dwell) console.log(engine.name(),"queued samples matched",totals.combined.length);
    } finally { await browser.close(); }
  }
} finally { await rm(scratch,{recursive:true,force:true}); }
