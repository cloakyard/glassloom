// The display stream and Playwright use different monotonic clocks. Bracket
// both ends of each run and keep the shortest round trip at each end.
import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {randomUUID} from "node:crypto";
import {once} from "node:events";
import {createInterface} from "node:readline";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const now = () => Number(process.hrtime.bigint()) / 1e6;
const round = value => Number(value.toFixed(3));

export async function displayFader(page,url,backend,recorder) {
  const solid = backend === "Solid";
  if (solid) await page.addInitScript(disableGlassAPIs);
  if (backend === "WebGL 2") await page.addInitScript(() => Object.defineProperty(navigator,"gpu",{value:undefined}));
  await page.goto(url+"?glass");
  const slider = page.getByRole("slider",{name:"Glass strength"});
  await slider.waitFor();
  await page.waitForFunction(prefix=>document.querySelector("p[role=status]").textContent.startsWith(prefix),
    solid ? "Opaque ·" : backend+" ·");
  const title = "GlassloomFader-"+randomUUID();
  await page.evaluate(title=>{document.title=title;},title);
  await slider.press("Home");
  const clear = await slider.inputValue()==="0" ? "Home" : "End";
  if (clear!=="Home") await slider.press(clear);
  assert.equal(await slider.inputValue(),"0");
  assert.deepEqual(await page.evaluate(()=>[innerWidth,innerHeight,devicePixelRatio]),[720,480,2]);
  await page.waitForTimeout(400);
  const child = spawn(recorder,[title],{stdio:["pipe","pipe","inherit"],timeout:30000});
  const exit = once(child,"exit");
  const lines = createInterface({input:child.stdout})[Symbol.asyncIterator]();
  async function read() {
    const {done,value} = await lines.next();
    assert(!done,"Display helper exited before finishing the run");
    return value;
  }
  async function sync() {
    const samples = [];
    for (let i=0;i<16;i++) {
      const start = now();
      child.stdin.write("clock\n");
      const native = Number(await read()), end = now();
      samples.push({offset:native-(start+end)/2,rtt:end-start});
    }
    return samples.sort((a,b)=>a.rtt-b.rtt)[0];
  }
  try {
    assert.equal(await read(),"ready");
    await page.waitForTimeout(250);
    const first = await sync(), presses = [];
    for (let i=0;i<24;i++) {
      const key = i%2===1 ? clear : clear==="Home" ? "End" : "Home";
      presses.push(now());
      await page.keyboard.press(key);
      assert.equal(await slider.getAttribute("aria-valuetext"),i%2 ? "0% Clear" : "100% Frosted");
      await page.waitForTimeout(140);
    }
    const last = await sync();
    child.stdin.end("stop\n");
    const frames = JSON.parse(await read());
    assert.equal((await exit)[0],0);
    const zero = presses[0], offset = (first.offset+last.offset)/2;
    assert.equal(await page.locator("#lens").isHidden(),solid);
    return {backend,clear,clockBoundMs:round((Math.abs(first.offset-last.offset)+Math.max(first.rtt,last.rtt))/2),
      presses:presses.map(x=>round(x-zero)),
      frames:frames.map(([time,track,material])=>[round(time-offset-zero),round(track),round(material)])};
  } finally { child.kill(); }
}

// Decode the browser track and the material independently. Every key must
// show the requested endpoint, without a later reversal before the next key.
// Keep queue completion, DOM value and the filtered display stream separate.
export function gradeFader({backend,clear,clockBoundMs,presses,frames}) {
  assert(["Home","End"].includes(clear));
  assert(Number.isFinite(clockBoundMs) && clockBoundMs>=0 && clockBoundMs<=1,"Clock alignment exceeded 1 ms");
  const solid = backend==="Solid";
  assert(["WebGPU","WebGL 2","Solid"].includes(backend));
  assert.equal(presses.length,24);
  assert.equal(presses[0],0);
  assert(presses.every((t,i)=>Number.isFinite(t) && (!i || t>presses[i-1]+120)));
  assert(frames.length>presses.length && frames[0][0]<0);
  const track = v=>v<100 ? 1 : v>190 ? 0 : -1;
  const face = v=>v>190 && v<225 ? 1 : v>135 && v<175 ? 0 : -1;
  const rail = [], glass = [];
  let i = -1;
  for (const [t,thumb,patch] of frames) {
    assert([t,thumb,patch].every(Number.isFinite));
    assert(thumb>=0 && thumb<=255 && patch>=0 && patch<=255);
    while (i+1<presses.length && t>=presses[i+1]) i++;
    function observe(value,delays) {
      assert(value!==-1,"Unrecognized pixel");
      if (i<0) return assert.equal(value,0,"Missing Clear baseline");
      if (value===1-i%2) {
        if (delays.length===i) delays.push(round(t-presses[i]));
      } else assert.equal(delays.length,i,"Reversed after reaching endpoint");
    }
    observe(track(thumb),rail);
    if (solid) assert(patch>=250,"Opaque material changed");
    else observe(face(patch),glass);
  }
  assert(frames.every(([t],j)=>!j || t>frames[j-1][0]),"Unordered display stream");
  assert.equal(rail.length,24,"Missing slider update");
  if (!solid) assert.equal(glass.length,24,"Missing glass update");
  function stats(data) {
    const times = data.toSorted((a,b)=>a-b);
    return {median:times[11],p95:times[22],max:times[23]};
  }
  return {rail:stats(rail),...(!solid && {glass:stats(glass),sameFrame:rail.filter((t,i)=>t===glass[i]).length})};
}
