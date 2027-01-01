// Replay the same geometry through the extracted package. White on black
// isolates coverage from tint. The second pass exercises real live optics.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdir, readFile, readdir, writeFile} from "node:fs/promises";
import {basename, join, resolve} from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import sharp from "sharp";
import {chromium, firefox, webkit} from "playwright";
import {checkConcentricWindow} from "./test-concentric-window.mjs";
import {tabKey} from "./tab-key.mjs";

const apple = process.argv.includes("--apple-gpu");
const [folder, output, fixture] = process.argv.slice(2).filter(v => v !== "--apple-gpu");
assert(folder && output, "Pass the extracted glassloom-HASH directory and an output directory");
const root = resolve(folder), files = new Set(await readdir(root));
const source = fixture || fileURLToPath(new URL("../../evidence/verification/glass-shape-masks", import.meta.url));
const {os, samples} = JSON.parse(await readFile(join(source, "samples.json")));
assert.equal(samples.length, 16);
assert.match(os, /Version 27\./);
// Reject conflicting shape modes before recording any GPU work. Verify
// clockwise packing without relying on one visually symmetric sample.
const {lensParameters} = await import(pathToFileURL(join(root,"glass.mjs")));
const lens = {x:0,y:0,width:120,height:96,scale:2};
const outline = radii => lensParameters({...lens,radii});
const readCorners = p => [20,25,26,27].map(i => p[i]);
assert.deepEqual(readCorners(outline([8,12,16,4])),[16,24,32,8]);
assert.deepEqual(readCorners(outline([64,4,50,3])),[128,8,100,6]);
assert.deepEqual(readCorners(outline([64,60,8,3])),[96,96,16,6]);
assert.deepEqual(readCorners(lensParameters({...lens,radius:12})),[0,0,0,0]);
for (const invalid of [{radii:[1,2,3]}, {radii:[NaN,0,0,0]}, {radii:[1,2,-1,3]},
    {ellipse:true,radius:24}, {ellipse:true,continuous:true}, {ellipse:true,group:{}},
    {ellipse:true,role:"slider",controlBevel:"track"}, {ellipse:true,standard:{thickness:"thin"}},
    {ellipse:true,radii:[2,4,6,8]}]) {
  assert.throws(() => lensParameters({...lens,...invalid}), RangeError);
}
await mkdir(output, {recursive:true});
const html = `<!doctype html><link rel="stylesheet" href="/layout.css">
<style>body{margin:0}main{position:relative;width:480px;height:160px;background:black}
canvas{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
button{appearance:none;position:absolute;border:none;padding:0;background:transparent}
@keyframes decorative{from{opacity:1}to{opacity:.9}}
section.decorative{animation:decorative 2s infinite alternate}
@media (prefers-reduced-motion:no-preference){section.moving{transition:border-radius .55s linear}}
section{position:absolute;left:320px;top:0;width:160px;height:160px}
canvas[hidden] ~ button,canvas[hidden] ~ section button{background:white}</style>
<main><canvas></canvas><canvas hidden></canvas>
<button class="gl-shape" data-shape="ellipse" aria-label="Ellipse"></button>
<button class="gl-shape" data-shape="uneven" aria-label="Uneven corners"></button>
<section class="gl-window"><div><button style="border-bottom-left-radius:3px" aria-label="Concentric"></button></div></section></main>`;

