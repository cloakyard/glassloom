// node site/scripts/replay-slider-returns.mjs [--repeat|--retaps] [chromium|firefox|webkit]
// Replay the actual delivery packets, keeping the original gaps for re-grips.
// These are synthetic PointerEvents. No video timestamps or trusted input are inferred.
import {loadRetaps,replayRetaps} from "./replay-slider-retaps.mjs";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,readdir,readFile,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const args = process.argv.slice(2);
const repeat = args[0] === "--repeat";
const retaps = args[0] === "--retaps";
if (repeat || retaps) args.shift();
const root = new URL("../../evidence/interaction/apple-27/slider-returns-0.3/",import.meta.url);
const source = repeat ? new URL("repeat/",root) : root;
const read = async file=>JSON.parse(await readFile(new URL(file,source),"utf8"));
const recordings = retaps ? {} : await read("contacts.json");
const sequence = ["hold","beyond","return","rail-tap","rail-hold","steps","steps-return"];
const cases = [];
for (const device of ["iPhone","iPad"]) for (const theme of ["light","dark"]) {
  const name = device+"-"+theme, points = recordings[name];
  if (retaps) {
    cases.push(await loadRetaps(name));
    continue;
  }
  const {conditions,gestures} = await read(name+".json");
  assert.deepEqual(Object.keys(points).sort(),[...sequence].sort(),name);
  const contacts = sequence.map(key=>{
    const samples = points[key], expected = gestures[key];
    assert.equal(samples.length,expected.samples);
    assert.equal(samples.filter(p=>p.delivered!=null).length,expected.dispatches);
    let received = 0;
    for (const [i,p] of samples.entries()) {
      assert.equal(p.phase,i===0 ? "down" : i===samples.length-1 ? "up" : "move");
      assert([p.seconds,p.x,p.y].every(Number.isFinite) && p.seconds>=(samples[i-1]?.seconds ?? 0));
      if (p.delivered==null) assert(p.phase==="move" && samples[i+1]?.phase==="move");
      else {
        assert(Number.isFinite(p.delivered) && p.delivered>=Math.max(received,p.seconds));
        received = p.delivered;
      }
    }
    const [,value,step] = /^Values (\d+) (\d+)$/.exec(expected.settledLabel);
    return {key,samples,expected:Number(value)/1000,step:Number(step)};
  });
  cases.push({name,conditions,contacts});
}

async function replay({contacts,conditions}) {
  const {mountMediaSlider} = await import("/index.mjs");
  if (innerWidth!==conditions.width || innerHeight!==conditions.height || devicePixelRatio!==conditions.scale)
    throw Error("Viewport mismatch");
  let now = 1000, id = 0, next = now;
  const pending = new Map();
  Object.defineProperty(performance,"now",{value:()=>now});
  window.requestAnimationFrame = f=>{pending.set(++id,f); return id};
  window.cancelAnimationFrame = n=>pending.delete(n);
  function advance(time) {
    while (next<=time) {
      now = next;
      next += 1000/conditions.maximumFramesPerSecond;
      const callbacks = [...pending.values()];
      pending.clear();
      for (const callback of callbacks) callback(now);
    }
    now = time;
  }

  // Keep both native ranges mounted throughout. No seeding from the observed
  // return value between contacts, including the tap and hold on exposed rail.
  document.body.innerHTML = '<div><input type="range" min="0" max="1" step="any" value="0.5"></div>'+
    '<div><input type="range" min="0" max="4" step="1" value="0"></div>';
  const [smooth,stepped] = document.querySelectorAll("input");
  const fields = [smooth,stepped], log = [];
  const controls = fields.map(field=>{
    field.parentElement.style.cssText = "width:252px;margin:76px auto";
    field.oninput = ()=>log.push("input");
    field.onchange = ()=>log.push("change");
    return mountMediaSlider(field,{width:37,height:24,touch:{
      thumbOnly:true,dragThreshold:"delivered",momentum:{sampling:"delivered"}},
      onBegin:()=>log.push("begin"),onEnd:()=>log.push("end"),onCancel:()=>log.push("cancel")});
  });
  const reports = [];
  for (const {key,samples,expected,step} of contacts) {
    const field = key.startsWith("steps") ? stepped : smooth;
    const box = field.getBoundingClientRect(), start = now;
    if (box.width!==252) throw Error("Wrong rail width");
    const packet = [];
    log.length = 0;
    for (const p of samples) {
      const e = new PointerEvent("pointer"+p.phase,{pointerType:"touch",pointerId:1,isPrimary:true,
        bubbles:true,cancelable:true,buttons:p.phase==="up" ? 0 : 1,
        clientX:box.left+126+(p.x-conditions.width/2),clientY:box.top+box.height/2+p.y-samples[0].y});
      Object.defineProperty(e,"timeStamp",{value:start+1000*p.seconds});
      packet.push(e);
      if (p.delivered==null) continue;
      advance(start+1000*p.delivered);
      const history = packet.splice(0);
      if (history.length>1) Object.defineProperty(e,"getCoalescedEvents",{value:()=>history});
      if (log.includes("change")) throw Error("Commit before lift in "+key);
      field.dispatchEvent(e);
    }
    advance(now+500);
    const count = event=>log.filter(x=>x===event).length;
    const drag = key!=="hold" && !key.startsWith("rail-");
    if (count("begin")!==Number(!key.startsWith("rail-")) || count("end")!==count("begin") ||
        count("cancel") || !!count("input")!==drag || count("change")!==Number(drag) ||
        stepped.valueAsNumber!==step) throw Error(key+" unexpected events or step "+log+" "+stepped.value);
    const actual = smooth.valueAsNumber;
    reports.push({key,expected,actual,railError:252*Math.abs(actual-expected)});
  }
  for (const control of controls) control.destroy();
  return reports;
}

