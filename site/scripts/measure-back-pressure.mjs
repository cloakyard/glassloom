// Replay the independently captured Listen contacts in a packaged Coastline page.
// GLASSLOOM_WEB_PACKAGE=/path/to/glassloom-web node site/scripts/measure-back-pressure.mjs
import assert from "node:assert/strict";
import {readdir,readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {chromium,firefox,webkit} from "playwright";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const source = process.argv[2] ?? new URL("../../evidence/interaction/convergence/search-apple/back/phone/repeats/trace.csv",import.meta.url);
const [header,...rows] = (await readFile(source,"utf8")).trim().split(/\r?\n/);
assert.equal(header,"run,take,frame,ms,elapsed,radius");
const contacts = new Map();
for (const line of rows) {
  const [run,take,,,elapsed,radius] = line.split(",").map(Number);
  const key = run+"/"+take;
  if (!contacts.has(key)) contacts.set(key,[]);
  const points = contacts.get(key);
  assert(points.length ? elapsed>points.at(-1)[0] : elapsed===0);
  assert(Number.isFinite(radius) && radius>0);
  points.push([elapsed,radius]);
}
assert.equal(contacts.size,6);
const times = [...contacts.values()].map(points=>points.map(([ms])=>ms));
if (!process.env.GLASSLOOM_WEB_PACKAGE) throw Error("Set GLASSLOOM_WEB_PACKAGE to the extracted package");
const folder = resolve(process.env.GLASSLOOM_WEB_PACKAGE);
const modules = (await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(modules.length,1);

function replay(times) {
  const button = document.querySelector("[data-gl-search-back]");
  const face = button.firstElementChild;
  const frames = new Map();
  let now = performance.now(), id = 0;
  Object.defineProperty(performance,"now",{value:()=>now});
  window.requestAnimationFrame = callback=>{frames.set(++id,callback);return id;};
  window.cancelAnimationFrame = key=>frames.delete(key);
  function tick(time) {
    now = time;
    for (const key of [...frames.keys()]) {
      const callback = frames.get(key);
      frames.delete(key);
      callback?.(now);
    }
  }
  function dispatch(type) {
    const {x,y,width,height} = button.getBoundingClientRect();
    const event = new PointerEvent(type,{isPrimary:true,pointerType:"touch",pointerId:77,button:0,
      buttons:+(type==="pointerdown"),clientX:x+width/2,clientY:y+height/2,bubbles:true,cancelable:true});
    Object.defineProperty(event,"timeStamp",{value:now});
    button.dispatchEvent(event);
  }
  return times.map(samples=>{
    if (button.inert || face.getBoundingClientRect().height!==48) throw Error("Expected resting Back");
    const start = now;
    dispatch("pointerdown");
    const values = samples.map(ms=>{
      tick(start+ms);
      return face.getBoundingClientRect().height/2;
    });
    // This replay measures the loading phase through the last sample
    // before rail expansion. Cancel so each new contact starts at rest.
    dispatch("pointercancel");
    tick(now+1000);
    tick(now+16);
    return values;
  });
}

const round = n=>+n.toFixed(3);
function summarize(radii) {
  const all = [];
  const result = [...contacts].map(([key,points],i)=>{
    const errors = points.map(([,native],j)=>Math.abs(radii[i][j]-native));
    all.push(...errors);
    const peak = Math.max(...errors);
    return {key,count:points.length,mean:round(errors.reduce((a,b)=>a+b,0)/points.length),max:round(peak),
      worstMs:points[errors.indexOf(peak)][0],lastRadius:round(radii[i].at(-1))};
  });
  return {count:all.length,mean:round(all.reduce((a,b)=>a+b,0)/all.length),max:round(Math.max(...all)),contacts:result};
}

const report = {module:modules[0],engines:{}};
let reference;
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    report.engines[engine.name()] = browser.version();
    for (const dir of ["ltr","rtl"]) {
      const page = await browser.newPage({viewport:{width:402,height:874},hasTouch:true,
        deviceScaleFactor:3,isMobile:engine!==firefox});
      page.setDefaultTimeout(6000);
      await page.addInitScript(disableGlassAPIs);
      await page.route("http://localhost/**",r=>r.fulfill({path:join(folder,new URL(r.request().url()).pathname)}));
      await page.goto("http://localhost/explore.html");
      await page.evaluate(dir=>document.documentElement.dir=dir,dir);
      await page.getByRole("button",{name:"Search",exact:true}).tap();
      await page.waitForFunction(()=>document.querySelector(".bar").style.getPropertyValue("--gl-search-fold")==="1");
      const values = await page.evaluate(replay,times);
      assert.deepEqual(await page.pageErrors(),[]);
      await page.close();
      reference ??= values;
      for (const [i,curve] of values.entries()) {
        assert(curve.every((r,j)=>Math.abs(r-reference[i][j])<.02),
          engine.name()+" "+dir+" pressure diverged from Chromium LTR");
      }
    }
  } finally { await browser.close(); }
}
report.chromiumLTR = summarize(reference);
console.log(JSON.stringify(report,null,2));
