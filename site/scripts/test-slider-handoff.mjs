// Re-grip a moving cap with another input device. Sample both sides at
// the same instant, including the lens values passed to the renderer.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

const root=resolve(process.argv[2] ?? fileURLToPath(new URL("../../ports/web/",import.meta.url)));
const {outputFiles}=await build({entryPoints:[join(root,"media-slider.mjs")],
  bundle:true,write:false,format:"iife",globalName:"glass",loader:{".wgsl":"text"}});
const css=await readFile(join(root,"layout.css"),"utf8");

function run({reduce,sparse}) {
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
  for (const rtl of [false,true]) for (const [first,second] of [["touch","mouse"],["touch","pen"],["mouse","touch"],
    ["pen","touch"],["touch","touch"],["mouse","pen"]]) {
    for (const gap of [0,36,120,175,280]) for (const endpoint of [false,true]) {
      const host=document.body.appendChild(document.createElement("div"));
      host.innerHTML='<input type="range" min="0" max="1" step="any" value=".5">';
      host.style.cssText="width:252px;--gl-media-thumb:rgb(232,245,255)";
      host.dir=rtl?"rtl":"ltr";
      const field=host.firstChild;
      let changes=0, replayed=false, missed=0;
      field.onchange=()=>changes++;
      const controller=glass.mountMediaSlider(field,{width:37,height:24,
        pointer:{width:44,height:28,trackExpansion:3}});
      const {thumb,layers:[track,lens],rail}=controller;
      const box=field.getBoundingClientRect();
      function send(type,kind,x,stamp=now) {
        const e=new PointerEvent("pointer"+type,{pointerType:kind,pointerId:4,isPrimary:true,
          bubbles:true,buttons:type==="down" || type==="move"?1:0,
          clientX:box.left+(rtl?252-x:x),clientY:box.top+22});
        Object.defineProperty(e,"timeStamp",{value:stamp});
        field.dispatchEvent(e);
      }
      function sample() {
        const face=thumb.getBoundingClientRect();
        const material=lens.enabled() && lens.material(face,2);
        const slab=rail.getBoundingClientRect();
        let coverage=0;
        if (track.enabled()) {
          const {foreground}=track.material(slab,2);
          const column=foreground.getContext("2d").getImageData(rtl?420:84,0,1,foreground.height);
          for (let i=3;i<column.data.length;i+=4) coverage+=column.data[i]/510;
        }
        return [face.width,face.height,face.x+face.width/2,material?.magnification??1,
          material?.dispersion??0,material?.lensOpacity??0,+(thumb.dataset.lift||0),
          parseFloat(rail.style.getPropertyValue(rtl?"--gl-pull-left":"--gl-pull-right"))||0,
          coverage];
      }
      const start=now, up=start+150, turn=up+gap;
      send("down",first,126);
      now=up-20;
      if (endpoint) send("move",first,300);
      now=up;
      send("up",first,endpoint?300:126);
      if (!sparse) tick(turn);
      else now=turn;
      const before=sample();
      const x=endpoint?234:126;
      send("down",second,x);
      tick(turn);
      const after=sample();
      const delta=after.map((v,i)=>Math.abs(v-before[i]));
      const path=[after];
      let end=turn, last=second;
      // Reverse a transfer while the second press is still rising.
      if (gap===36) {
        tick(turn+20);
        send("up",second,x);
        end=turn+42;
        if (sparse) now=end;
        else tick(end);
        const outgoing=sample();
        last=first;
        send("down",last,x);
        tick(end);
        const incoming=sample();
        incoming.forEach((v,i)=>delta[i]=Math.max(delta[i],Math.abs(v-outgoing[i])));
        path.push(incoming);
      }
      for (const ms of [1000/120,1000/60,50,100,220,350,550,1200]) {
        tick(end+ms);
        path.push(sample());
      }
      const held=path.at(-1);
      const expected=reduce?[37,24,1,0,0]:last==="touch"?[57,37,1.08,.2,1]:[44,28,1.18,.1,.48];
      const values=[held[0],held[1],...held.slice(3,6)];
      if (pending.size || expected.some((v,i)=>Math.abs(values[i]-v)>.001) ||
          field.getBoundingClientRect().width!==box.width || document.activeElement!==field)
        throw Error("Missed held state "+JSON.stringify({first,second,values,expected,pending:pending.size}));
      send("up",last,x);
      tick(now+1200);
      if (pending.size || lens.enabled() || sample()[0]!==37 || sample()[1]!==24 ||
          changes!==Number(endpoint) || field.valueAsNumber!==(endpoint?1:.5))
        throw Error("Bad resting state "+JSON.stringify({first,second,endpoint,changes,value:field.value}));
      if (!gap) {
        // A cancellation and a late release must clear the old transfer
        // before the next input claims the same range.
        send("down",first,x);
        tick(now+180);
        send("up",first,x);
        tick(now+20);
        send("down",second,x);
        tick(now+25);
        send("move",second,62);
        send("cancel",second,62);
        send("up",second,62);
        if (pending.size || lens.enabled() || thumb.style.transform || rail.style.getPropertyValue("--gl-pull-left") ||
            field.valueAsNumber!==(endpoint?1:.5) || changes!==Number(endpoint))
          throw Error("Cancellation let the previous grip leak");
        send("down",first,x);
        tick(now+1200);
        if (pending.size || Math.abs(sample()[0]-(reduce?37:first==="touch"?57:44))>.001)
          throw Error("Fresh input inherited the previous transfer");
        // A keyboard step takes ownership at keydown. If the step has
        // waited longer than the return spring, never replay that lift.
        const key=new KeyboardEvent("keydown",{key:"ArrowRight",bubbles:true,cancelable:true});
        Object.defineProperty(key,"timeStamp",{value:now});
        if (sparse) now+=600;
        field.dispatchEvent(key);
        send("up",first,x);
        tick(now+(sparse?0:600));
        replayed=!!(pending.size || lens.enabled() || thumb.style.transform || changes!==Number(endpoint));
      }
      controller.destroy();
      if (!endpoint && !gap && first==="touch" && second==="touch") {
        // A blocked main thread can deliver the lift halfway through
        // momentum. Its binding and cap must catch up on the same frame.
        for (const sampling of ["smoothed","delivered"]) {
          const coast=glass.mountMediaSlider(field,{touch:{dragThreshold:10,momentum:{sampling}}});
          coast.setValue(.5);
          changes=0;
          send("down","touch",126);
          for (const x of [150,158,166]) {
            tick(now+50);
            send("move","touch",x);
          }
          const lift=now;
          if (sparse) now+=200;
          send("up","touch",166,lift);
          for (const ms of [210,449,450,900]) {
            tick(lift+ms);
            path.push([field.valueAsNumber,coast.thumb.getBoundingClientRect().width,changes]);
            if (changes!==Number(reduce || ms>=450)) missed++;
          }
          coast.destroy();
        }
      }
      host.remove();
      rows.push({rtl,first,second,gap,endpoint,delta,path,replayed,missed});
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
      const rows=await page.evaluate(run,{reduce});
      const sparse=await page.evaluate(run,{reduce,sparse:true});
      assert.deepEqual(await page.pageErrors(),[]);
      await page.close();
      const max=i=>Math.max(...rows.map(r=>r.delta[i]));
      console.log(JSON.stringify({engine:engine.name(),version:browser.version(),reduce,
        count:rows.length,peaks:Object.fromEntries(["width","height","center","magnification",
          "dispersion","opacity","lift","pull","coverage"].map((name,i)=>[name,max(i)])),
        jumps:rows.filter(r=>r.delta.some(v=>v>.01)).length,
        replayed:sparse.filter(r=>r.replayed).length,missed:sparse.reduce((n,r)=>n+r.missed,0),
        sparse:rows.filter((r,i)=>JSON.stringify(r.path)!==JSON.stringify(sparse[i].path)).length}));
      if (!process.argv.includes("--measure")) for (const [i,row] of rows.entries()) {
        assert(row.delta.every(v=>v<.001),JSON.stringify(row));
        for (const result of [row,sparse[i]]) assert(!result.replayed && !result.missed,JSON.stringify(result));
        assert.deepEqual(sparse[i].path,row.path,JSON.stringify([row.first,row.second,row.gap,row.endpoint]));
      }
    }
  } finally { await browser.close(); }
}