const engines = [chromium,firefox,webkit].filter(e=>args.length===0 || e.name()===args[0]);
assert(engines.length && args.length<=1,"Expected [--repeat|--retaps] [chromium|firefox|webkit]");
const scratch = await mkdtemp(join(tmpdir(),"glassloom-returns-"));
try {
  const build = resolve(process.env.GLASSLOOM_WEB_PACKAGE ?? join(scratch,"web"));
  if (!process.env.GLASSLOOM_WEB_PACKAGE)
    execFileSync(process.execPath,[fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url)),build]);
  const versions = (await readdir(build)).filter(s=>/^glassloom-[a-f0-9]{16}$/.test(s));
  assert.equal(versions.length,1);
  const failed = [];
  for (const engine of engines) {
    const browser = await engine.launch();
    try {
      console.log(versions[0],engine.name(),browser.version());
      for (const recording of cases) {
        const {width,height,scale,backdrop} = recording.conditions;
        const page = await browser.newPage({viewport:{width,height},deviceScaleFactor:scale,
          isMobile:engine!==firefox,hasTouch:true,colorScheme:backdrop});
        await page.route("http://localhost/**",route=>{
          const path = new URL(route.request().url()).pathname;
          if (path==="/") return route.fulfill({contentType:"text/html",body:'<!doctype html>'+
            '<meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="layout.css"><body>'});
          return route.fulfill({path:join(build,versions[0],path)});
        });
        await page.goto("http://localhost/");
        const rows = await page.evaluate(retaps ? replayRetaps : replay,recording);
        assert.deepEqual(await page.pageErrors(),[]);
        await page.close();
        if (retaps) {
          for (const hz of [60,120]) {
            const set = rows.filter(r=>r.hz===hz);
            assert.equal(set.length,4);
            assert(set.every(r=>r.catches===6 && r.starts===6));
            console.log(recording.name,hz,"Hz, 4 phases, 6 re-grips each, pre-contact CSS widths",
              Math.min(...set.map(r=>r.min)).toFixed(2),Math.max(...set.map(r=>r.max)).toFixed(2));
          }
          continue;
        }
        const landing = rows.find(r=>r.key==="return");
        const peak = Math.max(...rows.map(r=>r.railError));
        console.log(recording.name,rows.length,"contacts, return",landing.actual.toFixed(6),
          "native",landing.expected,"peak",peak.toFixed(3),"rail pt");
        if (peak>=.5) failed.push(engine.name()+" "+recording.name);
      }
    } finally { await browser.close(); }
  }
  assert.deepEqual(failed,[],"Expected every settled label within half a rail point");
} finally { await rm(scratch,{recursive:true,force:true}); }
