// Run against a built or extracted Web directory. Frame intervals describe
// this browser's animation cadence, not physical display presentation times.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readdir,readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium} from "playwright";
import {measureFrames} from "./measure-frames.mjs";

const overlay = !process.argv.includes("--full");
const frameArg = process.argv.slice(2).find(arg => arg.startsWith("--frames="));
const frames = frameArg ? Number(frameArg.slice(9)) : 0;
const [folder,mode,extra] = process.argv.slice(2).filter(arg => arg !== "--full" && arg !== frameArg);
const spring = mode === "--spring";
if (!folder || extra || (spring ? frameArg || !overlay : mode && mode !== "--software") ||
    frameArg && (!Number.isInteger(frames) || frames < 1 || frames > 144)) {
  throw Error("Usage: node site/scripts/measure-editor.mjs glassloom-web [--spring | [--software] [--full] [--frames=1..144]]");
}
const modules = (await readdir(folder)).filter(name => /^glassloom-[0-9a-f]{16}$/.test(name));
assert.equal(modules.length,1);
const base = join(folder,modules[0]);
const files = new Map();
for (const name of await readdir(base)) files.set("/"+name,await readFile(join(base,name)));
if (frames) files.set("/coffee.png",await readFile(new URL("../../reference/groups/coffee.png",import.meta.url)));
const browser = await chromium.launch({args:["--enable-precise-memory-info",...(mode === "--software" ? [
  "--enable-unsafe-webgpu","--use-angle=swiftshader","--enable-features=Vulkan","--use-vulkan=swiftshader",
] : [])]});
try {
  console.log(JSON.stringify({version:modules[0],chromium:browser.version(),mode:mode ?? "default",overlay,
    ...(frames ? {frames,scale:2} : {viewport:[390,740]})}));
  for (const backend of ["WebGPU","WebGL 2","Solid"]) {
    const page = await browser.newPage({viewport:{width:390,height:740},deviceScaleFactor:frames ? 2 : 1});
    await page.route("**/*",route => {
      const path = new URL(route.request().url()).pathname;
      if (frames && path === "/") return route.fulfill({contentType:"text/html",body:"<!doctype html><body></body>"});
      if (path === "/") return route.fulfill({contentType:"text/html",body:`<!doctype html>
        <link rel="stylesheet" href="/layout.css"><link rel="stylesheet" href="/editor.css">
        <style>body{margin:0}canvas,main{position:fixed;inset:0;width:100%;height:100%}main{padding:12px}</style>
        <canvas></canvas><canvas hidden></canvas>
        <main><nav><div data-gl-section="view" role="tablist" aria-label="Workspace">
        <button id="photo" role="tab" aria-controls="one">Photo</button>
        <button id="batch" role="tab" aria-controls="two">Batch</button></div></nav>
        <div class="gl-stage"><div id="one"></div><div id="two" hidden></div></div></main>`});
      if (!files.has(path)) return route.abort();
      return route.fulfill({contentType:path.endsWith(".png") ? "image/png" : path.endsWith(".css") ? "text/css" :
        path.endsWith(".mjs") ? "text/javascript" : "text/plain",body:files.get(path)});
    });
    await page.goto("http://127.0.0.1/");
    if (spring) {
      await measureSpring(page);
      break;
    }
    if (frames) {
      await measureFrames(page,{backend,overlay,frames,software:!!mode});
      await page.close();
      continue;
    }
    const report = await page.evaluate(async ({backend,overlay}) => {
      if (backend === "WebGL 2") Object.defineProperty(navigator,"gpu",{value:undefined});
      const {loadShader,mountSurface,editorLayer,mountTabDock,mountEditorLayout} = await import("/index.mjs");
      const [art,canvas] = document.querySelectorAll("canvas");
      const host = document.querySelector("main"), bar = host.firstChild;
      let uploads = 0, pixels = 0, submissions = 0, paints = 0, revision = 0, x = 0, zoom = 1, state, surface;
      function observe(type,method,count) {
        if (!type) return;
        const original = type.prototype[method];
        type.prototype[method] = function(...args) {
          count(...args);
          return original.apply(this,args);
        };
      }
      observe(globalThis.GPUQueue,"copyExternalImageToTexture",(_src,_dst,size) => {
        uploads++;
        pixels += size.width * size.height;
      });
      observe(globalThis.GPUQueue,"submit",() => submissions++);
      observe(globalThis.WebGL2RenderingContext,"texSubImage2D",(...args) => {
        uploads++;
        pixels += args.length === 7 ? args[6].width * args[6].height : args[4]*args[5];
      });
      // Separate presentation blits from the texture and restore copies.
      // WebGPU also uses texture copies to put lower glass on the canvas.
      let blitPixels = 0, copyPixels = 0;
      observe(globalThis.GPUCommandEncoder,"copyTextureToTexture",(_src,_dst,size) => {
        copyPixels += size.width*size.height;
      });
      observe(globalThis.WebGL2RenderingContext,"copyTexSubImage2D",(...args) => {
        copyPixels += args[6]*args[7];
      });
      observe(globalThis.WebGL2RenderingContext,"blitFramebuffer",(x,y,right,bottom,_left,top,_right,end) => {
        if (top > end) blitPixels += (right-x)*(bottom-y);
        else copyPixels += (right-x)*Math.abs(bottom-y);
      });
      const layout = mountEditorLayout(host);
      let lens = false;
      const dock = mountTabDock(bar,{adaptive:{container:host,invalidate() {
        if (lens && backend !== "Solid") surface?.invalidate();
      }}});
      const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
      const start = performance.now();
      surface = mountSurface({art,canvas,overlay,shader:loadShader,preferStandalone:true,opaque:() => backend === "Solid",
        layers:[editorLayer(bar),{...editorLayer(dock.indicator),enabled:() => lens}],
        onState(s) {
          state = s;
          if (s.backend === "WebGL 2" && !canvas.hidden) submissions++;
        },backdropKey:() => revision,
        paintBackdrop(el) {
          paints++;
          const ctx = el.getContext("2d");
          ctx.fillStyle = "#1e3d5c";
          ctx.fillRect(0,0,el.width,el.height);
          ctx.fillStyle = "#ffbb55";
          for (let i=-1;i<24;i++) ctx.fillRect(x+i*22*zoom,0,9*zoom,el.height);
        }});
      while (!state || !(state.backend || state.reason || backend === "Solid")) {
        if (performance.now()-start > 10000) throw Error("Renderer startup timed out");
        await frame();
      }
      if (backend !== "Solid" && state.backend !== backend) return {unavailable:state.reason ?? state.mode};
      const result = {};
      const settle = async () => {
        for (const animation of dock.indicator.getAnimations()) await animation.finished;
        await frame(); await frame(); await frame();
      };
      const photo = document.getElementById("photo"), batch = document.getElementById("batch");
      const a = photo.getBoundingClientRect(), b = batch.getBoundingClientRect();
      function contact(type,i) {
        photo.dispatchEvent(new PointerEvent(type,{pointerId:7,pointerType:"touch",isPrimary:true,
          clientX:a.left+a.width/2+(b.left-a.left)*i/48,clientY:a.top+a.height/2,
          buttons:type === "pointerup" ? 0 : 1,bubbles:true,cancelable:true}));
      }
      for (const action of ["pan","zoom","highlight","lens","dragHighlight","dragLens"]) {
        lens = action === "lens" || action === "dragLens";
        const drag = action === "dragHighlight" || action === "dragLens";
        if (drag && dock.value !== "photo") {
          photo.click();
          await settle();
        }
        // Count setup separately. A second draw should already reuse the
        // first composition, including the lower glass under a moving lens.
        const cold = uploads, startPixels = pixels;
        for (let i=0;i<2;i++) { surface.invalidate(); await frame(); }
        const setupUploads = uploads-cold, setupPixels = pixels-startPixels;
        const heap = performance.memory.usedJSHeapSize;
        const initial = {uploads,pixels,paints,submissions,blitPixels,copyPixels};
        let previous = await frame();
        const intervals = [];
        if (drag) contact("pointerdown",0);
        for (let i=0;i<48;i++) {
          if (action === "pan" || action === "zoom") {
            if (action === "pan") x = i%20;
            else zoom = 1+i/96;
            revision++;
            surface.invalidate();
          } else if (drag) {
            contact("pointermove",i+1);
          } else if (i%12 === 0) {
            document.getElementById(i%24 === 0 ? "batch" : "photo").click();
          }
          const now = await frame();
          if (drag && i === 23) {
            const mid = dock.indicator.getBoundingClientRect().left;
            if (Math.abs(mid-(a.left+b.left)/2) > 1 || dock.value !== "photo")
              throw Error("Indicator did not follow the pointer independently of selection");
          }
          intervals.push(now-previous);
          previous = now;
        }
        if (drag) contact("pointerup",48);
        await settle();
        if (drag && (dock.value !== "batch" || Math.abs(dock.indicator.getBoundingClientRect().left-b.left) > 1))
          throw Error("Indicator missed the destination");
        intervals.sort((a,b) => a-b);
        result[action] = {setupUploads,setupPixels,frames:intervals.length,p95Ms:Number(intervals[Math.ceil(.95*intervals.length)-1].toFixed(2)),
          uploadedPixels:pixels-initial.pixels,over25Ms:intervals.filter(t => t>25).length,uploads:uploads-initial.uploads,paints:paints-initial.paints,
          submissions:submissions-initial.submissions,blitPixels:blitPixels-initial.blitPixels,copyPixels:copyPixels-initial.copyPixels,
          jsHeapBytes:[heap,performance.memory.usedJSHeapSize]};
      }
      const quiet = submissions;
      for (let i=0;i<12;i++) await frame();
      result.idleSubmissions = submissions-quiet;
      surface.destroy(); dock.destroy(); layout.destroy();
      return result;
    },{backend,overlay});
    console.log(JSON.stringify({backend,...report}));
    if (!report.unavailable) {
      assert.equal(report.idleSubmissions,0);
      assert.equal(report.highlight.submissions,0);
      assert.equal(report.dragHighlight.submissions,0);
      if (backend === "Solid") assert.equal(report.dragLens.submissions,0);
      else {
        const {submissions,blitPixels,copyPixels} = report.dragLens;
        assert(submissions > 0,"Expected live refraction during the drag");
        assert.equal(report.lens.setupUploads,1,"Repeated the initial artwork upload");
        if (overlay) {
          assert(report.lens.setupPixels < 390*740/2,"Uploaded the full editor for a dock");
          assert(blitPixels+copyPixels < submissions*390*740/4,"Copied more than the dock during tracking");
        }
      }
      for (const sample of [report.lens,report.highlight,report.dragHighlight,report.dragLens]) {
        assert.equal(sample.uploads,0);
        assert.equal(sample.paints,0);
      }
      assert.equal(report.pan.paints,48);
      assert.equal(report.zoom.paints,48);
    }
    await page.close();
  }
} finally { await browser.close(); }

