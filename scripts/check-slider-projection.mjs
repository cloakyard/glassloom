// Replay delivered contacts through the GPUI slider's real pickup and release
// code and through mounted browser ranges on an identical, virtual clock.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp, readFile, rm} from "node:fs/promises";
import {createRequire} from "node:module";
import {fileURLToPath} from "node:url";
import {tmpdir} from "node:os";
import {join, resolve} from "node:path";
const {chromium, firefox, webkit} = createRequire(new URL("../site/package.json", import.meta.url))("playwright");

const web = resolve(process.argv[2] ?? "ports/web");
const frames = [0,50,100,250,449,450];
const start = [[10,0],[30,24],[80,32],[130,35]];
// Values are in logical points on a 252 pt rail starting at 63 pt.
// Each pair is the input timestamp in ms and displacement since down.
const strokes = [
  ["hold",101.86,...start,[670,35],[700,35]],
  ["lift",98.86,...start,[130,35]],
  ["near",98.86,...start,[130.235,35]],
  ["separate",101.86,...start,[132,35]],
  ["reverse",67.12,...start.slice(0,3),[130,26],[160,26]],
  ["reverse-on-up",67.12,...start.slice(0,3),[130,26]],
  ["slow",80,[10,0],[30,24],[80,27],[130,27]],
  ["threshold",91.9,[10,0],[30,24],[80,29],[130,29]],
  ["limit",145,[10,0],[30,24],[50,44],[80,44]],
  ["end",252,[10,0],[30,24],[50,170],[80,170]],
  ["tie",88,...start.slice(0,3),[80,35],[130,35]],
  ["stale-up",88,...start,[260,35],[150,35]],
  ["stale-move",91,...start,[260,35],[150,35],[300,38],[341,38]],
  ["missing-time",91,...start,[0,35],[300,38],[341,38]],
  ["recovery",108.375,...start,[260,35],[150,35],[300,38],[340,43],[366,43]],
].map(([name, target, ...points])=>({name,target,points:points.map(([ms,x])=>[ms,63+x])}));

async function native() {
  const temp = await mkdtemp(join(tmpdir(),"glassloom-projection-"));
  try {
    // The package job shares its compiled probe with the recorded cadence replay.
    const bin = process.argv[3] ?? join(temp, process.platform==="win32" ? "probe.exe" : "probe");
    if (!process.argv[3]) execFileSync("rustc", ["--edition=2024","-Adead_code",
      fileURLToPath(new URL("./compare-slider-scrubbing.rs",import.meta.url)),"-o",bin]);
    const input = strokes.flatMap(({points})=>frames.map(ms=>[1,252,500,ms,450,...points.flat()].join(" "))).join("\n");
    const rows = execFileSync(bin,[],{input,encoding:"utf8"}).trim().split(/\r?\n/);
    assert.equal(rows.length,2*strokes.length*frames.length);
    // The existing probe emits absolute tracking first and grip-relative second.
    return strokes.map(({name,target},i)=>frames.map((_,j)=>{
      const row = rows[(i*frames.length+j)*2+1].split(" ");
      assert.equal(row[0],"true",name);
      const [value,active,landing,settled] = row.slice(-4);
      assert(Math.abs(+landing*252-target)<1e-6,name+" landing "+landing*252);
      assert.equal(settled,"false",name);
      assert(["true","false"].includes(active),name);
      return {value:+value*252,active:active==="true"};
    }));
  } finally { await rm(temp,{recursive:true,force:true}); }
}

