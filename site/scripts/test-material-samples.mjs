// Pair the same eleven sRGB points with the Rust history tests. Use the
// production canvas sampler and real host attributes in three browsers.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFile} from "node:fs/promises";
import {resolve} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const [folder] = process.argv.slice(2).filter(arg => arg !== "--before");
const before = process.argv.includes("--before");
const source = await readFile(folder ? resolve(folder,"luminance.mjs") :
  new URL("../../ports/web/luminance.mjs",import.meta.url),"utf8");

async function sample() {
  const {trackMaterial} = await import("/luminance.mjs");
  const art = document.querySelector("canvas"), ctx = art.getContext("2d");
  const [plate,neighbor] = document.querySelectorAll("button");
  const frame = {left:0,top:0,width:64,height:64,right:64,bottom:64};
  const left = {...frame,width:32,right:32}, right = {...frame,width:32,left:32};
  const points = [[9,10],[16,10],[22,10],[3,32],[9,32],[16,32],[22,32],[28,32],
    [9,53],[16,53],[22,53]];
  const tracker = trackMaterial(art);
  function draw(painting, fallback) {
    tracker.begin();
    const result = tracker.resolve(plate,left,frame,painting,fallback);
    const lens = tracker.dark(plate,fallback);
    const other = tracker.resolve(neighbor,right,frame,painting,!fallback);
    if (other || neighbor.dataset.glTone !== "light") throw Error("Neighbor lost its light history");
    if (!tracker.finish()) throw Error("Missing neighboring plate");
    return {result,lens,tone:plate.dataset.glTone};
  }
  function paint(color,other) {
    ctx.fillStyle = color;
    ctx.fillRect(0,0,32,64);
    ctx.fillStyle = other;
    ctx.fillRect(32,0,32,64);
  }
  let mixed = 0, missedFallbacks = 0, staleRecoveries = 0;
  for (const initialDark of [true,false]) {
    for (const alpha of [0,128,254]) for (const [x,y] of points) {
      paint(initialDark?"#000":"#fff","#fff");
      const initial = draw({},!initialDark);
      if (initial.result!==initialDark || initial.lens!==initialDark ||
          initial.tone!==(initialDark?"dark":"light")) throw Error("Opaque plate did not resolve");
      // The neighbor should stay light at #595959. A fresh plate at the
      // same luminance would start dark.
      paint(initialDark?"#000":"#fff","#595959");
      ctx.putImageData(new ImageData(new Uint8ClampedArray([255,0,0,alpha]),1,1),x,y);
      const stamp = {};
      for (const fallback of [!initialDark,initialDark]) {
        const invalid = draw(stamp,fallback);
        mixed++;
        if (invalid.result!==fallback || invalid.lens!==fallback || invalid.tone!=="host")
          missedFallbacks++;
      }
      // Inside the band, choose the opposite of the prior plate tone.
      paint(initialDark?"#565b54":"#595959","#595959");
      const recovered = draw({},initialDark);
      if (recovered.result===initialDark || recovered.lens===initialDark ||
          recovered.tone!==(initialDark?"light":"dark")) staleRecoveries++;
    }
  }
  tracker.clear();
  if (plate.dataset.glTone!=="host" || neighbor.hasAttribute("data-gl-tone"))
    throw Error("Lost host attributes");
  // Follow mountSurface's disposal path. No plate owns a tone, but an
  // unchanged painting should still need just one 64x64 sample grid.
  const proto = CanvasRenderingContext2D.prototype, getImageData = proto.getImageData;
  let reads = 0;
  proto.getImageData = function(...args) { reads++; return getImageData.apply(this,args); };
  let current;
  const key = {};
  ctx.clearRect(0,0,64,64);
  for (let n=0;n<120;n++) {
    current ??= trackMaterial(art);
    current.begin();
    const fallback = n%2===0;
    if (current.resolve(plate,left,frame,key,fallback)!==fallback ||
        plate.dataset.glTone!=="host" || current.dark(plate,fallback)!==fallback)
      throw Error("Missing host fallback");
    if (!current.finish()) { current.clear(); current = undefined; }
  }
  const transparentReads = reads;
  paint("#000","#fff");
  current ??= trackMaterial(art);
  current.begin();
  if (!current.resolve(plate,left,frame,{},false) || !current.finish())
    throw Error("Replacement painting did not recover");
  const recoveryReads = reads-transparentReads;
  current.begin();
  const stalePreview = !!current.preview(plate,{x:8,y:24,width:16,height:12},64,64);
  if (current.finish()) throw Error("Hidden plate retained");
  current.clear();
  proto.getImageData = getImageData;
  return {mixed,missedFallbacks,staleRecoveries,transparentReads,recoveryReads,stalePreview};
}

const report = {os:process.platform==="darwin" ?
  execFileSync("sw_vers",["-buildVersion"],{encoding:"utf8"}).trim() : process.platform, before, engines:{}};
for (const engine of [chromium, firefox, webkit]) {
  const browser = await engine.launch();
  try {
    const results = report.engines[engine.name()] = {version:browser.version()};
    for (const colorScheme of ["light","dark"]) {
      const page = await browser.newPage({colorScheme});
      await page.route("https://material.test/**",route=>route.fulfill(
        route.request().url().endsWith(".mjs") ? {body:source,contentType:"text/javascript"} :
        {body:'<!doctype html><canvas width="64" height="64"></canvas><button data-gl-tone="host">One</button><button>Two</button>',
          contentType:"text/html"}));
      await page.goto("https://material.test/");
      const result = results[colorScheme] = await page.evaluate(sample);
      assert.deepEqual(result,{mixed:132,missedFallbacks:before?132:0,staleRecoveries:before?66:0,
        transparentReads:before?120:1,recoveryReads:1,stalePreview:before});
      await page.close();
    }
  } finally { await browser.close(); }
}
console.log(JSON.stringify(report,null,2));
