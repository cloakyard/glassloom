// Compare pressure and scheduling on identical XCTest clocks. Use the
// actual pre-change source from Git, with no generated bundle or browser.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFileSync,readdirSync} from "node:fs";
import * as current from "../../../../ports/web/spring.mjs";

const source = execFileSync("git",["show","fbc786f87:ports/web/spring.mjs"],{cwd:new URL("../../../../",import.meta.url)});
const prior = await import("data:text/javascript;base64,"+source.toString("base64"));
const root = new URL("../../../interaction/apple-27/",import.meta.url);
const read = name=>readFileSync(new URL(name,root),"utf8");
const traces = new Map();
function add(kind,study,points) {
  const sequence = kind+","+study;
  if (!traces.has(sequence)) traces.set(sequence,[]);
  traces.get(sequence).push(points);
}
for (const study of ["return","flick","span","clearance","trajectory"]) {
  let points;
  for (const row of read("tabs/"+study+"/gpui/contacts.txt").trim().split("\n")) {
    const [tag,seconds] = row.split(" ");
    if (tag==="start") {
      points = [];
      add("plate",study,points);
    }
    else if (tag!=="check") points.push([tag,Number(seconds)*1000]);
  }
}
for (const run of ["","repeat/"]) for (const device of ["iPhone","iPad"])
  for (const mode of ["light","dark"]) {
    const dir = "sliders/"+run+device+"/"+mode+"/";
    for (const file of readdirSync(new URL(dir,root)).sort()) {
      const kind = file.split("-")[1];
      if (kind==="slider" || kind==="switch")
        add(kind,run ? "repeat" : "initial",JSON.parse(read(dir+file)).map(p=>[p.phase,p.seconds*1000]));
    }
  }
for (const study of ["retaps/initial","retaps","retaps/validation","retaps/brief","dwell","transitions"])
  for (const device of ["phone","tablet"]) for (const mode of ["light","dark"]) {
    const {groups} = JSON.parse(read("buttons/"+study+"/"+device+"-"+mode+".json"));
    for (const {taps} of groups)
      add("button",study,taps.flatMap(t=>[["down",t.down],["up",t.up]]));
  }

// A button paints its tint and optical face together while either moves.
// Other traces isolate the pressure response, as in ../replay.mjs.
function layers(api,kind) {
  const spring = (duration,bounce)=>api.createSpring({duration,bounce});
  if (kind==="button") return [
    {lift:api.controlLift({duration:450,bounce:.22,releaseDuration:380,releaseBounce:.48}),compress:true},
    {lift:api.buttonLift(),compress:true},
  ];
  if (kind==="plate") return [{lift:api.createLift(spring(350*.65,.25),72),
    recovery:spring(350,.35),cap:true,compress:true}];
  if (kind==="slider") return [{lift:api.controlLift({duration:235,bounce:.24}),
    recovery:spring(450,.30),compress:true}];
  assert.equal(kind,"switch");
  return [{lift:api.controlLift({duration:245,bounce:.18,minimumLift:82}),cap:true,compress:false}];
}

function replay(api,kind,series,hz) {
  const readings = [];
  let exp = 0, hypot = 0, frames = 0, contacts = 0;
  const original = {exp:Math.exp,hypot:Math.hypot};
  Math.exp = x=>{ exp++; return original.exp(x); };
  Math.hypot = (...args)=>{ hypot++; return original.hypot(...args); };
  try {
    for (const [sequence,points] of series.entries()) {
      const group = layers(api,kind);
      let tick = 1, pending = false, held = false;
      const origin = points[0][1];
      const time = ()=>origin+tick*1000/hz;
      function step() {
        assert(tick<hz*60,"Unbounded response");
        if (pending) {
          pending = false;
          frames++;
          for (const {lift,cap} of group) {
            const {lift:value,moving} = lift.sample(time(),cap);
            assert(Number.isFinite(value) && typeof moving==="boolean");
            readings.push(sequence,tick,value,moving);
            pending ||= moving;
          }
        }
        tick++;
      }
      let last = origin;
      for (const [phase,ms] of points) {
        assert(Number.isFinite(ms) && ms>=last);
        last = ms;
        while (time()<ms) step();
        if (phase==="down") {
          assert(!held);
          held = true;
          contacts++;
          for (const {lift} of group) lift.press(ms);
        } else if (phase==="up") {
          assert(held);
          held = false;
          for (const {lift,recovery,compress} of group) lift.release(ms,false,recovery,compress);
        } else assert(held && phase==="move");
        pending = true;
      }
      assert(!held);
      while (pending) step();
      for (let i=0;i<group.length;i++) assert.equal(readings.at(-2-i*4),0);
    }
  } finally {
    Object.assign(Math,original);
  }
  return {readings,frames,contacts,hypot,exp};
}

console.log("kind,study,hz,sequences,contacts,frames,readings,hypot_before,hypot_after,exp_before,exp_after");
for (const hz of [60,120]) for (const [name,series] of traces) {
  const [kind] = name.split(",");
  const a = replay(prior,kind,series,hz), b = replay(current,kind,series,hz);
  assert.deepEqual(b.readings,a.readings);
  assert.equal(b.frames,a.frames);
  assert.equal(b.contacts,a.contacts);
  assert(b.hypot<a.hypot);
  if (kind==="button") assert(b.exp<a.exp);
  else assert.equal(b.exp,a.exp);
  console.log([name,hz,series.length,a.contacts,a.frames,a.readings.length/4,a.hypot,b.hypot,a.exp,b.exp].join(","));
}
