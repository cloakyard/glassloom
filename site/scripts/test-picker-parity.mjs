// Replay the SwiftUI picker contacts against the assembled Web module.
// Pass the destination and set GLASSLOOM_WEB_PACKAGE to the extracted ZIP.
import assert from "node:assert/strict";
import {mkdir, readFile, readdir, writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const out=resolve(process.argv[2]);
const pkg=resolve(process.env.GLASSLOOM_WEB_PACKAGE);
const dirs=(await readdir(pkg)).filter(f=>/^glassloom-[0-9a-f]{16}$/.test(f));
assert.equal(dirs.length,1);
const version=dirs[0];
const evidence=fileURLToPath(new URL("../../evidence",import.meta.url));
const data=async (...parts)=>JSON.parse(await readFile(join(evidence,...parts),"utf8"));
const html=`<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="stylesheet" href="layout.css">
<style>
  body {margin:0;display:grid;place-content:center;height:100vh}
  section {position:relative;width:320px;height:78px;background:#388fa3}
  canvas {position:absolute;inset:0;width:100%;height:100%}
  .gl-segmented {width:252px;top:17px;left:34px}
</style><section><canvas id="art"></canvas><canvas id="face"></canvas>
<div class="gl-segmented" role="radiogroup" aria-label="Range">
<button role="radio">Near</button><button role="radio">Mid</button><button role="radio">Far</button>
</div></section>`;

// Anchor each SwiftUI movie interval to its own contact clock. Drive
// intermediate RAF ticks to keep the follower moving between checkpoints.
async function fixture({points,markers}) {
  const {mountPicker,mountSurface,loadShader}=await import("/index.mjs");
  const group=document.querySelector(".gl-segmented");
  const controls=[...group.children], edits=[];
  const picker=mountPicker(group,i=>{edits.push(i);picker.update(i);},{invalidate:()=>surface.invalidate()});
  picker.update(0);
  const surface=mountSurface({
    art:document.querySelector("#art"),canvas:document.querySelector("#face"),
    shader:loadShader,layers:picker.layers,webgpu:false,pixelRatio:devicePixelRatio,
    paintBackdrop(canvas) {
      const ctx=canvas.getContext("2d");
      ctx.fillStyle="#388fa3";
      ctx.fillRect(0,0,canvas.width,canvas.height);
    },
    onState({backend,mode,reason}) {document.body.dataset.mode=backend||reason||mode;}
  });
  await document.fonts.ready;
  await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
  const pending=new Map();
  let now=1000,id=0,at=0,frame=0;
  const request=window.requestAnimationFrame,cancel=window.cancelAnimationFrame;
  const clock=Object.getOwnPropertyDescriptor(performance,"now");
  const move=points[1].seconds,up=points.at(-1).seconds;
  function align(t) {
    const {down,movementBegan:start,up:end}=markers;
    if (t<start) return Math.max(0,(t-down)/(start-down)*move);
    if (t<=end) return move+(t-start)/(end-start)*(up-move);
    return up+t-end;
  }
  const box=group.getBoundingClientRect();
  function tick(t) {
    while (at<points.length && points[at].seconds<=t+1e-8) {
      const p=points[at++];
      now=1000+p.seconds*1000;
      const event=new PointerEvent("pointer"+p.phase,{bubbles:true,cancelable:true,
        pointerId:7,pointerType:"touch",isPrimary:true,buttons:p.phase==="up"?0:1,
        clientX:p.x,clientY:p.y});
      Object.defineProperty(event,"timeStamp",{value:now});
      controls[0].dispatchEvent(event);
    }
    now=1000+t*1000;
    for(const key of [...pending.keys()]) {
      const fn=pending.get(key);
      pending.delete(key);
      fn?.(now);
    }
  }
  function snapshot(stage) {
    if (stage==="rest") {
      Object.defineProperty(performance,"now",{configurable:true,value:()=>now});
      window.requestAnimationFrame=fn=>{pending.set(++id,fn);return id;};
      window.cancelAnimationFrame=id=>pending.delete(id);
    } else {
      const t=align(markers.frames[stage]);
      while (frame/60<t-1e-8) tick(frame++/60);
      tick(t);
      if (Math.abs(frame/60-t)<1e-8) frame++;
    }
    const style=getComputedStyle(group,"::after");
    return {
      ms:+(now-1000).toFixed(3),contacts:at,edits:[...edits],
      selected:controls.findIndex(el=>el.getAttribute("aria-checked")==="true"),
      pressed:controls.findIndex(el=>el.hasAttribute("data-pressed")),
      opacity:controls.map(el=>+getComputedStyle(el).opacity),
      width:parseFloat(style.width)-2*parseFloat(style.borderLeftWidth),
      centerX:34+parseFloat(style.left)+parseFloat(style.width)/2,
      lift:+group.style.getPropertyValue("--gl-lift"),
      ink:group.hasAttribute("data-gl-picker-ink")
    };
  }
  window.probe={snapshot,done() {
    if (clock) Object.defineProperty(performance,"now",clock);
    else delete performance.now;
    window.requestAnimationFrame=request;
    window.cancelAnimationFrame=cancel;
    picker.focus();
  }};
}

async function replay(browser,device,mode) {
  const {conditions:c,movieSeconds}= (await data("interaction/apple-27",device+"-motion.json"))[mode];
  const points=await data("verification/picker-parity",device,mode,"input.json");
  const markers=movieSeconds.selection;
  // Under Reduce Motion the nearest movie frame to up - 120 ms is up
  // itself. Use the final recorded frame strictly before release instead.
  if (c.reduceMotion) {
    assert.equal(markers.frames.dragged,markers.up);
    markers.frames.dragged=device==="iPhone"?15.38:14.748333;
  }
  const page=await browser.newPage({viewport:{width:c.width,height:c.height},
    deviceScaleFactor:c.scale,hasTouch:true,colorScheme:"light",
    reducedMotion:c.reduceMotion ? "reduce" : "no-preference"});
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  try {
    await page.route("https://picker.test/**",async route=>{
      const file=new URL(route.request().url()).pathname.slice(1);
      if (!file) return route.fulfill({contentType:"text/html",body:html});
      if (!/^[a-z0-9-]+\.(mjs|css|wgsl)$/.test(file)) return route.abort();
      await route.fulfill({path:join(pkg,version,file),
        contentType:file.endsWith("mjs")?"text/javascript":file.endsWith("css")?"text/css":"text/plain"});
    });
    await page.goto("https://picker.test/");
    await page.evaluate(fixture,{points,markers});
    await page.waitForFunction(()=>document.body.dataset.mode && !document.body.dataset.mode.startsWith("Checking"),
      null,{timeout:5000,polling:100});
    const backend=await page.evaluate(()=>document.body.dataset.mode);
    assert.equal(backend,"WebGL 2");
    const folder=join(out,browser.browserType().name(),device,mode);
    await mkdir(folder,{recursive:true});
    const frames={};
    const box=await page.locator("section").boundingBox();
    for(const stage of ["rest","held","mid","dragged","released"]) {
      frames[stage]=await page.evaluate(stage=>probe.snapshot(stage),stage);
      const frame=frames[stage];
      const released=stage==="released";
      assert.deepEqual(frame.edits,released?[2]:[]);
      assert.equal(frame.selected,released?2:0);
      if (c.reduceMotion) assert.ok(Math.abs(frame.centerX-(released?244:76))<.1,stage);
      await page.screenshot({path:join(folder,stage+".png"),clip:box});
    }
    await page.evaluate(()=>probe.done());
    const group=page.getByRole("radiogroup",{name:"Range"});
    const radios=group.getByRole("radio");
    const read=async ()=>({
      focus:await radios.evaluateAll(items=>items.indexOf(document.activeElement)),
      tree:await group.ariaSnapshot()
    });
    const far=await read();
    await page.keyboard.press("ArrowLeft");
    const preview=await read();
    await page.keyboard.press("Space");
    const commit=await read();
    assert.deepEqual(errors,[]);
    return {backend,frames,far,preview,commit};
  } finally {await page.close();}
}

for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch(engine===chromium ? {args:["--use-angle=swiftshader"]} : {});
  const runs={};
  try {
    for (const device of ["iPhone","iPad"]) for(const mode of ["standard","reduced"]) {
      const run=await replay(browser,device,mode);
      runs[device+"/"+mode]=run;
      console.log(version,engine.name(),device,mode,run.backend,run.frames.mid.centerX);
    }
    await writeFile(join(out,engine.name()+".json"),JSON.stringify({version,browser:browser.version(),runs},null,2)+"\n");
  } finally {await browser.close();}
}