// Compare the indicator's transform to the SwiftUI layout trajectory. Seeking
// removes browser scheduling latency. The reference retains its capture timing.
async function measureSpring(page) {
  // Isolate interpolation error from capture latency. Seek the actual
  // animated DOM bounds, including the shortened tail at the rest position.
  const cadence = await page.evaluate(async () => {
    const {mountTabDock} = await import("/index.mjs");
    const bar = document.querySelector("nav");
    const dock = mountTabDock(bar,{selection:"photo",adaptive:{container:bar.parentElement}});
    const [a,b] = [...bar.querySelectorAll("button")].map(el => el.getBoundingClientRect().left);
    dock.update({selection:"batch"});
    const [animation] = dock.indicator.getAnimations();
    animation.pause();
    const results = [60,120].map(hz => {
      let sum = 0, worst = 0;
      for (let i=0;i<=hz;i++) {
        const t = 2*Math.PI*i/(.35*hz);
        const expected = b+(a-b)*(1+t)*Math.exp(-t);
        animation.currentTime = 1000*i/hz;
        const error = Math.abs(dock.indicator.getBoundingClientRect().left-expected);
        worst = Math.max(worst,error);
        sum += error;
      }
      return {hz,travel:Math.abs(b-a),meanPx:sum/(hz+1),worstPx:worst};
    });
    dock.destroy();
    return results;
  });
  for (const run of cadence) {
    assert(run.travel > 0 && Number.isFinite(run.worstPx));
    console.log(JSON.stringify({reference:"350 ms smooth response",...run}));
  }
  const studies = ["","repeat","retarget"].map(run => JSON.parse(execFileSync("python3",
    ["scripts/verify-group-motion.py",join("evidence/interaction/group-motion",run),"--samples"],
    {cwd:new URL("../../",import.meta.url),encoding:"utf8"})));
  const {rows,timing} = await page.evaluate(async studies => {
    const {mountTabDock} = await import("/index.mjs");
    const bar = document.querySelector("nav");
    const left = node => node.getBoundingClientRect().left;
    function replay({phase,times,turn,gaps},offset) {
      const dock = mountTabDock(bar,{selection:phase === "separate" ? "batch" : "photo",
        adaptive:{container:bar.parentElement}});
      const [first,last] = bar.querySelectorAll("button");
      const origin = left(first), span = left(last)-origin;
      // Map the two destinations onto the fixture's 32 and 4 pt gap.
      const gap = () => 32-28*(left(dock.indicator)-origin)/span;
      function move(selection) {
        dock.update({selection});
        const [animation] = dock.indicator.getAnimations();
        if (!animation) throw Error("Missing selection motion in "+phase);
        animation.pause();
        return animation;
      }
      let animation = move(phase === "separate" ? "photo" : "batch"), start = 0;
      const errors = times.map((timestamp,i) => {
        const time = Math.max(0,timestamp-offset);
        if (turn && time >= turn && !start) {
          animation.currentTime = start = turn;
          const before = gap();
          animation = move("photo");
          animation.currentTime = 0;
          if (Math.abs(gap()-before) > .05) throw Error("Indicator jumped at the turn");
        }
        animation.currentTime = time-start;
        return Math.abs(gap()-gaps[i]);
      });
      dock.destroy();
      return {phase,mean:errors.reduce((a,b) => a+b)/errors.length,max:Math.max(...errors)};
    }
    // Keep the unadjusted comparison as the primary measurement. Estimate
    // one time shift on the original recording only. Neither the individual
    // turns nor the repeat recordings can influence that fit.
    const [original,...repeats] = studies;
    const held = repeats.flat();
    const error = (group,ms) => group.reduce((s,r) => s+replay(r,ms).mean,0)/group.length;
    const rows = studies.flat().map(r => replay(r,0));
    const fit = Array.from({length:41},(_,ms) => error(original,ms));
    const offset = fit.indexOf(Math.min(...fit));
    return {rows,timing:{fit_trials:original.length,held_out_trials:held.length,offset_ms:offset,
      raw_mae_pt:error(held,0),aligned_mae_pt:error(held,offset)}};
  },studies);
  for (const phase of ["merge","separate","reverse","all"]) {
    const group = rows.filter(row => phase === "all" || row.phase === phase);
    const mean = group.reduce((sum,row) => sum+row.mean,0)/group.length;
    assert(Number.isFinite(mean));
    console.log(JSON.stringify({reference:studies[0][0].os,phase,trials:group.length,
      gap_mae_pt:mean,worst_gap_pt:Math.max(...group.map(row => row.max))}));
  }
  assert(Object.values(timing).every(Number.isFinite));
  console.log(JSON.stringify({diagnostic:"single presentation time offset",...timing}));
}