async function replay({strokes,frames}) {
  const {mountTouchSlider} = await import("/slider.mjs");
  const pending = new Map();
  let time = 0, token = 0;
  Object.defineProperty(performance,"now",{value:()=>time});
  window.requestAnimationFrame = f=>{pending.set(++token,f);return token;};
  window.cancelAnimationFrame = id=>pending.delete(id);
  function run(points,options,interrupt) {
    time = 0;
    document.body.innerHTML = '<input type="range" min="0" max="252" step="any" value="63" style="width:252px;height:44px;margin:0;padding:0;border:0">';
    const field = document.querySelector("input");
    const box = field.getBoundingClientRect();
    if (box.width!==252) throw Error("Unexpected slider length");
    let commits = 0, cancels = 0;
    field.onchange = ()=>commits++;
    const control = mountTouchSlider(field,{inset:0,gripRadius:10,touchThreshold:10,
      touchMomentum:{sampling:"delivered",...options}, onCancel:()=>cancels++});
    function send(type,[ms,x]) {
      time = Math.max(time,ms);
      const event = new PointerEvent(type,{pointerType:"touch",pointerId:1,isPrimary:true,
        buttons:type==="pointerup" ? 0 : 1,bubbles:true,cancelable:true,clientX:box.left+x,clientY:box.top+22});
      Object.defineProperty(event,"timeStamp",{value:ms});
      field.dispatchEvent(event);
    }
    send("pointerdown",points[0]);
    for (const point of points.slice(1,-1)) send("pointermove",point);
    if (interrupt) send(interrupt,points.at(-1));
    send("pointerup",points.at(-1));
    const begin = time;
    const samples = frames.map(elapsed=>{
      time = begin+elapsed;
      const callbacks = [...pending.values()];
      pending.clear();
      for(const f of callbacks) f(time);
      return {value:field.valueAsNumber,active:pending.size>0};
    });
    if (commits!==Number(!interrupt) || cancels!==Number(!!interrupt) || pending.size)
      throw Error(JSON.stringify({points,commits,cancels,interrupt,pending:pending.size}));
    control.destroy();
    return samples;
  }
  return {
    defaults:strokes.map(s=>run(s.points,{})),
    matched:strokes.map(s=>run(s.points,{response:350})),
    override:run(strokes[0].points,{response:360}),
    scaled:run(strokes[0].points,{duration:300}),
    explicit:run(strokes[0].points,{duration:300,response:240}),
    interrupted:["pointercancel","lostpointercapture"].map(type=>run(strokes[0].points,{},type)),
    custom:run(strokes[0].points,{projection:40,maxTravel:3}),
  };
}

const reference = await native();
const report = {frames,strokes:strokes.map(({name,target})=>({name,target})),engines:{}};
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width:252,height:500},hasTouch:true});
    const errors = [];
    page.on("pageerror",error=>errors.push(error.message));
    await page.route("https://projection.test/**",async route=>{
      const file = new URL(route.request().url()).pathname.slice(1);
      if (!file) return route.fulfill({contentType:"text/html",body:"<!doctype html><body style='margin:0'></body>"});
      if (!/^[a-z-]+\.mjs$/.test(file)) return route.abort();
      return route.fulfill({contentType:"text/javascript",body:await readFile(join(web,file))});
    });
    await page.goto("https://projection.test/");
    const result = await page.evaluate(replay,{strokes,frames});
    assert.deepEqual(errors,[]);
    for (const samples of result.interrupted)
      for(const frame of samples) assert.deepEqual(frame,{value:63,active:false});
    assert.equal(result.custom.at(-1).value,91);
    assert.deepEqual(result.scaled,result.explicit);
    assert.notEqual(result.override[frames.indexOf(100)].value,result.defaults[0][frames.indexOf(100)].value);
    assert.deepEqual(result.override.at(-1),result.defaults[0].at(-1));
    let maxDefault = 0, maxMatched = 0, maxLanding = 0;
    const failures = {};
    for (const [i,stroke] of strokes.entries()) for (const [j,expected] of reference[i].entries()) {
      const ordinary = result.defaults[i][j], matched = result.matched[i][j];
      const error = Math.abs(ordinary.value-expected.value);
      const difference = Math.abs(matched.value-expected.value);
      const landing = j===frames.length-1;
      if (ordinary.active!==expected.active || matched.active!==expected.active ||
          !(difference<0.001 && error<0.001)) {
        // Retain the first divergence plus the final commit for each stroke.
        failures[stroke.name] ??= {ms:frames[j],ordinary,matched,expected,
          landed:result.defaults[i].at(-1).value};
      }
      if (landing) maxLanding = Math.max(maxLanding,error);
      maxDefault = Math.max(maxDefault,error);
      maxMatched = Math.max(maxMatched,difference);
    }
    report.engines[engine.name()] = {version:browser.version(),maxDefault,maxMatched,maxLanding,
      interruptions:result.interrupted.length,customLanding:result.custom.at(-1).value,failures};
  } finally {await browser.close();}
}
console.log(JSON.stringify(report,null,2));
for (const [engine,result] of Object.entries(report.engines))
  assert.deepEqual(result.failures,{},engine+" slider release mismatch");
