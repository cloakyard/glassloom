// Measure the projected lens at the input stamps visible in the SwiftUI
// recording. The separate WebGL comparison measures rendered pixels.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {basename,join,resolve} from "node:path";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

const root=resolve(process.argv[2] || "ports/web");
const {outputFiles}=await build({entryPoints:[join(root,"picker.mjs")],bundle:true,write:false,
  format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
const css=await readFile(join(root,"layout.css"),"utf8");
const previous=process.argv.includes("--baseline");
const validation=process.argv.includes("--validation");
const speeds=validation ? [140,270,420] : [180,100,360];
const studies=[];
for(const device of ["iPhone","iPad"]) for(const mode of ["light","dark"]) {
  const folder="../../evidence/verification/picker/travel/"+(validation?"validation/":"");
  const file=new URL(folder+device+"-"+mode+".json",import.meta.url);
  const {conditions,runs}=JSON.parse(await readFile(file,"utf8"));
  assert.equal(conditions.backdrop,mode);
  assert.equal(conditions.platform,device==="iPhone"?"iOS":"iPadOS");
  assert.equal(!!conditions.pickerValidation,validation);
  assert.deepEqual(runs.map(r=>r.speed),speeds.flatMap(s=>[s,s]));
  assert.deepEqual(runs.map(r=>r.start),[0,2,0,2,0,2]);
  studies.push({device,mode,conditions,runs});
}

function replay({runs,hz}) {
  const group=document.querySelector(".gl-segmented");
  const options=[...group.children], errors=[];
  const pending=new Map();
  let now=1000, key=0;
  window.requestAnimationFrame=fn=>{pending.set(++key,fn);return key};
  window.cancelAnimationFrame=id=>pending.delete(id);
  Object.defineProperty(performance,"now",{value:()=>now,configurable:true});
  function draw(time) {
    now=time;
    for(const id of [...pending.keys()]) {
      const callback=pending.get(id);
      pending.delete(id);
      callback?.(time);
    }
  }
  for(const {samples,frames,start,speed} of runs) {
    const edits=[];
    const picker=controls.mountPicker(group,i=>{edits.push(i);picker.update(i);},
      {foreground:"dom",invalidate:()=>{}});
    picker.update(start);
    const [lens]=picker.layers;
    const box=group.getBoundingClientRect(),origin=now;
    const byIndex=new Map(frames.map(([i,c,w])=>[i,[c,w]]));
    let tick=1, previousCenter;
    for(const [i,[ms,x]] of samples.entries()) {
      while(tick*1000/hz<ms-.0001) draw(origin+tick++*1000/hz);
      now=origin+ms;
      const phase=i===0?"down":i===samples.length-1?"up":"move";
      const event=new PointerEvent("pointer"+phase,{pointerId:9,pointerType:"touch",
        isPrimary:true,button:0,buttons:phase==="up"?0:1,bubbles:true,cancelable:true,
        clientX:box.left+x-34,clientY:box.top+22});
      Object.defineProperty(event,"timeStamp",{value:now});
      options[start].dispatchEvent(event);
      if(!byIndex.has(i)) continue;
      draw(now);
      if(edits.length || options[start].getAttribute("aria-checked")!=="true" || !lens.enabled())
        throw Error("Lost grip or committed during drag");
      lens.material(box);
      const b=lens.paintBounds(),center=b.x-box.x+34+b.width/2;
      const style=getComputedStyle(group,"::after");
      const cssCenter=34+parseFloat(style.left)+parseFloat(style.width)/2;
      if(Math.abs(center-cssCenter)>.05 || Math.abs(b.width-(parseFloat(style.width)-4))>.05 ||
         b.width<103.9 || b.width>112.1 || b.height!==44) throw Error("Lens and CSS diverged");
      const [c,w]=byIndex.get(i);
      // The native width scan is 7 points above the center of the capsule.
      const width=b.width-b.height+2*Math.sqrt((b.height/2)**2-7**2);
      errors.push([speed,start,Math.abs(c-center),Math.abs(w-width),i,c,center,previousCenter]);
      previousCenter=c;
    }
    for(let i=0;i<hz;i++) draw(now+1000/hz);
    if(edits.join()!==String(2-start) || pending.size || lens.enabled() ||
       group.getBoundingClientRect().width!==252 || Math.abs(parseFloat(getComputedStyle(group,"::after").width)-84)>.05)
      throw Error("Incorrect commit or unsettled lens "+[edits,pending.size,lens.enabled(),getComputedStyle(group,"::after").width]);
    picker.destroy();
    if(group.style.getPropertyValue("--gl-picker-stretch")) throw Error("Stale stretch after destruction");
  }
  return errors;
}

function summary(rows) {
  const metrics=[2,3].map(k=>{
    const a=rows.map(row=>row[k]).sort((a,b)=>a-b);
    return [a.reduce((s,v)=>s+v,0)/a.length,a[Math.ceil(.95*a.length)-1],a.at(-1)].map(n=>+n.toFixed(4));
  });
  // Keep every stamp in the score. A repeated native position during
  // a fast drag can dominate the peak even when the Web lens moves.
  const [speed,start,,,index,native,web,previousNative]=rows.reduce((a,b)=>a[2]>=b[2]?a:b);
  return {samples:rows.length,center:metrics[0],width:metrics[1],
    peakCenter:{speed,start,index,native,web,previousNative}};
}

for(const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    for(const hz of [60,120]) {
      const errors=[],captures={};
      for(const {device,mode,conditions:c,runs} of studies) {
        const page=await browser.newPage({viewport:{width:c.width,height:c.height},
          deviceScaleFactor:c.scale,hasTouch:true,colorScheme:mode});
        await page.setContent('<style>'+css+'</style><div role="radiogroup" class="gl-segmented" style="width:252px">'+
          ["Near","Mid","Far"].map(s=>'<button role="radio">'+s+'</button>').join("")+'</div>');
        await page.addScriptTag({content:outputFiles[0].text});
        const rows=await page.evaluate(replay,{runs,hz});
        assert.deepEqual(await page.pageErrors(),[]);
        await page.close();
        assert.equal(rows.length,runs.reduce((sum,r)=>sum+r.frames.length,0));
        captures[device+"-"+mode]=summary(rows);
        errors.push(...rows);
      }
      const bySpeed=speeds.map(speed=>({speed,...summary(errors.filter(r=>r[0]===speed))}));
      const all=summary(errors);
      console.log(JSON.stringify({package:basename(root),engine:engine.name(),version:browser.version(),
        hz,all,speeds:bySpeed,captures}));
      if(!previous) {
        // Keep score on both the full trace and the fastest drags.
        assert(all.center[0]<1.5 && all.center[1]<4.5, "Excess travel lag");
        assert(all.width[0]<.85 && all.width[1]<2.1 && all.width[2]<3.2, "Excess width error");
        assert(bySpeed.every(s=>s.center[0]<3 && s.width[0]<1.25));
      }
    }
  } finally {await browser.close();}
}
