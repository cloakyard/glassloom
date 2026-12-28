// Exercise the packaged or source dock with a scaled ancestor. Compare
// the visible grip to the actual button, independently of the release target.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

const baseline=process.argv.includes("--baseline");
const root=resolve(process.argv[2] ?? fileURLToPath(new URL("../../ports/web/",import.meta.url)));
const {outputFiles}=await build({stdin:{resolveDir:root,contents:`
  export {mountTabDock} from "./navigation.mjs";
  export {mountPicker} from "./picker.mjs";
  export {tabDockLayers} from "./dock-lens.mjs";
`},bundle:true,write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
const css=await Promise.all(["layout","editor"].map(file=>readFile(join(root,file+".css"),"utf8")));

async function exercise(page,{picker,x,y,dir}) {
  const names=picker ? ["Clear","Regular","Frosted"] : ["Home","Library","Saved"];
  await page.setContent(`<style>${css.join("\n")}
    :root{color-scheme:light dark}
    main{transform-origin:0 0;transform:scale(${x},${y});margin:14px}
    #bar{--gl-editor-dock-width:286.5px;--gl-editor-tint:#ff0000;--gl-editor-text:#111}
    #bar button{font-size:14px}
  </style>
  <main><nav id="bar" dir="${dir}">
    <div data-gl-section="main" role="${picker ? "radiogroup" : "tablist"}" aria-label="Options">
      ${names.map((name,i)=>`<button id="opt${i}" ${picker ? 'role="radio"' : 'role="tab" aria-controls="p'+i+'"'}>${name}</button>`).join("")}
    </div>
  </nav></main><div id="p0"></div><div id="p1"></div><div id="p2"></div>`);
  await page.addScriptTag({content:outputFiles[0].text});
  const first=await page.evaluate(async picker=>{
    const bar=document.getElementById("bar"), buttons=[...bar.querySelectorAll("button")];
    const events=[];
    const ctrl=picker ? controls.mountPicker(bar.firstElementChild,i=>{events.push(i);ctrl.update(i)},{dock:{}})
      : controls.mountTabDock(bar,{adaptive:{},onChange:id=>events.push(Number(id.at(-1)))});
    if(picker) ctrl.update(0);
    const layers=picker ? ctrl.layers : controls.tabDockLayers(ctrl);
    const mark=bar.querySelector(".gl-selection");
    const frame=()=>new Promise(requestAnimationFrame);
    const rect=i=>buttons[i].getBoundingClientRect();
    const selected=()=>buttons.findIndex(b=>b.getAttribute(picker ? "aria-checked" : "aria-selected")==="true");
    function point(name,i,type="pen",clientX) {
      const r=rect(i);
      buttons[i].dispatchEvent(new PointerEvent(name,{pointerId:7,pointerType:type,button:0,isPrimary:true,
        buttons:name==="pointerup" || name==="pointercancel" ? 0 : 1,bubbles:true,cancelable:true,
        clientX:clientX ?? r.x+r.width/2,clientY:r.y+r.height/2}));
    }
    function error(i) {
      const box=rect(i), grip=mark.getBoundingClientRect();
      return +Math.max(...["left","right","top","bottom"].map(k=>Math.abs(box[k]-grip[k]))).toFixed(3);
    }
    // Check the texture that actually supplies tab lettering to the renderer.
    function ink() {
      const box=bar.getBoundingClientRect();
      const {foreground}=layers[0].material(box,2,matchMedia("(prefers-color-scheme:dark)").matches);
      const {width:w,height:h}=foreground;
      const {data}=foreground.getContext("2d").getImageData(0,0,w,h);
      let left=w,right=0,top=h,bottom=0;
      for(let i=0;i<data.length;i+=4) if(data[i]>175 && data[i+1]<90 && data[i+2]<90) {
        const x=i/4%w, y=Math.floor(i/4/w);
        left=Math.min(left,x); right=Math.max(right,x); top=Math.min(top,y); bottom=Math.max(bottom,y);
      }
      return [right-left+1,bottom-top+1];
    }
    await frame();await frame();
    const rest=error(0), pixels=ink();
    buttons[0].focus();
    point("pointerdown",0);
    point("pointermove",2);
    const drag=error(2);
    point("pointermove",1);
    const reverse=error(1);
    function finishMotion() {
      for(const motion of mark.getAnimations()) motion.finish();
    }
    window.finish=()=>{
      const held=bar.hasAttribute("data-gl-pressed");
      point("pointerup",1);
      finishMotion();
      const escape=error(0), after=selected();
      point("pointerdown",0,"touch");
      point("pointermove",1,"touch");
      point("pointerup",2,"touch");
      finishMotion();
      const result={held,after,escape,commit:error(2),events,selected:selected(),focus:document.activeElement.id};
      // Reverse from the destination and catch the moving grip before
      // it reaches the other end. There may be no button under a bad grip.
      ctrl.update(picker ? 0 : {selection:"opt0"});
      const motion=mark.getAnimations()[0];
      if(motion) {
        motion.currentTime=40;
        const before=mark.getBoundingClientRect();
        const center=before.left+before.width/2;
        const i=buttons.findIndex((_,i)=>rect(i).left<=center && center<rect(i).right);
        if(i>=0) {
          point("pointerdown",i,"touch",center);
          if(!bar.hasAttribute("data-gl-pressed") || mark.getAnimations().length)
            throw new Error("A direct press did not take over the moving marker");
          const after=mark.getBoundingClientRect();
          result.handoff=+Math.max(Math.abs(after.left-before.left),Math.abs(after.right-before.right)).toFixed(3);
          point("pointercancel",i,"touch",center);
        } else result.handoff=null;
      }
      finishMotion();
      // The transform can change without firing ResizeObserver. Do not
      // commit a stale contact if it still lands inside the resized bar.
      point("pointerdown",0);
      point("pointermove",2);
      bar.parentElement.style.transform="scale(1.125,1.25)";
      point("pointerup",2);
      finishMotion();
      if(selected()!==0 || bar.hasAttribute("data-gl-pressed")) throw new Error("Rescale left a stale grip");
      result.rescaled=error(0);
      if(!picker) layers.forEach(layer=>layer.destroy?.());
      ctrl.destroy();
      return result;
    };
    return {rest,drag,reverse,pixels,selection:selected(),tracking:bar.hasAttribute("data-gl-tracking")};
  },picker);
  await page.keyboard.press("Escape");
  const rest=await page.evaluate(()=>finish());
  assert.deepEqual([first.selection,first.tracking,rest.held,rest.after,rest.events,rest.selected,rest.focus],
    [0,true,false,0,[2],2,"opt2"]);
  return {...first,...rest};
}

const report={};
for(const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    const rows=[];
    for(const width of [688,834]) for(const reduced of [false,true]) {
      const page=await browser.newPage({viewport:{width,height:844},deviceScaleFactor:2,hasTouch:true,
        colorScheme:reduced?"dark":"light",reducedMotion:reduced?"reduce":"no-preference"});
      page.setDefaultTimeout(4000);
      for(const picker of [false,true]) {
        let reference;
        for(const [x,y,dir] of [[1,1,"ltr"],[2,2,"ltr"],[1.375,1.25,"rtl"],[.875,.875,"rtl"]]) {
          const options={picker,x,y,dir};
          const {rest,drag,reverse,escape,commit,rescaled,handoff,pixels}=await exercise(page,options);
          const edges=[rest,drag,reverse,escape,commit,rescaled];
          const row={...options,width,reduced,edges,handoff,pixels};
          rows.push(row);
          reference??=pixels;
          assert.ok(pixels.every(n=>n>0));
          if(!baseline) {
            assert.ok(reduced ? handoff===undefined : Number.isFinite(handoff) && handoff<.1,JSON.stringify(row));
            assert.ok(Math.max(...edges)<.1,JSON.stringify(row));
            assert.ok(pixels.every((n,i)=>Math.abs(n-reference[i]*(i?y:x))<=4),JSON.stringify([reference,row]));
          }
        }
      }
      await page.close();
    }
    report[engine.name()]={version:browser.version(),rows};
  } finally {await browser.close()}
}
console.log(JSON.stringify(report));
