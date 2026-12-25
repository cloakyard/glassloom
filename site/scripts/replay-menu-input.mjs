// Replay the contacts in a SwiftUI Menu study against the packaged Web
// control. Compare the action and the open state before the outside tap.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,readFile,readdir,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {dirname,join} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const root = process.argv[2];
const engine = [chromium,firefox,webkit].find(e=>e.name()===(process.argv[3] ?? "chromium"));
if (!engine) throw Error("Expected chromium, firefox or webkit");
if (!root) throw Error("Pass an extracted SwiftUI menus artifact");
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
assert(cases.length,"No menu studies");
for (const device of new Set(cases.map(c=>c.conditions.device))) {
  const modes = cases.filter(c=>c.conditions.device===device).map(c=>c.conditions.backdrop);
  assert.deepEqual(modes.sort(),["dark","light"],"Expected both appearances for "+device);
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
      let opening, began;
      for (const p of points) {
        const time = p.seconds*1000;
        // Allow the opener's own hold timer to fire before a slow drag.
        // Step the mask separately so CPU stalls cannot reveal a row early.
        if (time>=260 && !open() && !opening) {
          await new Promise(resolve=>setTimeout(resolve,270));
          if (!open()) throw Error("Hold failed to open "+results[index].name);
          began = 260;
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
        if (began==null && open()) began = time;
      }
      outcomes.push({open:open(),actions:actions.splice(0)});
      menu.close();
      for (const a of document.getAnimations()) a.finish();
    }
  } finally { menu.destroy(); }
  return outcomes;
}

const build = await mkdtemp(join(tmpdir(),"glassloom-menu-"));
let browser;
try {
  const builder = fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url));
  const version = execFileSync(process.execPath,[builder,join(build,"web")],{encoding:"utf8"}).trim();
  browser = await engine.launch();
  console.log(version,engine.name(),browser.version());
  const mismatches = [];
  for (const study of cases) {
    const {width,height,scale,device,os,backdrop} = study.conditions;
    console.log(device,os,backdrop,study.anchor);
    const page = await browser.newPage({viewport:{width,height},deviceScaleFactor:scale,
      isMobile:engine!==firefox,hasTouch:true,colorScheme:backdrop});
    await page.route("http://localhost/**",route=>{
      const path = new URL(route.request().url()).pathname;
      if (path==="/") return route.fulfill({contentType:"text/html",body:'<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="commands.css"><nav></nav>'});
      return route.fulfill({path:join(build,"web",version,path)});
    });
    await page.goto("http://localhost/");
    assert.deepEqual(await page.evaluate(()=>[innerWidth,innerHeight,devicePixelRatio]),[width,height,scale]);
    const outcomes = await page.evaluate(replay,study);
    assert.deepEqual(await page.pageErrors(),[]);
    await page.close();
    let previous = "Relief"; // Explicitly selected before the first slide.
    for (const [i,{name,open,value}] of study.results.entries()) {
      const actual = outcomes[i];
      const selection = actual.actions[0] ?? previous;
      console.log(name,"SwiftUI",value,open,"Web",selection,actual.open,"callbacks",actual.actions.length);
      const inactive = name.includes("disabled") || name.includes("beyond");
      if (actual.open!==open || selection!==value || actual.actions.length>1 ||
          (inactive && actual.actions.length)) mismatches.push([device,backdrop,name]);
      previous = value;
    }
  }
  assert.deepEqual(mismatches,[],"Menu selection or dismissal differs from SwiftUI");
} finally {
  await browser?.close();
  await rm(build,{recursive:true,force:true});
}
