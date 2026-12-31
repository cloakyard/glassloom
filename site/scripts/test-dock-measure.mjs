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
  export {shapeLayer,editorLayer} from "./surface.mjs";
`},bundle:true,write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
const css=await Promise.all(["layout","editor"].map(file=>readFile(join(root,file+".css"),"utf8")));

// Sharing a live style declaration inside the dock must not expose it
// through either of the public material callbacks.
function checkCallbacks() {
  const element=document.body.appendChild(document.createElement("div"));
  const box=element.getBoundingClientRect();
  for(const layer of [controls.shapeLayer,controls.editorLayer]) {
    const projection=layer(element,(...args)=>({valid:args.length===3 &&
      args[0]===box && args[1]===2 && args[2]===true}));
    for(const radius of ["50%","12px","2px 4px"]) {
      element.style.borderRadius=radius;
      if(!projection.material(box,2,true).valid) throw Error("Unexpected material callback arguments");
    }
    projection.destroy?.();
  }
  element.remove();
}

// A text-only choice is the primary label. Only a stacked symbol needs
// the smaller caption, including when the user enlarges the root font.
function checkLabels() {
  const bar=document.body.appendChild(document.createElement("div"));
  bar.className="gl-destinations";
  bar.dataset.glDock="expanded";
  bar.innerHTML='<div data-gl-section="main"><button><span>Studio</span></button></div>';
  const button=bar.querySelector("button");
  for(const space of ["phone","short"]) for(const role of ["tab","radio"]) for(const size of [16,32]) {
    bar.dataset.glSpace=space;
    button.role=role;
    document.documentElement.style.fontSize=size+"px";
    if(getComputedStyle(button).fontSize!==getComputedStyle(bar).fontSize)
      throw Error(space+" "+role+" shrank a text-only label");
    const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
    button.prepend(svg);
    const caption=matchMedia("(any-pointer: coarse)").matches ? Math.min(13,size*.6875) : size*.75;
    if(parseFloat(getComputedStyle(button).fontSize)!==caption)
      throw Error(space+" "+role+" lost its symbol caption");
    svg.remove();
  }
  document.documentElement.style.removeProperty("font-size");
  bar.remove();
}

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
  let slot;
  const layers=picker?ctrl.layers:controls.tabDockLayers(ctrl,{},()=>slot);
  const dark=matchMedia("(prefers-color-scheme:dark)").matches;
  let counts;
  // Only count slot and style queries in the plate material call. Input events,
  // text ranges, marker transforms and the host's own reads are separate.
  const computed=window.getComputedStyle;
  window.getComputedStyle=function(element,...args) {
    if(counts && element===bar) counts.barStyles++;
    return computed.call(this,element,...args);
  };
  const text=Object.getOwnPropertyDescriptor(Node.prototype,"textContent");
  for(const button of buttons) {
    Object.defineProperty(button,"textContent",{get() {
      if(counts) counts.titles++;
      return text.get.call(this);
    },set:text.set});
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
    counts={rects:0,offsets:0,barStyles:0,titles:0,serializations:0};
    const stringify=JSON.stringify;
    JSON.stringify=(...args)=>{
      if(counts) counts.serializations++;
      return stringify(...args);
    };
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
    JSON.stringify=stringify;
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
  // A warm plate must still respond to in-place edits and slot changes.
  function change(apply) {
    const key=draw().foregroundKey;
    apply();
    if(draw().foregroundKey===key) throw Error("Stale dock ink after "+apply);
  }
  const title=buttons[1].textContent;
  // Keep the slot's dimensions but remove its ink. Changing a hidden
  // title must not change the texture until the slot becomes visible.
  buttons[1].style.visibility="hidden";
  const concealed=snapshot();
  buttons[1].textContent="Updated";
  const hiddenInk=concealed===original || snapshot()!==concealed;
  buttons[1].textContent=title;
  buttons[1].style.visibility="";
  change(()=>buttons[1].textContent="A:/|B");
  change(()=>buttons[1].textContent=title);
  change(()=>buttons[0].style.letterSpacing="1px");
  change(()=>buttons[0].style.letterSpacing="");
  change(()=>bar.style.setProperty("--gl-tab-wash","#17203280"));
  change(()=>bar.style.removeProperty("--gl-tab-wash"));
  change(()=>bar.dir=rtl?"ltr":"rtl");
  change(()=>bar.dir=rtl?"rtl":"ltr");
  change(()=>buttons[2].setAttribute("aria-disabled","true"));
  change(()=>buttons[2].removeAttribute("aria-disabled"));
  change(()=>buttons[2].hidden=true);
  change(()=>buttons[2].hidden=false);
  if(!picker) {
    change(()=>slot={button:buttons[2],progress:0});
    change(()=>slot.progress=.5);
    change(()=>slot=undefined);
  }
  if(snapshot()!==original) throw Error("Dock did not return to its original pixels");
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
  window.getComputedStyle=computed;
  if(!picker) layers.forEach(layer=>layer.destroy?.());
  ctrl.destroy();
  host.remove();
  return {idle,drag,moved:original!==fresh,correct:cached===fresh,restored,hiddenInk,tracking,events};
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
      await page.evaluate(checkCallbacks);
      if(!baseline) await page.evaluate(checkLabels);
      for(const picker of [false,true]) for(const rtl of [false,true]) {
        const result=await page.evaluate(probe,{picker,rtl});
        console.log(JSON.stringify({browser:engine.name(),version:browser.version(),width,picker,rtl,...result}));
        assert(result.tracking && result.moved);
        assert.deepEqual(result.events,[2]);
        assert.equal(result.idle.repaints,1);
        if(!baseline) {
          assert(!result.hiddenInk,"A CSS-hidden slot leaked into the dock artwork");
          assert(result.correct && result.restored);
          for(const stage of [result.idle,result.drag]) {
            assert(stage.serializations<=1,"Unchanged ink was repeatedly serialized");
            assert.equal(stage.offsets,0);
            assert.equal(stage.rects,120);
            assert.equal(stage.barStyles,40);
            assert.equal(stage.titles,120);
          }
        }
      }
      assert.deepEqual(await page.pageErrors(),[]);
      await page.close();
    }
  } finally {await browser.close()}
}
