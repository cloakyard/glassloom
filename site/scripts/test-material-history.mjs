// Compare two plates through the same sRGB probes used in adaptive_material.rs.
// This exercises real browser canvas reads without requiring a GPU adapter.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFile} from "node:fs/promises";
import {resolve} from "node:path";
import {chromium, firefox, webkit} from "playwright";

const [folder] = process.argv.slice(2).filter(arg => arg !== "--before");
const before = process.argv.includes("--before");
const source = await readFile(folder ? resolve(folder,"luminance.mjs") :
  new URL("../../ports/web/luminance.mjs",import.meta.url),"utf8");

async function replay() {
  const {trackMaterial,watchMaterial,setAdaptiveMaterial} = await import("/luminance.mjs");
  const calls = [0,0,0];
  const scope = new AbortController();
  const other = document.querySelector("iframe").contentDocument;
  const main = watchMaterial(document,()=>calls[0]++,scope.signal);
  const nested = watchMaterial(other,()=>calls[1]++,scope.signal);
  const disposed = new AbortController();
  disposed.abort();
  watchMaterial(document,()=>calls[2]++,disposed.signal);
  const policies = [[main.enabled,nested.enabled]];
  setAdaptiveMaterial(true);
  setAdaptiveMaterial(true);
  policies.push([main.enabled,nested.enabled]);
  setAdaptiveMaterial(true,other);
  setAdaptiveMaterial(false);
  policies.push([main.enabled,nested.enabled]);
  scope.abort();
  setAdaptiveMaterial(false,other);
  setAdaptiveMaterial(true);
  policies.push([main.enabled,nested.enabled]);

  const art = document.querySelector("canvas");
  const ctx = art.getContext("2d");
  const targets = Array.from(document.querySelectorAll("button"));
  const [first,second] = targets;
  const getImageData = CanvasRenderingContext2D.prototype.getImageData;
  let samples = 0;
  CanvasRenderingContext2D.prototype.getImageData = function(...args) {
    samples++;
    return getImageData.apply(this,args);
  };
  const tracker = trackMaterial(art);
  const frame = {left:0,top:0,width:64,height:64,right:64,bottom:64};
  const bounds = [{...frame,width:32,right:32},{...frame,width:32,left:32}];
  const tones = () => targets.map(el=>el.getAttribute("data-gl-tone"));
  const paint = colors => {
    for (const [i,color] of colors.entries()) {
      ctx.fillStyle = color;
      ctx.fillRect(32*i,0,32,64);
    }
  };
  let key, checks = 0;
  function check(colors,expected,boundsOrder = bounds) {
    if (colors) {
      paint(colors);
      key = {};
    }
    tracker.begin();
    for (const [i,target] of targets.entries()) {
      const dark = tracker.resolve(target,boundsOrder[i],frame,key,false);
      const value = dark ? "dark" : "light";
      if (value !== expected[i] || value !== target.dataset.glTone || tracker.dark(target,!dark) !== dark)
        throw new Error(JSON.stringify({colors,expected,actual:tones(),value,i}));
      checks++;
    }
    if (!tracker.finish()) throw new Error("Missing managed plates");
  }
  const initial = ["#575a5b","#565b54"];
  const retain = ["#5a5b54","#545a58"];
  const cross = ["#565c56","#555a55"];
  const normal = ["dark","light"], reversed = ["light","dark"];
  check(initial,normal);
  for (let n=0;n<32;n++) {
    check(retain,normal);
    check(cross,reversed);
    check(initial,reversed);
    check(cross.toReversed(),normal);
  }
  tracker.begin();
  tracker.finish();
  const restored = tones();
  check(initial.toReversed(),reversed);
  const sweeps = {samples,checks,restored};

  check(["#0000ff","#ff0000"],normal);
  const prior = samples;
  // The outer plate has the opposite tone. The slot paints on the inner
  // plate, including text inside the slotted component's own shadow root.
  const host = first.appendChild(document.createElement("span"));
  host.attachShadow({mode:"open"}).append(second);
  second.append(document.createElement("slot"));
  const slotted = host.appendChild(document.createElement("span"));
  const inner = slotted.attachShadow({mode:"closed"}).appendChild(document.createElement("span"));
  const box = {x:24,y:24,width:16,height:12};
  let wrongPreviews = 0;
  for (let n=0;n<120;n++) {
    const dark = n%2===0;
    check(null,dark ? reversed : normal,dark ? bounds.toReversed() : bounds);
    for (const label of [slotted,inner]) {
      const ink = tracker.preview(label,box,64,64);
      if (ink?.color!==(dark?"white":"black") || ink.face!==(dark?"dark":"light")) wrongPreviews++;
    }
  }
  slotted.dataset.glTone = "host";
  if (tracker.preview(inner,box,64,64)) throw Error("Preview crossed a host-owned tone");
  const extraReads = samples-prior;
  // Keep the lifted selection in the frame, but stop resolving its plate.
  // A stale source tone here disagrees with the later present() callback.
  tracker.begin();
  const atDraw = tracker.dark(first,false);
  tracker.resolve(second,bounds[1],frame,key,true);
  tracker.finish();
  const atPresent = tracker.dark(first,false);
  const hidden = tones();
  check(["#000","#fff"],normal);
  first.setAttribute("data-gl-tone","changed-by-host");
  tracker.clear();
  return {calls,policies,sweeps,extraReads,wrongPreviews,atDraw,atPresent,hidden,cleared:tones(),samples,checks};
}

const report = {os:process.platform==="darwin" ?
  execFileSync("sw_vers",["-buildVersion"],{encoding:"utf8"}).trim() : process.platform, before, engines:{}};
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const results = report.engines[engine.name()] = {version:browser.version()};
    for (const colorScheme of ["light","dark"]) {
      const page = await browser.newPage({colorScheme});
      const errors = [];
      page.on("pageerror",error=>errors.push(error.message));
      await page.route("https://material.test/**",route=>route.fulfill(
        route.request().url().endsWith(".mjs") ? {body:source,contentType:"text/javascript"} :
        {body:'<!doctype html><canvas width="64" height="64"></canvas><button data-gl-tone="host">One</button><button>Two</button><iframe></iframe>',
          contentType:"text/html"}));
      await page.goto("https://material.test/");
      const result = results[colorScheme] = await page.evaluate(replay);
      assert.deepEqual(result,{
        calls:[2,1,before ? 3 : 0],
        policies:[[false,false],[true,false],[false,true],[true,false]],
        sweeps:{samples:130,checks:260,restored:["host",null]},
        extraReads:0, wrongPreviews:before?240:0, atDraw:before, atPresent:false, hidden:["host","light"],
        cleared:["changed-by-host",null],samples:132,checks:504,
      });
      assert.deepEqual(errors,[]);
      await page.close();
    }
  } finally { await browser.close(); }
}
console.log(JSON.stringify(report,null,2));
