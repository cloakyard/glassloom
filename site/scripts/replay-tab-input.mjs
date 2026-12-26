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
  if (conditions.tabPositionProbe) names.push("before-crossing","after-crossing");
  if (conditions.tabDirectionProbe) names.push("reverse-near","reverse-far","forward-near","forward-far");
  if (conditions.tabSweepProbe) names.push("reset-map","sweep-forward","sweep-back","flick-forward","flick-back");
  if (conditions.tabReleaseProbe) names.push("medium-forward","medium-back","repeat-forward","repeat-back",
    "fast-forward","fast-back");
  if (conditions.tabPressProbe) names.push("press-next","press-back","press-last","press-first");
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
  // Phone accessibility frames overlap. Inset both sides equally while
  // retaining the actual unequal widths on tablets. Keep Web's 44 px floor.
  const [[left,top,w,h],[middle,,mw],[right,,rw]] = targets.map(t=>t.rect);
  const overlap = Math.max(0,left+w-middle,middle+mw-right);
  const height = Math.max(44,h);
  bar.style.cssText = "position:fixed;box-sizing:border-box;left:"+(left+overlap/2-4)+"px;top:"+
    (top+(h-height)/2-4)+"px;width:"+(right+rw-left-overlap+8)+"px;--gl-tab-height:"+height+"px";
  const tabs = targets.map(({label,rect:[x,,width]},i)=>{
    const tab = section.appendChild(document.createElement("button"));
    tab.style.flex = "0 0 "+(width-overlap)+"px";
    if (i) {
      const [prev,,size] = targets[i-1].rect;
      tab.style.marginLeft = (x-prev-size+overlap)+"px";
    }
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
    for (const [i,tab] of tabs.entries()) {
      const [x,y,w,h] = targets[i].rect, box = tab.getBoundingClientRect();
      if (Math.abs(box.x+box.width/2-x-w/2)>.5 || Math.abs(box.y+box.height/2-y-h/2)>.5)
        throw Error("Misaligned replay target "+tab.id);
    }
    for (const {name,points} of results) {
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
        // Earlier samples within a packet have no independent SwiftUI
        // reading. Compare the binding once, when the event was delivered.
        if (conditions.releaseProbe && targets[p.bindings?.selection]?.label!==dock.value)
          throw Error(name+" selection differs at "+p.phase+" ("+p.seconds+" s)");
        if (p.phase!=="up" && (dock.value!==initial || changes.length))
          throw Error("Preview committed before release");
        if (conditions.tabPressProbe && p.phase==="down") {
          if (!Array.isArray(p.pressMotion)) throw Error(name+" missing press clock");
          for (const {elapsed,bindings} of p.pressMotion)
            if (targets[bindings.selection]?.label!==dock.value)
              throw Error(name+" selection differs "+elapsed+" s into press");
        }
      }
      for (const animation of dock.indicator.getAnimations()) animation.finish();
      const after = points.at(-1).afterRelease;
      if (after && targets[after.bindings.selection]?.label!==dock.value)
        throw Error(name+" selection differs after release");
      if (conditions.tabReleaseProbe) {
        const readings = points.at(-1).releaseMotion;
        if (!(readings?.at(-1)?.elapsed>=.4)) throw Error(name+" missing settling samples");
        for (const {elapsed,bindings} of readings)
          if (targets[bindings.selection]?.label!==dock.value)
            throw Error(name+" selection differs "+elapsed+" s after release");
      }
      outcomes.push({value:dock.value,callbacks:changes.splice(0)});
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
