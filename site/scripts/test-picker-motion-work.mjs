// Animate one segmented control with a virtual display clock. Optionally
// compare with another built package at every frame, including reversals.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

async function bundle(dir) {
  const root=resolve(dir);
  const {outputFiles}=await build({entryPoints:[join(root,"picker.mjs")],
    bundle:true,write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
  return {js:outputFiles[0].text,css:await readFile(join(root,"layout.css"),"utf8")};
}
const current=await bundle(process.argv[2] ?? fileURLToPath(new URL("../../ports/web/",import.meta.url)));
const previous=process.argv[3] && await bundle(process.argv[3]);

// A warm text strip should see live CSS changes without requesting
// new computed declarations on every frame.
function inkWork(scaled=false) {
  const group=document.body.appendChild(document.createElement("div"));
  group.className="gl-segmented";
  group.style.cssText="width:300px;color:black;color-scheme:light";
  group.innerHTML=["Day","Week","Month"].map(text=>'<button role="radio">'+text+'</button>').join("");
  const picker=controls.mountPicker(group,()=>{});
  picker.update(0);
  const [ink,lens]=picker.layers, box=group.getBoundingClientRect();
  const read=()=>ink.material(box,2,false).foregroundKey;
  const computed=window.getComputedStyle;
  let calls=0;
  window.getComputedStyle=(...args)=>{calls++;return computed(...args)};
  try {
    for(let i=0;i<120;i++) if(read()!==1) throw Error("Unchanged artwork repainted");
    const warm=calls, x=lens.paintBounds().x;
    group.style.colorScheme="dark";
    if(read()!==2) throw Error("Stale track");
    group.firstElementChild.style.fontSize="15px";
    if(read()!==3) throw Error("Stale type");
    group.dir="rtl";
    if(read()!==4 || lens.paintBounds().x-x!==200) throw Error("Stale direction");
    group.remove();
    group.firstElementChild.style.color="red";
    document.body.appendChild(group);
    if(read()!==5) throw Error("Stale ink after reattachment");
    if(scaled) {
      // Equal device-pixel sizes must preserve the type and the rail.
      const raster=scale=>{
        const bounds=group.getBoundingClientRect();
        ink.material(bounds,1/scale,false); // Force fresh artwork.
        return ink.material(bounds,2/scale,false).foreground.toDataURL();
      };
      const original=raster(1);
      for(const scale of [.5,2]) {
        group.style.transform="scale("+scale+")";
        if(raster(scale)!==original) throw Error("Scaled artwork changed at "+scale);
      }
      group.style.transform="";
      // A hidden option must not reappear in a cached strip at pickup.
      // Leave that strip to the DOM until all labels are visible again.
      const radio=group.lastElementChild;
      for(const property of ["visibility","display"]) {
        radio.style[property]=property==="visibility"?"hidden":"none";
        const blank=ink.material(box,2,false).foreground;
        if(blank.getContext("2d").getImageData(0,0,blank.width,blank.height).data.some(Boolean))
          throw Error("Hidden radio in optical artwork: "+property);
        radio.style.removeProperty(property);
        if(raster(1)!==original) throw Error("Radio did not return");
      }
    }
    return {warm,total:calls};
  } finally {
    window.getComputedStyle=computed;
    picker.destroy();
    group.remove();
  }
}

function probe({rtl,cancel,hz,reduce,scale=1}) {
  const group=document.body.appendChild(document.createElement("div"));
  group.className="gl-segmented";
  group.setAttribute("role","radiogroup");
  group.dir=rtl?"rtl":"ltr";
  group.style.width="300px";
  if(scale!==1) group.style.cssText+="transform-origin:top left;transform:scale("+scale+")";
  group.innerHTML=["Day","Week","Month"].map(text=>'<button role="radio">'+text+'</button>').join("");
  const buttons=[...group.children], frames=new Map(), path=[], edits=[];
  let now=1000,id=0,wakes=0;
  const {requestAnimationFrame:request,cancelAnimationFrame:stop}=window;
  window.requestAnimationFrame=fn=>{frames.set(++id,fn);return id};
  window.cancelAnimationFrame=key=>frames.delete(key);
  Object.defineProperty(performance,"now",{configurable:true,value:()=>now});

  const writes={index:0,lift:0,stretch:0,duplicates:0,exponentials:0};
  const exp=Math.exp;
  Math.exp=x=>{writes.exponentials++;return exp(x)};
  const original=group.style.setProperty;
  group.style.setProperty=function(name,value,...args) {
    if(name==="--gl-index" || name==="--gl-lift" || name==="--gl-picker-stretch") {
      writes[name==="--gl-picker-stretch"?"stretch":name.slice(5)]++;
      if(this.getPropertyValue(name)===String(value)) writes.duplicates++;
    }
    return original.call(this,name,value,...args);
  };
  const picker=controls.mountPicker(group,i=>{edits.push(i);picker.update(i)},
    {invalidate:()=>wakes++,foreground:"dom"});
  const [lens]=picker.layers;
  picker.update(0);
  const index=()=>group.style.getPropertyValue("--gl-index");
  const lift=()=>group.style.getPropertyValue("--gl-lift");
  if(index()!=="0" || lift()!=="0") throw Error("Missing initial selection");
  const box=group.getBoundingClientRect();
  function send(type,step,target=buttons[0]) {
    const event=new PointerEvent("pointer"+type,{pointerId:7,pointerType:"touch",isPrimary:true,button:0,
      buttons:type==="up" || type==="cancel"?0:1,bubbles:true,cancelable:true,
      clientX:box.x+(50+(rtl?200-step:step))*scale,clientY:box.y+22*scale});
    Object.defineProperty(event,"timeStamp",{value:now});
    target.dispatchEvent(event);
  }
  function tick() {
    now+=1000/hz;
    for(const key of [...frames.keys()]) {
      const draw=frames.get(key);
      frames.delete(key);
      draw?.(now);
    }
    const face=getComputedStyle(group,"::after");
    const active=lens.enabled();
    if(active) {
      lens.material(box);
      const b=lens.paintBounds();
      const center=box.left+(parseFloat(face.left)+parseFloat(face.width)/2)*scale;
      if(Math.abs(center-b.x-b.width/2)>.08 || Math.abs((parseFloat(face.width)-4)*scale-b.width)>.08 ||
          Math.abs(parseFloat(face.height)*scale-b.height)>.08)
        throw Error("The face and the lens lost alignment");
    }
    path.push([index(),lift(),face.left,face.width,face.height,face.backgroundColor,
      active && lens.paintBounds(),lens.needsFrame(),frames.size,wakes,edits.length,
      buttons.indexOf(document.activeElement),buttons.map(b=>[b.tabIndex,b.getAttribute("aria-checked"),
        b.hasAttribute("data-pressed"),b.hasAttribute("data-gl-emphasis")])]);
  }
  send("down",0);
  for(let i=0;i<hz/2;i++) tick();
  if(index()!=="0" || lift()!==(reduce?"0":"1")) throw Error("Unexpected held position");
  // Traverse twice with a reversal. The binding stays put through the drag.
  const duration=hz/2;
  for(let i=1;i<=3*duration;i++) {
    send("move",(i<=duration?i:i<=2*duration?2*duration-i:i-2*duration)*200/duration);
    tick();
    // A long press must not consume the widening phase before travel starts.
    if(!reduce && (i===hz/10 || i===hz/4)) {
      const stretch=parseFloat(group.style.getPropertyValue("--gl-picker-stretch"));
      if(!(i===hz/10 ? stretch>0 && stretch<4 : stretch>7 && stretch<=8))
        throw Error(`Unexpected stretch ${stretch}px at ${i*1000/hz}ms of travel`);
    }
  }
  if(edits.length || (!reduce && Number(index())<1.4)) throw Error("Unexpected preview");
  send(cancel?"cancel":"up",200);
  for(let i=0;i<hz;i++) tick();
  if(edits.join()!==(cancel?"":"2") || index()!==(cancel?"0":"2") || lift()!=="0" ||
      frames.size || lens.enabled()) throw Error("Unexpected release");
  const drag={...writes};
  // Reverse the host binding twice before a paint, then land at the center.
  for(let i=0;i<hz;i++) {
    if(i===0) picker.update(cancel?2:0);
    if(i===6) {picker.update(cancel?0:2);picker.update(1);}
    tick();
  }
  if(index()!=="1" || lift()!=="0" || frames.size || lens.enabled()) throw Error("Stale binding");
  const host=Object.fromEntries(Object.entries(writes).map(([k,v])=>[k,v-drag[k]]));
  Math.exp=exp;
  if(scale!==1) {
    // At 100 pt/s the SwiftUI face still widens about 3 pt, holds a
    // smaller stretch during travel, then relaxes under a still finger.
    const touch=(type,x)=>send(type,x,buttons[1]);
    const stretch=()=>parseFloat(group.style.getPropertyValue("--gl-picker-stretch") || "0");
    edits.length=0;
    touch("down",100);
    for(let i=0;i<hz/2;i++) tick();
    let peak=0;
    for(let i=1;i<=hz;i++) {
      touch("move",100+i*100/hz);
      tick();
      peak=Math.max(peak,stretch());
    }
    if(peak<2.75 || peak>3.25 || stretch()!==1) throw Error("Lost slow picker stretch");
    for(let i=0;i<hz/2;i++) tick();
    if(stretch()!==0 || lift()!=="1") throw Error("Stretch outlasted motion");
    touch("cancel",200);
    for(let i=0;i<hz;i++) tick();
    if(edits.length || index()!=="1" || frames.size) throw Error("Slow drag survived cancellation");
    // Catch a moving face over the unselected middle radio. Underlying
    // values change only on lift, even after a turn through the pickup.
    picker.update(2);
    for(let i=0;i<hz/20;i++) tick();
    const caught=Number(index());
    if(!(caught>1.3 && caught<1.5)) throw Error("Expected a straddling selection");
    touch("down",120);
    tick();
    if(Number(index())!==caught || !lens.enabled()) throw Error("Lost moving picker at pickup");
    for(const dx of [-40,20,0]) {
      touch("move",120+dx);
      for(let i=0;i<hz/2;i++) tick();
      if(edits.length || Math.abs(Number(index())-caught-dx/100)>.001)
        throw Error("Picker lost its pickup offset after a reversal");
    }
    touch(cancel?"cancel":"up",120);
    for(let i=0;i<hz;i++) tick();
    if(edits.join()!==(cancel?"":"1") || index()!==(cancel?"2":"1") || lens.enabled() || frames.size)
      throw Error("Re-gripped picker did not land once");
    // The uncovered part of that same radio must still be a label press.
    picker.update(1);
    for(let i=0;i<hz;i++) tick();
    picker.update(2);
    for(let i=0;i<hz/20;i++) tick();
    touch("down",60);
    tick();
    if(Number(index())<=caught || lens.enabled()) throw Error("A label caught a distant picker");
    touch("cancel",60);
  }
  picker.destroy();
  if(index() || lift() || group.style.getPropertyValue("--gl-picker-stretch")) throw Error("Leaked inline selection");
  group.remove();
  delete performance.now;
  window.requestAnimationFrame=request;
  window.cancelAnimationFrame=stop;
  return {path,work:{drag,host}};
}

for(const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    for(const reduce of [false,true]) {
      async function open({css,js}) {
        const page=await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:2,
          hasTouch:true,reducedMotion:reduce?"reduce":"no-preference"});
        await page.setContent("<style>"+css+"</style>");
        await page.addScriptTag({content:js});
        return page;
      }
      const page=await open(current), baseline=previous && await open(previous);
      if(!reduce) {
        const requests=await page.evaluate(inkWork,true);
        assert(requests.total<=5,"Expected at most one live style per label, group and track");
        console.error(engine.name(),"computed style requests",{before:baseline && await baseline.evaluate(inkWork),after:requests});
      }
      for(const hz of [60,120]) for(const rtl of [false,true]) for(const cancel of [false,true]) {
        const args={hz,rtl,cancel,reduce};
        const {path,work:after}=await page.evaluate(probe,args);
        const prior=baseline && await baseline.evaluate(probe,args);
        assert.equal(path.length,hz*4);
        if(prior) assert.deepEqual(path,prior.path);
        for(const phase of ["drag","host"]) {
          assert.equal(after[phase].duplicates,0);
          if(prior) {
            const old=prior.work[phase];
            assert.equal(after[phase].index+after[phase].lift,old.index+old.lift-old.duplicates);
            assert(after[phase].exponentials<=old.exponentials);
          }
        }
        assert.equal(after.host.lift,0);
        assert.equal(after.host.stretch,0);
        if(reduce) assert.equal(after.drag.stretch,0);
        const trace=createHash("sha256").update(JSON.stringify(path)).digest("hex");
        console.log(JSON.stringify({browser:engine.name(),version:browser.version(),...args,
          frames:path.length,before:prior?.work,after,trace}));
      }
      if(!reduce) {
        await page.setViewportSize({width:820,height:844});
        for(const scale of [.5,2]) for(const rtl of [false,true])
          for(const hz of [60,120]) for(const cancel of [false,true])
            await page.evaluate(probe,{hz,rtl,scale,cancel});
      }
      for(const p of [page,baseline].filter(Boolean)) {
        assert.deepEqual(await p.pageErrors(),[]);
        await p.close();
      }
    }
  } finally {await browser.close()}
}
