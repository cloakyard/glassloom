// Replay SwiftUI layout proposals in nested scrolling Web components. Every
// position comes from a delivered GeometryReader callback, never a poll.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium, firefox, webkit} from "playwright";
import {tabKey} from "./tab-key.mjs";

const [dir="ports/web"] = process.argv.slice(2).filter(x=>x!=="--baseline");
const baseline = process.argv.includes("--baseline");
const native = JSON.parse(await readFile(new URL("../../evidence/verification/adaptive-layout/swiftui.json",import.meta.url)));
const css = await readFile(join(dir,"layout.css"),"utf8");
const js = await readFile(join(dir,"adaptive.mjs"),"utf8");

async function mount({lang,text,css}) {
  const {mountViewThatFits,mountGeometryReader}=await import("/adaptive.mjs");
  document.documentElement.lang=lang;
  const rtl=lang==="ar", sign=rtl?-1:1;
  const outside=document.querySelector("main").attachShadow({mode:"open"});
  const style=`<style>section {position:relative; overflow:hidden; width:500px; height:300px}
    aside {width:700px; height:450px}
    #stage {position:absolute; width:400px; height:220px; left:${110+sign*18}px; top:100px}
    #slot {position:absolute; top:142px; left:260px; transform:translateX(-50%); height:56px}
    .row {display:flex; gap:8px}
    button {border:none;background:none;color:CanvasText;padding:0;min-width:88px;
      min-height:44px;font:15px system-ui;white-space:nowrap}
    .wide {min-width:180px}</style>`;
  outside.innerHTML=style+'<section><aside></aside><div id="stage"></div></section>';
  const parent=outside.querySelector("section");
  const stage=outside.getElementById("stage").attachShadow({mode:"open"});
  const back='<button data-fit-focus="back"></button>';
  const save='<button data-fit-focus="save"></button>';
  stage.innerHTML='<style>'+css+'</style>'+style+`
    <section style="width:400px;height:220px"><aside></aside>
    <div id="slot" dir="${rtl?"rtl":"ltr"}">
      <div><div class="row">${back}<button class="wide" data-fit-focus="save"></button></div></div>
      <div><div class="row">${back}${save}</div></div>
      <div>${save}</div>
    </div></section>`;
  const region=stage.querySelector("section"), slot=stage.getElementById("slot");
  const buttons=slot.querySelectorAll("button");
  const actions=[];
  for(const button of buttons) {
    button.textContent=text[button.className==="wide"?1:button.dataset.fitFocus==="save"?2:0];
    button.onclick=()=>actions.push(button.textContent);
  }
  const shifts=[];
  slot.style.width="300px";
  parent.scrollTo(60,60);
  region.scrollTo(60,60);
  const fit=mountViewThatFits(slot,{axis:"horizontal",onChange:(_,i)=>shifts.push(i)});
  const trace=[];
  const rect=({x,y,width,height})=>[x,y,width,height];
  const reader=mountGeometryReader(slot,(box,origin)=>{
    trace.push([rect(box.local),rect(box.relativeTo(origin)),rect(box.frame)]);
  },{relativeTo:region});
  const settle=()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(()=>done()))));
  window.replay={
    async visit({width,delta,outer,large}) {
      for(const button of buttons) button.style.fontSize=large?"30px":"15px";
      slot.style.width=width+"px";
      parent.scrollTo(60+sign*outer,60+outer);
      region.scrollTo(60+sign*delta,60+2*delta);
      await settle();
      return {frames:trace.at(-1), count:trace.length, focus:stage.activeElement?.dataset.fitFocus,
        chosen:shifts.at(-1), changes:shifts.length};
    },
    focus:()=>stage.activeElement?.dataset.fitFocus,
    activate:()=>actions.splice(0),
    async finish(phases) {
      // A transform alone does not generate a resize. Explicit refresh must
      // deliver the new viewport box exactly once and leave selection intact.
      const before=trace.length;
      const projected=[];
      for(const p of phases) {
        await new Promise(requestAnimationFrame);
        slot.style.transform=`translateX(-50%) translate(${8*sign*p}px, ${-8*p}px) scale(${1+p/2})`;
        reader.refresh();
        reader.refresh();
        const [,named,global]=trace.at(-1);
        projected.push([[0,0,slot.offsetWidth,slot.offsetHeight],named,global]);
      }
      reader.destroy();
      fit.destroy();
      parent.scrollTo(0,0);
      region.scrollTo(0,0);
      slot.style.width="70px";
      await settle();
      return {projected,shifts,extra:trace.length-before,
        restored:!slot.hasAttribute("data-gl-fit")&&!slot.querySelector("[inert]")};
    }
  };
}

