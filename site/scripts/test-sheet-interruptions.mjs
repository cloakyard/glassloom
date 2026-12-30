// Exercise the shipped presentation against a real modal dialog. The
// optional directory accepts a previous package for before/after checks.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";
import {waitForPresentation} from "./presentation-ready.mjs";

const baseline=process.argv[3]==="--baseline";
const root=process.argv[2]?resolve(process.argv[2]):fileURLToPath(new URL("../../ports/web/",import.meta.url));
const {outputFiles}=await build({entryPoints:[join(root,"presentation.mjs")],
  bundle:true,write:false,format:"iife",globalName:"controls"});
const css=await readFile(join(root,"presentation.css"),"utf8");
const results=[];

// Route input through the browser's hit testing and native capture path.
// Repeat the catalog's two distances without trying to match its velocity.
async function catalog(page,viewport) {
  const sheet=page.locator("dialog"), grip=page.locator("#grip");
  const touch=page.context().browser().browserType()===chromium
    ? await page.context().newCDPSession(page) : null;
  async function drag(dy) {
    const box=await grip.boundingBox();
    const x=box.x+box.width/2, y=box.y+box.height/2;
    if (touch) {
      const send=(type,delta=0)=>touch.send("Input.dispatchTouchEvent",
        {type,touchPoints:type==="touchEnd"?[]:[{x,y:y+delta}]});
      await send("touchStart");
      await send("touchMove",dy/2);
      await send("touchMove",dy);
      await send("touchEnd");
    } else {
      await page.mouse.move(x,y);
      await page.mouse.down();
      await page.mouse.move(x,y+dy,{steps:3});
      await page.mouse.up();
    }
    await waitForPresentation(sheet);
    return (await grip.boundingBox()).y;
  }
  await waitForPresentation(sheet);
  const start=(await grip.boundingBox()).y;
  const commits=await page.evaluate(()=>window.state().changes.length);
  const returned=await drag(42), expanded=await drag(-.55*viewport.height);
  const state=await page.evaluate(()=>window.state());
  if (touch) await touch.detach();
  assert.ok(Math.abs(returned-start)<=2 && expanded<start-100);
  assert.equal(state.height,700);
  assert.deepEqual(state.changes.slice(commits),[700]);
  return {input:touch?"touch":"mouse",returnDelta:returned-start,expandedDelta:expanded-start};
}

