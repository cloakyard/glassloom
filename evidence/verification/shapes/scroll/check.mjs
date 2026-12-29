// Run against the built shapes page. Retain viewport crops rather than scrolling the lens into view.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {createRequire} from "node:module";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";

import {tabKey} from "../../../../site/scripts/tab-key.mjs";
const {chromium,webkit,firefox} = createRequire(new URL("../../../../site/scripts/inspect.mjs",import.meta.url))("playwright");
const dir = process.argv[2];
const sizes = JSON.parse(await readFile(join(dir,"sizes.json")));
const url = new URL("/showcase/shapes/",process.env.SITE_URL || "http://localhost:4321");
const os = execFileSync("sw_vers",[],{encoding:"utf8"}).trim();
const scripts = new Set();
const settle = page=>page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));

async function capture(page,folder,engine,theme,scale) {
  const tab = await tabKey(page);
  const errors = [];
  page.on("pageerror", e=>errors.push(e.message));
  page.on("response", res=>{ if(res.request().resourceType()==="script") scripts.add(res.url()); });
  page.setDefaultTimeout(6000);
  await page.goto(url.href);
  await page.waitForFunction(()=>/^(WebGPU|WebGL 2|Opaque)/.test(document.querySelector("#renderer").textContent));
  await page.evaluate(()=>document.fonts.ready);
  const reduced = await page.evaluate(()=>matchMedia("(prefers-reduced-motion: reduce)").matches);
  const renderer = await page.locator("#renderer").innerText();
  assert.match(renderer,/^(WebGPU|WebGL 2)/);
  const swatch = page.locator("#swatch"), lens = page.locator("#lens");
  const group = page.getByRole("group",{name:"Lens size"});
  const wide = group.getByRole("button",{name:"Wide"});
  const tall = group.getByRole("button",{name:"Tall"});
  await tall.tap();
  await tall.focus();
  await page.keyboard.press("Shift+"+tab);
  const focused = ()=>wide.evaluate(el=>document.activeElement===el && el.getAttribute("aria-pressed")==="true");
  // Leave sufficient room above and below for a scroll in either direction.
  await swatch.evaluate(el=>{
    el.scrollIntoView({block:"center",behavior:"instant"});
    scrollTo({top:Math.round(scrollY),behavior:"instant"});
    const {x,y} = el.getBoundingClientRect();
    el.style.left = Math.round(x)-x+"px";
    el.style.top = Math.round(y)-y+"px";
  });
  await settle(page);
  const home = await page.evaluate(()=>scrollY);
  const states = {};
  async function snap(name,solid=false) {
    await settle(page);
    const mode = await page.locator("#renderer").innerText();
    if(solid) assert.match(mode,/^Opaque/);
    else assert.equal(mode,renderer);
    const {x,y,width,height} = await swatch.boundingBox();
    assert(y>=0 && y+height<=page.viewportSize().height);
    const clip = {x:Math.round(x),y:Math.round(y),width,height};
    await page.screenshot({path:join(folder,name+".png"),clip});
    const state = states[name] = {mode,clip,artwork:await swatch.ariaSnapshot(),
      active:await focused(),scroll:await page.evaluate(()=>scrollY)};
    assert.equal(state.artwork,"");
    assert(state.active);
  }
  const frames = [];
  for(const [index,[w,h]] of sizes.entries()) {
    // Reuse the actual resize action with an extended list of arguments.
    await wide.evaluate((el,sz)=>el.dataset.size=sz,[w,h].join(","));
    await page.keyboard.press("Space");
    await page.waitForFunction(expected=>document.querySelector("#size").textContent===expected,
      "Continuous · "+w+" × "+h+" · Radius "+Math.min(w,h)/2);
    const box = await lens.boundingBox(), tile = await swatch.boundingBox();
    const bounds = [box.x-tile.x,box.y-tile.y,box.width,box.height];
    assert.deepEqual(bounds,[(152-w)/2,(96-h)/2,w,h]);
    await snap("size-"+index);
    frames.push(bounds);
  }
  const {x,y} = await lens.boundingBox();
  const begin = async()=>page.evaluate(()=>{
    const samples = window.motion = [];
    const mark = event=>samples.push([event.type,performance.now(),scrollY,event.isTrusted,
      event.target.id,event.timeStamp,event.changedTouches?.[0]?.clientY]);
    for(const type of ["pointerdown","touchstart","pointercancel","touchend","wheel"]) {
      window.addEventListener(type, mark, {once:true,passive:true,capture:true});
    }
    const start = performance.now();
    function sample(t) {
      const {y} = document.querySelector("#lens").getBoundingClientRect();
      samples.push(["frame",t,scrollY,y]);
      if(window.motion===samples && t-start<3000) requestAnimationFrame(sample);
    }
    requestAnimationFrame(sample);
  });
  await begin();
  await page.mouse.move(x+64,y+32);
  await page.mouse.wheel(0,112);
  await page.waitForFunction(start=>scrollY>=start+50,home);
  await page.waitForFunction(()=>window.motion.filter(x=>x[0]==='frame' && x[2]===scrollY).length>=6);
  const wheel = await page.evaluate(()=>window.motion);
  await snap("wheel");
  const reset = async (name,solid=false)=>{
    await page.evaluate(y=>scrollTo({top:y,behavior:"instant"}),home);
    await snap(name,solid);
  };
  await reset("returned");
  async function swipe() {
    await begin();
    const cdp = await page.context().newCDPSession(page);
    try {
      // Use a fixed clock for the touch packets. The velocity estimator
      // must not interpret stalls in the test driver as changes of speed.
      const t = Date.now()/1000 - .25;
      for(let step=0;step<=7;step++) {
        await cdp.send("Input.dispatchTouchEvent",{
          type:step===0?"touchStart":step===7?"touchEnd":"touchMove",
          touchPoints:step===7?[]:[{id:1,x:x+64,y:y+32-20*step}],
          timestamp:t+step*.032
        });
      }
      await page.waitForFunction(()=>{
        const samples = window.motion.filter(x=>x[0]==="frame");
        const end = window.motion.find(x=>x[0]==="touchend");
        return end && samples.length>=12 && samples.slice(-6).every(x=>x[1]>end[1] && x[2]===scrollY);
      });
      return await page.evaluate(()=>window.motion);
    } finally {
      await cdp.detach();
    }
  }
  let pan,opaque;
  if(engine==="chromium") {
    pan = await swipe();
    await snap("stopped");
    await reset("after-touch");
    const toggle = async solid=>{
      await page.locator("#opaque").evaluate(el=>el.click());
      await page.waitForFunction(on=>document.querySelector("#size").textContent.startsWith(on?"Solid":"Continuous"),solid);
      await page.evaluate(y=>scrollTo({top:y,behavior:"instant"}), home);
    };
    await toggle(true);
    await snap("solid",true);
    opaque = await swipe();
    await snap("solid-stopped",true);
    await reset("solid-returned",true);
    await toggle(false);
    await snap("restored");
  }
  assert.deepEqual(errors,[]);
  await writeFile(join(folder,"trace.json"), JSON.stringify({os,engine,version:page.context().browser().version(),
    theme,scale,renderer,tab,frames,home,wheel,pan,opaque,reduced,states})+"\n");
  console.log(engine,theme,scale,renderer,home,wheel.at(-1)[2],pan?.at(-1)[2]);
}
for(const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch(engine===chromium ? {args:["--enable-unsafe-webgpu","--use-angle=swiftshader",
    "--enable-features=Vulkan","--use-vulkan=swiftshader"]} : {});
  try {
    for(const colorScheme of ["light","dark"]) for(const deviceScaleFactor of [1,2]) {
      const folder = join(dir,engine.name()+"-"+colorScheme+"-"+deviceScaleFactor);
      await mkdir(folder);
      const page = await browser.newPage({viewport:{width:900,height:720},hasTouch:true,colorScheme,deviceScaleFactor,
        reducedMotion:colorScheme==="dark"?"reduce":"no-preference"});
      await capture(page,folder,engine.name(),colorScheme,deviceScaleFactor);
      await page.close();
    }
  } finally { await browser.close(); }
}
const manifest={};
for(const src of [...scripts].sort()) {
  const res=await fetch(src);
  assert(res.ok);
  manifest[new URL(src).pathname]=createHash("sha256").update(Buffer.from(await res.arrayBuffer())).digest("hex");
}
await writeFile(join(dir,"scripts.json"),JSON.stringify(manifest,null,2)+"\n");
