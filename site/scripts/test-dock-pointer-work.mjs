// Move a held mouse or touch lens through the actual dock's optical layers. The
// optional reference directory runs the same input against a previous build.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";
import {launch} from "./inspect/adapter.mjs";

const gl=process.argv.includes("--webgl");
const touch=process.argv.includes("--touch");
const dirs=process.argv.slice(2).filter(arg=>arg!=="--webgl" && arg!=="--touch");
const shader=gl && await readFile(new URL("../../shaders/glass.wgsl",import.meta.url),"utf8");

async function bundle(root) {
  const {outputFiles}=await build({stdin:{resolveDir:resolve(root),contents:`
    export {openWebGLRenderer} from "./webgl.mjs";
    export {mountTabDock} from "./navigation.mjs";
    export {mountPicker} from "./picker.mjs";
    export {tabDockLayers} from "./dock-lens.mjs";
  `},bundle:true,write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
  const css=await Promise.all(["layout","editor"].map(name=>readFile(join(root,name+".css"),"utf8")));
  return {src:outputFiles[0].text,css:css.join("\n")};
}

// Optional SwiftShader replay counts real uploads, independently of key
// changes. Read each optical output before its drawing buffer is discarded.
async function initialize(shader) {
  const canvas=document.createElement("canvas"),art=document.createElement("canvas");
  const context=canvas.getContext("webgl2",{alpha:false,antialias:false});
  const info=context.getExtension("WEBGL_debug_renderer_info");
  if(!info || !/SwiftShader/i.test(context.getParameter(info.UNMASKED_RENDERER_WEBGL)))
    throw Error("Expected software WebGL 2");
  const {renderer,reason}=await controls.openWebGLRenderer(canvas,shader,undefined,false,context);
  if(!renderer) throw Error(reason);
  window.uploads=0;
  for(const method of ["texImage2D","texSubImage2D"]) {
    const call=context[method];
    context[method]=function(...args){
      if(args.at(-1)===window.ink) window.uploads++;
      return call.apply(context,args);
    };
  }
  let pixels;
  window.submit=(bar,paint,plate,box,focus,dark)=>{
    if(!pixels) {
      art.width=Math.ceil(2*(bar.width+64));
      art.height=Math.ceil(2*(bar.height+48));
      const ctx=art.getContext("2d");
      ctx.fillStyle="#24527a";
      ctx.fillRect(0,0,art.width,art.height);
      ctx.fillStyle="#f0c961";
      for(let x=0;x<art.width;x+=40) ctx.fillRect(x,0,18,art.height);
      pixels=new Uint8Array(art.width*art.height*4);
    }
    const layer=({x,y,width,height},material)=>({...material,
      x:x-bar.x+32,y:y-bar.y+24,width,height,dark,active:true,scale:2});
    window.ink=plate.foreground;
    const stack=[layer(paint,plate)];
    if(focus.role) stack.push(layer(box,focus));
    renderer.draw(art,stack,0);
    context.readPixels(0,0,art.width,art.height,context.RGBA,context.UNSIGNED_BYTE,pixels);
    if(context.getError()!==context.NO_ERROR) throw Error("WebGL readback failed");
    return pixels;
  };
}

function replay({picker,dir,gap,touch}) {
  const frames=new Map();
  let now=performance.now()+500,serial=0;
  Object.defineProperty(performance,"now",{value:()=>now});
  Object.defineProperty(document.timeline,"currentTime",{get:()=>now});
  window.requestAnimationFrame=fn=>{frames.set(++serial,fn);return serial;};
  window.cancelAnimationFrame=id=>frames.delete(id);
  function tick(delay) {
    now+=delay;
    const batch=[...frames.values()];
    frames.clear();
    for (const fn of batch) fn(now);
  }
  const bar=document.querySelector("nav"),group=bar.firstElementChild;
  bar.dir=dir;
  group.role=picker?"radiogroup":"tablist";
  const buttons=[...group.children];
  buttons.forEach((el,i)=>{
    el.role=picker?"radio":"tab";
    if(!picker) el.setAttribute("aria-controls","p"+i);
  });
  if(gap) group.style.gap="11.5px";
  const optics=gap ? {spread:.04,overhangX:.12} : {};
  const changes=[];
  const ctrl=picker?controls.mountPicker(group,i=>{changes.push(i);ctrl.update(i)},{dock:{},...optics})
    :controls.mountTabDock(bar,{adaptive:{},onChange:id=>changes.push(Number(id.at(-1)))});
  if(picker) ctrl.update(0);
  const [plate,lens]=picker?ctrl.layers:controls.tabDockLayers(ctrl,optics);
  const tone=matchMedia("(prefers-color-scheme:dark)").matches;
  const face=lens.target, measure=face.getBoundingClientRect.bind(face);
  // Style declarations normalize floats on read. Count actual property
  // assignments, including no-ops that a MutationObserver could miss.
  const inline=face.style;
  let counting=false,scaleWrites=0,translateWrites=0;
  Object.defineProperty(face,"style",{value:new Proxy(inline,{
    get(style,name) {
      const value=style[name];
      return typeof value==="function" ? value.bind(style) : value;
    },
    set(style,name,value) {
      if(counting && name==="scale") scaleWrites++;
      if(counting && name==="translate") translateWrites++;
      return Reflect.set(style,name,value);
    }
  })});
  let reads=0;
  face.getBoundingClientRect=()=>{reads++;return measure()};
  const [a,,c]=buttons.map(el=>el.getBoundingClientRect());
  const start=a.x+a.width/2,end=c.x+c.width/2;
  function send(type,position) {
    const event=new PointerEvent(type,{pointerType:touch?"touch":"mouse",pointerId:10,isPrimary:true,
      button:0,buttons:type==="pointerup"?0:1,bubbles:true,cancelable:true,
      clientX:start+(end-start)*position,clientY:a.y+a.height/2});
    Object.defineProperty(event,"timeStamp",{value:now});
    buttons[0].dispatchEvent(event);
  }
  const trace=[];
  let previous,writes=0;
  function draw() {
    const area=bar.getBoundingClientRect();
    const material=plate.material(area,2,tone);
    const {foreground,foregroundKey}=material;
    if(foregroundKey!==previous) writes++;
    previous=foregroundKey;
    // The renderer separately measures the moving lens. Count only reads
    // performed by the plate, never this necessary geometry read.
    const box=measure();
    const focus=lens.enabled()?lens.material(box,2,tone):{};
    plate.present({live:true});
    lens.present({live:true});
    const data=window.submit?.(area,plate.paintBounds(area),material,box,focus,tone) ??
      foreground.getContext("2d").getImageData(0,0,foreground.width,foreground.height).data;
    let hash=0;
    for(const pixel of new Uint32Array(data.buffer)) hash=Math.imul(hash^pixel,16777619);
    trace.push([hash,box.x,box.y,box.width,box.height,focus.magnification,focus.lensOpacity]);
  }
  send("pointerdown",0);
  for(const dt of [16,32,48,900,16]) {tick(dt);draw()}
  reads=writes=0;
  counting=true;
  if(window.submit) window.uploads=0;
  for(const [from,to] of [[0,1],[1,0],[0,1]]) for(let i=1;i<=32;i++) {
    send("pointermove",from+(to-from)*i/32);
    tick(1000/120);
    draw();
  }
  const held=trace.slice(-96);
  counting=false;
  const work={reads,writes,uploads:window.uploads,scaleWrites,translateWrites};
  const tracking=bar.hasAttribute("data-gl-tracking");
  // If the host changes a retained inline transform the next draw must
  // restore it, even while the pointer stays still.
  const {scale,translate}=inline;
  inline.scale="2 3";
  inline.translate="20px";
  draw();
  const repaired=inline.scale===scale && inline.translate===translate &&
    trace.at(-1).every((value,i)=>value===held.at(-1)[i]);
  // A palette update with a stationary pointer must still repaint.
  const saved=trace.at(-1)[0];
  bar.style.setProperty("--gl-tab-wash","#316ca4");
  draw();
  const recolored=trace.at(-1)[0]!==saved;
  bar.style.removeProperty("--gl-tab-wash");
  draw();
  const restored=trace.at(-1)[0]===saved;
  buttons[1].textContent="Music";
  draw();
  const retitled=trace.at(-1)[0]!==saved;
  buttons[1].textContent="Library";
  draw();
  const reset=trace.at(-1)[0]===saved;
  send("pointerup",1);
  for (const dt of [16,32,48,900,16]) {tick(dt);draw()}
  const distinct=index=>new Set(held.map(row=>row[index])).size;
  if(!picker) {plate.destroy();lens.destroy()}
  ctrl.destroy();
  return {work,trace,checks:{repaired,recolored,restored,retitled,reset,tracking,changes,images:distinct(0),positions:distinct(1),magnifications:distinct(5)}};
}

async function run(browser,{src,css},config) {
  const page=await browser.newPage({viewport:{width:config.touch?390:820,height:820},deviceScaleFactor:2,
    hasTouch:true,colorScheme:config.dir==="rtl"?"dark":"light"});
  try {
    if(gl) {
      await page.route("**/*",route=>route.fulfill({contentType:"text/html",body:"<!doctype html>"}));
      await page.goto("http://localhost/");
    }
    await page.setContent(`<style>:root{color-scheme:light dark}${css}
      nav{--gl-editor-dock-width:306px;transform:scale(1.125);transform-origin:top center}
    </style><nav><div data-gl-section="main">
      <button id="s0">Home</button><button id="s1">Library</button><button id="s2">Saved</button>
    </div></nav><main id="p0"></main><main id="p1"></main><main id="p2"></main>`);
    await page.addScriptTag({content:src});
    if(gl) await page.evaluate(initialize,shader);
    const sample=await page.evaluate(replay,config);
    assert.deepEqual(await page.pageErrors(),[]);
    return sample;
  } finally {await page.close()}
}

const current=await bundle(dirs[0]??fileURLToPath(new URL("../../ports/web",import.meta.url)));
const reference=dirs[1] && await bundle(dirs[1]);
for(const type of gl?[chromium]:[chromium,firefox,webkit]) {
  const browser=gl?await launch("software","webgl"):await type.launch();
  try {
    for(const gap of [false,true]) for(const picker of [false,true]) for(const dir of ["ltr","rtl"]) {
      const config={picker,dir,gap,touch};
      const before=reference && await run(browser,reference,config);
      const {work,trace,checks}=await run(browser,current,config);
      if(before) {
        assert.deepEqual(checks,before.checks);
        assert.deepEqual(trace,before.trace);
      }
      assert(checks.recolored && checks.restored && checks.tracking && checks.positions>=28);
      assert.deepEqual(checks.changes,[2]);
      // Touch deliberately follows the grip instead of tinting a whole slot.
      assert.equal(work.reads,touch?96:0);
      assert(checks.repaired && checks.retitled && checks.reset);
      assert.equal(work.translateWrites,0);
      assert.equal(work.scaleWrites,touch?96:0);
      if(gl) assert.equal(work.uploads,work.writes);
      if(touch) {
        assert.equal(work.writes,96);
        assert(checks.images>=28);
      } else {
        assert(checks.magnifications>=8);
        assert(work.writes<=(gap ? 12 : 6) && checks.images>=(gap ? 4 : 3));
      }
      if(gl) assert(checks.images>=28,"The glass must still move over the retained artwork");
      console.log(JSON.stringify({engine:type.name(),version:browser.version(),...config,
        before:before?.work,work,checks,matchedFrames:before && trace.length}));
    }
  } finally {await browser.close()}
}