async function hiddenSlots() {
  const {mountViewThatFits}=await import("/adaptive.mjs");
  const root=document.body.appendChild(document.createElement("div"));
  root.style.cssText="width:180px;height:44px";
  root.innerHTML=[160,200,90].map(w=>`<div><button style="width:${w}px">Save</button></div>`).join("");
  const [wide,medium,small]=root.children;
  wide.hidden=true;
  const shifts=[];
  const fit=mountViewThatFits(root,{axis:"horizontal",onChange:(_,i)=>shifts.push(i)});
  const stops=[];
  for(const toggle of [null,small.firstChild,medium,wide,small.firstChild]) {
    if(toggle) toggle.hidden=!toggle.hidden;
    await new Promise(requestAnimationFrame);
    await new Promise(requestAnimationFrame);
    stops.push([...root.children].flatMap((el,i)=>el.inert?[]:[i]));
  }
  fit.destroy();
  root.remove();
  return {shifts,stops};
}

async function fallback(kind) {
  const {mountViewThatFits}=await import("/adaptive.mjs");
  const div=document.body.appendChild(document.createElement("div"));
  div.style.cssText="height:50px;width:280px";
  div.innerHTML=`<div><button style="width:240px" data-fit-focus="save">Save changes</button></div>
    <div><div style="display:flex;width:124px">
      <div ${kind==="inert"?"inert":'style="visibility:hidden"'}><button data-fit-focus="save">Unavailable</button></div>
      <button>Next</button>
    </div></div>`;
  const fit=mountViewThatFits(div,{axis:"horizontal"});
  div.querySelector("button").focus();
  div.style.width="160px";
  fit.refresh();
  const result=document.activeElement===div.querySelector("button:last-child:not([data-fit-focus])");
  fit.destroy();
  div.remove();
  return result;
}

async function measureFocus() {
  // Count direct geometry requests in a separate long-menu case. No
  // instrumentation is installed on the native-comparison controls.
  const {mountViewThatFits}=await import("/adaptive.mjs");
  const root=document.body.appendChild(document.createElement("div"));
  root.style.cssText="height:50px;width:280px";
  root.innerHTML='<div><button style="width:240px" data-fit-focus="63">More</button></div>'+
    '<div><div style="width:140px;height:48px;overflow:auto"></div></div>';
  let measures=0;
  const list=root.lastElementChild.firstElementChild;
  for(let i=0;i<64;i++) {
    const button=list.appendChild(document.createElement("button"));
    button.dataset.fitFocus=String(i);
    button.textContent="Route "+i;
    const rects=button.getClientRects.bind(button);
    button.getClientRects=()=>{ measures++; return rects(); };
  }
  const fit=mountViewThatFits(root,{axis:"horizontal"});
  root.querySelector("button").focus();
  root.style.width="160px";
  fit.refresh();
  const focused=document.activeElement===list.lastElementChild;
  fit.destroy();
  root.remove();
  return {measures,focused};
}

async function slotTrace() {
  // Neither box is a descendant of its scroller in the light DOM.
  const {mountGeometryReader}=await import("/adaptive.mjs");
  function region() {
    const host=document.body.appendChild(document.createElement("div"));
    const item=host.appendChild(document.createElement("div"));
    item.style.height="160px";
    const root=host.attachShadow({mode:"open"});
    root.innerHTML='<div style="height:40px;overflow:hidden"><slot></slot></div>';
    return {host,item,port:root.firstElementChild};
  }
  const one=region(),two=region(), offsets=[];
  const reader=mountGeometryReader(one.item,(box,origin)=>{
    offsets.push(box.relativeTo(origin).y);
  },{relativeTo:two.item});
  // Let the initial ResizeObserver report finish before moving either box.
  for(let n=0;n<3;n++) await new Promise(requestAnimationFrame);
  for(const [port,y] of [[one.port,10],[two.port,20],[one.port,0],[two.port,0]]) {
    port.scrollTop=y;
    for(let n=0;n<3;n++) await new Promise(requestAnimationFrame);
  }
  reader.destroy();
  one.host.remove();
  two.host.remove();
  return offsets;
}