async function run(page,viewport) {
  await page.setContent(`<!doctype html><style>${css}:root { color-scheme: light dark }</style>
    <button id="source">Review</button>
    <dialog class="gl-sheet gl-translucent"><div id="grip">Route overview</div>
      <button id="done">Done</button></dialog>`);
  await page.addScriptTag({content:outputFiles[0].text});
  const catches=await page.evaluate(()=>{
    const dialog=document.querySelector("dialog");
    const [grip,done]=dialog.children;
    const source=document.getElementById("source");
    const changes=[];
    const bind=pullLimit=>controls.mountPresentation(dialog,{initial:grip,grip,closeButton:done,
      detents:[280,460,700],pullLimit,onChange:h=>changes.push(h)});
    function hold() {
      const rect=grip.getBoundingClientRect();
      const x=rect.left+rect.width/2,y=rect.top+rect.height/2;
      if (document.elementFromPoint(x,y)!==grip) throw Error("Grip is outside the hit area");
      const send=(type,dy=0)=>grip.dispatchEvent(new PointerEvent("pointer"+type,{
        bubbles:true,cancelable:true,pointerType:"touch",isPrimary:true,pointerId:7,
        clientX:x,clientY:y+dy,buttons:type==="up"?0:1}));
      send("down");
      return send;
    }
    const top=()=>dialog.getBoundingClientRect().top;
    const catches=[];
    for (const pullLimit of [112,0]) {
      const sheet=bind(pullLimit);
      sheet.open(source);
      const [arrival]=dialog.getAnimations();
      if (arrival) {
        arrival.pause();
        arrival.currentTime=40;
        const before=top();
        const send=hold();
        const down=top();
        send("move",-8);
        const move=top();
        send("move",-48);
        const next=top();
        // Move inside the stops, then reverse through the original
        // pickup. The prior entry must not bypass the pull limit.
        send("move",-440);
        send("move",0);
        const reversed=top();
        send("cancel");
        if (dialog.getAnimations().length || changes.length || sheet.height!==280 ||
            grip.getAttribute("aria-valuenow")!=="280") throw Error("Interrupted entry changed detent");
        catches.push({pullLimit,down:down-before,first:move-before,second:next-before,reversed:reversed-top()});
      }
      sheet.destroy();
    }
    const sheet=bind(112);
    source.onclick=()=>sheet.open(source);
    sheet.open(source);
    for (const a of dialog.getAnimations()) a.finish();
    const start=top(), send=hold();
    // Count synchronous viewport queries during the drag only.
    const height=Object.getOwnPropertyDescriptor(VisualViewport.prototype,"height").get;
    let reads=0;
    Object.defineProperty(visualViewport,"height",{configurable:true,get(){
      reads++;
      return height.call(this);
    }});
    try {
      for (let dy=6;dy<=42;dy++) send("move",dy);
    } finally { delete visualViewport.height }
    const pull=top()-start;
    send("up",42);
    const [recoil]=dialog.getAnimations();
    if (recoil) {
      recoil.pause();
      recoil.currentTime=20;
      const before=top(), retry=hold();
      retry("move",-8);
      catches.push({recoil:top()-before});
      retry("up",-200);
    } else {
      hold()("up",-200);
    }
    if (sheet.height!==460 || changes.join()!=="460") throw Error("Lost large drag");
    window.state=()=>({height:sheet.height,changes:changes.slice(),
      rendered:dialog.getBoundingClientRect().height,
      value:Number(grip.getAttribute("aria-valuenow")),max:Number(grip.getAttribute("aria-valuemax"))});
    // A viewport getter can report its new size before the browser
    // dispatches resize. Let the outstanding release reach the grip first.
    window.releaseBeforeResize=dy=>{
      Object.defineProperty(visualViewport,"height",{configurable:true,value:380});
      let release;
      try {
        visualViewport.dispatchEvent(new Event("resize"));
        release=hold();
        if (dy) release("move",dy);
      } finally { delete visualViewport.height }
      release("up",dy);
      const released=window.state();
      visualViewport.dispatchEvent(new Event("resize"));
      return [released,window.state()];
    };
    return {pull,catches,reads};
  });
  await page.keyboard.press("End");
  const sample=async height=>{
    await page.setViewportSize({...viewport,height});
    await page.waitForFunction(h=>window.state().max===Math.min(700,h-16),height);
    return page.evaluate(()=>window.state());
  };
  const compact=await sample(380);
  await page.keyboard.press("ArrowUp");
  const restored=await sample(viewport.height);
  // Interrupt a live resize and release the stale contact after the
  // viewport has merged the upper stops. A fresh tap must also be inert.
  const grip=page.locator("#grip");
  const box=await grip.boundingBox();
  assert.ok(box.width>=44 && box.height>=44);
  await page.mouse.move(box.x+box.width/2,box.y+10);
  await page.mouse.down();
  await page.mouse.move(box.x+box.width/2,box.y+160);
  assert.equal(await page.evaluate(()=>window.state().value),restored.height-150);
  await sample(380);
  await page.mouse.up();
  await grip.tap();
  const tapped=await page.evaluate(()=>window.state().height);
  await page.keyboard.press("ArrowDown");
  const lower=await sample(viewport.height);
  const routed=await catalog(page,viewport);
  if (!baseline) {
    const expanded=await page.evaluate(()=>window.state());
    for (const dy of [0,60]) {
      const states=await page.evaluate(dy=>window.releaseBeforeResize(dy),dy);
      assert.deepEqual(states,[expanded,expanded],"Release before viewport resize, dy="+dy);
    }
  }
  await page.keyboard.press("Escape");
  assert.equal(await page.evaluate(()=>document.activeElement.id),"source");
  if (!baseline) {
    // A pending save finishes before the old pointer or Space lifts.
    // Only a fresh press may dismiss the sheet and return modal focus.
    await page.keyboard.press("Enter");
    await waitForPresentation(page.locator("dialog"));
    const done=page.locator("#done");
    const box=await done.boundingBox();
    const x=box.x+box.width/2, y=box.y+box.height/2;
    for (const action of ["disabled","busy","reopen","away"]) {
      if (action==="disabled") await done.evaluate(el=>el.disabled=true);
      await page.mouse.move(x,y);
      await page.mouse.down();
      if (action==="disabled") await done.evaluate(el=>el.disabled=false);
      if (action==="busy") await done.evaluate(el=>{
        el.parentElement.setAttribute("aria-disabled","true");
        el.parentElement.removeAttribute("aria-disabled");
      });
      if (action==="reopen") {
        await done.evaluate(el=>{el.closest("dialog").close();document.querySelector("#source").click()});
        await waitForPresentation(page.locator("dialog"));
      }
      if (action==="away") await page.mouse.move(x+100,y);
      await page.mouse.up();
      assert.ok(await done.isVisible(),action+" press dismissed the sheet");
    }
    await done.focus();
    await done.evaluate(el=>el.setAttribute("aria-disabled","true"));
    await page.keyboard.down("Space");
    await done.evaluate(el=>el.removeAttribute("aria-disabled"));
    await page.keyboard.up("Space");
    assert.ok(await done.isVisible(),"Disabled Space dismissed the sheet");
    if (viewport.width<700) await page.mouse.click(x,y);
    else await page.keyboard.press("Space");
    assert.equal(await page.evaluate(()=>document.activeElement.id),"source");
  }
  return {...catches,compact,restored,tapped,lower,routed};
}

for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    for (const viewport of [{width:402,height:874},{width:820,height:1180}]) {
      for (const colorScheme of ["light","dark"]) for (const reduced of [false,true]) {
        const page=await browser.newPage({viewport,hasTouch:true,deviceScaleFactor:2,
          reducedMotion:reduced?"reduce":"no-preference",colorScheme});
        const report=await run(page,viewport);
        results.push({engine:engine.name(),version:browser.version(),viewport,colorScheme,reduced,...report});
        await page.close();
        if (baseline) continue;
        assert.equal(report.catches.length,reduced?0:3);
        assert.equal(report.reads,0);
        assert.ok(Math.abs(report.pull-(reduced?0:31))<=1);
        for (const motion of report.catches) {
          if ("recoil" in motion) assert.ok(Math.abs(motion.recoil+8)<1);
          else {
            assert.ok(Math.abs(motion.down)<1);
            assert.ok(Math.abs(motion.first+8)<1);
            assert.ok(Math.abs(motion.second+48)<1);
            assert.ok(motion.reversed>=0 && motion.reversed<=motion.pullLimit);
          }
        }
        assert.deepEqual(report.compact,{height:700,changes:[460,700],rendered:364,value:364,max:364});
        assert.deepEqual(report.restored,{height:700,changes:[460,700],rendered:700,value:700,max:700});
        assert.equal(report.tapped,700);
        assert.deepEqual(report.lower,{height:280,changes:[460,700,280],rendered:280,value:280,max:700});
      }
    }
  } finally {await browser.close()}
}
console.log("[\n"+results.map(report=>"  "+JSON.stringify(report)).join(",\n")+"\n]");
