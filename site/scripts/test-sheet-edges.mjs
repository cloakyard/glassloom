// Resolve compact sheet geometry and interrupted motion from live DOM frames.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

const folder=process.argv[2]?resolve(process.argv[2]):fileURLToPath(new URL("../../ports/web/",import.meta.url));
const {outputFiles}=await build({entryPoints:[join(folder,"presentation.mjs")],
  bundle:true,write:false,format:"iife",globalName:"controls"});
const css=await readFile(join(folder,"presentation.css"),"utf8");

function replay() {
  const dialog=document.querySelector("dialog"), grip=dialog.firstElementChild;
  const opener=document.querySelector("#opener"), close=dialog.lastElementChild;
  const changes=[];
  const mount=(options={})=>controls.mountPresentation(dialog,{grip,initial:grip,closeButton:close,
    detents:[302,460,812],onChange:v=>changes.push(v),...options});
  const open=sheet=>{
    sheet.open(opener);
    for (const animation of dialog.getAnimations()) animation.finish();
  };
  function sample(committed) {
    const rect=dialog.getBoundingClientRect(), css=getComputedStyle(dialog);
    if (document.activeElement!==grip || grip.getAttribute("role")!=="slider")
      throw Error("Lost accessible grip focus");
    const value=+grip.getAttribute("aria-valuenow");
    if (value!==Math.round(committed??rect.height) || value<+grip.getAttribute("aria-valuemin") ||
        value>+grip.getAttribute("aria-valuemax") || grip.getAttribute("aria-valuetext")!==value+" pixels")
      throw Error("Accessible grip value disagrees with sheet height");
    return [rect.x,rect.y,rect.width,rect.height,parseFloat(css.paddingBottom),
      parseFloat(css.borderBottomLeftRadius),value];
  }
  const key=key=>grip.dispatchEvent(new KeyboardEvent("keydown",{key,bubbles:true,cancelable:true}));
  function hold() {
    const {y}=grip.getBoundingClientRect();
    const send=(type,dy=0)=>grip.dispatchEvent(new PointerEvent("pointer"+type,{
      bubbles:true,cancelable:true,pointerType:"touch",isPrimary:true,pointerId:7,
      clientX:201,clientY:y+20+dy,buttons:type==="up"?0:1}));
    send("down");
    return send;
  }
  const states={};
  const keyboard=new EventTarget();
  Object.defineProperty(navigator,"virtualKeyboard",{configurable:true,value:keyboard});
  const overlay=top=>{
    keyboard.boundingRect=new DOMRect(0,top,innerWidth,innerHeight-top);
    keyboard.dispatchEvent(new Event("geometrychange"));
  };
  const sheet=mount({expandToEdges:true});
  open(sheet);
  states.small=sample();
  key("ArrowUp");
  states.middle=sample();
  const up=hold();
  up("move",-172);
  states.half=sample();
  up("move",-344);
  states.top=sample();
  up("move",-172);
  states.reverse=sample();
  up("cancel");
  states.cancelled=sample();
  const jump=(a,b)=>Math.max(...a.slice(0,-1).map((value,i)=>Math.abs(value-b[i])));
  function settle(dy,expected) {
    const next=hold();
    next("move",dy);
    const before=sample();
    next("up",dy);
    const [snap]=dialog.getAnimations();
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      if (snap) throw Error("Unexpected motion on release");
      return;
    }
    if (!snap) throw Error("Missing detent motion");
    snap.pause();
    snap.currentTime=0;
    // The accessible value commits on lift. The box starts at the held
    // shape and keeps equal side and bottom insets through the morph.
    states.snapJump=Math.max(states.snapJump??0,jump(sample(expected),before));
    const {duration}=snap.effect.getTiming();
    for (let t=0;t<duration;t+=1000/120) {
      snap.currentTime=t;
      const [x,y,,height]=sample(expected);
      if (Math.abs(innerHeight-y-height-x)>.1) throw Error("Sheet detached during snap");
    }
    snap.currentTime=40;
    const live=sample(expected);
    const second=hold();
    states.pickup=Math.max(states.pickup??0,jump(sample(),live));
    second("move",12);
    states.followError=Math.max(states.followError??0,Math.abs(sample()[1]-live[1]-12));
    second("cancel");
  }
  settle(-128,460);
  settle(-264,812);
  states.committed=sample();
  const stale=hold();
  stale("move",172);
  key("Escape");
  stale("up",172);
  states.escape=sample();
  // With an overlay the layout viewport can stay full height. A second
  // notification for the same keyboard must not subtract its height twice.
  dialog.style.setProperty("--gl-sheet-safe-top","62px");
  overlay(478);
  states.overlay=sample();
  Object.defineProperty(visualViewport,"height",{configurable:true,value:478});
  visualViewport.dispatchEvent(new Event("resize"));
  states.both=sample();
  overlay(innerHeight);
  states.uncovered=sample();
  dialog.style.removeProperty("--gl-sheet-safe-top");
  // Simulate a keyboard shrinking only the visual viewport, then a
  // release before the resize notification on return to full size.
  Object.defineProperty(visualViewport,"height",{configurable:true,value:380});
  visualViewport.dispatchEvent(new Event("resize"));
  states.keyboard=sample();
  Object.defineProperty(visualViewport,"offsetTop",{configurable:true,value:96});
  visualViewport.dispatchEvent(new Event("scroll"));
  states.pan=sample();
  delete visualViewport.offsetTop;
  visualViewport.dispatchEvent(new Event("scroll"));
  const late=hold();
  late("move",48);
  delete visualViewport.height;
  late("up",48);
  states.earlyRelease=sample();
  visualViewport.dispatchEvent(new Event("resize"));
  states.restored=sample();
  if (dialog.style.getPropertyValue("--gl-sheet-keyboard-bottom"))
    throw Error("Keyboard inset survived dismissal");
  key("ArrowDown");
  states.lower=sample();
  sheet.destroy();
  if (document.activeElement!==opener || dialog.style.getPropertyValue("--gl-sheet-expansion"))
    throw Error("Destroy left sheet state behind");
  states.changes=changes.splice(0);
  for (const [name,options] of [
    ["default",{}],
    ["nearby",{expandToEdges:true,detents:[804,812]}],
    ["custom",{expandToEdges:true,margin:14}]
  ]) {
    const control=mount(options);
    open(control);
    key("End");
    states[name]=sample();
    control.destroy();
  }
  changes.length=0;
  const live=mount({expandToEdges:true});
  open(live);
  window.inspectSheet=()=>({box:sample(),changes:changes.slice()});
  window.openSheet=()=>open(live);
  window.overlay=overlay;
  return states;
}

