// Pass a versioned Web module directory to replay a package. Append
// --baseline only when recording the pre-fix behavior of an older build.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,webkit,firefox} from "playwright";
import {withTouch} from "./inspect/contact.mjs";

const root=process.argv[2]?resolve(process.argv[2]):fileURLToPath(new URL("../../ports/web",import.meta.url));
const baseline=process.argv[3]==="--baseline";
const {outputFiles}=await build({stdin:{resolveDir:root,contents:`
  export {mountTouchSlider} from "./slider.mjs";
  export {mountMediaSlider} from "./media-slider.mjs";
`},bundle:true,write:false,format:"iife",globalName:"ranges",loader:{".wgsl":"text"}});
const css=await readFile(join(root,"layout.css"),"utf8");

async function replay(page,kind,mode,{start,move,lift}) {
  const stop=mode.endsWith("Stop"), keep=mode.startsWith("keep");
  const [center,seek,low]=await page.evaluate(({kind,mode,stop,keep})=>{
    window.study?.slider.destroy();
    const host=document.querySelector("div"), next=document.querySelector("button");
    host.innerHTML='<input type="range" aria-label="Level" value="50">';
    const field=host.firstChild, actions=[];
    const mount=kind==="media"?ranges.mountMediaSlider:ranges.mountTouchSlider;
    let first=true;
    function redirect() {
      next.focus();
      if (mode.endsWith("Back")) field.focus();
      if (mode==="replace") slider.setValue(35);
    }
    const slider=mount(field,{mouse:true,onEnd(){
      actions.push("end");
      if (first && !mode.startsWith("late") && !keep) redirect();
      first=false;
    },onCancel(){actions.push("cancel")}});
    // The host may redirect focus inside onEnd or later in key dispatch.
    if (mode.startsWith("late")) field.addEventListener("keydown",redirect,{once:true});
    field.onchange=()=>actions.push(field.valueAsNumber);
    window.study={field,slider,actions};
    const box=field.getBoundingClientRect();
    return [.5,stop ? .99 : .8,.01].map(f=>[box.left+(document.dir==="rtl"?1-f:f)*box.width,box.top+box.height/2]);
  },{kind,mode,stop,keep});
  await start(...center);
  await move(...seek);
  const preview=await page.evaluate(()=>study.field.valueAsNumber);
  assert(stop?preview===100:preview>50 && preview<100,"Drag missed its preview");
  if (mode!=="lift") await page.keyboard.press("End");
  await lift();
  const out=await page.evaluate(async()=>{
    // Let the fallback at an unchanged limit drain pending removals.
    await new Promise(resolve=>setTimeout(resolve,0));
    const {field,actions,slider}=study;
    const result={value:field.valueAsNumber,actions:actions.splice(0),focus:document.activeElement.tagName};
    if (slider.thumb && result.actions.includes("cancel")) {
      const rail=slider.rail.getBoundingClientRect(), cap=slider.thumb.getBoundingClientRect();
      if (slider.thumb.hasAttribute("data-lift") || Math.abs(cap.x+cap.width/2-rail.x-rail.width/2)>.1)
        throw Error("Media thumb did not reset with the field");
    }
    slider.setValue(50);
    return result;
  });
  await start(...center);
  await move(...low);
  await lift();
  const retry=await page.evaluate(()=>[study.field.valueAsNumber,...study.actions]);
  assert.deepEqual(retry,[0,"end",0],"A fresh drag must commit exactly once");
  if (!baseline) {
    const value=keep?100:mode==="lift"?preview:mode==="replace"?35:50;
    const focus=keep || mode.endsWith("Back")?"INPUT":"BUTTON";
    const actions=mode==="replace"?["end"]:["end",value===50?"cancel":value];
    assert.deepEqual(out,{value,actions,focus},JSON.stringify({kind,mode,preview,out}));
  }
  return {preview,...out,retry};
}

const report=[];
for (const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    for (const dir of ["ltr","rtl"]) {
      const page=await browser.newPage({hasTouch:true,deviceScaleFactor:2,viewport:{width:390,height:844},
        colorScheme:dir==="ltr"?"light":"dark",reducedMotion:dir==="ltr"?"no-preference":"reduce"});
      await page.setContent(`<!doctype html><html dir="${dir}"><meta name="viewport" content="width=device-width,initial-scale=1">
        <style>${css} :root{color-scheme:light dark} body{margin:60px 32px;width:280px}
        input{width:280px;height:44px;margin:0}</style><body><div></div><button>Next</button></body>`);
      await page.addScriptTag({content:outputFiles[0].text});
      async function run(input,pointer) {
        for (const kind of ["range","media"]) {
          for (const mode of ["away","awayBack","late","lateBack","awayStop","lateStop","keep","keepStop","lift","replace"]) {
            const result=await replay(page,kind,mode,pointer);
            report.push({engine:engine.name(),version:browser.version(),dir,input,kind,mode,...result});
          }
        }
      }
      await run("mouse",{async start(x,y){await page.mouse.move(x,y);await page.mouse.down()},
        move:(x,y)=>page.mouse.move(x,y),lift:()=>page.mouse.up()});
      if (engine===chromium) await withTouch(page,pointer=>run("touch",pointer));
      await page.close();
    }
  } finally { await browser.close() }
}
console.log("[\n"+report.map(row=>"  "+JSON.stringify(row)).join(",\n")+"\n]");
