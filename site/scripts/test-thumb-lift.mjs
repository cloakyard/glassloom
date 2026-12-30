// A settled lift must not rewrite its marker as the raised thumb travels.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

async function bundle(dir) {
  const root=resolve(dir);
  const {outputFiles}=await build({stdin:{resolveDir:root,contents:`
    export {mountSwitch} from "./switch.mjs";
    export {mountMediaSlider} from "./media-slider.mjs";`},
    bundle:true,write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
  return {js:outputFiles[0].text,css:await readFile(join(root,"layout.css"),"utf8")};
}
const current=await bundle(process.argv[2] ?? fileURLToPath(new URL("../../ports/web/",import.meta.url)));
const previous=process.argv[3] && await bundle(process.argv[3]);

function probe({slider,rtl,cancel,reduce}) {
  const host=document.body.appendChild(document.createElement("div"));
  host.dir=rtl?"rtl":"ltr";
  if(slider) host.style.width="280px";
  const field=host.appendChild(document.createElement("input"));
  field.type=slider?"range":"checkbox";
  if(slider) field.step="any";
  const frames=new Map(), path=[];
  let now=1000,id=0,invalidations=0,changes=0;
  const {requestAnimationFrame:request,cancelAnimationFrame:stop}=window;
  window.requestAnimationFrame=fn=>{frames.set(++id,fn);return id};
  window.cancelAnimationFrame=key=>frames.delete(key);
  Object.defineProperty(performance,"now",{configurable:true,value:()=>now});
  field.onchange=()=>changes++;
  const mount=slider?controls.mountMediaSlider:controls.mountSwitch;
  const ctrl=mount(field,{invalidate:()=>invalidations++});
  const {thumb,rail,layers}=ctrl;
  const railPath=[], exp=Math.exp;
  const work={css:0,flags:0,duplicateCSS:0,duplicateFlags:0,exponentials:0};
  const range={writes:0,repeats:0,inputs:0,first:null};
  if(slider) {
    // The first assignment marks a pristine native input dirty, even
    // when the thumb is still inside its pickup threshold.
    const value=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value");
    field.oninput=()=>range.inputs++;
    Object.defineProperty(field,"value",{...value,set(next) {
      range.first??=String(next);
      range.writes++;
      if(range.inputs && value.get.call(this)===String(next)) range.repeats++;
      value.set.call(this,next);
    }});
  } else {
    // Count calls including idempotent operations, which a DOM mutation
    // observer would miss. The switch uses exp for its spring envelopes.
    Math.exp=x=>{work.exponentials++;return exp(x)};
    const flags=rail.toggleAttribute;
    rail.toggleAttribute=function(name,on) {
      work.flags++;
      if(this.hasAttribute(name)===on) work.duplicateFlags++;
      return flags.call(this,name,on);
    };
    for(const method of ["setProperty","removeProperty"]) {
      const original=rail.style[method];
      rail.style[method]=function(name,...args) {
        work.css++;
        if(this.getPropertyValue(name)===String(args[0]??"")) work.duplicateCSS++;
        return original.call(this,name,...args);
      };
    }
  }
  let cssWrites=0;
  for(const method of ["setProperty","removeProperty"]) {
    const original=thumb.style[method];
    thumb.style[method]=function(name,...args) {
      if(name==="--gl-lift") cssWrites++;
      return original.call(this,name,...args);
    };
  }
  const observer=new MutationObserver(()=>{});
  observer.observe(thumb,{attributeFilter:["data-lift"],attributeOldValue:true});
  const initial=thumb.getBoundingClientRect();
  const value=()=>slider?field.valueAsNumber:field.checked;
  function send(type,distance) {
    const event=new PointerEvent(type,{pointerId:9,pointerType:"touch",isPrimary:true,button:0,
      buttons:type==="pointerup"||type==="pointercancel"?0:1,bubbles:true,cancelable:true,
      clientX:initial.x+initial.width/2+(rtl?-1:1)*distance,clientY:initial.y+initial.height/2});
    Object.defineProperty(event,"timeStamp",{value:now});
    field.dispatchEvent(event);
  }
  let writes=0,duplicates=0;
  function tick(binding=false) {
    for(const key of [...frames.keys()]) {
      const draw=frames.get(key);
      frames.delete(key);
      draw?.(now);
    }
    const lift=thumb.getAttribute("data-lift"), records=observer.takeRecords();
    writes+=records.length;
    duplicates+=records.filter((record,i)=>record.oldValue===(i+1<records.length?records[i+1].oldValue:lift)).length;
    const cssLift=thumb.style.getPropertyValue("--gl-lift");
    if(!slider && cssLift!==(lift??"")) throw Error("Switch transform lost its lift");
    const rect=thumb.getBoundingClientRect();
    const sample=[rect.x,rect.y,rect.width,rect.height,lift,rail.style.cssText,value(),changes,invalidations];
    if(slider) sample.push(range.inputs,layers[1].needsFrame(),frames.size);
    sample.push(layers[1].enabled());
    if(!binding) path.push(sample);
    if(!slider) railPath.push([rail.hasAttribute("data-gl-on"),rail.hasAttribute("data-gl-mixing"),
      getComputedStyle(rail).backgroundColor,layers[1].needsFrame(),frames.size,...(binding?sample:[])]);
    now+=10;
  }
  send("pointerdown",0);
  for(let i=0;i<65;i++) tick();
  const held=thumb.getAttribute("data-lift");
  const before=writes, beforeCSS=cssWrites;
  // Hold, reverse, then cross the far stop. Leave time for the spring to land.
  for(let i=1;i<=90;i++) {
    const step=i<=30?i:i<=60?60-i:i-60;
    send("pointermove",step*(slider?6:1));
    tick();
  }
  const during=writes-before, duringCSS=cssWrites-beforeCSS;
  if(!reduce && path.slice(65).some(frame=>frame[4]!=="1" || !frame.at(-1)))
    throw Error("Raised thumb lost its glass");
  const x=i=>path[64+i][0]*(rtl?-1:1);
  if(!(x(30)>x(0)+8 && x(60)<x(30)-8 && x(90)>x(60)+8))
    throw Error("Missing thumb travel on reversal");
  if(!slider && [false,true,false,true].some((on,i)=>railPath[64+30*i][0]!==on))
    throw Error("Switch tint failed to follow the thumb");
  if(changes) throw Error("Committed before lift");
  send(cancel?"pointercancel":"pointerup",slider?180:30);
  for(let i=0;i<100;i++) tick();
  if(frames.size || thumb.hasAttribute("data-lift") || layers[1].enabled()) throw Error("Thumb still active");
  const counts={writes,during,duplicates,cssWrites,duringCSS};
  if(slider) counts.range=range;
  const result={held,counts,changes,value:value(),invalidations,path,railPath};
  if(!slider) {
    // Host binding changes can reverse the tint while the thumb is moving,
    // including a second retarget before the next display tick.
    counts.drag={...work};
    for(let i=0;i<120;i++) {
      if([0,6,12,18].includes(i)) field.click();
      if(i===24) {
        field.checked=!field.checked;
        ctrl.refresh();
        now+=4;
        field.checked=!field.checked;
        ctrl.refresh();
        now+=3;
      }
      tick(true);
    }
    if(field.checked!==result.value || changes!==result.changes+4 ||
       rail.hasAttribute("data-gl-on")!==field.checked || rail.hasAttribute("data-gl-mixing") ||
       rail.style.getPropertyValue("--gl-slide") || rail.style.getPropertyValue("--gl-tint") ||
       frames.size || layers[1].enabled()) throw Error("Switch failed to return to its native binding");
    counts.binding=Object.fromEntries(Object.entries(work).map(([k,v])=>[k,v-counts.drag[k]]));
    Math.exp=exp;
  }
  observer.disconnect();
  ctrl.destroy();
  host.remove();
  delete performance.now;
  window.requestAnimationFrame=request;
  window.cancelAnimationFrame=stop;
  return result;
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
      for(const slider of [false,true]) for(const rtl of [false,true]) for(const cancel of [false,true]) {
        const args={slider,rtl,cancel,reduce};
        const {path,railPath,counts:after,...result}=await page.evaluate(probe,args);
        let before;
        if(baseline) {
          const reference=await baseline.evaluate(probe,args);
          before=reference.counts;
          assert.equal(path.length,reference.path.length);
          path.forEach((sample,i)=>assert.deepEqual(sample,reference.path[i],"Changed frame "+i));
          assert.deepEqual(railPath,reference.railPath,"Changed rail state or binding response");
        }
        const trace=createHash("sha256").update(JSON.stringify(path)).digest("hex");
        const railTrace=slider?undefined:createHash("sha256").update(JSON.stringify(railPath)).digest("hex");
        console.log(JSON.stringify({browser:engine.name(),version:browser.version(),...args,...result,before,after,trace,railTrace}));
        if(slider) {
          assert.equal(after.range.first,"50","Missing initial write during pickup");
          assert(after.range.inputs>0 && after.range.writes>=after.range.inputs);
          assert.equal(after.range.repeats,0);
          if(before) assert.equal(after.range.writes,before.range.writes-before.range.repeats);
        }
        if(!slider) for(const stage of ["drag","binding"]) {
          const work=after[stage];
          assert.equal(work.duplicateCSS+work.duplicateFlags,0);
          if(before) {
            const previous=before[stage];
            assert.equal(work.css,previous.css-previous.duplicateCSS);
            assert.equal(work.flags,previous.flags-previous.duplicateFlags);
            assert(work.exponentials<=previous.exponentials);
          }
        }
        assert.equal(result.held,reduce?null:"1");
        assert.equal(result.changes,cancel?0:1);
        assert.equal(result.value,slider?(cancel?50:100):!cancel);
        if(!reduce) assert(result.invalidations>0 && after.writes>=2);
        assert.equal(after.duplicates+after.during+after.duringCSS,0);
        assert.equal(after.cssWrites,slider?0:after.writes);
      }
      for(const host of [page,baseline].filter(Boolean)) {
        assert.deepEqual(await host.pageErrors(),[]);
        await host.close();
      }
    }
  } finally {await browser.close()}
}
