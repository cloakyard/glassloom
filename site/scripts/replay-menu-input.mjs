// Replay the contacts in a SwiftUI Menu study against the packaged Web
// control. Compare the action and the open state before the outside tap.
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {dirname,join} from "node:path";
import {root,replayTouch} from "./replay-touch.mjs";

const cases = [];
for (const path of (await readdir(root,{recursive:true})).sort()) {
  if (!path.endsWith("/conditions.json")) continue;
  const dir = dirname(join(root,path));
  const conditions = JSON.parse(await readFile(join(root,path),"utf8"));
  const {fixture,backdrop,reduceMotion,reduceTransparency} = conditions;
  if (fixture!=="menu") continue;
  assert(!reduceMotion && !reduceTransparency && ["light","dark"].includes(backdrop),path);
  const log = await readFile(join(dir,"..",backdrop+"-tests.log"),"utf8");
  const frames = log.split("\n").find(s=>s.startsWith("Menu frames "+backdrop+" "));
  const anchor = frames?.match(/\(([^)]+)\)/)?.[1].split(", ").map(Number);
  assert(anchor?.length===4 && anchor.every(Number.isFinite),"Missing trigger frame in "+path);
  const results = [...log.matchAll(/^Menu result (light|dark) ([\w-]+) remained open (true|false) Selected (\w+)/gm)]
    .map(([,mode,name,open,value])=>{
      assert.equal(mode,backdrop);
      return {name,open:open==="true",value};
    });
  const disabled = results.some(r=>r.name==="disabled");
  assert.deepEqual(results.map(r=>r.name),disabled ?
    ["beyond","terrain","disabled","row-disabled","row-beyond","row-up","quick-terrain"] :
    ["beyond","terrain"],path);
  const paths = [];
  const files = (await readdir(dir)).filter(f=>/^gesture-\d+\.json$/.test(f));
  for (const file of files.sort((a,b)=>a.localeCompare(b,"en",{numeric:true}))) {
    const points = JSON.parse(await readFile(join(dir,file),"utf8"));
    if (!points.some(p=>p.phase==="move")) continue;
    assert(points[0].phase==="down" && points.at(-1).phase==="up" && points.every((p,i)=>
      [p.x,p.y,p.seconds].every(Number.isFinite) && p.seconds>=(points[i-1]?.seconds ?? 0)),file);
    paths.push(points);
  }
  // Do not invent missing contacts if UIKit handled a row in another window.
  assert.equal(paths.length,results.length,"Incomplete menu gestures in "+path);
  cases.push({conditions,anchor,paths,results,disabled});
}

async function replay({anchor,paths,results,disabled}) {
  const {mountCommands} = await import("/index.mjs");
  const bar = document.querySelector("nav");
  const [x,y,width,height] = anchor;
  bar.style.cssText = "position:fixed;left:"+x+"px;top:"+y+"px";
  const actions = [];
  const item = label=>({label,id:label,enabled:()=>label!=="Satellite",run:()=>actions.push(label)});
  const labels = ["Contours","Relief","Terrain"];
  if (disabled) labels.push("Satellite");
  const menu = mountCommands(document.body,{bar,menus:[{label:"Layers",groups:[
    {id:"view",items:labels.map(item)},{id:"other",items:[item("Reset")]}]}]});
  const opener = menu.triggers[0], popup = document.querySelector('[role="menu"]');
  opener.style.cssText = "box-sizing:border-box;width:"+width+"px;height:"+height+"px";
  const open = ()=>popup.matches(":popover-open");
  const outcomes = [];
  try {
    for (const [index,points] of paths.entries()) {
      const fromRow = results[index].name.startsWith("row-");
      if (fromRow) {
        opener.dispatchEvent(new PointerEvent("pointerdown",{isPrimary:true,pointerType:"touch"}));
        opener.dispatchEvent(new MouseEvent("click",{detail:1,bubbles:true}));
        for (const a of popup.getAnimations()) a.finish();
      }
      const source = document.elementFromPoint(points[0].x,points[0].y)?.closest("button");
      if (source!==(fromRow ? popup.children[1] : opener)) throw Error("Missed origin for "+results[index].name);
      let opening, began, hold;
      for (const p of points) {
        const time = p.seconds*1000;
        // Allow the opener's own hold timer to fire before a slow drag.
        // Step the mask separately so CPU stalls cannot reveal a row early.
        if (hold!=null && time>=hold && !open() && !opening) {
          await new Promise(resolve=>setTimeout(resolve,hold+10));
          if (!open()) throw Error("Hold failed to open "+results[index].name);
          began = hold;
        }
        if (!fromRow && open()) {
          opening ??= popup.getAnimations().find(a=>a.effect.getKeyframes()[0].clipPath);
          if (opening && opening.playState!=="finished") {
            opening.pause();
            opening.currentTime = time-began;
            if (opening.currentTime>=opening.effect.getTiming().duration) opening.finish();
          }
        }
        const event = new PointerEvent("pointer"+p.phase,{pointerType:"touch",pointerId:1,isPrimary:true,
          clientX:p.x,clientY:p.y,bubbles:true,cancelable:true,buttons:p.phase==="up"?0:1});
        source.dispatchEvent(event);
        if (!fromRow && p.phase==="down") {
          const lift = opener.getAnimations().find(a=>a.effect.getKeyframes().some(f=>f.scale));
          hold = lift.effect.getTiming().duration;
        }
        if (began==null && open()) began = time;
      }
      outcomes.push({open:open(),actions:actions.splice(0)});
      menu.close();
      for (const a of document.getAnimations()) a.finish();
    }
  } finally { menu.destroy(); }
  return outcomes;
}

const mismatches = [];
await replayTouch(cases,["commands"],replay,(study,outcomes)=>{
  const {device,backdrop} = study.conditions;
  let previous = "Relief"; // Explicitly selected before the first slide.
  for (const [i,{name,open,value}] of study.results.entries()) {
    const actual = outcomes[i];
    const selection = actual.actions[0] ?? previous;
    console.log(name,"SwiftUI",value,open,"Web",selection,actual.open,"callbacks",actual.actions.length);
    const inactive = name.includes("disabled") || name.includes("beyond");
    if (actual.open!==open || selection!==value || actual.actions.length!==(inactive ? 0 : 1))
      mismatches.push([device,backdrop,name,actual]);
    previous = value;
  }
});
assert.deepEqual(mismatches,[],"Menu selection or dismissal differs from SwiftUI");
