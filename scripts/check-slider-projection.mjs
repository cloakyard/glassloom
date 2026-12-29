// Replay delivered contacts through the GPUI slider's real pickup and release
// code and through mounted browser ranges on an identical, virtual clock.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp, readFile, rm} from "node:fs/promises";
import {createRequire} from "node:module";
import {fileURLToPath} from "node:url";
import {tmpdir} from "node:os";
import {join, resolve} from "node:path";

const web = resolve(process.argv[2] ?? "ports/web");
const simulator = process.argv[2]==="--simulator";
const compare = !simulator && process.argv.at(-1)==="--webkit-traces";
const probe = simulator ? process.argv[4] : (process.argv[3]==="--webkit-traces" ? undefined : process.argv[3]);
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
  ["fast-lift",157,[10,0],[30,24],[50,40],[70,56],[70,56]],
  ["fast-high",252,[10,0],[30,24],[100,160],[130,180],[130,180]],
  ["fast-low",0,[10,0],[30,-24],[90,-42],[100,-56],[100,-56]],
  ["fast-reverse",37,[10,0],[30,24],[50,42],[60,32],[60,32]],
  ["fast-reverse-grip",37.36,[10,0],[30,24],[50,20],[60,10],[60,10]],
  ["long-jump",197,[10,0],[30,24],[90,40],[103,96],[103,96]],
  ["long-return",41,[10,0],[30,24],[90,98],[103,36],[103,36]],
  ["return-from-zero",69,[10,0],[30,-24],[90,-80],[103,-52],[103,-52]],
  ["back-to-grip",63,[10,0],[30,24],[90,40],[103,0],[103,0]],
].map(([name, target, ...points])=>({name,target,points:points.map(([ms,x])=>[ms,63+x])}));

// A wide grip can absorb only the next nearby outward move. Each row gives
// the expected change at rest, the crossing and everything through lift.
for (const sign of [-1,1]) for (const [name,change,...tail] of [
  ["reverse",7.5,[30,12.5],[40,11],[50,18],[70,20],[80,20]],
  ["lift",3.5,[30,12.5],[44,16]],
  ["jump",61.5,[30,10.5],[40,21.5],[55,24],[70,24]],
  ["fast-lift",61.5,[30,10.5],[40,21.5],[55,24],[55,24]],
  ["hold",7.5,[30,12.5],[40,12.5],[50,18],[70,20],[80,20]],
  ["duplicate",2,[30,12.5],[30,12.5],[50,18],[70,20],[80,20]],
  ["boundary",2,[30,10],[40,20],[55,22],[70,22]],
  ["stale",7.5,[30,12.5],[29,18],[70,20],[80,20]],
]) {
  strokes.push({name:"wide-"+name+(sign>0 ? "-right" : "-left"),target:63+change*sign,wide:true,
    points:[[10,0],[20,9],...tail].map(([ms,x])=>[ms,63+sign*x])});
}

// XCTest exercises a centered 252-point rail in each device's own viewport.
// Reflect RTL coordinates before replay. The Rust probe uses logical LTR.
function touchStrokes(saved) {
  const [width,height,scale] = saved.viewport;
  assert([width,height,scale].every(n=>Number.isFinite(n) && n>0));
  assert.equal(saved.drags.length,4);
  return saved.drags.map(({events,dir,lateInput,left,width:rail,values,commits,final,cancels},i)=>{
    assert.equal(dir,i%2 ? "rtl" : "ltr");
    assert.equal(lateInput,i<2 ? "precise" : "settle");
    assert.equal(rail,252);
    assert.equal(left,(width-rail)/2);
    assert.equal(cancels,0);
    assert.deepEqual(commits,[final]);
    assert.equal(values.at(-1),final);
    assert(values.every(v=>Number.isFinite(v) && v>=0 && v<=rail));
    assert(events.length>=4);
    const points = events.map(([type,ms,x,pointer,trusted],j)=>{
      assert.equal(type,j===0 ? "pointerdown" : j===events.length-1 ? "pointerup" : "pointermove");
      assert.equal(pointer,"touch");
      assert.equal(trusted,true);
      assert(Number.isFinite(ms) && ms>0 && (!j || ms>=events[j-1][1]));
      assert(Number.isFinite(x) && x>=left && x<=left+rail);
      return [ms,dir==="rtl" ? left+rail-x : x-left];
    });
    assert(Math.abs(points[0][1]-63)<1 && Math.abs(points.at(-1)[1]-189)<1);
    assert(points.at(-1)[0]-points.at(-2)[0]>=400,"missing hold before lift");
    return {name:dir+"-"+lateInput,points,width,height,dir,lateInput,values,target:final};
  });
}

