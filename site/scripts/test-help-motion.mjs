// Replay the Calendar help gesture rhythm with real browser pointer and key events.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {join,resolve} from "node:path";
import {release} from "node:os";
import {chromium,firefox,webkit} from "playwright";
import {helpSize} from "./help-geometry.mjs";
import {withTouch} from "./inspect/contact.mjs";

const root=resolve(process.argv[2]);
const modules=(await readdir(root)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(modules.length,1);
const folder=join(root,modules[0]),files=new Set(await readdir(folder));
const report={module:modules[0],platform:process.platform,release:release(),runs:[]};
const html=`<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel=stylesheet href="/layout.css">
<style>:root{color-scheme:light dark}body{font:14px system-ui;margin:12px;text-align:right}
dialog{width:306px;height:222px;text-align:center}#done{min-width:60px;min-height:28px}
@media(any-pointer:coarse){#done{min-height:44px}}</style>
<button id="help">Help</button>
<dialog id="panel"><strong>Plan your visit</strong>
<p>Choose one arrival and any number of sessions. Faded dates are unavailable.</p>
<p>Move with arrows. Press Space to select. Page Up and Page Down change months.</p>
<button id="done">Done</button></dialog>`;

async function install() {
  const {mountHelpLink}=await import("/index.mjs");
  const opener=document.querySelector("#help"),dialog=document.querySelector("#panel");
  const done=document.querySelector("#done"),calls=[],pointers=[],loading=[];
  const now=()=>performance.now(),round=x=>+x.toFixed(3);
  const focus=()=>document.activeElement.id;
  const rect=node=>{
    const {left,top,width,height}=node.getBoundingClientRect();
    return [left,top,width,height].map(round);
  };
  let opened,first,exit;
  // Sample computed style once per animation frame. Never change animation time.
  let frames,handle;
  function sample() {
    const seen=[];
    const start=now();
    cancelAnimationFrame(handle);
    function tick() {
      const visible=dialog.getClientRects().length>0;
      seen.push([round(now()-start),visible?round(Number(getComputedStyle(dialog).opacity)):0]);
      if (dialog.getAnimations().length) handle=requestAnimationFrame(tick);
    }
    tick();
    frames=seen;
  }
  const animations=()=>dialog.getAnimations().map(a=>a.effect.getTiming().duration);
  function panel() {
    return {ms:round(now()-opened),box:rect(dialog),opacity:round(Number(getComputedStyle(dialog).opacity)),
      focus:focus(),touch:dialog.hasAttribute("data-gl-touch"),arrow:dialog.classList.contains("gl-anchored"),
      expanded:opener.getAttribute("aria-expanded"),animations:animations()};
  }
  function closed() {
    const b=done.getBoundingClientRect();
    const target=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2);
    return {open:dialog.open,focus:focus(),expanded:opener.getAttribute("aria-expanded"),
      visible:b.width>0,inert:dialog.inert,hittable:dialog.contains(target),
      opacity:b.width?round(Number(getComputedStyle(dialog).opacity)):0,animations:animations()};
  }
  const controller=mountHelpLink({opener,dialog,done,label:"Calendar help",
    onOpen(){calls.push("open")},
    onShow(){
      opened=now();
      first=panel();
      // The caller's initial focus is applied just after onShow.
      queueMicrotask(()=>{first.focus=focus()});
      sample();
    },
    onClose(reason){calls.push(reason);exit=closed();sample()}});
  const face=opener.firstElementChild;
  function press() {
    return {box:rect(opener),face:round(face.getBoundingClientRect().width),
      tint:getComputedStyle(face).backgroundColor,pressure:round(Number(face.style.getPropertyValue("--gl-pressure"))),
      open:dialog.open};
  }
  let hold;
  for (const name of ["pointerdown","pointerup","pointercancel"]) {
    opener.addEventListener(name,e=>{
      const start=now();
      pointers.push([e.type,e.pointerType,e.isTrusted,start]);
      if (name!=="pointerdown") return cancelAnimationFrame(hold);
      loading.length=0;
      function tick() {
        const {pressure,face}=press();
        loading.push([round(now()-start),pressure,face]);
        hold=requestAnimationFrame(tick);
      }
      hold=requestAnimationFrame(tick);
    });
  }
  window.probe={panel,press,first:()=>first,calls,pointers,controller,loading,
    age:()=>now()-opened,closed,frames:()=>frames,exit:()=>exit,
    resting:()=>!face.style.length&&!dialog.inert&&!dialog.getClientRects().length};
}

