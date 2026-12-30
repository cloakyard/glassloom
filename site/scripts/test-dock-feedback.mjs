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
      <button id="mix" role="tab" aria-controls="p2" aria-disabled="false"><svg aria-hidden="true"><title>Shuffle</title></svg><span>Mix</span></button>
    </div>
    <div data-gl-section="extra" role="tablist" aria-label="More">
      <button id="saved" role="tab" aria-controls="p3"><svg><desc>Bookmark</desc></svg><span>Saved</span></button>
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
    const contact=(name,button,outside=false,x,pointerType="touch")=>{
      const b=button.getBoundingClientRect();
      button.dispatchEvent(new PointerEvent(name,{bubbles:true,cancelable:true,isPrimary:true,pointerId:73,
        pointerType,button:0,buttons:name==="pointerup"?0:1,clientX:x ?? b.x+b.width/2,
        clientY:outside ? b.bottom+16 : b.y+b.height/2}));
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
    // On tablet the whole label changes tint when the pen leaves
    // or re-enters the row. Do not repaint a sleeping surface by hand.
    const turns=[];
    if (innerWidth===820) {
      dock.update({selection:"saved"});
      saved.focus();
      bar.style.setProperty("--gl-editor-tint","#ee0000");
      async function settle() {
        for(let i=0;i<180;i++) {
          await frame();
          if(!dock.pressurePending && !dock.indicator.getAnimations().length) return;
        }
        throw Error("Dock did not settle");
      }
      function accent() {
        icons=[];
        const box=bar.getBoundingClientRect();
        const {foreground}=plate.material(box,2,dark);
        const ctx=foreground.getContext("2d");
        // Count accent pixels on the actual offscreen plate. Spare a
        // margin at either edge for the expansion of a held tab.
        return [home,mix,saved].filter(tab=>{
          const b=tab.getBoundingClientRect();
          const x=Math.round((b.left+b.width/2-box.left)*foreground.width/box.width);
          const half=Math.round(b.width*foreground.width/box.width*.38);
          const {data}=ctx.getImageData(x-half,0,2*half,foreground.height);
          let count=0;
          for(let i=0;i<data.length;i+=4) if(data[i]>160 && data[i+1]<80 && data[i+2]<80) count++;
          return count>10;
        }).map(tab=>tab.id).join();
      }
      function selected() {
        const current=bar.querySelector('[aria-selected="true"]');
        if(current?.id!==dock.value || current!==document.activeElement ||
            ![home,mix,saved].every(tab=>
              tab.getAttribute("aria-selected")===String(tab===current) &&
              document.getElementById(tab.getAttribute("aria-controls")).hidden===(tab!==current)))
          throw Error("Tab focus, selection and visible panel disagree");
        return dock.value;
      }
      const pen=(name,outside)=>contact(name,name==="pointerdown"?saved:mix,outside,undefined,"pen");
      for(const reenter of [false,true]){
        await settle();
        changes=[];
        pen("pointerdown");
        pen("pointermove");
        await settle();
        let drawn=accent();
        const start=drawn,steps=[];
        for(const outside of reenter?[true,true,false,false]:[true,true]){
          invalidations=0;
          pen("pointermove",outside);
          await frame();
          if(invalidations) drawn=accent();
          steps.push({outside,wakes:invalidations,drawn,highlight:bar.querySelector("[data-gl-highlight]")?.id,
            selected:selected(),changes:changes.length});
        }
        pen("pointerup",!reenter);
        await settle();
        turns.push({start,steps,value:selected(),changes:[...changes],rest:accent()});
      }
      for(const edge of [home,saved]){
        const x=edge.getBoundingClientRect().left<mix.getBoundingClientRect().left ? 2 : innerWidth-2;
        changes=[];
        contact("pointerdown",mix);
        contact("pointermove",edge,false,x);
        await settle();
        if(accent()!==edge.id || selected()!=="mix" || changes.length)
          throw Error("A tablet overpull must tint only the end label");
        contact("pointermove",edge,true);
        await settle();
        if(accent()!==edge.id || selected()!=="mix" || changes.length)
          throw Error("An acquired drag lost the label when leaving the row");
        contact("pointerup",edge,false,x);
        await settle();
        if(accent()!=="mix" || selected()!=="mix" || changes.length)
          throw Error("Outside lift must restore the original tint without switching panels");
      }
    }
    for (const layer of layers) layer.destroy?.();
    dock.destroy();
    return {first,availability,blocked,held,same,transient,recovery,drag,turns};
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
function check(result,totals,vertical) {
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
  for(const [index,{start,steps,value,changes,rest}] of result.turns.entries()) {
    assert.equal(start,"mix");
    assert.equal(steps.length,index?4:2);
    for(const [i,step] of steps.entries()) {
      const target=step.outside?"saved":"mix";
      assert.equal(step.highlight,target);
      assert.equal(step.selected,"saved");
      assert.equal(step.changes,0);
      if(i%2===0) {
        vertical.changes++;
        vertical.singleWakes+=Number(step.wakes===1);
        vertical.correctTint+=Number(step.drawn===target);
      } else {
        assert.equal(step.wakes,0);
        assert.equal(step.drawn,steps[i-1].drawn);
        vertical.idleRepeats++;
      }
    }
    assert.equal(value,index?"mix":"saved");
    assert.equal(rest,value);
    assert.deepEqual(changes,index?["mix"]:[]);
    vertical.releases++;
  }
}
const report={};
for(const engine of [chromium,webkit,firefox]){
  const browser=await engine.launch();
  try {
    const totals={trials:0,changes:0,singleInvalidations:0,correctCSS:0,correctArtwork:0,
      correctHeldArtwork:0,taps:0,drags:0,dockBoundsReads:0};
    const counts=()=>({changes:0,singleWakes:0,correctTint:0,idleRepeats:0,releases:0});
    const vertical={standard:counts(),reduced:counts()};
    report[engine.name()]={version:browser.version(),totals,vertical};
    for(const width of [390,820]) for(const theme of ["light","dark"]) for(const reduced of [false,true]){
      const page=await browser.newPage({viewport:{width,height:844},deviceScaleFactor:2,hasTouch:true,
        colorScheme:theme,reducedMotion:reduced?"reduce":"no-preference"});
      const dir=theme==="dark"?"rtl":"ltr";
      const result=await run(page,dir);
      check(result,totals,reduced?vertical.reduced:vertical.standard);
      await page.close();
    }
    if(!baseline) assert.deepEqual(totals,{trials:8,changes:40,singleInvalidations:40,correctCSS:40,
      correctArtwork:40,correctHeldArtwork:8,taps:8,drags:8,dockBoundsReads:0},engine.name());
    if(!baseline) for(const mode of Object.values(vertical)) assert.deepEqual(mode,
      {changes:6,singleWakes:6,correctTint:6,idleRepeats:6,releases:4},engine.name());
  } finally {await browser.close()}
}
console.log(JSON.stringify(report,null,2));
