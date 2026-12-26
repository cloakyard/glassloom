// Replay the contact JSON in a SwiftUI controls artifact. Only delivery
// changes between trials. This measures batching error, not native latency.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,readFile,readdir,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {dirname,join} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";
import {sliderPickup} from "./slider-pickup.mjs";

const root = process.argv[2];
const args = process.argv.slice(3);
const deliveredLandings = args.at(-1)==="--delivered-landings";
if (deliveredLandings) args.pop();
if (args.length>1) throw Error("Expected [engine] [--delivered-landings]");
const engine = [chromium,firefox,webkit].find(e=>e.name()===(args[0] ?? "chromium"));
if (!engine) throw Error("Expected chromium, firefox or webkit");
if (!root) throw Error("Pass a directory of extracted SwiftUI controls artifacts");
const traces = [];
const captures = new Map();
for (const name of (await readdir(root,{recursive:true})).sort()) {
  const match = /(\d\d)-(switch|picker|slider)-(?:repeat-)?(forward|return|on|off|short|tap|hold)\.json$/.exec(name);
  if (!match) continue;
  const [,index,kind,action] = match;
  const points = JSON.parse(await readFile(join(root,name),"utf8"));
  const stationary = action==="tap" || action==="hold";
  // Older logs lack the starting switch state for a tap after a partial drag.
  if (stationary && !points[0]?.bindings) continue;
  assert(points.length>=(stationary ? 2 : 3) && points[0].phase==="down" && points.at(-1).phase==="up",name);
  for (const [i,p] of points.entries()) {
    assert([p.x,p.y,p.seconds].every(Number.isFinite) && p.seconds>=(points[i-1]?.seconds ?? 0),name);
    if (i && i<points.length-1) assert.equal(p.phase,"move",name);
  }
  // The dispatch clock is absent in earlier movies. Keep gaps visible
  // without shifting input timestamps or dropping a stalled gesture.
  if (kind==="slider" && points.at(-1).delivered!=null) {
    let last = 0, peak = 0, lastMove = 0;
    for (const [i,p] of points.entries()) {
      if (i && p.x!==points[i-1].x) lastMove = p.seconds;
      if (!p.bindings) continue;
      assert(Number.isFinite(p.delivered) && p.delivered>=last,"Invalid delivery time in "+name);
      peak = Math.max(peak,p.delivered-p.seconds);
      last = p.delivered;
    }
    const gap = points.at(-1).seconds-lastMove;
    console.log(name,"lift gap",Math.round(gap*1000),"ms, max dispatch lag",Math.round(peak*1000),"ms");
  }
  // Translate from the recorded window instead of assuming a fixed grip
  // on the return trip. The fixture centres its 252 pt slider in that window.
  const folder = dirname(name);
  if (!captures.has(folder)) {
    const {width,height,scale,backdrop} = JSON.parse(await readFile(join(root,folder,"conditions.json"),"utf8"));
    assert([width,height,scale].every(x=>Number.isFinite(x) && x>0),folder);
    assert(["light","dark"].includes(backdrop),folder);
    captures.set(folder,{viewport:{width,height},deviceScaleFactor:scale,colorScheme:backdrop});
  }
  traces.push({name,folder,index:Number(index),kind,reverse:["return","off"].includes(action),
    pickup:kind==="slider" ? sliderPickup(points) : undefined,
    offset:points[0].x-captures.get(folder).viewport.width/2,points});
}
assert.equal(new Set(traces.map(t=>t.kind)).size,3,"Expected slider, switch and picker contacts");

// Picker and switch bindings can change after up. Never infer their
// settled state from the gesture name or skip across a missing contact.
for (let i=0;i<traces.length-1;i++) {
  const trace = traces[i], next = traces[i+1];
  if (trace.folder===next.folder && next.index===trace.index+1)
    trace.following = next.points[0].bindings;
}

