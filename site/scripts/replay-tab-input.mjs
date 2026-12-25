// Replay native window coordinates against the packaged Web dock. Compare
// settled selection independently of the magnifier's transient highlight.
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {dirname,join} from "node:path";
import {root,replayTouch} from "./replay-touch.mjs";

const cases = [];
const labels = ["Map","Routes","Saved"];
for (const path of (await readdir(root,{recursive:true})).sort()) {
  if (!path.endsWith("/conditions.json")) continue;
  const dir = dirname(join(root,path));
  const conditions = JSON.parse(await readFile(join(root,path),"utf8"));
  const {fixture,backdrop,reduceMotion,reduceTransparency} = conditions;
  if (fixture!=="tabs") continue;
  assert(!reduceMotion && !reduceTransparency && ["light","dark"].includes(backdrop),path);
  const log = await readFile(join(dir,"..",backdrop+"-tests.log"),"utf8");
  const targets = [...log.matchAll(/^Tab target (\w+) \(([^)]+)\)/gm)].map(([,label,frame])=>{
    const rect = frame.split(",").map(Number);
    assert(rect.length===4 && rect.every(Number.isFinite) && rect[2]>0 && rect[3]>0,path);
    return {label,rect};
  });
  assert.deepEqual(targets.map(t=>t.label),labels,path);
  const results = [...log.matchAll(/^Tab result ([\w-]+) Current (\w+)/gm)]
    .map(([,name,value])=>({name,value}));
  const names = ["tap","hold","forward","return","last"];
  if (conditions.releaseProbe) names.push("right-edge","first","left-edge");
  assert.deepEqual(results.map(r=>r.name),names,path);
  assert.equal((await readdir(dir)).filter(f=>/^gesture-\d+\.json$/.test(f)).length,names.length,path);
  for (const [i,result] of results.entries()) {
    const points = JSON.parse(await readFile(join(dir,"gesture-"+(i+1)+".json"),"utf8"));
    assert(points.length>=2 && points.every((p,j)=>
      [p.x,p.y,p.seconds].every(Number.isFinite) && p.seconds>=(points[j-1]?.seconds ?? 0) &&
      p.phase===(j===0 ? "down" : j===points.length-1 ? "up" : "move")),result.name);
    if (conditions.releaseProbe) {
      assert(points[0].bindings && points.at(-1).bindings,result.name);
      result.beforeUp = points.slice(0,-1).some(p=>p.bindings && p.bindings.selection!==points[0].bindings.selection);
      result.atUp = labels[points.at(-1).bindings.selection];
    }
    result.points = points;
  }
  cases.push({conditions,targets,results});
}

async function replay({targets,results,conditions}) {
  const {mountTabDock} = await import("/index.mjs");
  const bar = document.querySelector("nav");
  const section = bar.appendChild(document.createElement("div"));
  section.dataset.glSection = "views";
  section.role = "tablist";
  // XCTest reports overlapping button frames. Match their centres and
  // common height with nonoverlapping slots, keeping all contacts intact.
  const centers = targets.map(({rect:[x,,w]})=>x+w/2);
  const half = (centers[2]-centers[0])/4;
  const [,top,,height] = targets[1].rect;
  bar.style.cssText = "position:fixed;box-sizing:border-box;left:"+(centers[0]-half-4)+"px;top:"+
    (top-4)+"px;width:"+(6*half+8)+"px;--gl-tab-height:"+height+"px";
  const tabs = targets.map(({label})=>{
    const tab = section.appendChild(document.createElement("button"));
    tab.id = tab.textContent = label;
    tab.setAttribute("role","tab");
    const panel = document.body.appendChild(document.createElement("section"));
    panel.id = label+"-panel";
    tab.setAttribute("aria-controls",panel.id);
    return tab;
  });
  const changes = [], outcomes = [];
  const dock = mountTabDock(bar,{adaptive:{},onChange:key=>changes.push(key)});
  try {
    for (const {points} of results) {
      const start = document.elementFromPoint(points[0].x,points[0].y);
      if (!tabs.includes(start)) throw Error("Recorded contact missed all tabs");
      const initial = dock.value, time = performance.now();
      let packet = [];
      for (const p of points) {
        const event = new PointerEvent("pointer"+p.phase,{bubbles:true,isPrimary:true,pointerId:1,
          pointerType:"touch",clientX:p.x,clientY:p.y,buttons:p.phase==="up" ? 0 : 1});
        Object.defineProperty(event,"timeStamp",{value:time+p.seconds*1000});
        if (p.phase==="move" && conditions.releaseProbe) {
          if (p.delivered==null) { packet.push(event); continue; }
          if (packet.length) Object.defineProperty(event,"getCoalescedEvents",{value:()=>packet});
        } else if (packet.length) throw Error("Unfinished contact packet");
        start.dispatchEvent(event);
        packet = [];
        if (p.phase!=="up" && (dock.value!==initial || changes.length))
          throw Error("Preview committed before release");
      }
      outcomes.push({value:dock.value,callbacks:changes.splice(0)});
      for (const animation of dock.indicator.getAnimations()) animation.finish();
    }
  } finally { dock.destroy(); }
  return outcomes;
}

const mismatches = [];
await replayTouch(cases,["layout","editor"],replay,(study,outcomes)=>{
  let previous = labels[0];
  for (const [i,{name,value,beforeUp,atUp}] of study.results.entries()) {
    const actual = outcomes[i];
    console.log(name,"SwiftUI",value,"Web",actual.value,"changes",actual.callbacks.length,
      atUp ? "native changed during hold "+beforeUp+", at lift "+atUp : "");
    if (actual.value!==value || actual.callbacks.length!==Number(previous!==value) ||
        actual.callbacks.some(key=>key!==value)) mismatches.push([study.conditions.device,study.conditions.backdrop,name]);
    previous = value;
  }
});
assert.deepEqual(mismatches,[],"Tab selection or callback count differs from the recorded transition");