async function setup({backend, samples, scale}) {
  const {shapeLayer, mountSurface, createContainerShape, concentricLayer, loadShader} = await import("/index.mjs");
  const [art, canvas, ellipse, uneven, host] = document.querySelector("main").children;
  const concentric = host.querySelector("button"), options = {};
  const test = window.test = {frames:0, hits:[], strength:.5, shift:null};
  document.addEventListener("click", event => test.hits.push(event.target.getAttribute("aria-label") ?? "-"));
  function bounds(el, x, y, width, height) {
    Object.assign(el.style,{left:x+"px",top:y+"px",width:width+"px",height:height+"px"});
  }
  function set(i, zoom = 1) {
    // Keep the painted frames identical while scaling a face directly and
    // a concentric control through an ancestor, as during a press.
    uneven.style.scale = String(zoom);
    if (i === -1) {
      bounds(uneven,240-36/zoom,80-36/zoom,72/zoom,72/zoom);
      uneven.style.borderRadius=36/zoom+"px";
      test.continuous=false;
      return;
    }
    host.style.transformOrigin = "0 0";
    host.style.transform = zoom === 1 ? "" : "scale("+zoom+")";
    host.style.width = host.style.height = 160/zoom+"px";
    const {width:w,height:h,corners,continuous,margins,parent,minimum,rtl} = samples[i];
    bounds(ellipse,80-w/2,80-h/2,w,h);
    bounds(uneven,240-w/2/zoom,80-h/2/zoom,w/zoom,h/zoom);
    uneven.dir = rtl ? "rtl" : "ltr";
    const [topLeading,topTrailing,bottomTrailing,bottomLeading] = corners;
    const tile = {x:0,y:0,width:w,height:h};
    const shape = createContainerShape(tile,{topLeading,topTrailing,bottomTrailing,bottomLeading},
      {direction:uneven.dir,style:continuous?"continuous":"circular"});
    uneven.style.borderRadius = shape.radiiIn(tile).map(r => r/zoom+"px").join(" ");
    const [top,leading,bottom,trailing] = margins;
    host.style.borderRadius = parent/zoom+"px";
    host.dir = uneven.dir;
    options.minimum = minimum/zoom;
    const child = {x:(rtl ? trailing : leading),y:top,width:160-leading-trailing,height:160-top-bottom};
    bounds(concentric,child.x/zoom,child.y/zoom,child.width/zoom,child.height/zoom);
    test.continuous = continuous;
  }
  const finish = () => test.shift === null ? {strength:test.strength, brightness:1, rim:0, highlight:0, halo:0} : {strength:test.strength};
  // Logical radii must be resolved afresh after a direction change.
  const sample = shapeLayer(uneven);
  const boundsForProbe = {width:120,height:96};
  uneven.style.setProperty("--gl-top-leading","24px");
  for (const dir of ["ltr","rtl"]) {
    uneven.dir = dir;
    const values = sample.material(boundsForProbe,scale,false).radii;
    if (values[dir === "rtl" ? 1 : 0] !== 24) throw new Error("Missing logical corner");
  }
  uneven.style.removeProperty("--gl-top-leading");
  const layers = [shapeLayer(ellipse,finish), shapeLayer(uneven,() => ({...finish(),continuous:test.continuous})),
    concentricLayer(concentric,finish,options)];
  for (const minimum of [-1,Infinity,NaN,"12px"]) {
    let rejected = false;
    try { concentricLayer(concentric, finish, {minimum}); }
    catch(error) { rejected = error instanceof RangeError; }
    if (!rejected) throw new Error("Expected an invalid corner minimum to fail");
  }
  test.replace = minimum => test.surface.setLayout({layers:[concentricLayer(concentric, finish, {minimum})]});
  set(0);
  test.surface = mountSurface({art,canvas,layers,shader:loadShader,preferStandalone:true,pixelRatio:scale,
    webgpu:backend==="WebGPU",webgl:backend==="WebGL 2",opaque:()=>backend==="Opaque",
    onState(state) { test.state = state; test.frames++; test.sample?.(); },
    paintBackdrop(el) {
      const ctx = el.getContext("2d");
      ctx.fillStyle = "black";
      ctx.fillRect(0,0,el.width,el.height);
      if (test.shift !== null) {
        for(let x=-32;x<480;x+=32) {
          ctx.fillStyle = "#d79341";
          ctx.fillRect((x+test.shift)*scale,0,16*scale,el.height);
        }
      }
    },
  });
  test.change = ([i,shift,strength,zoom]) => {
    set(i,zoom);
    test.shift = shift;
    test.strength = strength;
    test.surface.invalidate();
    return test.frames;
  };
}

function overlap(frame, reference, row, scale) {
  const side = 160*scale;
  return [0,1,2].map(column => {
    let common=0, either=0;
    for(let y=0;y<side;y++) for(let x=column*side;x<(column+1)*side;x++) {
      const k = y*3*side + x;
      const actual = frame[k] >= 128, target = reference[row*frame.length+k] >= 128;
      common += actual && target;
      either += actual || target;
    }
    return +(common/either).toFixed(5);
  });
}