async function run(page,states,ax) {
  const {lang,dark,text}=states[0];
  await page.emulateMedia({colorScheme:dark?"dark":"light", reducedMotion:dark?"reduce":"no-preference"});
  await page.goto("https://adaptive.test/");
  const tab=await tabKey(page);
  await page.evaluate(mount,{lang,text,css});
  const main=page.locator("main");
  await page.locator("input").focus();
  await page.keyboard.press(tab);
  assert.equal(await page.evaluate(()=>replay.focus()),"back");
  await page.keyboard.press(tab);
  const observations=[];
  for(const state of states) {
    const result=await page.evaluate(s=>replay.visit(s),state);
    assert.equal(result.focus,"save");
    assert.deepEqual(state.items.map(x=>x.label),state.calls);
    assert.equal(await main.getByRole("button").count(),state.items.length);
    assert.equal(await main.locator("button:visible").count(),state.items.length);
    if(ax) {
      const {nodes}=await ax.send("Accessibility.getFullAXTree");
      const exposed=nodes.filter(node=>!node.ignored && node.role.value==="button");
      assert.deepEqual(exposed.map(node=>node.name.value),state.calls);
      assert(exposed.at(-1).properties.some(p=>p.name==="focused" && p.value.value));
    }
    let centerError=0;
    for (const {label,frame:[x,y,w,h],role} of state.items) {
      assert.equal(role,"AXButton");
      const button=main.getByRole("button",{name:label,exact:true});
      const b=await button.boundingBox();
      assert(b.width>=44 && b.height>=44);
      centerError=Math.max(centerError,Math.abs(x+w/2-b.x-b.width/2),Math.abs(y+h/2-b.y-b.height/2));
    }
    assert(centerError<=1,JSON.stringify({state,result,centerError}));
    const save=state.calls.at(-1);
    await page.keyboard.press("Enter");
    const button=main.getByRole("button",{name:save,exact:true});
    if(dark) await button.tap();
    else await button.click();
    assert.deepEqual(await page.evaluate(()=>replay.activate()),[save,save]);
    // WebKit on Mac can release keyboard focus after clicking a button.
    await button.focus();
    if(!baseline) assert.deepEqual(result.frames,state.frames);
    observations.push({...result,centerError,save});
  }
  const transforms=native.projections.filter(s=>s.dark===dark && s.lang===lang);
  const finish=await page.evaluate(p=>replay.finish(p),transforms.map(s=>s.phase));
  assert.deepEqual(finish.shifts,lang==="ar"?[0,1,2,1,0]:[0,1,2,1,0,1,0]);
  assert.equal(finish.extra,6);
  assert(finish.restored);
  assert.deepEqual(finish.projected,transforms.map(s=>s.frames));
  const inert=await page.evaluate(fallback,"inert"), hidden=await page.evaluate(fallback,"hidden");
  const reads=await page.evaluate(measureFocus);
  const offsets=await page.evaluate(slotTrace);
  assert(reads.focused);
  if(!baseline) {
    assert(inert&&hidden,JSON.stringify({inert,hidden}));
    assert.deepEqual(offsets,[-40,-50,-30,-20,-40]);
    assert.equal(reads.measures,1);
  }
  return {lang,dark,tab,nativeBrowserAX:!!ax,observations,finish,inert,hidden,reads,offsets};
}

assert.equal(native.states.length,84);
for(const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({viewport:{width:500,height:300},deviceScaleFactor:2,hasTouch:true});
    await page.route("https://adaptive.test/**",route=>route.request().url().endsWith(".mjs") ?
      route.fulfill({contentType:"application/javascript",body:js}) :
      route.fulfill({contentType:"text/html",body:`<!doctype html><meta charset=utf-8>
        <style>${css}</style><style>body{margin:0;color-scheme:light dark}input{position:absolute;top:272px}</style>
        <input aria-label="Before"><main></main>`}));
    const ax=engine===chromium?await page.context().newCDPSession(page):null;
    if (!baseline) {
      await page.goto("https://adaptive.test/");
      assert.deepEqual(await page.evaluate(hiddenSlots),{shifts:[2,1,-1,0],stops:[[2],[1],[],[0],[0]]});
    }
    for(let i=0;i<native.states.length;i+=14) {
      const result=await run(page,native.states.slice(i,i+14),ax);
      console.log(JSON.stringify({engine:engine.name(),version:browser.version(),...result}));
    }
  } finally {
    await browser.close();
  }
}