async function native(touch,touches) {
  const series = [...strokes,...touch];
  const temp = await mkdtemp(join(tmpdir(),"glassloom-projection-"));
  try {
    // The package job shares its compiled probe with the recorded cadence replay.
    const bin = probe ?? join(temp, process.platform==="win32" ? "probe.exe" : "probe");
    if (!probe) execFileSync("rustc", ["--edition=2024","-Adead_code",
      fileURLToPath(new URL("./compare-slider-scrubbing.rs",import.meta.url)),"-o",bin]);
    const input = series.flatMap(({points,wide,width=wide ? 768 : 252,height=wide ? 1024 : 500})=>{
      const centered = points.flatMap(([ms,x])=>[ms,x+(width-252)/2]);
      return frames.map(ms=>[1,width,height,ms,450,...centered].join(" "));
    }).join("\n");
    const rows = execFileSync(bin,[],{input,encoding:"utf8"}).trim().split(/\r?\n/);
    assert.equal(rows.length,2*series.length*frames.length);
    // The existing probe emits absolute tracking first and grip-relative second.
    return series.map(({name,target,values},i)=>frames.map((_,j)=>{
      const row = rows[(i*frames.length+j)*2+1].split(" ");
      assert.equal(row[0],"true",name);
      const [value,active,landing,settled] = row.slice(-4);
      // Simulator samples include subpixel input that GPUI stores in f32.
      assert(Math.abs(+landing*252-target)<(values ? .001 : 1e-6),name+" landing "+landing*252);
      if (values && !j) {
        // The probe also emits the binding just before each delivered
        // event and on lift. An unchanged value emits no input event.
        let previous = 63, maxError = 0, changes = 0;
        for (const token of row.slice(1,-4)) {
          const point = +token*252;
          if (point!==previous) maxError = Math.max(maxError,Math.abs(point-values[changes++]));
          previous = point;
        }
        assert(changes>0 && maxError<.001,name+" drag "+maxError);
        assert(changes<values.length,name+" missing release");
        touches.push({name,changes,maxError,landingError:Math.abs(+landing*252-target)});
      }
      assert.equal(settled,"false",name);
      assert(["true","false"].includes(active),name);
      return {value:+value*252,active:active==="true"};
    }));
  } finally { await rm(temp,{recursive:true,force:true}); }
}

