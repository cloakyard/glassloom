// Run with two independently built Web packages. Hash whole composited frames
// separately from timed draws so readback and instrumentation cannot bias them.
import assert from "node:assert/strict";
import {readdir, readFile, writeFile} from "node:fs/promises";
import {resolve, join} from "node:path";
import {launch, installAdapterProbe, verifyAdapter} from "../../../site/scripts/inspect/adapter.mjs";

const [before, after, out] = process.argv.slice(2);
assert(before && after && out, "Pass before and after build roots and an output JSON path");

async function setup(shader) {
  if (!crossOriginIsolated) throw Error("Need a high-resolution clock");
  const {openGlassRenderer} = await import("/glass.mjs");
  const errors = [], canvas = document.querySelector("canvas");
  const {renderer, reason} = await openGlassRenderer(canvas, shader, e => errors.push(String(e)));
  if (!renderer) throw Error(String(reason));
  const device = canvas.getContext("webgpu").getConfiguration().device;
  device.addEventListener("uncapturederror", e => errors.push(e.error.message));
  const image = new Image();
  image.src = "/brick.png";
  await image.decode();
  const src = document.createElement("canvas"), paint = src.getContext("2d");
  const target = document.createElement("canvas"), read = target.getContext("2d",{willReadFrequently:true});
  window.series = async ({scale,width,height,count,verify}) => {
    const w = target.width = src.width = scale*width, h = target.height = src.height = scale*height;
    const left = width/2 - 105;
    const toolbar = {x:12,y:16,width:width-24,height:48,radius:24,strength:.5,scale};
    const dock = {x:left,y:height-70,width:210,height:50,radius:25,strength:.5,scale};
    const layers = [toolbar, dock];
    const frames = [];
    for (let i=0; i<count+10; i++) {
      const offset = i%37;
      paint.drawImage(image,-offset,-offset*2,w+48,h+96);
      // The dock moves as the artwork pans. Neither layer has a cache key.
      dock.x = left + 6*Math.sin(i*.23);
      const start = performance.now();
      renderer.draw(src,layers);
      if (verify && i >= 10) read.drawImage(canvas,0,0);
      await device.queue.onSubmittedWorkDone();
      if (i < 10) continue;
      if (!verify) {
        frames.push(Math.round((performance.now()-start)*1000));
      } else {
        const pixels = read.getImageData(0,0,w,h).data;
        const hash = new Uint8Array(await crypto.subtle.digest("SHA-256",pixels));
        frames.push(Array.from(hash,b => b.toString(16).padStart(2,"0")).join(""));
      }
    }
    if (errors.length) throw Error(errors.join(", "));
    return frames;
  };
}

async function load(browser, root) {
  const modules = (await readdir(root)).filter(name => /^glassloom-[a-f0-9]{16}$/.test(name));
  assert.equal(modules.length,1);
  const dir = resolve(root,modules[0]);
  const files = await readdir(dir);
  const shader = await readFile(join(dir, files.find(f=>f.endsWith(".wgsl"))),"utf8");
  const page = await browser.newPage({viewport:{width:640,height:480}});
  await installAdapterProbe(page,"hardware");
  await page.route("**/*", route => {
    const file = new URL(route.request().url()).pathname.slice(1);
    if (!file) return route.fulfill({contentType:"text/html",
      headers:{"Cross-Origin-Opener-Policy":"same-origin","Cross-Origin-Embedder-Policy":"require-corp"},
      body:'<canvas id="glass"></canvas>'});
    if (file === "brick.png") return route.fulfill({path:"reference/groups/brick.png",contentType:"image/png"});
    if (!files.includes(file) || !file.endsWith(".mjs")) return route.abort();
    return route.fulfill({path:join(dir,file),contentType:"text/javascript"});
  });
  await page.goto("http://127.0.0.1/");
  await page.evaluate(setup,shader);
  return {page,version:modules[0],adapter:await verifyAdapter(page,"hardware")};
}

const browser = await launch("hardware");
try {
  const a = await load(browser,before), b = await load(browser,after);
  assert.deepEqual(a.adapter,b.adapter);
  const result = {before:a.version, after:b.version, adapter:a.adapter, chromium:browser.version(), series:[]};
  for (const [width,height,scale] of [[390,740,1],[390,740,1.5],[390,740,2],[1024,768,2],[1920,1080,2]]) {
    const scene = {width,height,scale};
    const run = (build,verify) => build.page.evaluate(params => window.series(params),
      {...scene, verify, count:verify?8:40});
    const hashes = await run(a,true);
    assert.equal(new Set(hashes).size,hashes.length);
    assert.deepEqual(await run(b,true),hashes);
    const samples = {before:[],after:[]};
    for (let round=0; round<4; round++) {
      for (const build of round%2 ? [b,a] : [a,b]) {
        samples[build===a?"before":"after"].push(...await run(build,false));
      }
    }
    const stats = values => {
      const sorted = values.toSorted((x,y)=>x-y);
      const mid = sorted.length/2;
      return {median_us:(sorted[mid-1]+sorted[mid])/2,p95_us:sorted[Math.ceil(.95*sorted.length)-1]};
    };
    const summary = {before:stats(samples.before),after:stats(samples.after)};
    console.log(width,height,scale,JSON.stringify(summary));
    result.series.push({...scene,hashes,samples,summary});
  }
  await writeFile(out, JSON.stringify(result,null,2)+"\n");
} finally {
  await browser.close();
}
