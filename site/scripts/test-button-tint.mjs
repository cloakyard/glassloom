// Cross-check button pressure and geometry with optional previous module.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

async function bundle(dir) {
  const root=resolve(dir);
  const {outputFiles}=await build({entryPoints:[join(root,"button.mjs")],
    bundle:true,write:false,format:"iife",globalName:"glass",loader:{".wgsl":"text"}});
  return {js:outputFiles[0].text,css:await readFile(join(root,"layout.css"),"utf8")};
}
const current=await bundle(process.argv[2] ?? fileURLToPath(new URL("../../ports/web/",import.meta.url)));
const previous=process.argv[3] && await bundle(process.argv[3]);

function probe({variant,pointer,hz}) {
  const button=document.body.appendChild(document.createElement("button"));
  button.innerHTML="<span>Save</span>";
  const face=button.firstChild;
  face.style.cssText="width:132px;height:44px";
  let now=1000,id=0,writes=0,redundant=0,draws=0,callbacks=0,surfaceFrames=0;
  const path=[],frames=new Map(),values=new Map();
  const {requestAnimationFrame:request,cancelAnimationFrame:stop}=window;
  window.requestAnimationFrame=fn=>{frames.set(++id,fn);return id};
  window.cancelAnimationFrame=key=>frames.delete(key);
  Object.defineProperty(performance,"now",{configurable:true,value:()=>now});
  for(const method of ["setProperty","removeProperty"]) {
    const original=face.style[method];
    face.style[method]=function(name,...args) {
      if(name==="--gl-pressure" || name==="--gl-touch-pressure") {
        writes++;
        if(values.get(name)===args[0]) redundant++;
        values.set(name,args[0]);
      }
      return original.call(this,name,...args);
    };
  }
  const controller=glass.mountGlassButton(button,{invalidate:()=>draws++,
    navigation:variant==="navigation",...(variant==="custom"?{touchScale:1.2,pointerScale:1.1,spring:{bounce:.3}}:{})});
  const box=button.getBoundingClientRect();
  function send(type,distance=0,kind=pointer) {
    const event=new PointerEvent("pointer"+type,{pointerId:3,pointerType:kind,isPrimary:true,
      buttons:type==="up"||type==="cancel"?0:1,bubbles:true,cancelable:true,
      clientX:box.left+box.width/2+distance,clientY:box.top+box.height/2});
    Object.defineProperty(event,"timeStamp",{value:now});
    button.dispatchEvent(event);
  }
  function advance(ms) {
    const start=now;
    for(let i=1;i<=Math.round(ms*hz/1000);i++) {
      now=start+i*1000/hz;
      const batch=[...frames.values()];
      frames.clear();
      callbacks+=batch.length;
      for(const fn of batch) fn(now);
      const tint=face.style.getPropertyValue("--gl-pressure");
      const touch=face.style.getPropertyValue("--gl-touch-pressure");
      surfaceFrames+=Number(controller.layer.needsFrame());
      path.push([tint,touch,controller.scale,face.getBoundingClientRect().width,draws]);
    }
  }
  send("down");advance(500);
  const busyAt500ms=!!frames.size;
  advance(150);
  if(Number(path.at(-1)[0])<.98 || path.at(-1)[1] !== (pointer==="mouse"?"0":path.at(-1)[0]))
    throw Error("Incorrect tint while held");
  send("move",170);advance(100);
  send("move");advance(200);
  send("up");advance(50);
  send("down");advance(100);
  send("cancel");advance(550);
  send("down");advance(50);
  send("up");advance(50);
  const other=pointer==="touch"?"mouse":"touch";
  send("down",0,other);advance(200);
  send("up",0,other);advance(900);
  const [tint,touch,scale]=path.at(-1);
  if(tint || touch || scale!==1 || frames.size) throw Error("Button did not settle");
  const counts={writes,redundant,callbacks,surfaceFrames,busyAt500ms};
  controller.destroy();
  button.remove();
  delete performance.now;
  window.requestAnimationFrame=request;
  window.cancelAnimationFrame=stop;
  return {path,counts};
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
      const page=await open(current),baseline=previous && await open(previous);
      for(const variant of ["standalone","navigation","custom"]) for(const pointer of ["touch","mouse","pen"])
        for(const hz of [60,120]) {
          const args={variant,pointer,hz};
          const {path,counts:after}=await page.evaluate(probe,args);
          let before;
          if(baseline) {
            const reference=await baseline.evaluate(probe,args);
            before=reference.counts;
            assert.equal(path.length,reference.path.length);
            path.forEach((sample,i)=>assert.deepEqual(sample,reference.path[i],JSON.stringify({args,i})));
          }
          const trace=createHash("sha256").update(JSON.stringify(path)).digest("hex");
          console.log(JSON.stringify({browser:engine.name(),version:browser.version(),...args,reduce,before,after,samples:path.length,trace}));
          assert.equal(after.redundant,0);
          if(pointer==="touch" && variant!=="custom") assert.equal(after.busyAt500ms,false);
          if(before) {
            assert(after.callbacks<=before.callbacks && after.surfaceFrames<=before.surfaceFrames);
            assert.equal(after.writes,before.writes-before.redundant);
          }
        }
      for(const host of [page,baseline].filter(Boolean)) {
        assert.deepEqual(await host.pageErrors(),[]);
        await host.close();
      }
    }
  } finally {await browser.close()}
}
