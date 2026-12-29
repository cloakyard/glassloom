// Check pickup while CSS-only travel owns the next callback. The simulated
// surface observes the same invalidate/needsFrame contract as mountSurface.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

const root=process.argv[2]?resolve(process.argv[2]):fileURLToPath(new URL("../../ports/web",import.meta.url));
const baseline=process.argv[3]==="--before";
const {outputFiles}=await build({stdin:{resolveDir:root,contents:`
  export {mountPicker} from "./picker.mjs";
  export {mountSwitch} from "./switch.mjs";
`},bundle:true,write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
const css=await readFile(join(root,"layout.css"),"utf8");

async function probe({hz,rtl}) {
  let now=1000, id=0, queued=0, ticks=0, missed=0, pickups=0;
  const {requestAnimationFrame:request,cancelAnimationFrame:cancel}=window;
  const frames=new Map();
  window.requestAnimationFrame=fn=>{frames.set(++id,fn);return id};
  window.cancelAnimationFrame=key=>frames.delete(key);
  Object.defineProperty(performance,"now",{configurable:true,value:()=>now});
  function tick(ms=1000/hz) {
    now+=ms;
    for (const key of [...frames.keys()]) {
      const fn=frames.get(key);
      frames.delete(key);
      if (fn) {ticks++;fn(now)}
    }
  }
  function settle() {
    tick(2000);
    tick();
    if (frames.size) throw Error("Pending idle work");
  }
  let idle, reset, changes=0;
  for (const picker of [false,true]) {
    const form=document.body.appendChild(document.createElement("form"));
    form.dir=rtl?"rtl":"ltr";
    form.innerHTML=picker?'<div role="radiogroup" class="gl-segmented" style="width:252px">'+
      '<button type="button" role="radio">First</button><button type="button" role="radio">Last</button></div>':
      '<div><input type="checkbox"></div>';
    const group=form.firstChild, field=group.firstChild;
    let submitted;
    function invalidate() {
      if (queued) return;
      queued=requestAnimationFrame(()=>{
        queued=0;
        submitted=sample();
        if (lens.needsFrame()) invalidate();
      });
    }
    const control=picker?controls.mountPicker(group,()=>changes++,{invalidate,foreground:"dom"}):
      controls.mountSwitch(field,{invalidate});
    if (picker) control.update(0);
    else field.onchange=()=>changes++;
    const lens=control.layers.at(-1);
    const sample=()=>picker?group.style.getPropertyValue("--gl-lift"):control.thumb.getAttribute("data-lift");
    if (!picker) {
      const before=ticks;
      for (let i=0;i<120;i++) {control.refresh();tick()}
      idle=ticks-before;
      field.checked=true;
      control.refresh();
      settle();
      form.reset();
      settle();
      if (field.checked || control.rail.hasAttribute("data-gl-on")) throw Error("Stale form reset");
      field.defaultChecked=true;
      await Promise.resolve();
      settle();
      if (!field.checked) throw Error("Missing native default");
      reset=control.rail.hasAttribute("data-gl-on");
      field.defaultChecked=false;
      await Promise.resolve();
      settle();
    }
    for (const delay of [0,1,4,8]) {
      if (picker) control.update(1);
      else {field.checked=true;control.refresh()}
      for (let j=0;j<delay;j++) tick();
      const target=picker?group.lastChild:field;
      const b=(picker?target:control.thumb).getBoundingClientRect();
      function send(type) {
        const event=new PointerEvent("pointer"+type,{pointerId:7,pointerType:"touch",isPrimary:true,
          button:0,buttons:type==="down"?1:0,bubbles:true,cancelable:true,
          clientX:b.x+b.width/2,clientY:b.y+b.height/2});
        Object.defineProperty(event,"timeStamp",{value:now});
        target.dispatchEvent(event);
      }
      send("down");
      for (let j=0;j<3;j++) {
        submitted=null;
        tick();
        if (!(Number(sample())>0)) throw Error("Missing press");
        pickups++;
        if (submitted!==sample()) missed++;
      }
      send("cancel");
      settle();
      if (Number(sample())!==0 || lens.enabled()) throw Error("Stale lift after cancellation");
      if (picker) control.update(0);
      else {field.checked=false;control.refresh()}
      settle();
    }
    control.destroy();
    settle();
    form.remove();
  }
  delete performance.now;
  window.requestAnimationFrame=request;
  window.cancelAnimationFrame=cancel;
  return {hz,rtl,idle,reset,pickups,missed,changes};
}

for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({viewport:{width:390,height:844},hasTouch:true,deviceScaleFactor:2});
    await page.setContent("<style>"+css+"</style>");
    await page.addScriptTag({content:outputFiles[0].text});
    for (const hz of [60,120]) for (const rtl of [false,true]) {
      const row=await page.evaluate(probe,{hz,rtl});
      console.log(JSON.stringify({engine:engine.name(),version:browser.version(),...row}));
      assert.deepEqual(row,{hz,rtl,idle:baseline?120:0,reset:!baseline,
        pickups:24,missed:baseline?24:0,changes:0});
    }
    assert.deepEqual(await page.pageErrors(),[]);
  } finally { await browser.close() }
}