// A native modal uses viewport coordinates. An ancestor transform changes
// the containing block as soon as close() returns it to the page.
async function hostExit(page) {
  await page.evaluate(async()=>{
    const {mountHelpLink}=await import("/index.mjs");
    const dialog=document.querySelector("#panel"),host=document.createElement("div");
    dialog.replaceWith(host);
    host.append(dialog);
    let mode;
    const controller=mountHelpLink({opener:document.querySelector("#help"),dialog,
      done:document.querySelector("#done"),label:"Calendar help",
      onClose(reason){
        probe.returning={reason,box:probe.panel().box,...probe.closed()};
        if (mode!=="transformed") dialog.inert=true;
        if (mode==="destroyed") controller.destroy();
      }});
    probe.session=value=>{
      mode=value;
      probe.returning=null;
      host.style.transform=mode==="transformed"?"translate(70px,38px)":"none";
      controller.open();
      return probe.panel().box;
    };
  });
  const result={};
  for (const mode of ["transformed","locked","destroyed"]) {
    const before=await page.evaluate(value=>probe.session(value),mode);
    assert.deepEqual(before.slice(2),[306,222]);
    await page.keyboard.press("Escape");
    const exit=await page.evaluate(()=>probe.returning);
    assert.equal(exit.reason,"escape");
    assert(!exit.open && !exit.hittable && exit.focus==="help" && exit.expanded==="false");
    await page.waitForFunction(()=>!document.querySelector("#panel").getClientRects().length);
    const locked=await page.evaluate(()=>{
      const dialog=document.querySelector("#panel"),locked=dialog.inert;
      dialog.inert=false;
      return locked;
    });
    result[mode]={before,exit,locked};
  }
  return result;
}