// Retain the scenario identities when grading a saved trace. A duplicated
// case must not stand in for a missing direction, delay or interruption.
const grips = [], delays = [];
for (const sign of [-1,1]) for (const ms of [50,100,449]) {
  const index = strokes.findIndex(s=>s.name==="wide-jump-"+(sign<0 ? "right" : "left"));
  for (const end of ["pointerup","pointercancel","lostpointercapture"])
    grips.push({index,ms,sign,end});
}
for (const [index,stroke] of strokes.entries()) {
  const [move,up] = stroke.points.slice(-2);
  if (move[1]!==up[1] || up[0]<move[0] || up[0]-move[0]>1) continue;
  for (const dir of ["ltr","rtl"]) for (const moves of [1,2]) {
    for (const options of [{lateInput:"settle"},{lateInput:"precise"},{lateInput:"settle",maxTravel:3},
                           {lateInput:"settle",projection:5}])
      delays.push({index,options,dir,moves});
  }
}
const plan = {strokes,frames,grips,delays};
async function replay({strokes,frames,grips,delays,touch}) {
  const {mountTouchSlider} = await import("/slider.mjs");
  const pending = new Map();
  let time = 0, token = 0;
  Object.defineProperty(performance,"now",{value:()=>time});
  window.requestAnimationFrame = f=>{pending.set(++token,f);return token;};
  window.cancelAnimationFrame = id=>pending.delete(id);
  const editFailures = [];
  function run({name,points,wide,dir},options,{interrupt,regrip,stall}={}) {
    time = 0;
    document.body.innerHTML = '<input type="range" min="0" max="252" step="any" value="63" style="display:block;width:252px;height:44px;margin:0 auto;padding:0;border:0">';
    const field = document.querySelector("input");
    field.dir = stall?.dir ?? dir ?? "ltr";
    const box = field.getBoundingClientRect();
    if (box.width!==252) throw Error("Unexpected slider length");
    const changes = [];
    const previews = [];
    if (stall || dir) field.oninput = ()=>previews.push(field.valueAsNumber);
    let cancels = 0, returns = 0;
    field.onchange = ()=>changes.push(field.valueAsNumber);
    const control = mountTouchSlider(field,{inset:0,gripRadius:10,touchThreshold:wide || dir ? "delivered" : 10,
      touchMomentum:{sampling:"delivered",...options},onCancel:()=>cancels++,onReturn:()=>returns++});
    function send(type,[ms,x]) {
      time = Math.max(time,ms);
      const event = new PointerEvent(type,{pointerType:"touch",pointerId:1,isPrimary:true,
        buttons:type==="pointerup" ? 0 : 1,bubbles:true,cancelable:true,
        clientX:box.left+(field.dir==="rtl" ? 252-x : x),clientY:box.top+22});
      Object.defineProperty(event,"timeStamp",{value:ms});
      field.dispatchEvent(event);
    }
    send("pointerdown",points[0]);
    let before;
    for (let i=1;i<points.length-1;i++) {
      if (stall && i===points.length-1-stall.moves) {
        // Delay delivery only. Preserve the contact clock and interval speed.
        before = field.valueAsNumber;
        previews.length = 0;
        time = points.at(-1)[0]+600;
      }
      send("pointermove",points[i]);
    }
    if (interrupt) send(interrupt,points.at(-1));
    send("pointerup",points.at(-1));
    const begin = time;
    function tick(elapsed) {
      time = begin+elapsed;
      const callbacks = [...pending.values()];
      pending.clear();
      for(const f of callbacks) f(time);
      return {value:field.valueAsNumber,active:pending.size>0};
    }
    if (regrip) {
      const {ms,sign,end} = regrip;
      const first = tick(ms);
      const queued = [...pending.values()];
      const x = Math.round(first.value);
      send("pointerdown",[time+1,x]);
      // Reverse during the next pickup. A callback already dequeued on
      // the previous flight must never replace the second drag's value.
      for (const dx of [9,12.5,11,18,20]) send("pointermove",[time+10,x+sign*dx]);
      const preview = field.valueAsNumber;
      for (const f of queued) f(time);
      const retained = field.valueAsNumber;
      send(end,[time+10,x+sign*20]);
      if (end!=="pointerup") send("pointerup",[time+10,x+sign*20]);
      const settled = tick(ms+600);
      control.destroy();
      return {...regrip,first,preview,retained,settled,changes,cancels};
    }
    const drag = dir ? previews.slice() : null;
    const samples = frames.map(tick);
    if (stall) {
      control.destroy();
      return {before,previews,changes,cancels,returns,samples};
    }
    const returned = name==="back-to-grip";
    if (changes.length!==Number(!interrupt && !returned) || returns!==Number(returned) ||
        cancels!==Number(!!interrupt) || pending.size)
      editFailures.push({name,options,changes,cancels,returns,interrupt,pending:pending.size});
    control.destroy();
    return dir ? {drag,samples} : samples;
  }
  if (touch) return {samples:touch.map(s=>run(s,{lateInput:s.lateInput})),editFailures};
  const regrips = grips.map(grip=>run(strokes[grip.index],{},{regrip:grip}));
  const stalled = delays.map(({index,options,dir,moves})=>{
    const stroke = strokes[index], stall = {dir,moves};
    // Custom throws compare with their unstalled browser run. Stock
    // configurations compare with the independently compiled Rust probe.
    const custom = options.maxTravel!=null || options.projection!=null;
    const live = custom ? run(stroke,options).at(-1).value : undefined;
    return {index,options,live,...stall,...run(stroke,options,{stall})};
  });
  return {
    regrips,editFailures,stalled,
    defaults:strokes.map(s=>run(s,{})),
    matched:strokes.map(s=>run(s,{response:350})),
    override:run(strokes[0],{response:360}),
    scaled:run(strokes[0],{duration:300}),
    explicit:run(strokes[0],{duration:300,response:240}),
    interrupted:["pointercancel","lostpointercapture"].map(interrupt=>run(strokes[0],{},{interrupt})),
    custom:run(strokes[0],{projection:40,maxTravel:3}),
  };
}

