// Run against a versioned Web package. --baseline records earlier failures.
import assert from "node:assert/strict";
import {basename,join,resolve} from "node:path";
import {readFile} from "node:fs/promises";
import {isDeepStrictEqual} from "node:util";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";
import {withTouch} from "./inspect/contact.mjs";

const folder = resolve(process.argv[2]);
const baseline = process.argv.includes("--baseline");
const css = await readFile(join(folder,"presentation.css"),"utf8");
const {outputFiles} = await build({entryPoints:[join(folder,"swipe.mjs")],
  bundle:true,write:false,format:"iife",globalName:"swipe"});
const failures = [];

async function exercise(page,engine,dir,input) {
  const reverse = dir==="rtl";
  await page.setContent(`<!doctype html><html dir="${dir}"><meta name="viewport" content="width=device-width,initial-scale=1">
    <style>${css} :root{color-scheme:light dark} body{margin:16px} .gl-swipe{margin-top:40px}
    #face{width:100%;height:82px;border:0}</style>
    <input id="before"><div class="gl-swipe"><button id="face">Message</button></div><input id="after"></html>`);
  await page.addScriptTag({content:outputFiles[0].text});
  const [x,y] = await page.evaluate(async()=>{
    const face = document.querySelector("#face");
    const calls = [], contacts = [];
    const row = swipe.mountSwipeActions(face.parentElement,{button:face,actionWidth:70.375,
      leading:[{label:"Pin",color:"#0765bc",run:()=>calls.push("pin")}],
      activate:()=>calls.push("read"),trailing:[{label:"Later",color:"#0765bc",run:()=>calls.push("later")}]});
    face.addEventListener("pointerdown",e=>{if (e.isTrusted) contacts.push(e.pointerType);});
    window.study = {face,row,calls,contacts};
    // The new page can receive a press before its first layout settles.
    // A resize during contact intentionally cancels the row's activation.
    await document.fonts.ready;
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    const box = face.getBoundingClientRect();
    return [box.x+box.width/2,box.y+box.height/2];
  });
  const observations = [], misses = [];
  async function check(stage,want,ring,open=false) {
    const state = await page.evaluate(()=>{
      const {face,row} = study, active = document.activeElement;
      const style = getComputedStyle(active);
      return {focus:active.id || active.closest(".gl-swipe-actions") && "action" || active.localName,
        ring:style.outlineStyle!=="none" && parseFloat(style.outlineWidth)>0,
        focusVisible:active.matches(":focus-visible"),source:face.dataset.glFocus ?? null,open:row.open,
        expanded:face.getAttribute("aria-expanded")};
    });
    if (state.focus!==want || state.ring!==ring || state.open!==open || state.expanded!==String(open) ||
        (want==="action" && state.source!==null))
      misses.push(stage);
    observations.push({stage,...state});
  }
  const drag = input==="swipe" || input==="pen" || input==="mouse-drag";
  const end = x+(reverse ? 90 : -90);
  if (input==="swipe") {
    await withTouch(page,async touch=>{
      await touch.start(x,y);
      await check("held","face",false);
      await touch.move(end,y);
      await touch.lift();
    });
  } else if (input==="pen") {
    const session = await page.context().newCDPSession(page);
    try {
      const dispatch = (type,x,buttons)=>session.send("Input.dispatchMouseEvent",
        {type,x,y,pointerType:"pen",button:"left",buttons,clickCount:1});
      await dispatch("mousePressed",x,1);
      await check("held","face",false);
      await dispatch("mouseMoved",end,1);
      await dispatch("mouseReleased",end,0);
    } finally {await session.detach();}
  } else if (input==="mouse-drag") {
    await page.mouse.move(x,y);
    await page.mouse.down();
    await check("held","face",false);
    await page.mouse.move(end,y,{steps:3});
    await page.mouse.up();
  } else if (input==="touch") await page.touchscreen.tap(x,y);
  else await page.mouse.click(x,y);
  await page.evaluate(async()=>{await Promise.all(document.getAnimations().map(a=>a.finished.catch(()=>{})))});
  await check("released","face",false,drag);
  // A touchend can precede its compatibility click. Finish that one
  // activation before revealing a tray that would change what a click does.
  if (input==="touch") await page.waitForFunction(()=>study.calls.length>0,null,{timeout:3000})
    .catch(error=>{throw new Error(engine+" "+dir+" touch did not activate the row",{cause:error});});
  assert.deepEqual(await page.evaluate(()=>study.calls),drag?[]:["read"],engine+" "+dir+" "+input+" first release");
  const open = reverse ? "ArrowLeft" : "ArrowRight";
  await page.keyboard.press(drag ? "Escape" : open);
  await check("keyboard-after-pointer","face",true,!drag);
  if (!drag) await page.keyboard.press("Escape");

  // Tab order can be restricted to text inputs on macOS. Option+Tab
  // traverses all buttons on those hosts.
  const enter = async key=>{
    await page.focus("#before");
    await page.keyboard.press(key);
    return page.evaluate(()=>document.activeElement===study.face);
  };
  const tab = await enter("Tab") ? "Tab" : "Alt+Tab";
  if (tab!=="Tab") await enter(tab);
  await check("tab-in","face",true);
  await page.keyboard.press(open);
  await check("reveal","face",true,true);
  await page.keyboard.press(tab);
  await check("tab-action","action",true,true);
  await page.keyboard.press("Escape");
  await check("escape-return","face",true);
  // The first keydown runs the command. Further keydowns before keyup
  // now reach the primary button, which must not activate in turn.
  const holdReturn = async()=>{
    for (let i=0; i<3; i++) await page.keyboard.down("Enter");
    await page.keyboard.up("Enter");
  };
  await page.keyboard.press(open);
  await page.keyboard.press(tab);
  await holdReturn();
  await check("command-return","face",true);

  // Acting on an exposed command should restore focus without reusing
  // the keyboard ring from the contact that opened it.
  await page.keyboard.press(open);
  const action = page.locator(".gl-swipe-actions button");
  if (input==="touch" || input==="swipe") await action.tap();
  else await action.click();
  await check("pointer-command-return","face",false);
  await page.keyboard.press(open);
  await holdReturn();
  await check("primary-return","face",true);

  // A new direct press on a keyboard-focused row must hide its old ring.
  await page.touchscreen.tap(x,y);
  await check("retap","face",false);
  await page.keyboard.press(open);
  await check("arrow-after-retap","face",true,true);
  const tray = page.locator(".gl-swipe");
  assert.equal(await tray.ariaSnapshot(),'- button "Message" [expanded]\n- button "Later"');
  await page.keyboard.press(tab);
  await page.evaluate(()=>study.row.reveal("trailing"));
  await check("keep-action","action",true,true);
  await page.evaluate(()=>study.row.reveal("leading"));
  await check("replace-action","face",true,true);
  assert.equal(await tray.ariaSnapshot(),'- button "Message" [expanded]\n- button "Pin"');
  await page.focus("#face");
  await page.keyboard.press(tab);
  await page.evaluate(()=>study.row.close());
  await check("host-close","face",true);
  assert.equal(await tray.ariaSnapshot(),'- button "Message"');
  await page.focus("#face");
  await page.evaluate(()=>study.face.parentElement.setAttribute("aria-disabled","true"));
  await page.keyboard.press(open);
  await check("disabled-arrow","face",true);
  await page.evaluate(()=>study.row.reveal("trailing"));
  await check("disabled-api","face",true);
  await page.evaluate(()=>study.face.parentElement.removeAttribute("aria-disabled"));
  await page.evaluate(()=>study.row.close());
  // Re-enabling a tray command or its row before lift must not revive a
  // press. Keep each gesture browser-routed, including the delayed click.
  const holds = input==="mouse" ? ["mouse","Space"] : input==="swipe" ? ["touch"] : [];
  for (const kind of holds) {
    for (const owner of ["command","face","row"]) for (const attr of ["aria-disabled","hidden","inert"]) {
      await page.evaluate(()=>study.row.reveal("trailing"));
      await action.focus();
      const box=await action.boundingBox();
      const point=[box.x+box.width/2,box.y+box.height/2];
      const suspend=()=>action.evaluate((el,{owner,attr})=>{
        const target=owner==="row" ? study.face.parentElement : owner==="face" ? study.face : el;
        target.setAttribute(attr,"true");
        target.removeAttribute(attr);
      },{owner,attr});
      if (kind==="touch") await withTouch(page,async touch=>{
        await touch.start(...point);
        await suspend();
        await touch.lift();
      });
      else if (kind==="mouse") {
        await page.mouse.move(...point);
        await page.mouse.down();
        await suspend();
        await page.mouse.up();
      } else {
        await page.keyboard.down(kind);
        await suspend();
        await page.keyboard.up(kind);
      }
      if (!await page.evaluate(()=>study.row.open)) misses.push([kind,owner,attr].join("-"));
    }
    // A fresh press on the same command must still work exactly once.
    await page.evaluate(()=>study.row.reveal("trailing"));
    if (kind==="Space") {
      await action.focus();
      await page.keyboard.press(kind);
    } else if (kind==="touch") await action.tap();
    else await action.click();
    await page.waitForFunction(()=>!study.row.open);
  }
  await page.focus("#face");
  await page.keyboard.press(open);
  await page.keyboard.press(tab);
  await check("action-before-destroy","action",true,true);
  await page.evaluate(()=>study.row.destroy());
  if (!await page.evaluate(()=>document.activeElement===study.face)) misses.push("destroy-return");
  await page.keyboard.press(open);
  const {contacts,calls,clean} = await page.evaluate(()=>{
    const {face,contacts,calls} = study;
    return {contacts,calls,clean:!face.hasAttribute("data-gl-focus") && !face.hasAttribute("aria-expanded") &&
      !face.style.transform && !document.querySelector(".gl-swipe-actions")};
  });
  const pointer = input==="swipe" ? "touch" : input==="mouse-drag" ? "mouse" : input;
  assert.deepEqual(contacts,[pointer,"touch"]);
  const expected = drag ? ["later","later","later","read"] : ["read","later","later","later","read"];
  for (const kind of holds) expected.push("later");
  if (!isDeepStrictEqual(calls,expected)) misses.push("command-sequence");
  assert(clean,"Destroy must remove the focus listener, marker, tray and transform");
  if (misses.length) failures.push({engine,dir,input,misses});
  return {dir,input,tab,contacts,calls,clean,observations,misses};
}

for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const inputs = ["touch","mouse","mouse-drag"];
    if (engine===chromium) inputs.push("swipe","pen");
    for (const dir of ["ltr","rtl"]) for (const input of inputs) {
      const page = await browser.newPage({hasTouch:true,deviceScaleFactor:2,viewport:{width:390,height:520},
        colorScheme:dir==="ltr" ? "light" : "dark"});
      const errors = [];
      page.on("pageerror",error=>errors.push(error.message));
      const result = await exercise(page,engine.name(),dir,input);
      assert.deepEqual(errors,[]);
      console.log(JSON.stringify({module:basename(folder),engine:engine.name(),version:browser.version(),...result}));
      await page.close();
    }
  } finally {await browser.close();}
}
if (!baseline) assert.deepEqual(failures,[]);
