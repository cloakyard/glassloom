// Run from the checkout root. Requires the baseline commit in local Git history.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFileSync} from "node:fs";
import {motionReport as after} from "../../../../site/scripts/inspect/motion.mjs";

const source = execFileSync("git",["show","d6d1d7822:site/scripts/inspect/motion.mjs"]);
const {motionReport:before} = await import("data:text/javascript;base64,"+source.toString("base64"));

function replay(path) {
  return readFileSync(new URL(path,import.meta.url),"utf8").trim().split("\n")
    .flatMap(line=>{ const item = JSON.parse(line); return item.strokes ?? [item]; })
    .map(({rows,events})=>[{
      targets:["iris","iris.row"],
      // The archived strokes retain only the message's x coordinate.
      rows:rows.map(([ms,x])=>({ms,bounds:[[x,0,358,82],[16,0,358,82]]}))
    },{hz:60,stepPx:16,relativeTo:"iris.row",direction:"left"},events,false]);
}
const swipes = ["../samples.jsonl","../startup/samples.jsonl","../../swipe-motion/contact/inbox.jsonl"].flatMap(replay);
assert.equal(swipes.length,120);

// A five-second trace with 600 callbacks plus explicit endpoints. Vary
// each moving face independently and resize the reference on both axes.
function many(relative,direction) {
  const targets = Array.from({length:16},(_,i)=>"target-"+i);
  const rows = Array.from({length:602},(_,i)=>({ms:i*1000/120,
    bounds:targets.map((_,j)=>[j*20+Math.sin(i/20+j),j*40,200+Math.cos(i/30),40+Math.cos(i/10)])}));
  const motion = {hz:120,stepPx:.1};
  if (relative) motion.relativeTo = targets[7];
  if (direction) motion.direction = direction;
  return [{targets,rows},motion,[],false];
}
const cases = [
  ["inbox",swipes,40],["viewport",[many(false)],40],
  ["local",[many(true)],40],["direction",[many(true,"left")],40]
];
function check(args) {
  assert.deepStrictEqual(after(...args),before(...args));
}
for (const [,inputs] of cases) inputs.forEach(check);
let checked = 0;
for (const relative of [false,true]) for (const direction of [undefined,"up","down","left","right"])
  for (const truncated of [false,true]) {
    const args = many(relative,direction);
    const [trace] = args;
    trace.truncated = truncated;
    // Exercise missing tracks, zero dimensions and gaps including the
    // explicit final read with and without a capped recording.
    for (let i=1;i<trace.rows.length;i++) {
      const row = trace.rows[i];
      row.ms += 50*Math.floor(i/55);
      if (i%9===0) row.bounds[i%16] = null;
      if (i%10===0) row.bounds[i%16] = [0,0,0,0];
      if (i%44===0) row.bounds[7] = [12,14,100,0];
    }
    trace.rows.at(-1).ms += 500;
    check(args);
    checked++;
  }
console.error(swipes.length,"Inbox traces, 3 synthetic scans and",checked,"irregular scans matched");
let checksum = 0;
function batch(report,inputs,repeats) {
  let steps = 0;
  const start = process.hrtime.bigint();
  for (let i=0;i<repeats;i++) for (const input of inputs)
    steps += report(...input).targets[0].steps;
  const ns = Number(process.hrtime.bigint()-start);
  checksum += steps;
  return ns;
}
console.log("case,pair,count,beforeNs,afterNs");
for (const [name,inputs,repeats] of cases) {
  for (let pair=-4;pair<16;pair++) {
    const order = pair%2 ? [after,before] : [before,after];
    const times = order.map(report=>batch(report,inputs,repeats));
    if (pair%2) times.reverse();
    if (pair>=0) console.log([name,pair+1,inputs.length*repeats,...times].join(","));
  }
}
console.error("checksum",checksum);