// Use exactly the desktop strokes and virtual clock in a separate WebKit
// frame. The parent keeps the real browser clock for XCTest input.
if (process.argv[2]==="--fixture") {
  await new Promise(resolve=>process.stdout.write(`<!doctype html><body style="margin:0"><script type="module">
    try {
      const result = await (${replay.toString()})(${JSON.stringify(plan)});
      parent.postMessage({result,viewport:[innerWidth,innerHeight]},location.origin);
    } catch (error) { parent.postMessage({error:String(error)},location.origin); }
  </script></body>`,resolve));
  process.exit(0);
}

const report = {frames,strokes:strokes.map(({name,target})=>({name,target})),engines:{}};
const saved = simulator ? JSON.parse(await readFile(process.argv[3],"utf8")).records : undefined;
const batches = [];
if (compare) {
  for (const trial of ["","repeat/"]) for (const model of ["iPhone-17","iPad-A16"]) {
    const path = new URL("../evidence/verification/slider-response/webkit/"+trial+model+".json",import.meta.url);
    const {records} = JSON.parse(await readFile(path,"utf8"));
    batches.push({viewport:records.viewport,touch:touchStrokes(records)});
  }
}
if (simulator || compare) report.touches = [];
const reference = await native(simulator ? touchStrokes(saved) : batches.flatMap(b=>b.touch),report.touches);

function grade(result,version) {
  assert.equal(result.defaults.length,strokes.length);
  assert.equal(result.matched.length,strokes.length);
  assert.equal(result.interrupted.length,2);
  assert.equal(result.regrips.length,18);
  assert.equal(result.stalled.length,208);
  assert.deepEqual(result.regrips.map(({index,ms,sign,end})=>({index,ms,sign,end})),grips);
  assert.deepEqual(result.stalled.map(({index,options,dir,moves})=>({index,options,dir,moves})),delays);
  for (const samples of [...result.defaults,...result.matched,...result.interrupted,
        result.custom,result.override,result.scaled,result.explicit])
    assert.equal(samples.length,frames.length);
  for (const samples of result.interrupted)
    for(const frame of samples) assert.deepEqual(frame,{value:63,active:false});
  const regripFailures = [];
  for (const grip of result.regrips) {
    const {index,ms,sign,end,first,preview,retained,settled,changes,cancels} = grip;
    const from = reference[index][frames.indexOf(ms)];
    const commit = end==="pointerup";
    const caught = first.active && from.active && Math.abs(first.value-from.value)<.001;
    const moved = Math.abs(preview-first.value-sign*7.5)<.001 && retained===preview;
    const ended = changes.length===(commit ? 2 : 1) && changes[0]===first.value &&
      (!commit || changes[1]===preview) && cancels===Number(!commit) &&
      settled.value===(commit ? preview : first.value) && !settled.active;
    if (!caught || !moved || !ended) regripFailures.push({ms,sign,end,caught,moved,ended});
  }
  const stalledFailures = [];
  let worstStall = 0;
  for (const {index,options,live,dir,moves,before,previews,changes,cancels,returns,samples} of result.stalled) {
    assert.equal(samples.length,frames.length);
    assert.equal(Number.isFinite(live),options.maxTravel!=null || options.projection!=null);
    const settle = options.lateInput==="settle";
    const target = live ?? reference[index].at(settle ? -1 : 0).value;
    const error = Math.abs(samples[0].value-target);
    worstStall = Math.max(worstStall,error);
    const previewed = settle && (previews.length!==Number(before!==samples[0].value) ||
      previews.some(value=>value!==samples[0].value));
    const returned = strokes[index].name==="back-to-grip";
    if (!(error<.001) || samples.some(s=>s.active || s.value!==samples[0].value) ||
        previewed || changes.length!==Number(!returned) || (!returned && changes[0]!==samples[0].value) ||
        cancels || returns!==Number(returned))
      stalledFailures.push({name:strokes[index].name,dir,moves,options,target,
        actual:samples[0].value,previewed,commits:changes.length,cancels,returns});
  }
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
  return {version,maxDefault,maxMatched,maxLanding,
    interruptions:result.interrupted.length,editFailures:result.editFailures,
    regrips:result.regrips.length,regripFailures,
    stalled:result.stalled.length,worstStall,stalledFailures,
    customLanding:result.custom.at(-1).value,failures};
}