async function replay({src,traces}) {
  const {mountSwitch,mountPicker,mountMediaSlider} = await import(src);
  // Use exactly the same frame boundaries even for fractional timestamps
  // at the end of a stroke. No wall clock, timers or animation sleeps.
  let now, id = 0;
  const pending = new Map();
  Object.defineProperty(performance,"now",{value:()=>now});
  window.requestAnimationFrame = fn=>{ pending.set(++id,fn); return id; };
  window.cancelAnimationFrame = id=>pending.delete(id);

  function trial({points,kind,reverse,offset,pickup},hz,batch,{threshold,momentum=false,probes,recorded=false}={}) {
    now = 0;
    const host = document.body.appendChild(document.createElement("div"));
    host.style.cssText = "width:252px;margin:64px";
    const toggle = kind==="switch", picker = kind==="picker";
    host.innerHTML = toggle ? '<span><input type="checkbox"></span>' : picker ?
      '<div class="gl-segmented"><button role="radio">Near</button><button role="radio">Mid</button><button role="radio">Far</button></div>' :
      '<div><input type="range" style="width:252px" step="any" min="0" max="1"></div>';
    const el = host.querySelector(picker ? ".gl-segmented" : "input");
    if (toggle) el.checked = points[0].bindings?.alerts ?? reverse;
    else if (!picker) el.value = points[0].bindings?.slider ?? (reverse ? .75 : .25);
    let selection = points[0].bindings?.selection ?? (reverse ? 2 : 0), commits = 0, paints = 0;
    el.onchange = ()=>commits++;
    const control = toggle ? mountSwitch(el) : picker ?
      mountPicker(el,i=>{ commits++; selection=i; control.update(i); }) :
      mountMediaSlider(el,{width:37,height:24,invalidate:()=>paints++,
        touch:{momentum,dragThreshold:threshold ?? "auto"}});
    if (picker) control.update(selection);
    // Translate each original contact to its initial grip in the fixture.
    const box = el.getBoundingClientRect();
    const x = box.left+box.width/2+offset;
    const events = points.map(p=>{
      const e = new PointerEvent("pointer"+p.phase,{pointerId:1,pointerType:"touch",isPrimary:true,
        clientX:x+p.x-points[0].x,clientY:box.top+box.height/2+p.y-points[0].y,
        bubbles:true,cancelable:true,buttons:p.phase==="up" ? 0 : 1});
      Object.defineProperty(e,"timeStamp",{value:1000+p.seconds*1000});
      return e;
    });
    const frames = [];
    // In a recorded packet only the last sample has a binding. Keep
    // each original event timestamp for velocity, and advance the
    // display to the packet's actual receipt before dispatching it.
    // Older traces retain packet boundaries but only the sample clock.
    const receipt = events.map(e=>e.timeStamp);
    if (recorded) {
      for (let i=points.length-1;i>=0;i--) {
        const p = points[i];
        if (p.bindings) receipt[i] = 1000+(p.delivered ?? p.seconds)*1000;
        else if (p.phase==="move" && points[i+1]?.phase==="move") receipt[i] = receipt[i+1];
        else throw Error("Missing packet boundary");
      }
    }
    const up = receipt.at(-1);
    let atLift, aligned = 0;
    let i = 0, pathError = 0, observations = 0, lifted = false, cleared;
    const times = Array.from({length:Math.ceil((up-1000+700)*hz/1000)},(_,i)=>1000+i*1000/hz);
    // A separate trial samples the live range at the exact recorded
    // release times. Never interpolate across a gap in the native trace.
    if (probes) {
      while (times.at(-1)>=up) times.pop();
      times.push(up,...probes.map(p=>up+p.elapsed*1000));
    }
    for (const end of times) {
      while (i<events.length && receipt[i]<=end) {
        const first = i;
        let e = events[i++];
        if ((batch || recorded) && e.type==="pointermove") {
          if (recorded) {
            while (!points[i-1].bindings) e = events[i++];
          } else {
            while (events[i]?.type==="pointermove" && receipt[i]<=end) e = events[i++];
          }
          const samples = events.slice(first,i);
          Object.defineProperty(e,"getCoalescedEvents",{value:()=>samples});
        }
        now = receipt[i-1];
        // A separate diagnostic uses the same packet alignment as the
        // pickup inference. Keep the unshifted errors below as well.
        if (recorded && threshold==="delivered" && pickup && i-1>=pickup.first && e.type==="pointermove")
          aligned = Math.max(aligned,252*Math.abs(el.valueAsNumber-points[i-1].bindings.slider));
        el.dispatchEvent(e);
        if (kind==="slider" && e.type==="pointerup") atLift = el.valueAsNumber;
        // Only compare values the two controls received at the same
        // contact. SwiftUI has no binding observation within a packet.
        const binding = points[i-1].bindings?.slider;
        if (kind==="slider" && binding!=null) {
          const error = 252*Math.abs(el.valueAsNumber-binding);
          if (!Number.isFinite(error)) throw Error("Invalid slider observation");
          pathError = Math.max(pathError,error);
          observations++;
        }
      }
      now = end;
      const callbacks = [...pending.values()];
      pending.clear();
      for (const draw of callbacks) draw(now);
      if (kind==="slider") {
        if (control.thumb.hasAttribute("data-lift")) lifted = true;
        else if (lifted && i===events.length) {
          cleared ??= paints;
          if (!control.thumb.style.transform && pending.size && (!momentum || now-up>=450))
            throw Error("Slider requested a frame after landing");
        }
        if (cleared!=null && (paints!==cleared || control.layers.some(layer=>layer.enabled())))
          throw Error("Solid cap reactivated the glass surface");
      }
      const face = toggle ? 22*Number(control.rail.style.getPropertyValue("--gl-slide") || +el.checked) :
        picker ? 84*Number(el.style.getPropertyValue("--gl-index")) :
        37*new DOMMatrix(control.thumb.style.transform || "none").a;
      const tint = toggle ? parseFloat(control.rail.style.getPropertyValue("--gl-tint") ||
        100*Number(control.rail.hasAttribute("data-gl-on"))) : 0;
      frames.push({face,tint,value:momentum ? el.valueAsNumber : undefined});
    }
    if (kind==="slider" && (pending.size || control.thumb.style.transform))
      throw Error("Slider did not return to rest");
    const value = toggle ? el.checked : picker ? selection : el.valueAsNumber;
    control.destroy();
    host.remove();
    if (pending.size) throw Error("Detached control kept a pending frame");
    return {frames,commits,value,atLift,pathError,observations,aligned};
  }

  // The fixture holds before lifting. Also release at speed, when the
  // stretch envelope lasts longer than the visible spring.
  const flick = {kind:"slider",offset:-54,points:[
    {phase:"down",seconds:0,x:72,y:0},
    {phase:"move",seconds:.24,x:188,y:0},
    {phase:"up",seconds:.245,x:188,y:0},
  ]};
  for (const hz of [30,60,120]) {
    const result = trial(flick,hz,false);
    const widths = result.frames.map(f=>f.face);
    const narrowest = Math.min(...widths);
    const trough = widths.indexOf(narrowest)/hz-flick.points.at(-1).seconds;
    if (result.commits!==1 || widths.at(-1)!==37 || Math.abs(narrowest-36.1)>.2 ||
        trough<.26 || trough>.36)
      throw Error("Fast slider release failed to settle");
  }
  const results = [], landings = new Map();
  for (const trace of traces) for (const hz of [60,30,15]) {
    const a = trial(trace,hz,false), b = trial(trace,hz,true);
    if (a.commits!==1 || b.commits!==1 || a.value!==b.value) throw Error("Commit mismatch in "+trace.name);
    const peak = key=>Math.max(...a.frames.map((frame,i)=>Math.abs(frame[key]-b.frames[i][key])));
    const expected = trace.kind==="slider" ? trace.points.at(-1).bindings?.slider : undefined;
    const end = expected==null ? null : 252*Math.abs(a.value-expected);
    const release = trace.points.at(-1).afterRelease;
    const key = {slider:"slider",picker:"selection",switch:"alerts"}[trace.kind];
    // SwiftUI can move the binding for several frames after up. Preserve
    // the early read as motion and only compare idle with an inactive value.
    let idle = null, probeError = null;
    const motion = trace.points.at(-1).releaseMotion;
    if (release && !(release.elapsed>0)) throw Error("Invalid release time in "+trace.name);
    if (trace.kind==="slider" && (release || motion)) {
      const valid = (p,i)=>Number.isFinite(p.elapsed) && p.elapsed>(i ? motion[i-1].elapsed : 0) &&
        Number.isFinite(p.bindings.slider) && p.bindings.slider>=0 && p.bindings.slider<=1;
      if (!release || !valid(release,0) || (motion && (!motion.length || !motion.every(valid) ||
          motion.at(-1).elapsed<.6 || motion.at(-1).bindings.sliderEditing)))
        throw Error("Invalid slider release trace in "+trace.name);
      probeError = 252*Math.abs(a.value-release.bindings.slider);
      const last = motion?.at(-1) ?? release;
      if (!last.bindings.sliderEditing) idle = 252*Math.abs(a.value-last.bindings.slider);
      else if (trace.following?.sliderEditing!==false)
        throw Error("No inactive observation after "+trace.name);
    }
    // Keep the default seek gate below. The opt-in mode has to keep
    // the same lift value and commit once regardless of packet grouping.
    let projected, releasePath, deliveredError, intervalError, intervalPath, earlyCount, packet, landing;
    if (motion && idle!=null) {
      const direct = trial(trace,hz,false,{momentum:true});
      const grouped = trial(trace,hz,true,{momentum:true});
      if ([direct,grouped].some(t=>t.commits!==1 || t.atLift!==a.value) ||
          direct.frames.some((f,i)=>Math.abs(f.value-grouped.frames[i].value)*252>.0001))
        throw Error("Momentum changed pickup, delivery or commits in "+trace.name);
      projected = 252*Math.abs(direct.value-motion.at(-1).bindings.slider);
      // The two-interval response uses the actual packet boundaries.
      // Vary display cadence independently, never re-batch these events.
      const lift = trace.points.at(-1);
      const stale = lift.delivered-lift.seconds>=.45;
      const delivered = trial(trace,hz,false,{momentum:{sampling:"delivered"},recorded:true,
        probes:hz===60 ? motion : undefined});
      if (delivered.commits!==1 || delivered.atLift!==a.value || (stale && delivered.value!==a.value))
        throw Error("Delivered sampling changed pickup, stale lift or commit count in "+trace.name);
      // Vary pickup alone. This trial uses actual packet boundaries at
      // every refresh rate and never substitutes for the default seek.
      const grip = trial(trace,hz,false,{threshold:"delivered",recorded:true,
        momentum:{sampling:"delivered"},probes:hz===60 ? motion : undefined});
      if (grip.commits!==1 || (stale && grip.value!==grip.atLift))
        throw Error("Delivered pickup changed stale lift or commit count in "+trace.name);
      const following = trace.following?.slider;
      landing = {idle:252*Math.abs(grip.value-motion.at(-1).bindings.slider),
        nextDown:following==null ? null : 252*Math.abs(grip.value-following)};
      // Test the late-input policy against the same packet clock. Never
      // manufacture a stall by delaying a frame on the replay machine.
      const down = trace.points[0];
      const missed = down.delivered-down.seconds>=.45;
      const recovery = trial(trace,hz,false,{threshold:"delivered",recorded:true,
        momentum:{sampling:"delivered",lateInput:"settle"},probes:hz===60 ? motion : undefined});
      if (missed ? recovery.commits || 252*Math.abs(recovery.value-down.bindings.slider)>=.0001 :
          recovery.commits!==1 || (stale && recovery.value!==recovery.atLift) ||
          (!stale && (recovery.value!==grip.value || recovery.atLift!==grip.atLift)))
        throw Error("Late input leaked a commit or changed an ordinary release in "+trace.name);
      // Equal absolute errors can hide landings on opposite sides.
      const previous = landings.get(trace);
      if (previous && (252*Math.abs(previous.direct-direct.value)>=.0001 ||
          252*Math.abs(previous.grip-grip.value)>=.0001 ||
          252*Math.abs(previous.recovery-recovery.value)>=.0001 ||
          252*Math.abs(previous.lift-grip.atLift)>=.0001 ||
          252*Math.abs(previous.delivered-delivered.value)>=.0001))
        throw Error("Cadence changed momentum in "+trace.name);
      landings.set(trace,{direct:direct.value,delivered:delivered.value,grip:grip.value,
        recovery:recovery.value,lift:grip.atLift});
      intervalError = 252*Math.abs(delivered.value-motion.at(-1).bindings.slider);
      if (hz===60) {
        const sampled = trial(trace,hz,false,{momentum:true,recorded:true,probes:motion});
        if (sampled.commits!==1 || sampled.atLift!==a.value || sampled.value!==(stale ? a.value : direct.value))
          throw Error("Unexpected pickup, landing or commit count with recorded delivery in "+trace.name);
        deliveredError = 252*Math.abs(sampled.value-motion.at(-1).bindings.slider);
        const path = t=>motion.map((p,i)=>252*Math.abs(t.frames.at(i-motion.length).value-p.bindings.slider));
        releasePath = path(sampled);
        intervalPath = path(delivered);
        packet = {lift:252*Math.abs(grip.atLift-expected),path:path(grip),missed,stale,
          recovery:252*Math.abs(recovery.value-motion.at(-1).bindings.slider),recoveryPath:path(recovery),
          idle:landing.idle,aligned:grip.aligned,contactError:grip.pathError};
        earlyCount = motion.filter(p=>p.elapsed<=.125).length;
      }
    }
    const following = trace.following?.[key];
    const nextDown = trace.kind!=="slider" || following==null ? null : 252*Math.abs(a.value-following);
    const choices = trace.kind==="slider" ? [] :
      [release?.bindings[key],following].filter(value=>value!=null);
    if (choices.some(value=>value!==a.value))
      throw Error("Selection mismatch "+trace.name+" Web "+a.value+" SwiftUI "+choices);
    if (a.observations && (a.observations<2 || end==null)) throw Error("Incomplete slider binding in "+trace.name);
    const threshold = hz===60 && end!=null ? trace.pickup?.distance : undefined;
    const afterPickup = threshold==null ? null : 252*Math.abs(trial(trace,hz,false,{threshold}).value-expected);
    results.push({name:trace.name,kind:trace.kind,hz,px:peak("face"),tint:peak("tint"),end,idle,landing,probeError,matched:choices.length>0,
      pathError:Math.max(a.pathError,b.pathError),observations:a.observations,threshold,pickupCount:trace.pickup?.count,
      afterPickup,nextDown,projected,releasePath,deliveredError,intervalError,intervalPath,earlyCount,packet});
  }
  return results;
}

