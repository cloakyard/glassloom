// Sample immediately before and after a change of input. The clock is
// synthetic. Native activation is covered separately by test-button-ownership.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

const root=resolve(process.argv[2] ?? fileURLToPath(new URL("../../ports/web/",import.meta.url)));
const {outputFiles}=await build({entryPoints:[join(root,"button.mjs")],
  bundle:true,write:false,format:"iife",globalName:"glass",loader:{".wgsl":"text"}});
const css=await readFile(join(root,"layout.css"),"utf8");

function run({reduce,measure,sparse,queued}) {
  let now=1000, id=0;
  const pending=new Map();
  Object.defineProperty(performance,"now",{configurable:true,value:()=>now});
  window.requestAnimationFrame=fn=>{pending.set(++id,fn);return id};
  window.cancelAnimationFrame=key=>pending.delete(key);
  function tick(t) {
    now=t;
    const batch=[...pending.values()];
    pending.clear();
    for (const fn of batch) fn(t);
  }
  const rows=[];
  for (const variant of ["button","navigation","custom","link"]) {
    for (const [first,second,exit="up"] of [["touch","mouse"],["touch"," "],["pen","mouse"],
      ["touch","pen"],["pen","touch"],["mouse","touch"],["touch","touch"],
      ["Enter","touch"],[" ","touch"],["pen","touch","cancel"],["mouse","touch","move"]]) {
      if (variant==="link" && (first===" " || second===" ")) continue;
      for (const gap of [0,48,100,184]) {
        const el=document.body.appendChild(document.createElement(variant==="link"?"a":"button"));
        if (variant==="link") el.href="#save";
        el.innerHTML="<span>Save</span>";
        const face=el.firstChild;
        face.style.cssText="width:132px;height:44px";
        const controller=glass.mountGlassButton(el,{navigation:variant==="navigation",
          ...(variant==="custom"?{pointerScale:1.06,touchScale:1.18}:{})});
        function send(type,kind,stamp=now) {
          const box=el.getBoundingClientRect();
          const e=kind===" " || kind==="Enter" ? new KeyboardEvent("key"+type,{key:kind,bubbles:true})
            : new PointerEvent("pointer"+type,{pointerType:kind,pointerId:4,isPrimary:true,
              bubbles:true,buttons:type==="down" || type==="move"?1:0,
              clientX:type==="move"?box.right+80:box.left+box.width/2,clientY:box.top+box.height/2});
          Object.defineProperty(e,"timeStamp",{value:stamp});
          el.dispatchEvent(e);
        }
        const tint=key=>+face.style.getPropertyValue("--gl-"+key);
        const start=now, up=start+150, turn=up+gap, h=.001;
        // A long task can queue the entire sequence before the first frame.
        if (queued) now=turn;
        send("down",first,start);
        // Include coalesced delivery and a relabel while the face returns.
        if (gap) {
          if (!queued) now=up;
          send(exit,first,up);
        }
        if (first===second) face.style.width="196px";
        if (!sparse) tick(turn-h);
        const previous=controller.scale;
        if (!sparse) tick(turn);
        else now=turn;
        const at=controller.scale, box=el.getBoundingClientRect(), width=face.getBoundingClientRect().width;
        const pressure=tint("pressure"), direct=tint("touch-pressure");
        if (!gap) send(exit,first);
        send("down",second);
        tick(turn);
        const caught=controller.scale;
        const jump=Math.abs(width-face.getBoundingClientRect().width);
        // Reduced motion changes input-specific tint immediately.
        const tintJump=reduce ? 0 : Math.max(Math.abs(pressure-tint("pressure")),Math.abs(direct-tint("touch-pressure")));
        if (reduce && (pending.size || tint("pressure")!==1 ||
            tint("touch-pressure")!==Number(!["mouse"," "].includes(second)))) throw Error("Delayed still feedback");
        if (box.width!==el.getBoundingClientRect().width) throw Error("Input expanded the hit target");
        if (!measure && !reduce && Math.abs(at-1)>.002 && !controller.layer.needsFrame())
          throw Error("The glass stopped tracking a moving plate");
        tick(turn+h);
        const slope=Math.abs((controller.scale-caught)-(at-previous))*face.offsetWidth*1000/h;
        const path=[caught,tint("pressure"),tint("touch-pressure")];
        for (const ms of [1000/120,1000/60,50,100,220,340,550]) {
          tick(turn+ms);
          path.push(controller.scale,tint("pressure"),tint("touch-pressure"));
        }
        tick(turn+1100);
        const goal=reduce ? 1 : variant==="custom" ? ["mouse"," "].includes(second)?1.06:1.18
          : ["mouse"," "].includes(second)?1:1+16/face.offsetWidth;
        if (pending.size || controller.scale!==goal || tint("pressure")!==1 ||
            tint("touch-pressure")!==Number(!["mouse"," "].includes(second)))
          throw Error("Stale grip "+JSON.stringify({variant,first,second,gap,goal,scale:controller.scale,pending:pending.size}));
        send("up",second);
        tick(now+1200);
        if (controller.scale!==1 || tint("pressure") || tint("touch-pressure") || pending.size || controller.layer.needsFrame())
          throw Error("The return did not settle");
        controller.destroy();
        el.remove();
        rows.push({variant,first,second,exit,gap,jump,slope,tintJump,path});
      }
    }
  }
  return rows;
}
for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    for (const reduce of [false,true]) {
      const page=await browser.newPage({hasTouch:true,deviceScaleFactor:2,
        reducedMotion:reduce?"reduce":"no-preference"});
      await page.setContent("<style>"+css+"</style>");
      await page.addScriptTag({content:outputFiles[0].text});
      const measure=process.argv.includes("--measure");
      const rows=await page.evaluate(run,{reduce,measure});
      const sparse=await page.evaluate(run,{reduce,measure,sparse:true});
      const queued=await page.evaluate(run,{reduce,measure,sparse:true,queued:true});
      for (const [i,row] of rows.entries()) {
        const label=JSON.stringify([row.variant,row.first,row.second,row.exit,row.gap]);
        assert.deepEqual(sparse[i].path,row.path,label);
        if (!measure) assert.deepEqual(queued[i].path,row.path,"Queued "+label);
      }
      assert.deepEqual(await page.pageErrors(),[]);
      await page.close();
      const max=key=>Math.max(...rows.map(r=>r[key]));
      console.log(JSON.stringify({engine:engine.name(),version:browser.version(),reduce,
        count:rows.length,queuedMismatches:rows.filter((r,i)=>r.path.some((v,j)=>v!==queued[i].path[j])).length,
        jump:max("jump"),tintJump:max("tintJump"),slope:max("slope"),
        jumps:rows.filter(r=>r.jump>.01).length}));
      if (!measure) for (const row of rows) {
        assert(row.jump<.01 && row.slope<.2 && row.tintJump<.001,JSON.stringify(row));
      }
    }
  } finally { await browser.close(); }
}
