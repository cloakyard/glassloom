// Use the checkout or pass the versioned module directory of an extracted
// Web ZIP. Add --baseline after the directory to measure an older build.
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

async function fixture(page,dir) {
  await page.setContent(`<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
    <style>${css} :root{color-scheme:light dark} body{margin:60px 32px;width:280px}
    input{width:280px;height:44px;margin:0}</style><form dir="${dir}"></form>`);
  await page.addScriptTag({content:outputFiles[0].text});
  await page.evaluate(()=>{
    const form=document.querySelector("form");
    function setup(kind,mode,queued=false) {
      window.study?.slider.destroy();
      form.innerHTML='<div><input type="range" min="0" max="100" step="1" value="50" aria-label="Level"></div>';
      const host=form.firstChild, field=host.firstChild;
      if (mode==="mixed") field.style.direction=form.dir==="ltr"?"rtl":"ltr";
      const actions=[];
      let first=true;
      function update() {
        if (!first) return;
        first=false;
        switch(mode) {
          case "same": field.max="100"; break;
          case "limits": field.max="200"; break;
          case "value": field.valueAsNumber=35; break;
          case "restore": field.max="200"; field.max="100"; break;
          case "disable": field.disabled=true; field.disabled=false; break;
          case "panel": host.setAttribute("aria-disabled","true"); host.removeAttribute("aria-disabled"); break;
          case "remount": host.remove(); form.append(host); break;
        }
      }
      const mount=kind==="media"?ranges.mountMediaSlider:ranges.mountTouchSlider;
      const size=mode==="scaled" ? {width:40,inset:20} : {};
      const slider=mount(field,{...size,onEnd(){actions.push("end"); if (!queued) update()},
        onCancel(){actions.push("cancel")}});
      if (queued) field.addEventListener("keydown",update);
      field.onchange=()=>actions.push(field.valueAsNumber);
      function point(f) {
        const b=field.getBoundingClientRect();
        return {x:b.left+(form.dir==="rtl"?1-f:f)*b.width,y:b.top+b.height/2};
      }
      function send(name,at) {
        const {x,y}=point(at);
        field.dispatchEvent(new PointerEvent("pointer"+name,{bubbles:true,cancelable:true,
          pointerType:"touch",pointerId:3,isPrimary:true,button:0,buttons:name==="up"?0:1,clientX:x,clientY:y}));
      }
      return window.study={slider,field,point,send,actions};
    }
    window.setup=setup;
  });
}

async function synthetic(page) {
  return page.evaluate(async()=>{
    const results={};
    for (const kind of ["range","media"]) {
      const modes=results[kind]={};
      for (const mode of ["same","limits","value","restore","disable","panel","remount"]) {
        const captures=modes[mode]={};
        for (const end of ["up","cancel","key","queued"]) {
          const {field,send,actions,slider}=setup(kind,mode,end==="queued");
          send("down",.5);
          send("move",1);
          if (field.valueAsNumber!==100) throw Error("Missing preview");
          if (end==="key" || end==="queued") {
            const key=new KeyboardEvent("keydown",{key:"End",bubbles:true,cancelable:true});
            field.dispatchEvent(key);
            await new Promise(resolve=>setTimeout(resolve,0));
            send("up",0);
          } else send(end,1);
          captures[end]=[field.valueAsNumber,...actions.splice(0)];
          if (mode==="value" && kind==="media") {
            const b=slider.rail.getBoundingClientRect(), cap=slider.thumb.getBoundingClientRect();
            const fraction=getComputedStyle(field).direction==="rtl" ? .65 : .35;
            const expected=b.x+slider.thumb.offsetWidth/2+(b.width-slider.thumb.offsetWidth)*fraction;
            captures[end].push(Math.abs(cap.x+cap.width/2-expected)<.1);
          }
          field.max="100";
          slider.setValue(50);
          send("down",.5);send("move",0);send("up",0);
          if (field.valueAsNumber!==0 || actions.join()!=="end,0") throw Error("Missing fresh edit "+actions);
        }
      }
    }
    return results;
  });
}