const scratch = await mkdtemp(join(tmpdir(),"glassloom-input-"));
let browser;
try {
  const builder = fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url));
  const build = join(scratch,"web");
  const version = execFileSync(process.execPath,[builder,build],{encoding:"utf8"}).trim();
  browser = await engine.launch();
  // Use the actual fixture dimensions. A desktop-sized page would apply
  // tablet pickup to every phone stroke even if the track width matched.
  // Load the package once per device geometry and appearance. Every
  // trial still mounts and destroys its own controls and animation queue.
  const groups = Map.groupBy(traces,t=>JSON.stringify(captures.get(t.folder)));
  const results = [];
  for (const group of groups.values()) {
    const {folder} = group[0];
    const conditions = captures.get(folder);
    const page = await browser.newPage({hasTouch:true,isMobile:engine!==firefox,...conditions});
    await page.route("http://localhost/**",route=>{
      const path = new URL(route.request().url()).pathname;
      if (path==="/") return route.fulfill({contentType:"text/html",
        body:'<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="layout.css"><body></body>'});
      return route.fulfill({path:join(build,version,path)});
    });
    await page.goto("http://localhost/");
    const {viewport,deviceScaleFactor} = conditions;
    assert.deepEqual(await page.evaluate(()=>[innerWidth,innerHeight,devicePixelRatio]),
      [viewport.width,viewport.height,deviceScaleFactor],folder);
    results.push(...await page.evaluate(replay,{src:"/index.mjs",traces:group}));
    assert.deepEqual(await page.pageErrors(),[]);
    await page.close();
  }
  console.log(version,engine.name(),browser.version(),traces.length,"gestures");
  for (const kind of ["switch","picker","slider"]) {
    const rows = results.filter(r=>r.kind===kind);
    console.log(kind,rows.length,"trials, peak differences",Math.max(...rows.map(r=>r.px)),"px,",
      Math.max(...rows.map(r=>r.tint)),"tint percentage points");
    if (kind!=="slider") console.log(kind,rows.filter(row=>row.matched).length,"trials with a confirmed native selection");
  }
  const bound = results.filter(row=>row.end!=null);
  if (bound.length) {
    console.log(bound.length,"native slider endpoints, peak error",
      Math.max(...bound.map(row=>row.end)),"pt of rail travel");
    // Each source stroke runs at three cadences. Count its contacts once.
    const observations = bound.filter(row=>row.hz===60).reduce((sum,row)=>sum+row.observations,0);
    console.log(observations,"native slider observations, peak path error",
      Math.max(...bound.map(row=>row.pathError)),"pt of rail travel");
    const probes = bound.filter(row=>row.probeError!=null);
    if (probes.length) console.log(probes.length,"early release probes, peak difference",
      Math.max(...probes.map(row=>row.probeError)),"pt of rail travel");
    const idle = bound.filter(row=>row.idle!=null);
    if (idle.length) console.log(idle.length,"post-release observations, peak slider error",
      Math.max(...idle.map(row=>row.idle)),"pt of rail travel");
    const next = bound.filter(row=>row.nextDown!=null);
    if (next.length) console.log(next.length,"following presses, peak slider error",
      Math.max(...next.map(row=>row.nextDown)),"pt of rail travel");
    const comparison = bound.filter(row=>row.releasePath);
    if (comparison.length) {
      const mean = values=>values.reduce((s,x)=>s+x,0)/values.length;
      const samples = comparison.flatMap(row=>row.releasePath);
      console.log("Momentum diagnostic,",samples.length,"timed samples, smoothed error",mean(samples),
        "pt, delivered",mean(comparison.flatMap(row=>row.intervalPath)),"pt");
      const early = key=>comparison.flatMap(row=>row[key].slice(0,row.earlyCount));
      const first = early("releasePath");
      if (first.length) console.log("First 125 ms,",first.length,"timed samples, smoothed error",mean(first),
        "pt, delivered",mean(early("intervalPath")),"pt");
      console.log("Recorded packets, mean idle error",mean(comparison.map(row=>row.deliveredError)),
        "pt, delivered",mean(comparison.map(row=>row.intervalError)),"pt, within 0.5 pt",
        comparison.filter(row=>row.intervalError<.5).length,"of",comparison.length);
      const changed = comparison.map(row=>row.packet.idle-row.intervalError);
      console.log("Delivered pickup, mean lift error",mean(comparison.map(row=>row.packet.lift)),
        "pt, release",mean(comparison.flatMap(row=>row.packet.path)),"pt, idle",mean(comparison.map(row=>row.packet.idle)),
        "pt, within 0.5 pt",comparison.filter(row=>row.packet.idle<.5).length,"of",comparison.length,
        "improved",changed.filter(d=>d<-.0001).length,"worse",changed.filter(d=>d>.0001).length);
      console.log("Late input,",comparison.filter(row=>row.packet.stale).length,"expired lifts,",
        comparison.filter(row=>row.packet.missed).length,"expired presses, mean release error",
        mean(comparison.flatMap(row=>row.packet.recoveryPath)),"pt, idle",
        mean(comparison.map(row=>row.packet.recovery)),"pt, within 0.5 pt",
        comparison.filter(row=>row.packet.recovery<.5).length,"of",comparison.length);
      console.log(comparison.length,"strokes, mean idle error",mean(comparison.map(row=>row.idle)),
        "pt, with momentum",mean(comparison.map(row=>row.projected)),"pt, peak",Math.max(...comparison.map(row=>row.projected)),"pt");
      for (const row of comparison) console.log(row.name,"idle",row.idle,"pt, with momentum",row.projected,"pt",
        "recorded dispatch",row.deliveredError,"pt, delivered",row.intervalError,"pt, delivered pickup",row.packet.idle,
        "pt, next press",row.landing.nextDown,"pt, lift",row.packet.lift,"pt, mean release",mean(row.packet.path),
        "pt, peak same-contact error",row.packet.contactError,"pt");
    }
    const measured = bound.filter(row=>row.afterPickup!=null);
    if (measured.length) {
      console.log("Pickup inferred from consistent moving bindings,",measured.length,"of",
        bound.filter(row=>row.hz===60).length,"strokes at 60 Hz");
      for (const row of measured) console.log(row.name,"pickup",row.threshold,
        "pt, default error",row.end,"pt, next press error",row.nextDown,"pt, matched pickup error",row.afterPickup,"pt,",
        row.pickupCount,"moving bindings",row.packet ?
          "with delivered pickup, peak previous-packet error "+row.packet.aligned+" pt" : "");
    }
  }
  // Keep the precise seek check as the default. The separate delivered
  // check requires both measured landing observations at each cadence.
  // It makes no claim about the value at lift or the in-flight path.
  console.log("Checking",deliveredLandings ? "delivered landings" : "precise seeking");
  const failures = [];
  for (const {name,kind,hz,px,tint,end,idle,nextDown,landing} of results) {
    if (!(px<.01 && tint<.01))
      failures.push({name,hz,packetDifference:{px,tint}});
    if (deliveredLandings && kind==="slider") {
      if (!landing || ![landing.idle,landing.nextDown].every(error=>Number.isFinite(error) && error<.5))
        failures.push({name,hz,deliveredErrorPt:landing ?? "missing release motion"});
    } else if (![end,idle,nextDown].every(error=>error==null || error<.5))
      failures.push({name,hz,preciseErrorPt:{end,idle,nextDown}});
  }
  assert(!failures.length,engine.name()+" control replay failures\n"+failures.map(f=>JSON.stringify(f)).join("\n"));
} finally {
  await browser?.close();
  await rm(scratch,{recursive:true,force:true});
}