async function replay(browser,backend,scale,theme) {
  const engine = browser.browserType().name();
  const page = await browser.newPage({viewport:{width:480,height:160},colorScheme:theme,hasTouch:true,deviceScaleFactor:scale});
  page.setDefaultTimeout(20000);
  const errors = [];
  page.on("pageerror",err => errors.push(err.message));
  await page.route("**/*",route => {
    const file = new URL(route.request().url()).pathname.slice(1);
    if (!file) return route.fulfill({body:html,contentType:"text/html"});
    if (!files.has(file)) return route.abort();
    const contentType = file.endsWith(".mjs") ? "text/javascript" : file.endsWith(".css") ? "text/css" : "text/plain";
    return route.fulfill({path:join(root,file),contentType});
  });
  await page.goto("http://127.0.0.1/");
  await page.evaluate(setup,{backend,samples,scale});
  const visible = backend !== "Opaque";
  const native = await sharp(join(source,"swiftui-"+scale+".png")).greyscale().raw().toBuffer();
  assert.equal(native.length, samples.length*480*160*scale*scale);
  const scores = [], frames = [];
  async function capture(i,shift=null,strength=.5,zoom=1) {
    const count = await page.evaluate(args => test.change(args), [i, shift, strength, zoom]);
    await page.waitForFunction(n => test.state?.reason || (test.frames>n &&
      (test.state?.backend || test.state?.mode==="Opaque")),count);
    const state = await page.evaluate(() => test.state);
    assert.equal(state.backend,visible ? backend : null, JSON.stringify(state));
    const frame = await page.screenshot();
    return sharp(frame).greyscale().raw().toBuffer();
  }
  for(let i=0;i<samples.length;i++) {
    const frame = await capture(i);
    scores.push(overlap(frame,native,i,scale));
    frames.push(frame);
  }
  const label = [engine,backend.replace(" ",""),theme,scale].join("-");
  await sharp(Buffer.concat(frames),{raw:{width:480*scale,height:160*scale*frames.length,channels:1}})
    .png().toFile(join(output,label+".png"));
  const minima = [0,1,2].map(col => Math.min(...scores.map(row => row[col])));
  console.log(label,minima);
  const bounds = visible ? [.998,.997,.998] : [.99,.99,.99];
  for (const [i, value] of minima.entries()) assert(value >= bounds[i], label+" contour "+i+" overlap "+value);
  assert(frames[0].equals(frames.at(-1)), "Changing shape must not retain the previous mask");
  const responses = [];
  if (visible) {
    for (const i of [0,1,3]) for (const zoom of [.5,2]) {
      const scaled = await capture(i,null,.5,zoom);
      assert(frames[i].equals(scaled), label+" scaled corners "+i+" at "+zoom);
    }
    await capture(0);
    // Neither scale nor border radius wakes ResizeObserver. After an
    // interrupted press the stationary glass must agree with a fresh paint.
    const motion = await page.evaluate(async () => {
      const face = document.querySelector('[aria-label="Uneven corners"]');
      const tick = () => new Promise(requestAnimationFrame);
      for (let i=0;i<4;i++) await tick();
      const start = test.frames;
      face.style.transition = "scale .4s linear, border-radius .4s linear";
      face.style.scale = ".6";
      face.style.borderRadius = "6px";
      const down = face.getAnimations();
      while (down.some(a=>a.playState==="running") && parseFloat(getComputedStyle(face).scale)>.8) await tick();
      const held = test.frames;
      face.style.scale = ".9";
      face.style.borderRadius = "23px";
      await Promise.all(face.getAnimations().map(a=>a.finished.catch(()=>{})));
      for (let i=0;i<4;i++) await tick();
      const settled = test.frames;
      face.style.transition = "none";
      for (let i=0;i<5;i++) await tick();
      return [held-start,settled-held,test.frames-settled];
    });
    assert(motion[0]>1 && motion[1]>1 && motion[2]===0,label+" press, reverse, idle "+motion);
    const settled = await page.screenshot();
    await page.evaluate(() => test.surface.invalidate());
    await page.evaluate(() => new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
    assert(settled.equals(await page.screenshot()),label+" stale settled mask");
    await capture(0);
    // The directional crest may change color, never a circular silhouette.
    // Compare each pixel with its quarter-turn around the same pixel center.
    for (const strength of [0,.5,1]) {
      const disk = await capture(-1,null,strength);
      assert(disk.equals(await capture(-1,null,strength,2)), label+" scaled circle "+strength);
      const at=(x,y)=>disk[(44*scale+y)*480*scale+204*scale+x];
      let error=0, mismatch=0, radialError=0;
      const side=72*scale;
      for (let y=0;y<side;y++) for (let x=0;x<side;x++) {
        const coverage=at(x,y);
        const diff=Math.abs(coverage-at(side-1-y,x));
        error=Math.max(error,diff);
        if (diff>2) mismatch++;
        const distance=Math.hypot(x+.5-side/2,y+.5-side/2)-side/2;
        if ((coverage>=128)!==(distance<=0)) radialError=Math.max(radialError,Math.abs(distance));
      }
      assert(error<=2, label+" asymmetric circle "+strength+" at "+mismatch+" pixels, max "+error);
      assert(radialError<=.5, label+" circle "+strength+" missed radius by "+radialError+" px");
      const a = await capture(0,0,strength), b = await capture(0,8,strength);
      responses.push([80,240,400].map(center => {
        let sum=0, count=0;
        for(let y=62*scale;y<98*scale;y++) for(let x=(center-32)*scale;x<(center+32)*scale;x++) {
          const i=y*480*scale+x;
          sum+=Math.abs(a[i]-b[i]); count++;
        }
        return +(sum/count).toFixed(3);
      }));
    }
    await capture(0);
  }
  for (let col=0;col<3 && visible;col++) {
    const [clear,regular,frosted] = responses.map(row => row[col]);
    assert(clear > regular && regular > frosted && frosted > 1, label+" unresponsive layer "+col);
  }
  let adapter;
  if (apple) {
    adapter = await page.evaluate(async () => {
      if (test.state.backend === "WebGPU") {
        const {info} = await navigator.gpu.requestAdapter();
        return {vendor:info.vendor, architecture:info.architecture, fallback:info.isFallbackAdapter};
      }
      const gl = document.querySelectorAll("canvas")[1].getContext("webgl2");
      const ext = gl.getExtension("WEBGL_debug_renderer_info");
      return gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
    });
    if (backend === "WebGPU") {
      assert.equal(adapter.vendor, "apple");
      assert.equal(adapter.fallback,false);
      assert.match(adapter.architecture,/^metal-/);
    } else assert.match(adapter,/ANGLE Metal Renderer: Apple M/);
  }
  const names = ["Ellipse","Uneven corners","Concentric"];
  const tab = await tabKey(page);
  for (const name of names) {
    await page.keyboard.press(tab);
    const button = page.getByRole("button",{name,exact:true});
    assert(await button.evaluate(el => el === document.activeElement && el.matches(":focus-visible")));
    await page.keyboard.press("Space");
  }
  for (const name of names) await page.getByRole("button",{name,exact:true}).tap();
  for(const [x,y] of [[19,51],[23,80],[179,51],[301,51],[179,109],[301,109],[330,10],[400,80]]) {
    await page.mouse.click(x,y);
  }
  const inheritance = await checkConcentricWindow(page);
  const hits = await page.evaluate(() => {test.surface.destroy();return test.hits;});
  assert.deepEqual(hits,[...names,...names,"-",names[0],"-",names[1],names[1],"-","-",names[2]]);
  assert.deepEqual(errors,[]);
  await page.close();
  return {engine,version:browser.version(),backend,adapter,theme,scale,minima,scores,responses,hits,inheritance};
}

const runs = [];
const args = ["--enable-unsafe-webgpu","--use-angle=swiftshader","--enable-features=Vulkan","--use-vulkan=swiftshader","--enable-unsafe-swiftshader"];
for(const engine of apple ? [chromium] : [chromium,firefox,webkit]) {
  const browser = await engine.launch(apple ? {args:["--enable-gpu"]} : engine===chromium ? {args} : {});
  try {
    for(const backend of apple ? ["WebGPU","WebGL 2"] : engine===chromium ? ["WebGPU","WebGL 2","Opaque"] : ["Opaque"]) {
      for(const [scale,theme] of [[1,"light"],[2,"dark"]]) {
        runs.push(await replay(browser,backend,scale,theme));
      }
    }
  } finally {await browser.close();}
}
const host = process.platform==="darwin" ? execFileSync("sw_vers",[],{encoding:"utf8"}).trim() : process.platform;
await writeFile(join(output,"results.json"),JSON.stringify({host,os,version:basename(root),runs},null,2)+"\n");
