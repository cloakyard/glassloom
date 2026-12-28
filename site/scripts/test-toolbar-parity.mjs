// Replay the native Place Library join, outward drag and return on the built showcase.
import assert from "node:assert/strict";
import {mkdir, readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium, firefox, webkit} from "playwright";
import {tabKey} from "./tab-key.mjs";
import {quiet, withTouch} from "./inspect/contact.mjs";

const reference = JSON.parse(await readFile(new URL(
  "../../evidence/interaction/library-toolbar-capsule/hit/results.json", import.meta.url)));
const url = new URL("/showcase/library/", process.env.SITE_URL || "http://localhost:4321");
const baseline = process.argv.includes("--baseline");
const frames = process.env.TOOLBAR_FRAMES;
if (frames) await mkdir(frames,{recursive:true});

async function replay(browser, colorScheme) {
  const page = await browser.newPage({viewport:{width:1200,height:960},hasTouch:true,
    deviceScaleFactor:2,colorScheme,reducedMotion:"no-preference"});
  page.setDefaultTimeout(8000);
  const errors = [];
  page.on("pageerror",e=>errors.push(e.message));
  const group = page.getByRole("group",{name:"Place navigation"});
  const next = group.getByRole("button",{name:"Next",exact:true});
  const previous = group.getByRole("button",{name:"Previous"});
  const title = () => page.locator(".library [data-title]").textContent();
  const choose = async name => {
    await page.getByRole("option",{name,exact:true}).click();
    assert.equal(await title(),name);
    await group.scrollIntoViewIfNeeded();
  };
  const geometry = () => group.getByRole("button").evaluateAll(buttons=>buttons.map(button=>{
    const b = button.getBoundingClientRect();
    return [button.getAttribute("aria-label"),b.width,b.height,b.x,b.y];
  }));
  const face = () => next.evaluate(button=>{
    const span = button.querySelector("span");
    const box = button.getBoundingClientRect();
    const width = (span ?? button).getBoundingClientRect().width;
    return {width:Math.round(width*100)/100,hit:box.width,
      pressure:Number(span?.style.getPropertyValue("--gl-pressure") || 0)};
  });
  const sample = (held,target=held?47:44) => quiet(page,face,row=>baseline ||
    row.pressure===Number(held) && row.width===target);
  try {
    await page.goto(url.href);
    await group.waitFor();
    await page.waitForFunction(()=>!document.querySelector("[data-renderer]").textContent.startsWith("Checking"));
    const mode = await page.locator(".library [data-renderer]").textContent();
    await choose("Lagoon");
    const initial = await geometry();
    assert.deepEqual(initial.map(row=>row.slice(0,3)),[
      ["Previous",44,44],["Next",44,44],["Place actions",44,44]]);
    async function cross(controls,center) {
      const actions = [];
      for (const offset of reference.offsets_from_midpoint_pt) {
        await choose("Lagoon");
        assert.deepEqual(await geometry(),controls);
        await page.mouse.click(center+offset,controls[1][4]+22);
        const action = {Lake:"Previous",Lagoon:"No action",Larch:"Next"}[await title()];
        assert(action);
        actions.push(action);
      }
      return actions;
    }
    // Address the middle CSS pixel of the join, then probe both edges.
    const seam = Math.floor((initial[0][3]+44+initial[1][3])/2);
    const y = initial[1][4]+22;
    const hits = await cross(initial,seam);
    if(!baseline) assert.deepEqual(hits,reference.themes[colorScheme].swiftui);
    await choose("Lake");
    const x = initial[1][3]+22;
    const down = async()=>{await page.mouse.move(x,y); await page.mouse.down()};
    const out = ()=>page.mouse.move(x,y+60);
    async function capture(phase) {
      if (!frames || browser.browserType()!==chromium) return;
      await page.screenshot({path:join(frames,colorScheme+"-"+phase+".png"),
        clip:{x:x-92,y:y-40,width:186,height:80}});
    }
    const drag = {};
    drag.rest = await sample(false);
    await capture("idle");
    await down();
    drag.press = await sample(true);
    await capture("held");
    await page.mouse.move(x+8,y);
    drag.inside = await sample(true);
    await out();
    drag.outside = await sample(false);
    await page.mouse.up();
    drag.cancelled = await title();
    assert.equal(drag.cancelled,"Lake");
    await down();
    await out();
    await page.mouse.move(x,y);
    drag.returned = await sample(true);
    await page.mouse.up();
    drag.committed = await title();
    assert.equal(drag.committed,"Lagoon");
    drag.release = await sample(false);
    assert.deepEqual(await geometry(),initial);
    const tab = await tabKey(page);
    await previous.focus();
    await page.keyboard.press(tab);
    assert(await next.evaluate(b=>b===document.activeElement && b.matches(":focus-visible") &&
      parseFloat(getComputedStyle(b).outlineWidth)>=2));
    await page.keyboard.down("Space");
    const keyboard = await sample(true);
    await page.keyboard.up("Space");
    assert.equal(await title(),"Larch");
    await sample(false);
    if(!baseline) {
      for(const row of [drag.press,drag.inside,drag.returned,keyboard])
        assert.deepEqual(row,{width:47,hit:44,pressure:1});
      for(const row of [drag.rest,drag.outside,drag.release])
        assert.deepEqual(row,{width:44,hit:44,pressure:0});
    }
    // Use the measured midpoint, including fractional button placement.
    // The 1180px layout used to send +2 to Next in Chromium and WebKit.
    await page.setViewportSize({width:1180,height:960});
    await choose("Lagoon");
    const shifted = await geometry();
    const fractional = await cross(shifted,(shifted[0][3]+44+shifted[1][3])/2);
    const joins = {};
    if (!baseline) {
      assert.deepEqual(fractional,reference.themes[colorScheme].swiftui);
      const more = group.getByRole("button",{name:"Place actions"});
      // Probe the last inactive and first active pixel at both joins. Include
      // the split view breakpoint, fractional gutters and the page width cap.
      for (const width of [320,375,390,610,704,705,780,800,820,1024,1281,1440]) {
        await page.setViewportSize({width,height:1180});
        await choose("Lagoon");
        const items = await geometry();
        const outcomes = [];
        for (const index of [0,1]) {
          const [,w,h,left,top] = items[index];
          const right = items[index+1][3];
          assert.equal(right-left-w,5);
          const center = (left+w+right)/2;
          for (const offset of [-3,-2,2,3]) {
            await page.mouse.click(center+offset,top+h/2);
            const menu = await more.getAttribute("aria-expanded")==="true";
            const selection = await title();
            const action = menu ? "Place actions" : {Lake:"Previous",Lagoon:"No action",Larch:"Next"}[selection];
            if (menu) {
              assert.equal(selection,"Lagoon");
              await page.keyboard.press("Escape");
            }
            const expected = Math.abs(offset)===2 ? "No action" : items[index+Number(offset>0)][0];
            assert.equal(action,expected,JSON.stringify({width,index,offset,center,action,expected}));
            outcomes.push(action);
            if (selection!=="Lagoon") await choose("Lagoon");
          }
        }
        joins[width] = outcomes;
      }
    }
    const touch = {};
    for(const width of [820,390]) {
      const reduced = width===390;
      await page.setViewportSize({width,height:width===390?844:1180});
      await page.emulateMedia({reducedMotion:reduced?"reduce":"no-preference"});
      await choose("Lake");
      const items = await geometry();
      assert(items.every(([,w,h,left])=>w===44 && h===44 && left>=0 && left+w<=width));
      const record = touch[width] = {targets:items.map(row=>row.slice(1,3))};
      if(browser.browserType()===chromium) {
        await withTouch(page,async({start,cancel})=>{
          await start(items[1][3]+22,items[1][4]+22);
          record.hold = await sample(true,reduced?44:60);
          await cancel();
          record.cancel = await sample(false);
          assert.equal(await title(),"Lake");
          if (!baseline) {
            assert.deepEqual(record.hold,{width:reduced?44:60,hit:44,pressure:1});
            assert.deepEqual(record.cancel,{width:44,hit:44,pressure:0});
          }
        });
      }
      await next.tap();
      record.tap = await title();
      assert.equal(record.tap,"Lagoon");
      await sample(false);
    }
    assert.deepEqual(errors,[]);
    return {mode,hits,fractional,joins,drag,keyboard,touch};
  } finally {await page.close()}
}

const results = {};
for (const engine of [chromium,webkit,firefox]) {
  const browser = await engine.launch();
  try {
    const runs = results[engine.name()] = {version:browser.version()};
    for (const theme of ["light","dark"]) {
      runs[theme] = await replay(browser,theme);
      console.error(engine.name(),theme,runs[theme].mode);
    }
  } finally {await browser.close()}
}
console.log(JSON.stringify(results,null,2));