async function run(browser,touch,reduced) {
  const engine=browser.browserType().name();
  const page=await browser.newPage({viewport:touch?{width:390,height:844}:{width:688,height:484},
    colorScheme:touch?"dark":"light",hasTouch:touch,reducedMotion:reduced?"reduce":"no-preference"});
  page.setDefaultTimeout(4000);
  try {
    await page.route("**/*",route=>{
      const url=new URL(route.request().url()),file=url.pathname.slice(1);
      if (url.origin!=="http://127.0.0.1") return route.abort();
      if (!file) return route.fulfill({contentType:"text/html",body:html});
      if (!files.has(file)) return route.abort();
      return route.fulfill({path:join(folder,file),contentType:file.endsWith(".css")?"text/css":"text/javascript"});
    });
    await page.goto("http://127.0.0.1/");
    await page.evaluate(install);
    const help=page.getByRole("button",{name:"Calendar help"}),done=page.getByRole("button",{name:"Done"});
    const size=touch?44:24;
    await helpSize(help,size);
    const press=()=>page.evaluate(()=>probe.press());
    const initial=await press();
    const [x,y]=[initial.box[0]+size/2,initial.box[1]+size/2];
    const result={engine,version:browser.version(),touch,reduced,initial};
    const tap=()=>touch?page.touchscreen.tap(x,y):page.mouse.click(x,y);
    const pause=ms=>page.evaluate(ms=>new Promise(resolve=>setTimeout(resolve,ms)),ms);
    const at=async ms=>{
      await page.waitForFunction(ms=>probe.age()>=ms,ms);
      return page.evaluate(()=>probe.panel());
    };
    const closed=async()=>{
      const {state,after,exit}=await page.evaluate(()=>{
        const state=probe.closed();
        document.querySelector("#done").focus();
        return {state,after:document.activeElement.id,exit:probe.exit()};
      });
      assert(!state.open && !state.hittable && state.expanded==="false");
      assert.equal(state.focus,"help");
      assert.equal(after,"help");
      return exit;
    };
    const escape=async()=>{await page.keyboard.press("Escape");return closed()};
    const settle=async()=>{
      await page.waitForFunction(()=>probe.resting());
      assert.deepEqual(await press(),initial);
    };
    async function hold({start,lift},input) {
      await start(x,y);
      await pause(230);
      const held=await press();
      assert.deepEqual(held.box,initial.box);
      assert(!held.open && held.pressure>.75 && held.tint!==initial.tint);
      if (input==="touch"&&!reduced) assert(held.face>size+12 && held.face<size+18);
      else assert.equal(held.face,size);
      await lift();
      const first=await page.evaluate(()=>probe.first());
      const sample=await at(90),rest=await at(520);
      const entry=await page.evaluate(()=>probe.frames());
      const returned=await escape();
      const [loading,down,up]=await page.evaluate(()=>[probe.loading,...probe.pointers.splice(0)]);
      assert.deepEqual([down.slice(0,3),up.slice(0,3)],[["pointerdown",input,true],["pointerup",input,true]]);
      await settle();
      const exit=await page.evaluate(()=>probe.frames());
      return {input,duration:Math.round(up[3]-down[3]),loading,held,first,sample,rest,returned,entry,exit};
    }
    result.mouse=await hold({start:async()=>{await page.mouse.move(x,y);await page.mouse.down()},
      lift:()=>page.mouse.up()},"mouse");
    if (touch && engine==="chromium")
      await withTouch(page,async input=>{result.finger=await hold(input,"touch")});

    // Escape cancels the pending Space activation before keyup.
    await page.keyboard.down("Space");
    await pause(230);
    result.space=await press();
    assert(result.space.pressure>.75 && !result.space.open);
    await page.keyboard.press("Escape");
    await page.keyboard.up("Space");
    await settle();
    await closed();

    // Interrupt the reveal, then reopen before its old deadline.
    await tap();
    const first=await page.evaluate(()=>probe.first());
    const sample=await at(90),returned=await escape();
    await tap();
    const next=await page.evaluate(()=>probe.first());
    const rest=await at(520);
    if (touch) await done.tap(); else await done.click();
    result.interrupt={first,sample,returned,next,rest,done:await closed()};
    await settle();
    await page.keyboard.down("Enter");
    await page.keyboard.down("Enter");
    await page.keyboard.up("Enter");
    result.keyboard=await at(90);
    result.keyExit=await escape();
    await settle();

    // A backdrop press releases focus and input immediately. A change to
    // Reduce Motion must remove even the last inert paint of the dialog.
    await tap();
    await at(120);
    if (touch) await page.touchscreen.tap(20,325);
    else await page.mouse.click(20,325);
    result.outside=await closed();
    if (!reduced) await page.emulateMedia({reducedMotion:"reduce"});
    await settle();
    if (!reduced) await page.emulateMedia({reducedMotion:"no-preference"});

    // Explicit dismissal and teardown leave no effect or temporary state.
    result.immediate=await page.evaluate(()=>{
      probe.controller.open();
      probe.controller.dismiss();
      return probe.closed();
    });
    await page.keyboard.press("Enter");
    await at(90);
    await escape();
    result.calls=await page.evaluate(()=>{
      probe.controller.destroy();
      if (!probe.resting() || probe.closed().animations.length) throw Error("Help effect survived teardown");
      return probe.calls;
    });
    const cycle=["open","escape"];
    assert.deepEqual(result.calls,[...cycle,...(result.finger?cycle:[]),...cycle,"open","done",
      ...cycle,"open","outside","open","action",...cycle]);
    if (!reduced) result.host=await hostExit(page);
    assert.deepEqual(await page.pageErrors(),[]);
    return result;
  } finally {await page.close()}
}

for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    for (const touch of [false,true]) for (const reduced of [false,true]) {
      try {
        const r=await run(browser,touch,reduced);
        console.error(r.engine,touch?"touch":"desktop",reduced?"reduced":"ordinary","passed");
        report.runs.push(r);
      } catch (cause) {throw Error(engine.name()+" "+JSON.stringify({touch,reduced}),{cause})}
    }
  } finally {await browser.close()}
}
console.log(JSON.stringify(report,null,2));
