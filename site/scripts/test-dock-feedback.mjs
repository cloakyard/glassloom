// Drive the public dock and its actual optical artwork in a 2× browser.
// The optional directory can be a versioned module from an extracted ZIP.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

const baseline=process.argv[3]==="--baseline";
const root=process.argv[2]?resolve(process.argv[2]):fileURLToPath(new URL("../../ports/web/",import.meta.url));
const {outputFiles}=await build({stdin:{resolveDir:root,contents:`
  export {mountTabDock} from "./navigation.mjs";
  export {tabDockLayers} from "./dock-lens.mjs";
`},bundle:true,write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
const css=await Promise.all(["layout","editor"].map(file=>readFile(join(root,file+".css"),"utf8")));

async function run(page,dir){
  await page.setContent(`<style>${css.join("\n")}
    :root{color-scheme:light dark}
    #dock{--gl-editor-dock-width:340px}
    #dock [role=tab]{width:96px;flex:none}
  </style>
  <nav id="dock" dir="${dir}">
    <div data-gl-section="main" role="tablist" aria-label="Library">
      <button id="home" role="tab" aria-controls="p1">Home</button>
      <button id="mix" role="tab" aria-controls="p2" aria-disabled="false"><svg></svg><span>Mix</span></button>
    </div>
    <div data-gl-section="extra" role="tablist" aria-label="More">
      <button id="saved" role="tab" aria-controls="p3"><svg></svg><span>Saved</span></button>
    </div>
  </nav>
  <div id="p1"></div><div id="p2"></div><div id="p3"></div>`);
  await page.addScriptTag({content:outputFiles[0].text});
  return page.evaluate(async()=>{
    const bar=document.querySelector("#dock"), [home,mix,saved]=bar.querySelectorAll("[role=tab]");
    const frame=()=>new Promise(requestAnimationFrame);
    let invalidations=0, changes=[], icons=[];
    const dock=controls.mountTabDock(bar,{adaptive:{invalidate(){invalidations++}},onChange:id=>changes.push(id)});
    const layers=controls.tabDockLayers(dock,{paintIcon(ctx,tab,selected) {
      icons.push([tab.id,Number(ctx.globalAlpha.toFixed(2)),selected]);
      ctx.fillRect(0,0,16,16);
    }});
    const [plate]=layers;
    const dark=matchMedia("(prefers-color-scheme:dark)").matches;
    function sample() {
      const ink=[];
      icons=[];
      const proto=CanvasRenderingContext2D.prototype, original=proto.fillText;
      proto.fillText=function(text,...args) {
        ink.push([text,Number(this.globalAlpha.toFixed(2))]);
        return original.call(this,text,...args);
      };
      try {plate.material(bar.getBoundingClientRect(),2,dark)}
      finally {proto.fillText=original}
      return {ink,icons};
    }
    const contact=(name,button)=>{
      const b=button.getBoundingClientRect();
      button.dispatchEvent(new PointerEvent(name,{bubbles:true,cancelable:true,isPrimary:true,pointerId:73,
        pointerType:"touch",button:0,buttons:name==="pointerup"?0:1,clientX:b.x+b.width/2,clientY:b.y+b.height/2}));
    };
    // Let ResizeObserver settle before counting wakes on a stationary bar.
    await frame(); await frame(); await frame();
    const first=sample();
    const availability=[];
    for(const [element,attr,tab] of [[mix,"disabled",mix],[mix,"aria-disabled",mix],
        [mix,"inert",mix],[saved.parentElement,"aria-disabled",saved],[saved.parentElement,"inert",saved]]){
      invalidations=0;
      element.setAttribute(attr,"true");
      await Promise.resolve();
      const wakes=invalidations;
      const css=Number(getComputedStyle(tab).opacity);
      const disabled=sample(), cached=sample();
      tab.click();
      invalidations=0;
      if(element===mix && attr==="aria-disabled") element.setAttribute(attr,"false");
      else element.removeAttribute(attr);
      await Promise.resolve();
      availability.push({attr,tab:tab.id,wakes,css,disabled,cached,restores:invalidations,enabled:sample()});
    }
    const blocked=changes.splice(0);
    mix.setAttribute("aria-disabled","true");
    await Promise.resolve();
    contact("pointerdown",home);
    await frame();await frame();
    const held=sample();
    contact("pointerup",home);
    mix.setAttribute("aria-disabled","false");
    await frame();
    // Repeat an unchanged render during pickup. A real disable/enable
    // in the same task must still invalidate the original gesture.
    async function switchTo(target,mutation) {
      changes=[];
      contact("pointerdown",target);
      const wasHeld=bar.hasAttribute("data-gl-pressed");
      mutation();
      contact("pointerup",target);
      await Promise.resolve();
      return {wasHeld,value:dock.value,changes:changes.slice()};
    }
    const same=await switchTo(mix,()=>mix.setAttribute("aria-disabled","false"));
    const transient=await switchTo(saved,()=>{
      saved.disabled=true; saved.disabled=false;
    });
    const recovery=await switchTo(saved,()=>{});
    dock.update({selection:"home"});
    await frame();
    changes=[];
    contact("pointerdown",home);
    contact("pointermove",saved);
    // Count only dock geometry reads during unchanged host renders.
    // Exclude input, release, painting and animation frames.
    const proto=Element.prototype, measure=proto.getBoundingClientRect;
    let reads=0;
    proto.getBoundingClientRect=function(...args) {
      if(bar.contains(this)) reads++;
      return measure.apply(this,args);
    };
    try {
      for(let i=0;i<32;i++) {
        mix.setAttribute("aria-disabled","false");
        await Promise.resolve();
      }
    } finally {proto.getBoundingClientRect=measure}
    const stillHeld=bar.hasAttribute("data-gl-pressed");
    contact("pointerup",saved);
    const drag={stillHeld,reads,value:dock.value,changes:changes.slice()};
    for (const layer of layers) layer.destroy?.();
    dock.destroy();
    return {first,availability,blocked,held,same,transient,recovery,drag};
  });
}

// Cover the normal ink and, when present, its selected-lens variant.
function matchesInk({ink,icons},muted) {
  const opacity=id=>id===muted ? .45 : 1;
  return ink.length>=3 && ink.length%3===0 && icons.length*3===ink.length*2 &&
    ink.every(([text,value],i)=>text===["Home","Mix","Saved"][i%3] && value===opacity(text.toLowerCase())) &&
    icons.every(([id,value,selected],i)=>id===["mix","saved"][i%2] &&
      value===opacity(id) && !(id===muted && selected));
}
function check(result,totals) {
  const {first,availability,blocked,held,same,transient,recovery,drag}=result;
  assert.ok(matchesInk(first));
  assert.deepEqual(blocked,[]);
  assert.equal(availability.length,5);
  for(const {tab,wakes,css,disabled,cached,restores,enabled} of availability) {
    totals.changes++;
    totals.singleInvalidations+=Number(wakes===1 && restores===1);
    totals.correctCSS+=Number(css===.45);
    totals.correctArtwork+=Number(matchesInk(disabled,tab) && matchesInk(enabled));
    assert.deepEqual(cached,{ink:[],icons:[]});
  }
  assert.ok(same.wasHeld && transient.wasHeld && recovery.wasHeld);
  assert.deepEqual(transient.changes,[]);
  assert.equal(transient.value,same.value);
  assert.deepEqual(recovery.changes,["saved"]);
  assert.equal(recovery.value,"saved");
  totals.trials++;
  totals.correctHeldArtwork+=Number(matchesInk(held,"mix"));
  totals.taps+=Number(same.value==="mix" && same.changes.join()==="mix");
  totals.drags+=Number(drag.stillHeld && drag.value==="saved" && drag.changes.join()==="saved");
  totals.dockBoundsReads+=drag.reads;
}
const report={};
for(const engine of [chromium,webkit,firefox]){
  const browser=await engine.launch();
  try {
    const totals={trials:0,changes:0,singleInvalidations:0,correctCSS:0,correctArtwork:0,
      correctHeldArtwork:0,taps:0,drags:0,dockBoundsReads:0};
    report[engine.name()]={version:browser.version(),totals};
    for(const width of [390,820]) for(const theme of ["light","dark"]) for(const reduced of [false,true]){
      const page=await browser.newPage({viewport:{width,height:844},deviceScaleFactor:2,hasTouch:true,
        colorScheme:theme,reducedMotion:reduced?"reduce":"no-preference"});
      const dir=theme==="dark"?"rtl":"ltr";
      const result=await run(page,dir);
      check(result,totals);
      await page.close();
    }
    if(!baseline) assert.deepEqual(totals,{trials:8,changes:40,singleInvalidations:40,correctCSS:40,
      correctArtwork:40,correctHeldArtwork:8,taps:8,drags:8,dockBoundsReads:0},engine.name());
  } finally {await browser.close()}
}
console.log(JSON.stringify(report,null,2));