// A player can report the same time at a higher cadence than its steps.
// Measure CSS calls only. Verify the thumb and fill at both reversals.
async function playback(page) {
  return page.evaluate(()=>{
    const {field,slider}=setup("media","same");
    const {rail,thumb}=slider, {style}=rail;
    let writes=0, samples=0, aligned=0;
    for (const method of ["setProperty","removeProperty"]) {
      const call=style[method].bind(style);
      style[method]=(...args)=>{
        if (["--progress","--gl-end-fill"].includes(args[0])) writes++;
        return call(...args);
      };
    }
    try {
      const rtl=getComputedStyle(field).direction==="rtl";
      for (let step=0;step<=20;step++) {
        const value=100-10*Math.abs(step-10);
        for (let n=0;n<8;n++) {
          slider.setValue(value);
          samples++;
        }
        const box=rail.getBoundingClientRect(), cap=thumb.getBoundingClientRect();
        const x=cap.x+cap.width/2-box.x;
        const target=cap.width/2+(box.width-cap.width)*(rtl?100-value:value)/100;
        const fill=style.getPropertyValue("--gl-end-fill");
        if (field.valueAsNumber===value && Math.abs(x-target)<.1 &&
            fill===(value===0 || value===100?value+"%":"")) aligned++;
      }
    } finally {delete style.setProperty;delete style.removeProperty}
    return {writes,samples,aligned};
  });
}

// Preserve the off-centre grip when a player scales the whole rail.
async function scaled(page) {
  await page.evaluate(()=>{
    for (const kind of ["range","media"]) for (const scale of [.5,2]) {
      for (const value of [0,25,75,100]) {
        const {field,send,actions}=setup(kind,"scaled");
        field.parentElement.style.cssText="position:absolute;left:24px;width:160px;transform-origin:top left;transform:scale("+scale+")";
        field.style.width="160px";
        const offset=value<50 ? -12 : 12;
        const at=(20+120*value/100+offset)/160;
        send("down",.5+offset/160);
        send("move",at);
        const preview=field.valueAsNumber;
        send("up",at);
        if (preview!==value || field.valueAsNumber!==value || actions.join()!=="end,"+value)
          throw Error(JSON.stringify({kind,scale,value,preview,actions}));
      }
    }
  });
}

// A player can override its document's direction using CSS alone.
// The range still owns native key handling and every preview.
async function mixedDirection(page,dir) {
  const [start,end]=await page.evaluate(()=>{
    const {point,slider}=setup("media","mixed");
    slider.setValue(25);
    return [point(.75),point(.25)];
  });
  const aligned=()=>page.evaluate(()=>{
    const {field,slider:{rail,thumb}}=study;
    const rtl=getComputedStyle(field).direction==="rtl";
    const b=rail.getBoundingClientRect(), cap=thumb.getBoundingClientRect();
    const progress=field.valueAsNumber/100;
    const x=b.left+thumb.offsetWidth/2+(b.width-thumb.offsetWidth)*(rtl?1-progress:progress);
    const fill=getComputedStyle(rail,"::before").getPropertyValue("--gl-media-direction").trim();
    return Math.abs(cap.left+cap.width/2-x)<.1 && fill===(rtl?"to left":"to right");
  });
  assert(await aligned(),"Misplaced media thumb or fill at rest");
  await page.mouse.move(start.x,start.y);
  await page.mouse.down();
  await page.mouse.move(end.x,end.y);
  assert(await aligned() && await page.evaluate(()=>study.field.valueAsNumber>60),"Reversed media preview");
  await page.evaluate(()=>study.field.style.removeProperty("direction"));
  await page.mouse.up();
  assert(await aligned() && await page.evaluate(()=>study.field.valueAsNumber===25),"Stale mirrored release");
  await page.evaluate(dir=>{
    study.field.parentElement.style.direction=dir==="ltr"?"rtl":"ltr";
    study.slider.refresh();
  },dir);
  assert(await aligned(),"Explicit refresh missed a player direction change");
  await page.keyboard.press("ArrowUp");
  assert(await aligned() && await page.evaluate(()=>study.field.valueAsNumber===26),"Misplaced keyboard step");
}