if (simulator) {
  assert.deepEqual(saved.virtual.viewport,[768,1024]);
  report.engines.WKWebView = grade(saved.virtual.result,saved.userAgent);
} else {
  const {chromium,firefox,webkit} = createRequire(new URL("../site/package.json", import.meta.url))("playwright");
  for (const engine of [chromium,firefox,webkit]) {
    const browser = await engine.launch();
    try {
      const page = await browser.newPage({viewport:{width:768,height:1024},hasTouch:true});
      const errors = [];
      page.on("pageerror",error=>errors.push(error.message));
      await page.route("https://projection.test/**",async route=>{
        const file = new URL(route.request().url()).pathname.slice(1);
        if (!file) return route.fulfill({contentType:"text/html",body:"<!doctype html><body style='margin:0'></body>"});
        if (!/^[a-z-]+\.mjs$/.test(file)) return route.abort();
        return route.fulfill({contentType:"text/javascript",body:await readFile(join(web,file))});
      });
      await page.goto("https://projection.test/");
      const result = await page.evaluate(replay,plan);
      assert.deepEqual(errors,[]);
      const score = report.engines[engine.name()] = grade(result,browser.version());
      if (compare) {
        // The new package receives the simulator's delivered positions,
        // including right-to-left subpixel moves, at the original width.
        let index = strokes.length, worst = 0, changes = 0;
        for (const {viewport:[width,height],touch} of batches) {
          await page.setViewportSize({width,height});
          await page.reload();
          const res = await page.evaluate(replay,{frames,touch});
          assert.deepEqual(res.editFailures,[]);
          assert.equal(res.samples.length,touch.length);
          for (const [n,{drag,samples}] of res.samples.entries()) {
            assert.equal(drag.length,report.touches[index-strokes.length].changes);
            for (const [i,value] of drag.entries())
              assert(Math.abs(value-touch[n].values[i])<.001,"mobile drag mismatch");
            changes += drag.length;
            assert.equal(samples.length,frames.length);
            const expected = reference[index++];
            for (const [i,{value,active}] of samples.entries()) {
              assert.equal(active,expected[i].active);
              worst = Math.max(worst,Math.abs(value-expected[i].value));
            }
          }
        }
        assert.deepEqual(errors,[]);
        score.mobile = {drags:index-strokes.length,changes,worst};
      }
    } finally {await browser.close();}
  }
}
console.log(JSON.stringify(report,null,2));
for (const [engine,result] of Object.entries(report.engines)) {
  if (compare) assert(result.mobile.worst<.001,engine+" mobile release mismatch");
  assert.deepEqual(result.failures,{},engine+" slider release mismatch");
  assert.deepEqual(result.editFailures,[],engine+" slider commit mismatch");
  assert.deepEqual(result.regripFailures,[],engine+" slider re-grip mismatch");
  assert.deepEqual(result.stalledFailures,[],engine+" slider stalled delivery mismatch");
}
