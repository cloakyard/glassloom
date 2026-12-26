// Compare face geometry only. Synthetic pointer events cannot test a
// browser's click synthesis, gesture arbitration or display latency.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,readFile,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

async function replay({gestures,groups}) {
  const {mountGlassButton} = await import("/index.mjs");
  let now = 0, id = 0;
  const frames = new Map();
  Object.defineProperty(performance,"now",{value:()=>now});
  window.requestAnimationFrame = fn=>{ frames.set(++id,fn); return id; };
  window.cancelAnimationFrame = key=>frames.delete(key);
  function tick(time) {
    now = time;
    const batch = [...frames.values()];
    frames.clear();
    for (const fn of batch) fn(now);
  }
  const errors = groups ? {first:[],interrupted:[],retap:[],settle:[]} : {press:[],held:[],dragged:[],release:[]};
  for (const g of groups ?? gestures) {
    if (g.excluded) continue;
    const button = document.body.appendChild(document.createElement("button"));
    button.innerHTML = "<span>Go</span>";
    const face = button.firstChild;
    face.style.cssText = "width:"+g.rest+"px;height:50px";
    button.style.cssText = "position:fixed;left:50%;top:50%;transform:translate(-50%,-50%)";
    const controller = mountGlassButton(button);
    const box = button.getBoundingClientRect();
    function send(type,x=0,y=0) {
      button.dispatchEvent(new PointerEvent("pointer"+type,{isPrimary:true,bubbles:true,
        pointerId:7,pointerType:"touch",buttons:type==="up"?0:1,
        clientX:box.left+box.width/2+x,clientY:box.top+box.height/2+y}));
    }
    function compare(phase,time,native) {
      tick(time);
      const width = face.getBoundingClientRect().width;
      errors[phase].push(Math.abs(width-native));
      if (Math.abs(button.getBoundingClientRect().width-box.width)>.01)
        throw Error("Pressure changed the button's layout width");
    }
    now = 0;
    if (groups) {
      // One continuous clock per sequence. A new contact can take
      // ownership before the previous release reaches its first zero.
      for (const [i,tap] of g.taps.entries()) {
        if (now>tap.down) throw Error("Release readings crossed into the next tap");
        tick(tap.down);
        send("down");
        for (const [ms,w] of tap.press) compare(i?"retap":"first",tap.down+ms,w);
        if (now>tap.up) throw Error("Press readings crossed into release");
        tick(tap.up);
        send("up");
        const phase = i+1===g.taps.length ? "settle" : "interrupted";
        for (const [ms,w] of tap.release) compare(phase,tap.up+ms,w);
      }
      tick(now+3000);
    } else {
      // Preserve the stamped press and release clocks. Compare the settled
      // endpoint of the separate drag without interpolating a finger path.
      send("down");
      for (const [ms,w] of g.press) compare("press",ms,w);
      compare("held",600,g.held);
      send("move",g.dx,g.dy);
      compare("dragged",1100,g.dragged);
      send("up",g.dx,g.dy);
      for (const [ms,w] of g.release) compare("release",1100+ms,w);
      tick(4100);
    }
    if (frames.size || Math.abs(face.getBoundingClientRect().width-box.width)>.05)
      throw Error("Unsettled release");
    // Independent regression. A re-grip cancelled while compressed
    // must not jump straight back to the stationary face width.
    const time = now;
    send("down");
    tick(time+600);
    send("up");
    tick(time+810);
    send("down");
    tick(time+811);
    const caught = face.getBoundingClientRect().width;
    send("cancel");
    tick(time+811);
    if (caught>=box.width || Math.abs(face.getBoundingClientRect().width-caught)>.01)
      throw Error("A cancelled re-grip snapped to rest");
    tick(time+2000);
    if (frames.size || Math.abs(face.getBoundingClientRect().width-box.width)>.05)
      throw Error("Re-grip never settled");
    controller.destroy();
    button.remove();
  }
  return errors;
}

const root = new URL("../../",import.meta.url);
const scratch = await mkdtemp(join(tmpdir(),"glassloom-button-"));
const builder = fileURLToPath(new URL("ports/web/build.mjs",root));
const repeated = process.argv.includes("--retaps");
const input = process.argv.slice(2).find(arg=>arg!=="--retaps") ??
  fileURLToPath(new URL("evidence/interaction/apple-27/buttons"+(repeated?"/retaps":""),root));
try {
  const build = join(scratch,"web");
  const version = execFileSync(process.execPath,[builder,build],{encoding:"utf8"}).trim();
  console.log(version);
  for (const engine of [chromium,firefox,webkit]) {
    const browser = await engine.launch();
    try {
      const totals = {};
      for (const family of ["phone","tablet"]) for (const colorScheme of ["light","dark"]) {
        const file = join(input,family+"-"+colorScheme+".json");
        const data = JSON.parse(await readFile(file));
        const {conditions,gestures,groups} = data;
        const {width,height,scale} = conditions;
        assert.equal(conditions.backdrop,colorScheme);
        if (repeated) assert.deepEqual(groups.map(g=>g.taps.length),[1,2,3,1,2,3,1,2,3]);
        else {
          assert.equal(gestures.length,24);
          assert(gestures.filter(g=>!g.excluded).length>=23,"Too many missing button drags");
        }
        const page = await browser.newPage({viewport:{width,height},colorScheme,deviceScaleFactor:scale,
          hasTouch:true,isMobile:engine!==firefox});
        await page.route("http://localhost/**",route=>{
          const path = new URL(route.request().url()).pathname;
          if (path==="/") return route.fulfill({contentType:"text/html",
            body:'<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="layout.css"><body></body>'});
          return route.fulfill({path:join(build,version,path)});
        });
        await page.goto("http://localhost/");
        const errors = await page.evaluate(replay,data);
        assert.deepEqual(await page.pageErrors(),[]);
        await page.close();
        for (const [phase,values] of Object.entries(errors)) {
          if (phase==="interrupted" && !values.length) continue;
          assert(values.length && values.every(Number.isFinite));
          (totals[phase] ??= []).push(...values);
        }
      }
      const limits = {press:2,held:1,dragged:1,release:1.6};
      const summary = Object.entries(totals).map(([phase,errors])=>{
        const mean = errors.reduce((a,b)=>a+b,0)/errors.length;
        if (!repeated) assert(mean<=limits[phase],engine.name()+" "+phase+" mean width error "+mean+" pt");
        return phase+" n="+errors.length+" MAE="+mean.toFixed(3);
      });
      console.log(engine.name(),browser.version(),summary.join("  "));
    } finally { await browser.close(); }
  }
} finally { await rm(scratch,{recursive:true,force:true}); }
