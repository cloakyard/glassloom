// Exercise the in-page Capture status item, including a real held touch in Chromium.
import assert from "node:assert/strict";
import {mkdir,readFile,readdir,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {release} from "node:os";
import {chromium,firefox,webkit} from "playwright";
import {withTouch} from "./inspect/contact.mjs";
import {launch} from "./inspect/adapter.mjs";
import {tabKey} from "./tab-key.mjs";
import {installOpeningClock} from "./inspect/step-opening.mjs";

const root=resolve(process.argv[2]);
const modules=(await readdir(root)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(modules.length,1);
const folder=join(root,modules[0]),files=new Set(await readdir(folder));
const before=process.argv.includes("--before");
const faces=process.argv.includes("--faces") && resolve(process.argv[process.argv.indexOf("--faces")+1]);
const report={module:modules[0],platform:process.platform,release:release(),runs:[]};
const samples=JSON.parse(await readFile(new URL("../../evidence/interaction/convergence/menu/lift.json",import.meta.url)));
const sizes={desktop:[740,520,2],iPhone:[402,874,3],iPad:[820,1180,2]};
const html=`<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel=stylesheet href="/commands.css"><link rel=stylesheet href="/layout.css">
<style>
:root{color-scheme:light dark}body{margin:0;font:13px/16px system-ui}
#bar{display:flex;justify-content:center;margin-top:32px}#bar button{width:71px;height:24px;font:inherit}
#panel{width:288px;height:162px;padding:0;border:0;font:inherit}
#content{position:relative;isolation:isolate;box-sizing:border-box;border-radius:inherit;
 display:flex;flex-direction:column;align-items:center;justify-content:center;gap:9px;height:100%;padding:0 18px}
#actions{display:flex;justify-content:space-between;align-items:center;width:100%}
#actions button>span{min-width:56px;min-height:24px;padding:0 12px}
canvas{position:absolute;inset:0;z-index:-1;width:100%;height:100%;pointer-events:none}
@media(any-pointer:coarse){#bar button{width:119px;height:51.5px}#actions button>span{min-height:44px}}
@media(any-pointer:coarse) and (max-width:500px){#bar button{height:51.3333px}}
</style>
<main><nav id=bar></nav><dialog id=panel aria-label=Capture>
<div id=content><canvas hidden></canvas><canvas hidden></canvas>
<strong>Capture source</strong><div id=actions>
<button id=next><span>Next device</span></button><button id=done><span>Done</span></button>
</div></div></dialog></main>`;

async function install({api,before}) {
  const {mountMenuExtra,mountGlassButton,mountSurface,shapeLayer,loadShader}=await import("/index.mjs");
  const get=id=>document.getElementById(id);
  const dialog=get("panel"),next=get("next"),done=get("done");
  let provider="scanner",surface;
  const calls=[],events=[];
  const items=["Take Photo","Scan Document","Add Sketch"].map((label,i)=>({
    id:"capture-"+i,label,enabled:()=>provider!=="offline" && (provider==="tablet"?i!==1:i===1),
    run:()=>calls.push([label,provider])
  }));
  const extra=mountMenuExtra(document.querySelector("main"),{bar:get("bar"),label:"Capture",
    groups:[{id:"devices",items}],dialog,initial:next});
  if ((typeof extra.invalidateCommands==="function")===before) throw Error("Unexpected controller version");
  const select=id=>{provider=id;extra.invalidateCommands?.()};
  next.onclick=()=>select("tablet");
  done.onclick=()=>dialog.close();
  const buttons=[next,done].map(button=>mountGlassButton(button,{escapeOwner:dialog,invalidate:()=>surface?.invalidate()}));
  const {opener}=extra,menu=document.querySelector('[role="menu"]');
  const round=n=>+n.toFixed(3);
  const box=el=>{
    const {left,top,width,height}=el.getBoundingClientRect();
    return [left,top,width,height].map(round);
  };
  const focus=()=>document.activeElement===opener?"Capture":document.activeElement===menu?"menu":
    document.activeElement.getAttribute("aria-label")||document.activeElement.id;
  const state=()=>({open:extra.expanded,focus:focus(),panel:dialog.open,actions:calls.splice(0)});
  // Observe openings at the microtask checkpoint before the first animation frame.
  let opening;
  const observer=new MutationObserver(()=>{
    if (!extra.expanded) return;
    const el=extra.panel?dialog:menu;
    const ink=extra.panel?dialog:menu.children[1];
    const level=()=>round(Number(getComputedStyle(ink).opacity));
    const sample=opening={durations:el.getAnimations().map(a=>a.effect.getTiming().duration),
      opacity:level(),focus:focus(),trace:[]};
    if (window.stepOpening?.(el,sample,level)) return;
    const start=performance.now();
    function observe(){
      if (sample!==opening || !extra.expanded) return;
      sample.trace.push([round(performance.now()-start),level()]);
      if(el.getAnimations().length) requestAnimationFrame(observe);
    }
    observe();
  });
  observer.observe(opener,{attributes:true,attributeFilter:["aria-expanded"]});
  for(const type of ["pointerdown","pointerup","pointercancel","click"])
    opener.addEventListener(type,e=>events.push([type,e.pointerType,e.isTrusted]));
  const panelState=()=>({box:box(dialog),buttons:[next,done].map(el=>box(el)),focus:focus(),
    opacity:Number(getComputedStyle(dialog).opacity),arrow:dialog.classList.contains("gl-anchored")});
  if (api) {
    const [art,canvas]=dialog.querySelectorAll("canvas");
    art.hidden=false;
    surface=mountSurface({art,canvas,shader:loadShader,layers:[shapeLayer(get("content")),...buttons.map(b=>b.layer)],
      webgpu:api==="webgpu",webgl:api==="webgl",paintBackdrop(el){
        const ctx=el.getContext("2d");
        ctx.fillStyle="#202020";
        ctx.fillRect(0,0,el.width,el.height);
      },onState:({backend})=>window.backend=backend});
  }
  window.statusProbe={extra,opener,menu,select,focus,state,box,events,panelState,
    opening:()=>opening,device:()=>provider,replaceAtFocus(){
      opener.addEventListener("focus",()=>select("replacement"),{once:true});
    },destroy(){observer.disconnect();surface?.destroy();buttons.forEach(b=>b.destroy());extra.destroy()}};
}

// Reuse the two SwiftUI Layers anchors. This test seeks the opener's lift.
// The optional opening clock only controls the subsequent menu or dialog.
function lift(times) {
  const {opener,box}=statusProbe;
  const event=name=>opener.dispatchEvent(new PointerEvent(name,{bubbles:true,pointerType:"touch",
    buttons:name==="pointerdown"?1:0,pointerId:8,isPrimary:true}));
  event("pointerdown");
  const [effect]=opener.getAnimations();
  effect?.pause();
  const sizes=times.map(t=>{
    if (effect) effect.currentTime=t;
    return [t,...box(opener).slice(2)];
  });
  event("pointercancel");
  return sizes;
}

async function fixture(browser,model,reduced,api) {
  const [width,height,deviceScaleFactor]=sizes[model];
  const page=await browser.newPage({viewport:{width,height},deviceScaleFactor,hasTouch:model!=="desktop",
    colorScheme:model==="desktop"?"dark":"light",reducedMotion:reduced?"reduce":"no-preference"});
  page.setDefaultTimeout(5500);
  await page.route("**/*",route=>{
    const url=new URL(route.request().url()),file=url.pathname.slice(1);
    if (url.origin!=="http://127.0.0.1") return route.abort();
    if (!file) return route.fulfill({contentType:"text/html",body:html});
    if (!files.has(file)) return route.abort();
    return route.fulfill({path:join(folder,file),contentType:file.endsWith(".css")?"text/css":"text/javascript"});
  });
  if (process.argv.includes("--step-openings")) await page.addInitScript(installOpeningClock);
  await page.goto("http://127.0.0.1/");
  await page.evaluate(install,{api,before});
  return page;
}

async function stale(page) {
  const out={};
  const read=()=>page.evaluate(()=>statusProbe.state());
  const key=k=>page.keyboard.press(k);
  for (const path of ["mouse","space","enter","focus"]) {
    await page.evaluate(()=>statusProbe.select("scanner"));
    await page.locator("#bar button").click();
    await key("ArrowDown");
    assert.equal((await read()).focus,"Scan Document");
    if (path==="mouse") {
      await page.getByRole("menuitem",{name:"Scan Document"}).hover();
      await page.mouse.down();
    }
    if (path==="space") await page.keyboard.down("Space");
    if (path==="focus") await page.evaluate(()=>statusProbe.replaceAtFocus());
    else await page.evaluate(()=>{statusProbe.select("offline");statusProbe.select("replacement")});
    if (path==="mouse") await page.mouse.up();
    else if(path==="space") await page.keyboard.up("Space");
    else await key("Enter");
    const stale=await read();
    if(stale.open) await key("Escape");
    await page.locator("#bar button").press("ArrowDown");
    await key("Enter");
    const fresh=await read();
    out[path]={stale,fresh};
  }
  return out;
}

async function run(browser,model,reduced) {
  const engine=browser.browserType().name(),touch=model!=="desktop";
  const page=await fixture(browser,model,reduced);
  const result={engine,version:browser.version(),model,reduced};
  const button=page.locator("#bar button"),menu=page.getByRole("menu",{name:"Capture",exact:true});
  const dialog=page.getByRole("dialog",{name:"Capture",exact:true});
  const tab=await tabKey(page);
  const wait=ms=>page.evaluate(ms=>new Promise(r=>setTimeout(r,ms)),ms);
  const state=()=>page.evaluate(()=>statusProbe.state());
  const press=el=>touch?el.tap():el.click();
  const settle=()=>page.waitForFunction(()=>!document.querySelector(".gl-menu-return")&&!document.getAnimations().length);
  const escape=async()=>{
    await page.keyboard.press("Escape");
    await page.waitForFunction(()=>!statusProbe.extra.expanded);
    await settle();
    return state();
  };
  try {
    result.anchor=await button.evaluate(el=>statusProbe.box(el));
    const [left,top,w,h]=result.anchor;
    const x=left+w/2,y=top+h/2;
    const mouse={start:async()=>{await page.mouse.move(x,y);await page.mouse.down()},lift:()=>page.mouse.up()};
    const hold=async(input,duration)=>{
      await page.evaluate(()=>statusProbe.events.length=0);
      await input.start(x,y);
      await wait(duration);
      const held=await page.evaluate(()=>({open:statusProbe.extra.expanded,size:statusProbe.box(statusProbe.opener).slice(2)}));
      await input.lift();
      await settle();
      return {duration,held,after:await state(),events:await page.evaluate(()=>statusProbe.events)};
    };
    for(const mode of ["menu","panel"]){
      await page.evaluate(panel=>statusProbe.extra.setPanel(panel),mode==="panel");
      const row=result[mode]={};
      if (!touch) row.press=await hold(mouse,320);
      else await press(button);
      const node=mode==="menu"?menu:dialog;
      await node.waitFor();
      await settle();
      row.opening=await page.evaluate(()=>statusProbe.opening());
      row.tree=await node.ariaSnapshot();
      if (mode==="menu"){
        row.box=await menu.evaluate(el=>statusProbe.box(el));
        row.items=await menu.getByRole("menuitem").evaluateAll(items=>items.map(el=>[el.textContent,!el.disabled,el.offsetHeight]));
        await page.keyboard.press("ArrowDown");
        row.skip=await state();
      } else {
        row.rest=await page.evaluate(()=>statusProbe.panelState());
        await page.keyboard.press(tab);
        row.advance=await state();
      }
      row.closed=await escape();
      await press(button);
      await node.waitFor();
      await settle();
      row.reopened=await state();
      if (mode==="menu"){
        await page.keyboard.press("ArrowDown");
        await page.keyboard.press("Enter");
      } else {
        await press(page.locator("#next"));
        row.updated=await page.evaluate(()=>[statusProbe.device(),statusProbe.extra.expanded]);
        await press(page.locator("#done"));
      }
      await page.waitForFunction(()=>!statusProbe.extra.expanded);
      await settle();
      row.finished=await state();
      // A tablet can switch from touch to a pointer and back without a
      // page reload. The menu and the panel must both forget the old input.
      if (model==="iPad"){
        row.pointer=await hold(mouse,320);
        row.pointerStart=await page.evaluate(()=>statusProbe.opening());
        row.pointerEnd=await escape();
        await press(button);
        await node.waitFor();
        await settle();
        row.touchAgain=await page.evaluate(()=>statusProbe.opening());
        row.touchEnd=await escape();
      }
    }
    if (touch) {
      if(engine==="chromium") await withTouch(page,async input=>{
        result.holds=[];
        for(const duration of [285,550]){
          result.holds.push(await hold(input,duration));
          if((await state()).open) await escape();
        }
        result.switches=[];
        for(const mode of [true,false]){
          await page.evaluate(mode=>statusProbe.extra.setPanel(mode),mode);
          await input.start(x,y);
          await page.evaluate(mode=>statusProbe.extra.setPanel(!mode),mode);
          await input.lift();
          await settle();
          result.switches.push(await state());
          if((await state()).open) await escape();
        }
        await page.evaluate(()=>{statusProbe.extra.setPanel(false);statusProbe.select("scanner")});
        await input.start(x,y);
        await page.waitForFunction(()=>statusProbe.extra.expanded);
        await settle();
        const scan=await page.getByRole("menuitem",{name:"Scan Document"}).boundingBox();
        await input.move(scan.x+scan.width/2,scan.y+scan.height/2);
        const preview=await page.locator("[data-gl-preview]").textContent();
        await input.lift();
        await settle();
        result.drag={preview,after:await state()};
        await page.evaluate(()=>statusProbe.select("tablet"));
        await input.start(x,y);
        await page.waitForFunction(()=>statusProbe.extra.expanded);
        await input.lift();
        await settle();
        const entry=page.getByRole("menuitem",{name:"Take Photo"});
        const box=await entry.boundingBox();
        await input.start(box.x+12,box.y+12);
        await page.evaluate(()=>{statusProbe.select("offline");statusProbe.select("tablet")});
        await input.lift();
        await settle();
        result.finger=await state();
        if(result.finger.open) await escape();
        await press(button);
        await settle();
        await press(entry);
        await settle();
        result.fresh=await state();
      });
      const times=[...new Set(Object.values(samples[model]).flatMap(row=>row.samples.map(s=>s[0])))].sort((a,b)=>a-b);
      for(const mode of ["menu","panel"]){
        await page.evaluate(panel=>statusProbe.extra.setPanel(panel),mode==="panel");
        result[mode].lift=await page.evaluate(lift,times);
        await settle();
      }
    } else {
      await page.evaluate(()=>statusProbe.extra.setPanel(false));
      result.replacement=await stale(page);
    }
    await page.evaluate(()=>statusProbe.destroy());
    assert.deepEqual(await page.pageErrors(),[]);
    return result;
  } finally {await page.close()}
}

async function capture(browser,api) {
  const page=await fixture(browser,"desktop",false,api);
  try{
    await page.evaluate(()=>statusProbe.extra.setPanel(true));
    await page.locator("#bar button").click();
    await page.waitForFunction(()=>document.querySelectorAll("#panel [data-gl-live]").length===2);
    const driver=await page.evaluate(()=>{
      const canvas=document.querySelector("#content canvas + canvas");
      if(window.backend==="WebGPU"){
        const {vendor,architecture,isFallbackAdapter}=canvas.getContext("webgpu").getConfiguration().device.adapterInfo;
        return {vendor,architecture,isFallbackAdapter};
      }
      const gl=canvas.getContext("webgl2");
      return gl.getParameter(gl.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL);
    });
    const panel=page.locator("#panel"),next=page.locator("#next");
    const result={api,driver,backend:await page.evaluate(()=>window.backend),panel:await page.evaluate(()=>statusProbe.panelState())};
    const shot=state=>panel.screenshot({path:join(faces,api+"-"+state+".png")});
    await shot("rest");
    await next.hover();
    await page.mouse.down();
    await page.waitForFunction(()=>Number(document.querySelector("#next span").style.getPropertyValue("--gl-pressure"))>.9);
    await shot("held");
    await page.mouse.up();
    await page.waitForFunction(()=>statusProbe.device()==="tablet" && !document.querySelector("#next span").style.length);
    await shot("released");
    await page.keyboard.press("Escape");
    await page.evaluate(()=>statusProbe.destroy());
    assert.deepEqual(await page.pageErrors(),[]);
    return result;
  } finally {await page.close()}
}

if (faces){
  await mkdir(faces);
  const browser=await launch("hardware");
  try {
    for(const api of ["webgpu","webgl"]) report.runs.push(await capture(browser,api));
  } finally {await browser.close()}
  await writeFile(join(faces,"faces.json"),JSON.stringify(report,null,2)+"\n");
} else {
  for (const engine of [chromium,firefox,webkit]) {
    const browser=await engine.launch();
    try {
      for(const [model,reduced] of [["desktop",false],["iPhone",false],["iPad",false],["iPhone",true]]) {
        console.error(engine.name(),model,reduced);
        report.runs.push(await run(browser,model,reduced));
      }
    } finally {await browser.close()}
  }
  console.log(JSON.stringify(report));
}