// End on the keyboard before the pointer lifts. If the host replaces
// the limits, applying End to the next track would jump all the way to 200.
async function routed(page,touch) {
  const samples={};
  for (const mode of ["limits","same"]) {
    const [from,to]=await page.evaluate(mode=>{
      const {point}=setup("media",mode);
      return [point(.5),point(.8)];
    },mode);
    async function drag({start,move,lift}) {
      await start(from.x,from.y);
      await move(to.x,to.y);
      const preview=await page.evaluate(()=>study.field.valueAsNumber);
      assert(preview>50 && preview<100,"Missing live preview");
      await page.keyboard.press("End");
      await lift();
      const result=await page.evaluate(()=>({value:study.field.valueAsNumber,actions:study.actions,
        focused:document.activeElement===study.field,keyboard:study.field.dataset.glFocus==="keyboard",
        ring:getComputedStyle(study.field.parentElement).outlineStyle!=="none"}));
      const level=page.getByRole("slider",{name:"Level",exact:true});
      assert.equal(await level.count(),1);
      assert.equal(await page.getByRole("slider").count(),1);
      const active=await level.ariaSnapshot();
      await level.evaluate(field=>field.disabled=true);
      const disabled=await level.ariaSnapshot();
      assert.equal(await page.getByRole("slider",{name:"Level",disabled:true}).count(),1);
      samples[mode]={preview,...result,active,disabled};
    }
    if (touch) await withTouch(page,drag);
    else await drag({async start(x,y){await page.mouse.move(x,y);await page.mouse.down()},
      move:(x,y)=>page.mouse.move(x,y),lift:()=>page.mouse.up()});
  }
  return samples;
}

function grade({replay,mouse,touch,playback}) {
  assert.equal(playback.aligned,21);
  assert(playback.writes>=21 && playback.writes<=26,JSON.stringify(playback));
  for (const [kind,cases] of Object.entries(replay)) {
    for (const [mode,states] of Object.entries(cases)) {
      for (const [end,value] of Object.entries(states)) {
        const expected=mode==="value" ? [35,"end"]
          : mode!=="same" ? [100,"end"]
          : end==="cancel" ? [50,"end","cancel"] : [100,"end",100];
        if (mode==="value" && kind==="media") expected.push(true);
        assert.deepEqual(value,expected,JSON.stringify({mode,end,value}));
      }
    }
  }
  for (const samples of [mouse,touch].filter(Boolean)) {
    for (const [mode,r] of Object.entries(samples)) {
      assert(r.focused && r.keyboard && r.ring);
      assert.equal(r.value,mode==="same"?100:r.preview);
      assert.deepEqual(r.actions,mode==="same"?["end",100]:["end"]);
      assert.equal(r.active,'- slider "Level": "'+r.value+'"');
      assert.equal(r.disabled,'- slider "Level" [disabled]: "'+r.value+'"');
    }
  }
}

const output={};
for (const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    const result=output[engine.name()]={version:browser.version()};
    for (const dir of ["ltr","rtl"]) {
      const page=await browser.newPage({hasTouch:true,deviceScaleFactor:2,viewport:{width:390,height:844},
        colorScheme:dir==="ltr"?"light":"dark",reducedMotion:dir==="ltr"?"no-preference":"reduce"});
      await fixture(page,dir);
      const run=result[dir]={playback:await playback(page),replay:await synthetic(page),mouse:await routed(page,false)};
      if (engine===chromium) run.touch=await routed(page,true);
      if (!baseline) {
        grade(run);
        await mixedDirection(page,dir);
        await scaled(page);
      }
      await page.close();
    }
  } finally { await browser.close() }
}
console.log(JSON.stringify(output,null,2));
