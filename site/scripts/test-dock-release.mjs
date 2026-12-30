// Compare two lifts 1 ms apart. A pressure threshold must not change the
// shape of a contact that is otherwise identical. Sample the actual face
// before clipping, using the dock's live layer to update optical geometry.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

const baseline=process.argv.includes("--baseline");
const work=process.argv.includes("--work");
const root=resolve(process.argv[2] ?? fileURLToPath(new URL("../../ports/web/",import.meta.url)));
const {outputFiles}=await build({stdin:{resolveDir:root,contents:`
  export {mountTabDock} from "./navigation.mjs";
  export {mountPicker} from "./picker.mjs";
  export {tabDockLayers} from "./dock-lens.mjs";`},
  bundle:true,write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
const css=await Promise.all(["layout","editor"].map(file=>readFile(join(root,file+".css"),"utf8")));

function probe({picker,mirror,slot,spring,hold,skip,selected,cancel,reduce,work,drift,wash,dx=0}) {
  const bar=document.createElement("nav");
  document.body.prepend(bar);
  const group=bar.appendChild(document.createElement("div"));
  group.dataset.glSection="main";
  group.role=picker ? "radiogroup" : "tablist";
  bar.dir=mirror ? "rtl" : "ltr";
  // Give the resting tablet face the same 4 px inset as the optical wash.
  bar.style.cssText="box-sizing:border-box;padding-inline:4px;--gl-tab-height:44px;--gl-tab-face-inset:4;width:"+(8+slot*3)+"px";
  if(wash) {
    bar.style.setProperty("--gl-tab-wash","#000");
    bar.style.setProperty("--gl-tab-pressed-wash","#fff");
  }
  const buttons=["A","B","C"].map(label=>{
    const button=group.appendChild(document.createElement("button"));
    button.textContent=button.id=label;
    button.role=picker ? "radio" : "tab";
    button.style.flex="0 0 "+slot+"px";
    if(!picker) button.setAttribute("aria-controls","p"+label);
    return button;
  });
  const events=[];
  const ctrl=picker ? controls.mountPicker(group,i=>{events.push(i);ctrl.update(i)},{dock:{spring}})
    : controls.mountTabDock(bar,{adaptive:{spring},onChange:key=>events.push("ABC".indexOf(key))});
  if(picker) ctrl.update(0);
  const layers=picker ? ctrl.layers : controls.tabDockLayers(ctrl);
  const marker=bar.querySelector(".gl-selection"),face=marker.firstElementChild;
  const timeline=document.timeline, pending=new Map();
  const {requestAnimationFrame:request,cancelAnimationFrame:cancelFrame}=window;
  let now=1000,id=0,animation,start;
  Object.defineProperty(performance,"now",{configurable:true,value:()=>now});
  Object.defineProperty(timeline,"currentTime",{configurable:true,get:()=>now});
  window.requestAnimationFrame=fn=>{pending.set(++id,fn);return id};
  window.cancelAnimationFrame=i=>pending.delete(i);
  const bounds=bar.getBoundingClientRect();
  const button=buttons[selected?0:2], box=button.getBoundingClientRect();
  function contact(type,dx=0) {
    const evt=new PointerEvent(type,{pointerType:"touch",pointerId:7,isPrimary:true,button:0,
      buttons:+(type==="pointerdown" || type==="pointermove"),bubbles:true,cancelable:true,clientX:box.x+box.width/2+dx,clientY:box.y+box.height/2});
    Object.defineProperty(evt,"timeStamp",{value:now});
    button.dispatchEvent(evt);
  }
  const tones=[];
  function frame(t) {
    now=1000+t;
    if(document.timeline.currentTime!==now) throw Error("Lost the dock replay clock");
    const glide=marker.getAnimations()[0];
    if(glide) {
      if(animation!==glide) {
        glide.pause();
        start=now-(glide.currentTime??0);
        animation=glide;
      }
      const duration=glide.effect.getTiming().duration;
      glide.currentTime=Math.min(duration,now-start);
      if(now-start>=duration) glide.onfinish?.();
    }
    for(const key of [...pending.keys()]) {
      const cb=pending.get(key);
      pending.delete(key);
      cb?.(now);
    }
    const {foreground}=layers[0].material(bounds,2,matchMedia("(prefers-color-scheme:dark)").matches);
    if(wash) {
      // Sample the plate above the labels and outside the selection.
      tones.push(foreground.getContext("2d").getImageData(foreground.width/2,3,1,1).data[0]);
    }
    const r=face.getBoundingClientRect();
    return [r.x+r.width/2,r.width,r.height];
  }
  if(Math.abs(box.width-slot)>.01 || document.elementFromPoint(box.x+box.width/2,box.y+box.height/2)!==button)
    throw Error("Test missed the intended button");
  if((bar.dataset.glSpace==="tablet")!==(innerWidth===820)) throw Error("Wrong bar size");
  let exponentials=0;
  const exp=Math.exp;
  if(work) Math.exp=t=>{exponentials++;return exp(t)};
  frame(0);
  contact("pointerdown");
  frame(0);
  if(!skip) for(let t=1000/120;t<hold;t+=1000/120) frame(t);
  if(events.length) throw Error("Selection changed before lift");
  const raised=skip ? null : frame(hold);
  now=1000+hold;
  if(dx) contact("pointermove",dx);
  const tracking=bar.hasAttribute("data-gl-tracking");
  contact(cancel?"pointercancel":"pointerup",dx);
  let landed;
  const path=Array.from({length:73},(_,i)=>{
    const t=1000*i/120, point=frame(hold+t);
    if(ctrl.lift===0) landed??=t;
    return point;
  });
  if(drift) {
    // Stay inside the selected button but give the two shoulders
    // different return curves. Catch them in flight and after rest.
    let t=hold+1400;
    const advance=ms=>path.push(frame(t+=ms));
    advance(0);
    contact("pointerdown");
    advance(96);
    contact("pointermove",mirror?-17:17);
    advance(16);
    contact("pointerup",mirror?-17:17);
    for(const delay of [40,1000]) {
      advance(delay);
      contact("pointerdown");
      for(let i=0;i<16;i++) advance(1000/120);
      contact("pointerup");
      for(let i=0;i<16;i++) advance(1000/120);
    }
  }
  const rest=frame(hold+(drift?5000:2000));
  if(wash) {
    const ramp=values=>values.some(v=>v>5 && v<250);
    const peak=tones.indexOf(255);
    if(reduce ? tones.some(Boolean) : tones[0] || tones.at(-1) || peak<0 ||
       !ramp(tones.slice(0,peak)) || !ramp(tones.slice(peak)))
      throw Error("Incorrect pressure tint "+tones);
  }
  const active=buttons.findIndex(btn=>btn.getAttribute(picker?"aria-checked":"aria-selected")==="true");
  const end=buttons[cancel||selected ? 0 : 2].getBoundingClientRect();
  if(Math.abs(rest[0]-end.x-end.width/2)>.1 || Math.abs(rest[1]-end.width)>.1 ||
      Math.abs(rest[2]-36)>.1 || pending.size)
    throw Error("Selection did not settle "+JSON.stringify({rest,end,pending:pending.size}));
  // A broken dock that simply snaps to rest would pass the pairwise
  // comparison. Require motion for normal input and none when reduced.
  if(reduce) {
    if(path.some(point=>point.some((v,i)=>Math.abs(v-rest[i])>.1))) throw Error("Moving reduced selection");
  } else if(!cancel && !path.some(point=>point[2]>rest[2]+1)) throw Error("Missing release motion");
  if(!picker) layers.forEach(layer=>layer.destroy?.());
  ctrl.destroy();
  bar.remove();
  window.requestAnimationFrame=request;
  window.cancelAnimationFrame=cancelFrame;
  delete performance.now;
  delete timeline.currentTime;
  if(work) Math.exp=exp;
  return {events,active,path,rest,raised,exponentials,tracking,landed};
}

function difference(before,after) {
  return [0,1,2].map(j=>Math.max(...before.map((p,i)=>Math.abs(p[j]-after[i][j]))));
}
const results={};
for(const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({viewport:{width:820,height:1180},deviceScaleFactor:2});
    const rows=[];
    await page.setContent(`<!doctype html><style>${css.join("\n")}</style>
      <div id="pA"></div><div id="pB"></div><div id="pC"></div>`);
    await page.addScriptTag({content:outputFiles[0].text});
    async function run(opts) {
      const result=await page.evaluate(probe,{...opts,work});
      assert.deepEqual(result.events,opts.cancel||opts.selected ? [] : [2]);
      assert.equal(result.active,opts.cancel||opts.selected ? 0 : 2);
      return result;
    }
    for(const width of [390,820]) {
      await page.setViewportSize({width,height:844});
      await page.emulateMedia({reducedMotion:"no-preference"});
      // At lift a slight drift may just meet the 6 pt drag threshold.
      // With no time to build strain, both land like the stationary hold.
      if(!baseline) for(const dx of [0,-5,-6]) for(const releaseDuration of [undefined,120]) {
        const {tracking,landed}=await run({hold:300,slot:81,dx,spring:{releaseDuration}});
        assert.equal(tracking,dx===-6);
        const expected=releaseDuration ? 70 : width===820 ? 348 : 193;
        assert(Math.abs(landed-expected)<9,JSON.stringify({width,dx,releaseDuration,landed}));
      }
      for(const picker of [false,true]) for(const mirror of [false,true]) {
        await page.emulateMedia({colorScheme:mirror?"dark":"light"});
        if(!baseline && !mirror) for(const reduce of [false,true]) {
          await page.emulateMedia({reducedMotion:reduce?"reduce":"no-preference"});
          await run({picker,slot:81,hold:450,wash:true,selected:true,reduce});
        }
        if(!baseline && width===820) {
          // On a quick two-slot tap the outer edge arrives first.
          // The opposite shoulder is still opening at 500 ms (120 Hz).
          await page.emulateMedia({reducedMotion:"no-preference"});
          const {path,rest}=await run({picker,mirror,slot:81,hold:70});
          const [x,w]=path[60], offset=(x-rest[0])*(mirror?-1:1);
          assert(rest[1]-w>3 && Math.abs(offset+(w-rest[1])/2)<.5,"Late outer edge");
          assert(path.slice(68).every(([x])=>Math.abs(x-rest[0])<.1),"Late lateral drift");
        }
        for(const [time,variant] of [
          [170],[198],[227],[256],[284],[227,{selected:true}],[227,{cancel:true}],
          [227,{spring:{releaseDuration:120}}],[259.5,{spring:{duration:400}}],[227,{reduce:true}]
        ]) {
          const options={picker,mirror,skip:mirror,slot:81,...variant};
          if(work && options.selected) options.drift=true;
          await page.emulateMedia({reducedMotion:options.reduce?"reduce":"no-preference"});
          const a=await run({...options,hold:time});
          const b=await run({...options,hold:time+1});
          const delta=difference(a.path,b.path);
          const jump=mirror || options.cancel ? null : Math.max(
            ...difference([a.raised,b.raised],[a.path[0],b.path[0]]));
          const row={width,...options,time,delta:delta.map(n=>+n.toFixed(3)),jump:jump===null ? null : +jump.toFixed(3)};
          if(!baseline) {
            assert(Math.max(...delta)<.5,JSON.stringify(row));
            if(jump!==null) assert(jump<.1,JSON.stringify(row));
          }
          if(work) row.traces=[a,b];
          rows.push(row);
        }
      }
    }
    assert.deepEqual(await page.pageErrors(),[]);
    results[engine.name()]={version:browser.version(),rows};
  } finally {await browser.close()}
}
for(const [engine,{version,rows}] of Object.entries(results))
  for(const row of rows) console.log(JSON.stringify({engine,version,...row}));
