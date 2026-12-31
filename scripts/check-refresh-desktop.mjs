// Feed both production responses the same input on a deterministic clock.
// Keep the raw SwiftUI return error separate from Rust vs Web agreement.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp, readFile, rm} from "node:fs/promises";
import {createRequire} from "node:module";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
const require = createRequire(new URL("../site/package.json",import.meta.url));
const {chromium,firefox,webkit} = require("playwright");
const {build} = require("esbuild");

const commands = [];
for (const reduced of [false,true]) for (const model of ["iPhone-17","iPad-A16"]) {
  const rows = JSON.parse(await readFile("evidence/verification/refresh-handoff/return/swiftui/"+model+".json","utf8"));
  assert.equal(rows.length,19);
  for (const row of rows.slice(0,17)) {
    commands.push(["begin",0,+reduced]);
    for (const [i,[y,offset]] of row.points.entries()) {
      const loading = row.activation >= 0 && i >= row.activation;
      commands.push([i===row.points.length-1?"lift":"move",row.time[i],y+10,
        reduced?null:offset,null,loading]);
    }
    const lift = row.time.at(-1);
    for (const [ms,offset] of row.frames) {
      commands.push(["frame",lift+ms,0,reduced?null:offset]);
    }
    commands.push(["frame",lift+1250,0,null,row.count]);
  }
}

async function desktop() {
  const tmp = await mkdtemp(join(tmpdir(),"glassloom-refresh-"));
  try {
    const exe = join(tmp,"compare");
    execFileSync("rustc",["--edition=2024","scripts/check-refresh-desktop.rs","-o",exe]);
    const input = commands.map(line=>line.slice(0,3).join(" ")).join("\n");
    const output = execFileSync(exe,{input,encoding:"utf8"});
    return output.trim().split("\n").map(line=>line.split(" ").map(Number));
  } finally {
    await rm(tmp,{recursive:true,force:true});
  }
}

function browserTrial(commands) {
  const pane = document.querySelector("main");
  const frames = new Map();
  const reduce = new EventTarget();
  const result = [];
  let controller, distance, fraction, calls, now, id=0;
  window.matchMedia = () => reduce;
  Object.defineProperty(performance,"now",{value:()=>now});
  window.requestAnimationFrame = fn => {frames.set(++id,fn); return id;};
  window.cancelAnimationFrame = n => frames.delete(n);
  if (!("ontouchstart" in window)) Object.defineProperty(window,"ontouchstart",{value:null});
  for (const [cmd,time,dy] of commands) {
    now = time;
    if (cmd==="frame") {
      const jobs = Array.from(frames.values());
      frames.clear();
      for (const job of jobs) job(now);
    } else {
      if (cmd==="begin") {
        controller?.destroy();
        calls = distance = fraction = 0;
        reduce.matches = Boolean(dy);
        controller = refreshModule.mountRefreshable(pane,{
          response:"elastic", pickup:10, refresh(){calls++},
          progress(value,y){fraction=value; distance=y;}
        });
      }
      const phase = {begin:"start",move:"move",lift:"end"}[cmd];
      const event = new Event("touch"+phase,{bubbles:true,cancelable:true});
      Object.defineProperty(event,"timeStamp",{value:time});
      const point = {identifier:7,clientX:80,clientY:80+(cmd==="begin"?0:dy)};
      Object.assign(event,{changedTouches:[point],touches:phase==="end"?[]:[point]});
      pane.dispatchEvent(event);
    }
    result.push([calls,fraction,distance,frames.size]);
  }
  controller.destroy();
  return result;
}

const native = await desktop();
assert.equal(native.length,commands.length);
const errors = [], before = [], loading = [];
let decisions = 0;
for (const [i,[cmd,,,expected,count,activated]] of commands.entries()) {
  if (cmd==="frame" && expected!=null) errors.push(Math.abs(native[i][2]-expected));
  if (cmd==="move" && expected!=null) {
    (activated?loading:before).push(Math.abs(native[i][2]-expected));
  }
  if (count!=null) {
    assert.deepEqual(native[i],[count,0,0,0]);
    decisions++;
  }
}
assert.equal(decisions,68);
assert.equal(errors.length,1261);
const round = v=>+v.toFixed(6);
function measure(values, meanLimit, peakLimit) {
  const mean = values.reduce((sum,e)=>sum+e,0)/values.length;
  const peak = Math.max(...values);
  assert(mean<meanLimit && peak<peakLimit, JSON.stringify({mean,peak,meanLimit,peakLimit}));
  return {mean:round(mean),peak:round(peak)};
}
assert.equal(before.length,607);
assert.equal(loading.length,217);
const report = {samples:commands.length,decisions,swiftui:{
  frames:errors.length,...measure(errors,0.9,13),
  before:{moves:before.length,...measure(before,0.05,0.25)},
  loading:{moves:loading.length,...measure(loading,4.8,20)},
},web:[]};
const root = resolve(process.argv[2] ?? "ports/web");
const {outputFiles} = await build({entryPoints:[join(root,"refresh.mjs")],bundle:true,
  write:false,format:"iife",globalName:"refreshModule"});
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width:820,height:1180},deviceScaleFactor:2});
    const faults = [];
    page.on("pageerror",e=>faults.push(e.message));
    await page.setContent('<main style="width:320px;height:360px;overflow:auto"></main>');
    await page.addScriptTag({content:outputFiles[0].text});
    const web = await page.evaluate(browserTrial,commands);
    assert.deepEqual(faults,[]);
    assert.equal(web.length,native.length);
    let peak = 0;
    for (const [i,[count,fraction,offset,active]] of web.entries()) {
      const row = native[i];
      assert.equal(row[0],count);
      assert(Math.abs(row[1]-fraction)<1e-6);
      peak = Math.max(peak,Math.abs(row[2]-offset));
      assert.equal(row[3],active);
    }
    assert(peak<0.0001,"Offset mismatch "+peak);
    report.web.push({engine:engine.name(),version:browser.version(),peak:round(peak)});
  } finally {
    await browser.close();
  }
}
console.log(JSON.stringify(report,null,2));
