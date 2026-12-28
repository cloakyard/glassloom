// Exercise the same controls a host retains while it updates attributes.
// Optional argument: the versioned module folder of an extracted Web package.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,webkit,firefox} from "playwright";
import {withTouch} from "./inspect/contact.mjs";

const baseline=process.argv[3]==="--baseline";
const root=process.argv[2]?resolve(process.argv[2]):fileURLToPath(new URL("../../ports/web/",import.meta.url));
const {outputFiles}=await build({stdin:{resolveDir:root,contents:`
  export {mountMediaSlider} from "./media-slider.mjs";
  export {mountSwitch} from "./switch.mjs";
  export {mountStepper} from "./stepper.mjs";
`},bundle:true,write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
const css=await readFile(join(root,"layout.css"),"utf8");

async function install(page,dir) {
  await page.setContent(`<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
  <style>${css} body{margin:24px;width:320px} #bar{margin:32px 0} :root{color-scheme:light dark}</style>
  <form dir="${dir}">
    <div id="bar"><input aria-label="Playback" type="range" min="0" max="100" step="1" value="50"></div>
    <div><input aria-label="Repeat" type="checkbox"></div>
    <input type="number" aria-label="Copies" value="5" min="0" max="100" step="1">
    <div><button type="button" aria-label="Less">−</button><button type="button" aria-label="More">+</button></div>
  </form>`);
  await page.addScriptTag({content:outputFiles[0].text});
  await page.evaluate(()=>{
    const [field,toggle,number,minus,plus]=document.querySelector("form").elements;
    const edits=[],actions=[];
    const slider=controls.mountMediaSlider(field,{onCancel:()=>edits.push("cancel"),touch:{momentum:false}});
    const step=controls.mountStepper(number,{decrement:minus,increment:plus});
    const repeat=controls.mountSwitch(toggle);
    field.onchange=()=>edits.push(field.valueAsNumber);
    number.onchange=()=>actions.push(number.valueAsNumber);
    const frame=()=>new Promise(requestAnimationFrame);
    function send(el,name,at=.5) {
      const b=el.getBoundingClientRect();
      el.dispatchEvent(new PointerEvent("pointer"+name,{pointerId:27,pointerType:"touch",isPrimary:true,
        button:0,buttons:name==="up"?0:1,bubbles:true,cancelable:true,clientX:b.left+at*b.width,clientY:b.top+b.height/2}));
    }
    function limits(el,key="max") {
      const original=el.getAttribute(key);
      el.setAttribute(key,{min:"-10",max:"110",step:"2"}[key]);
      el.setAttribute(key,original);
    }
    window.fixture={field,toggle,number,minus,plus,slider,repeat,step,send,edits,actions,limits,frame};
  });
}

async function mutations(page) {
  return page.evaluate(async()=>{
    const {field,toggle,number,plus,slider,repeat,step,send,edits,actions,limits,frame}=window.fixture;
    await frame();await frame();
    const positions=[];
    const defaults=[];
    function position() {
      const {rail,thumb}=slider, a=rail.getBoundingClientRect(), b=thumb.getBoundingClientRect();
      const center=b.left+b.width/2-a.left;
      const f=(field.valueAsNumber-Number(field.min))/(Number(field.max)-Number(field.min));
      const fraction=getComputedStyle(field).direction==="rtl"?1-f:f;
      positions.push(Math.abs(center-(b.width/2+(a.width-b.width)*fraction))<.1);
    }
    for(const [key,value] of [["max","200"],["min","-100"],["value","80"],["step","100"],
      ["min","0"],["step","1"],["max","100"],["value","50"]]) {
      field.setAttribute(key,value);
      await Promise.resolve();
      position();
    }
    for(const on of [true,false,true,false]){
      toggle.toggleAttribute("checked",on);
      await frame();await frame();
      defaults.push(repeat.rail.hasAttribute("data-gl-on")===toggle.checked);
    }
    const initial=edits.splice(0);
    slider.setValue(50);
    send(field,"down"); send(field,"move",.75);
    const measure=field.getBoundingClientRect.bind(field);
    let reads=0;
    field.getBoundingClientRect=()=>{reads++;return measure()};
    try {
      for(let i=0;i<32;i++) {
        field.setAttribute("max","100");
        await Promise.resolve();
      }
    } finally {delete field.getBoundingClientRect}
    send(field,"up",.75);
    const sustained=edits.splice(0);
    const cancelled=[],taps=[],restored=[];
    for(const asyncDelivery of [false,true]){
      for(const key of ["min","max","step"]) {
        slider.setValue(50);
        send(field,"down");send(field,"move",.75);
        limits(field,key);
        if(asyncDelivery) await Promise.resolve();
        send(field,"up",.8);
        cancelled.push(edits.splice(0));
      }
      for(const mode of ["max","text","step"]){
        const before=number.valueAsNumber;
        send(plus,"down");
        if(mode==="text") plus.textContent="+";
        else number.setAttribute(mode,number.getAttribute(mode));
        if(asyncDelivery) await Promise.resolve();
        send(plus,"up");
        taps.push(number.valueAsNumber===before+1 && actions.length===1);
        actions.length=0;
      }
      send(plus,"down");
      limits(number);
      if(asyncDelivery) await Promise.resolve();
      send(plus,"up");
      restored.push(actions.splice(0));
    }
    await frame();
    return {positions,defaults,initial,reads,sustained,cancelled,taps,restored};
  });
}
// Browser-routed mouse and keyboard input in all engines, plus touch in Chromium.
// A single dispatch cannot race a mutation callback here. The synthetic cases
// above separately exercise release before mutation delivery.
async function native(page,dir,engine) {
  const step=[];
  for (const mode of ["same","revoke","retry"]) {
    await page.locator('[aria-label="More"]').focus();
    await page.keyboard.down("Space");
    await page.evaluate(mode=>{
      const {number,limits}=window.fixture;
      if(mode==="same") number.setAttribute("min","0");
      if(mode==="revoke") limits(number);
    },mode);
    await page.keyboard.up("Space");
    step.push(await page.evaluate(()=>fixture.actions.splice(0).length));
  }
  const motion={};
  for(const kind of engine===chromium?["mouse","touch"]:["mouse"]) {
    const runs=motion[kind]=[];
    for (const revoke of [false,true,false]) {
      const {x,y}=await page.evaluate(async()=>{
        const {field,slider,frame}=fixture;
        slider.setValue(50);
        await frame();
        const b=field.getBoundingClientRect();
        return {x:b.x+b.width/2,y:b.y+b.height/2};
      });
      async function drag({start,move,lift}){
        await start(x,y);
        await move(x+80,y);
        const moved=await page.evaluate(revoke=>{
          const {limits,field}=fixture;
          const changed=field.valueAsNumber!==50;
          if(revoke) limits(field);
          else field.setAttribute("step","1");
          return changed;
        },revoke);
        assert(moved,kind+" preview");
        await lift();
      }
      if(kind==="touch") await withTouch(page,drag);
      else await drag({
        async start(x,y){await page.mouse.move(x,y);await page.mouse.down()},
        move:(x,y)=>page.mouse.move(x,y),lift:()=>page.mouse.up()
      });
      const {actions,value}=await page.evaluate(()=>({actions:fixture.edits.splice(0),value:fixture.field.valueAsNumber}));
      assert.equal(actions.length,1,JSON.stringify({actions,kind,value,revoke}));
      if(actions[0]==="cancel") assert.equal(value,50);
      else {
        assert.equal(actions[0],value);
        assert(dir==="rtl"?value<50:value>50);
      }
      runs.push(actions[0]==="cancel"?"cancel":"commit");
    }
  }
  return {step,motion};
}

function grade(r,dir) {
  assert(r.positions.every(Boolean),"The visible thumb lost the native value");
  assert(r.defaults.every(Boolean),"The track disagrees with the checkbox");
  assert.deepEqual(r.initial,[]);
  assert.equal(r.reads,0);
  assert.equal(r.sustained.length,1);
  assert(dir==="rtl"?r.sustained[0]<50:r.sustained[0]>50);
  assert.deepEqual(r.cancelled,Array(6).fill(["cancel"]));
  assert.deepEqual(r.taps,Array(6).fill(true));
  assert.deepEqual(r.restored,[[],[]]);
  assert.deepEqual(r.native.step,[1,0,1]);
  for(const entries of Object.values(r.native.motion))
    assert.deepEqual(entries,["commit","cancel","commit"]);
}
const results={};
for(const engine of [chromium,webkit,firefox]){
  const browser=await engine.launch();
  try{
    const runs=results[engine.name()]={version:browser.version()};
    for(const dir of ["ltr","rtl"]) {
      const page=await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:2,hasTouch:true,
        colorScheme:dir==="ltr"?"light":"dark",reducedMotion:"reduce"});
      await install(page,dir);
      const result=runs[dir]=await mutations(page);
      result.native=await native(page,dir,engine);
      if(!baseline) grade(result,dir);
      await page.close();
    }
  } finally {await browser.close()}
}
console.log(JSON.stringify(results,null,2));
