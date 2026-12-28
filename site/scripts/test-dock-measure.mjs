// Count button geometry reads through the public Web dock on a 2× page.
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

function probe({picker,rtl}) {
  const host=document.body.appendChild(document.createElement("main"));
  host.style.cssText="transform-origin:0 0;transform:scale(1.125);padding:10px";
  const bar=host.appendChild(document.createElement("nav"));
  bar.dir=rtl?"rtl":"ltr";
  bar.style.cssText="--gl-editor-dock-width:286.5px";
  const group=bar.appendChild(document.createElement("div"));
  group.role=picker?"radiogroup":"tablist";
  group.dataset.glSection="main";
  group.style.translate="0px";
  const buttons=(picker?["Clear","Regular","Frosted"]:["Home","Library","Saved"]).map((text,i)=>{
    const button=group.appendChild(document.createElement("button"));
    button.textContent=text;
    button.id="slot"+i;
    button.role=picker?"radio":"tab";
    if(!picker) button.setAttribute("aria-controls","p"+i);
    return button;
  });
  const events=[];
  const ctrl=picker ? controls.mountPicker(group,i=>{events.push(i);ctrl.update(i)},{dock:{}})
    : controls.mountTabDock(bar,{adaptive:{},onChange:id=>events.push(Number(id.at(-1)))});
  if(picker) ctrl.update(0);
  const layers=picker?ctrl.layers:controls.tabDockLayers(ctrl);
  const dark=matchMedia("(prefers-color-scheme:dark)").matches;
  let counts;
  // Only count slot geometry in the plate material call. Input events,
  // text ranges, marker transforms and the host's own reads are separate.
  for(const button of buttons) {
    for(const name of ["offsetLeft","offsetTop","offsetWidth","offsetHeight"]) {
      const {get}=Object.getOwnPropertyDescriptor(HTMLElement.prototype,name);
      Object.defineProperty(button,name,{get() {
        if(counts) counts.offsets++;
        return get.call(this);
      }});
    }
    const measure=button.getBoundingClientRect;
    button.getBoundingClientRect=function() {
      if(counts) counts.rects++;
      return measure.call(this);
    };
  }
  function draw(tone=dark) {
    return layers[0].material(bar.getBoundingClientRect(),2,tone);
  }
  function series(move) {
    counts={rects:0,offsets:0};
    let repaints=0,previous;
    for(let i=0;i<40;i++) {
      const save=counts;
      counts=null;
      move(i);
      counts=save;
      const {foregroundKey}=draw();
      if(foregroundKey!==previous) repaints++;
      previous=foregroundKey;
    }
    const result={...counts,repaints};
    counts=null;
    return result;
  }
  const idle=series(i=>host.style.translate=(i%5)+"px");
  host.style.translate="";
  // A relative shift inside the bar must refresh its texture even though
  // offsetLeft, width and every label string are unchanged.
  const snapshot=()=>draw().foreground.toDataURL();
  const original=snapshot();
  group.style.translate=".375px";
  const cached=snapshot();
  draw(!dark);
  const fresh=snapshot();
  group.style.translate="0px";
  const restored=snapshot()===original;
  function contact(type,i) {
    const box=buttons[i].getBoundingClientRect();
    buttons[i].dispatchEvent(new PointerEvent(type,{isPrimary:true,pointerType:"touch",pointerId:7,
      bubbles:true,cancelable:true,button:0,buttons:type==="pointerup"?0:1,
      clientX:box.x+box.width/2,clientY:box.y+box.height/2}));
  }
  contact("pointerdown",0);
  const drag=series(i=>contact("pointermove",[1,2,1,0][i%4]));
  const tracking=bar.hasAttribute("data-gl-tracking");
  contact("pointerup",2);
  if(!picker) layers.forEach(layer=>layer.destroy?.());
  ctrl.destroy();
  host.remove();
  return {idle,drag,moved:original!==fresh,correct:cached===fresh,restored,tracking,events};
}

for(const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    for(const width of [390,820]) {
      const page=await browser.newPage({viewport:{width,height:844},deviceScaleFactor:2,
        colorScheme:width===390?"light":"dark",hasTouch:true});
      await page.setContent('<style>:root{color-scheme:light dark}'+css.join("\n")+
        '</style><div id="p0"></div><div id="p1"></div><div id="p2"></div>');
      await page.addScriptTag({content:outputFiles[0].text});
      for(const picker of [false,true]) for(const rtl of [false,true]) {
        const result=await page.evaluate(probe,{picker,rtl});
        console.log(JSON.stringify({browser:engine.name(),version:browser.version(),width,picker,rtl,...result}));
        assert(result.tracking && result.moved);
        assert.deepEqual(result.events,[2]);
        assert.equal(result.idle.repaints,1);
        if(!baseline) {
          assert(result.correct && result.restored);
          for(const stage of [result.idle,result.drag]) {
            assert.equal(stage.offsets,0);
            assert.equal(stage.rects,120);
          }
        }
      }
      assert.deepEqual(await page.pageErrors(),[]);
      await page.close();
    }
  } finally {await browser.close()}
}
