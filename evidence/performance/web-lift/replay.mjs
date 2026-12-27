// Count positive-time analytical spring evaluations for one Web lift per
// contact. Drive pressure only. No browser, timers or GPU are involved.
import assert from "node:assert/strict";
import {readFileSync,readdirSync} from "node:fs";
import {pathToFileURL} from "node:url";
import * as current from "../../../ports/web/spring.mjs";

if (!process.argv[2]) throw Error("Pass the earlier spring.mjs file");
const prior = await import(pathToFileURL(process.argv[2]));
const source = new URL("../../interaction/apple-27/",import.meta.url);
const read = name=>readFileSync(new URL(name,source),"utf8");
const contacts = {plate:[],slider:[],switch:[]};
for (const study of ["return","flick","span","clearance","trajectory"]) {
  const path = "tabs/"+study+"/gpui/contacts.txt";
  for (const line of read(path).trim().split("\n")) {
    const [tag,seconds] = line.split(" ");
    if (tag==="start") contacts.plate.push([]);
    else if (tag!=="check") contacts.plate.at(-1).push([tag,+seconds*1000]);
  }
}
for (const run of ["","repeat/"]) for (const device of ["iPhone","iPad"])
  for (const theme of ["light","dark"]) {
    const dir = "sliders/"+run+device+"/"+theme+"/";
    for (const name of readdirSync(new URL(dir,source)).sort()) {
      const kind = name.split("-")[1];
      if (kind==="slider" || kind==="switch")
        contacts[kind].push(JSON.parse(read(dir+name)).map(p=>[p.phase,p.seconds*1000]));
    }
  }
assert.deepEqual(Object.values(contacts).map(list=>list.length),[216,32,8]);

// Default direct-touch pressure from editor-dock, media-slider and
// selection-motion. The tab plate and slider can compress after lift.
function replay(api,kind,points,hz) {
  let solves = 0;
  function spring(duration,bounce) {
    const response = api.createSpring({duration,bounce});
    return {...response,sample(from,to,v,ms) {
      if (ms>0) solves++;
      return response.sample(from,to,v,ms);
    }};
  }
  const plate = kind==="plate", slider = kind==="slider";
  const lift = plate ? api.createLift(spring(350*.65,.25),72) :
    slider ? api.createLift(spring(235,.24),72) : api.createLift(spring(245,.18),82);
  const release = plate ? spring(350,.35) : slider ? spring(450,.30) : undefined;
  const frames = [];
  let pending = false, tick = 1;
  const start = points[0][1];
  function draw() {
    assert(tick<hz*10,"Unbounded response");
    const p = lift.sample(start+tick*1000/hz,!slider);
    frames.push([tick,p.lift,p.moving]);
    pending = p.moving;
  }
  for (const [phase,ms] of points) {
    while (start+tick*1000/hz<ms) {
      if (pending) draw();
      tick++;
    }
    if (phase==="down") lift.press(ms);
    else if (phase==="up") lift.release(ms,false,release);
    else assert.equal(phase,"move");
    pending = true;
  }
  while (pending) { draw(); tick++; }
  assert.equal(frames.at(-1)[1],0);
  return {frames,solves};
}

const report = [];
for (const hz of [60,120]) for (const [kind,series] of Object.entries(contacts)) {
  const row = {hz,kind,contacts:series.length,readings:0,before:0,after:0};
  for (const points of series) {
    assert.equal(points[0][0],"down");
    assert.equal(points.at(-1)[0],"up");
    assert(points.every(([,t],i)=>Number.isFinite(t) && (!i || t>=points[i-1][1])));
    const a = replay(prior,kind,points,hz), b = replay(current,kind,points,hz);
    assert.deepEqual(b.frames,a.frames);
    assert(b.solves<=a.solves);
    row.readings += a.frames.length;
    row.before += a.solves;
    row.after += b.solves;
  }
  assert(row.after<row.before);
  report.push(row);
}

// Compare rapid interruptions too. The archived inputs above begin at
// rest. These fixed-seed synthetic contacts include immediate re-grips,
// changes of cap, cancellations and occasional resets of the input clock.
let seed = 1467587;
const random = ()=>((seed=Math.imul(seed,48271)>>>0)/2**32);
const choose = list=>list[Math.floor(random()*list.length)];
let contactsTested = 0, reads = 0;
for (let i=0;i<6000;i++) {
  const duration = choose([0,35,100,245,800,1000*random()]);
  const bounce = choose([0,.18,.9,.999999,random()]);
  const minimum = choose([0,72,200,1000*random()]);
  const pair = [prior,current].map(api=>i%5
    ? api.createLift(api.createSpring({duration,bounce}),minimum) : api.buttonLift());
  let now = 0;
  function sample(delta) {
    now += delta;
    const cap = random()<.5;
    assert.deepEqual(pair[1].sample(now,cap),pair[0].sample(now,cap));
    reads++;
  }
  for (let j=0;j<10;j++) {
    const displayed = random()<.025 ? random() : undefined;
    for (const lift of pair) lift.press(now,displayed);
    for (let k=0;k<8;k++) sample(choose([0,1,10,1000*random()]));
    const cancel = random()<.45, compress = random()<.6;
    for (const lift of pair) lift.release(now,cancel,undefined,compress);
    for (let k=0;k<5;k++) sample(choose([0,1,10,220*random()]));
    if (random()<.05) {
      for (const lift of pair) lift.reset();
      now = 0;
    }
    contactsTested++;
  }
}
console.log(JSON.stringify({recorded:report,synthetic:{contacts:contactsTested,reads}},null,2));
