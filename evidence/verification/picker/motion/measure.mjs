// Measure synchronous binding changes and DOM work separately from rendering.
import assert from "node:assert/strict";
import {createRequire} from "node:module";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";

const require=createRequire(new URL("../../../../site/package.json",import.meta.url));
const {chromium,webkit,firefox}=require("playwright"), {build}=require("esbuild");
const dirs=process.argv.slice(2).map(p=>resolve(p));
assert.equal(dirs.length,2,"Pass the previous and current extracted Web modules");
const css=await readFile(join(dirs[0],"layout.css"),"utf8");
assert.equal(css,await readFile(join(dirs[1],"layout.css"),"utf8"));
const sources=await Promise.all(dirs.map(async (root,i)=>{
  const {outputFiles}=await build({entryPoints:[join(root,"picker.mjs")],bundle:true,
    write:false,format:"iife",globalName:i?"after":"before",loader:{".wgsl":"text"}});
  return outputFiles[0].text;
}));

function compare() {
  const real=performance.now.bind(performance), frames=new Map();
  let now=1000,id=0;
  Object.defineProperty(performance,"now",{value:()=>now});
  window.requestAnimationFrame=fn=>{frames.set(++id,fn);return id};
  window.cancelAnimationFrame=k=>frames.delete(k);
  function run({mountPicker}) {
    const targets=Array.from({length:32},()=>{
      const group=document.body.appendChild(document.createElement("div"));
      group.className="gl-segmented";
      group.innerHTML=["Day","Week","Month"].map(text=>'<button role="radio">'+text+'</button>').join("");
      const control=mountPicker(group,()=>{throw Error("Unexpected commit")});
      control.update(0);
      return {group,control};
    });
    document.body.getBoundingClientRect();
    const start=real();
    let callbacks=0;
    for(let tick=0;tick<3600;tick++) {
      // Six rapid host reversals, then a long enough pause for both
      // directions to land. Repeat eighteen times at a virtual 120 Hz.
      if(tick%200<60 && tick%10===0) for(const {control} of targets)
        control.update(tick%20===0 ? 2 : 0);
      now+=1000/120;
      const next=[...frames.values()];
      frames.clear();
      callbacks+=next.length;
      for(const fn of next) fn(now);
    }
    const ms=real()-start;
    if(frames.size) throw Error("Picker never settled");
    for(const {group,control} of targets) {
      if(group.firstChild.getAttribute("aria-checked")!=="true" ||
          group.style.getPropertyValue("--gl-index")!=="0" || group.style.getPropertyValue("--gl-lift")!=="0")
        throw Error("Unexpected final picker state");
      control.destroy();
      group.remove();
    }
    return {ms,callbacks};
  }
  const pairs=[];
  for(let i=-4;i<16;i++) {
    const order=i%2?[after,before]:[before,after];
    const values=order.map(run);
    if(i%2) values.reverse();
    if(values[0].callbacks!==values[1].callbacks) throw Error("Frame counts differ");
    if(i>=0) pairs.push([values[0].ms,values[1].ms,values[0].callbacks]);
  }
  return pairs;
}

for(const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({reducedMotion:"no-preference"});
    await page.setContent("<style>"+css+"</style>");
    for(const content of sources) await page.addScriptTag({content});
    const pairs=await page.evaluate(compare);
    assert.deepEqual(await page.pageErrors(),[]);
    console.log(JSON.stringify({engine:engine.name(),version:browser.version(),pairs}));
  } finally {await browser.close()}
}