const results=[];
for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    for (const reducedMotion of ["no-preference","reduce"]) {
      const page=await browser.newPage({hasTouch:true,reducedMotion,viewport:{width:402,height:874},deviceScaleFactor:3});
      await page.setContent(`<!doctype html><style>${css}</style><button id="opener">Review</button>
        <dialog class="gl-sheet" style="--gl-sheet-safe-bottom:34px" aria-label="Review">
          <div aria-label="Height"></div><button>Close</button></dialog>`);
      await page.addScriptTag({content:outputFiles[0].text});
      const states=await page.evaluate(replay);
      const middle=[8,406,386,460,26,54,460], expanded=[0,62,402,812,34,0,812];
      assert.deepEqual(states.small,[8,564,386,302,26,54,302]);
      for (const name of ["middle","cancelled","lower"]) assert.deepEqual(states[name],middle,name);
      for (const name of ["half","reverse"]) assert.deepEqual(states[name],[4,234,394,636,30,27,636],name);
      for (const name of ["top","committed","escape","earlyRelease","restored","custom"])
        assert.deepEqual(states[name],expanded,name);
      for (const name of ["default","nearby"]) assert.deepEqual(states[name],[8,54,386,812,26,54,812],name);
      assert.deepEqual(states.keyboard,[8,8,386,364,26,54,364]);
      assert.deepEqual(states.pan,[8,104,386,364,26,54,364]);
      for (const name of ["overlay","both","uncovered"])
        assert.deepEqual(states[name],[8,62,386,408,26,54,408],name);
      assert.deepEqual(states.changes,[460,812,460]);
      if (reducedMotion==="reduce") assert.equal(states.snapJump,undefined);
      else {
        assert(states.snapJump<.1 && states.pickup<.1,JSON.stringify(states));
        assert(states.followError<.2,JSON.stringify(states));
      }
      await page.keyboard.press("End");
      const resized=async (width,height,visible)=>{
        // Layout and the visual viewport can move before resize is
        // delivered. Read both geometry and ARIA only after the handler.
        await page.evaluate(()=>{window.resized=false;
          addEventListener("resize",()=>window.resized=true,{once:true})});
        await page.setViewportSize({width,height});
        await page.waitForFunction(value=>window.resized &&
          +document.querySelector('[role=slider]').getAttribute("aria-valuenow")===value,visible);
        const {box,changes}=await page.evaluate(()=>window.inspectSheet());
        assert.deepEqual(changes,[812]);
        return box;
      };
      await page.mouse.move(201,80);
      await page.mouse.down();
      await page.mouse.move(201,252);
      assert.deepEqual((await page.evaluate(()=>window.inspectSheet())).box,states.half);
      states.short=await resized(402,380,364);
      assert.deepEqual(states.short,[8,8,386,364,26,54,364]);
      await page.mouse.up(); // A late release must not commit the old preview.
      states.returned=await resized(402,874,812);
      assert.deepEqual(states.returned,expanded);
      // Crossing the compact breakpoint while dragging must also roll
      // back the preview, even when all three detents still fit.
      await page.mouse.move(201,80);
      await page.mouse.down();
      await page.mouse.move(201,252);
      assert.deepEqual((await page.evaluate(()=>window.inspectSheet())).box,states.half);
      states.wide=await resized(820,874,812);
      assert.deepEqual(states.wide,[120,42,580,812,0,32,812]);
      await page.mouse.up();
      states.compact=await resized(402,874,812);
      assert.deepEqual(states.compact,expanded);
      // Observe a browser-routed tap through touchend. A compatibility
      // click could otherwise reach the sheet behind a moving grip.
      await page.evaluate(()=>{
        window.contact={ends:[],clicks:0};
        document.addEventListener("touchend",e=>window.contact.ends.push(e.defaultPrevented));
        document.addEventListener("click",()=>window.contact.clicks++,true);
      });
      await page.getByRole("slider").tap();
      states.contact=await page.evaluate(()=>window.contact);
      assert.deepEqual(states.contact,{ends:[true],clicks:0});
      assert.deepEqual(await page.evaluate(()=>window.inspectSheet()),{box:expanded,changes:[812]});
      await page.keyboard.press("Escape");
      assert.equal(await page.evaluate(()=>document.activeElement.id),"opener");
      // Move the keyboard between touch down and the compatibility click.
      // The lower edge should rise without moving Close off the finger.
      await page.evaluate(()=>window.openSheet());
      await page.keyboard.press("End");
      await page.evaluate(()=>{
        const dialog=document.querySelector("dialog"),close=dialog.lastElementChild;
        dialog.style.setProperty("--gl-sheet-safe-top","62px");
        window.overlay(620);
        close.addEventListener("pointerdown",event=>{
          window.overlay(478);
          const {top,bottom}=dialog.getBoundingClientRect();
          window.contact.after=[event.pointerType,top,bottom,document.elementFromPoint(event.clientX,event.clientY)===close];
        },{once:true});
      });
      await page.getByRole("button",{name:"Close"}).tap();
      assert.deepEqual(await page.evaluate(()=>window.contact.after),["touch",62,470,true]);
      assert.equal(await page.evaluate(()=>document.activeElement.id),"opener");
      assert.deepEqual(await page.pageErrors(),[]);
      results.push({engine:engine.name(),version:browser.version(),reducedMotion,states});
      await page.close();
    }
  } finally { await browser.close() }
}
console.log(JSON.stringify(results,null,2));
