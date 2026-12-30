// Exercise the packaged HTML and CSS while the app module is still in flight.
// Run from the repository root. Set GLASSLOOM_WEB_PACKAGE to test an extracted ZIP.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const viewports = [{width:402,height:874},{width:820,height:1180},{width:874,height:402}];
const search = "[data-gl-search-field] button";
function initial(wide) {
  const bar = document.querySelector(".bar");
  if (!bar.inert) throw Error("Dock is interactive before the app loads");
  const plate = bar.querySelector("[data-gl-tab-rail] > .gl-destinations");
  const style = getComputedStyle(plate);
  const transparent = "rgba(0, 0, 0, 0)";
  if (parseFloat(style.borderRadius) < plate.clientHeight/2 || style.backgroundColor === transparent)
    throw Error("Missing dock capsule " + JSON.stringify(plate.getBoundingClientRect()));
  const field = bar.querySelector("[data-gl-search-field]");
  if ((getComputedStyle(field).backgroundColor === transparent) !== wide)
    throw Error("Search should share the dock capsule only on tablet");
  // A label can have the right accessible name while visually clipped.
  function readable(el) {
    const range = document.createRange();
    range.selectNodeContents(el);
    const text = range.getBoundingClientRect();
    const box = (el.closest("[role=tab]") || el.parentElement).getBoundingClientRect();
    const ink = getComputedStyle(el), color = ink.webkitTextFillColor || ink.color;
    if (!el.checkVisibility({opacityProperty:true,visibilityProperty:true}) ||
        color === transparent || (plate.contains(el) && color === style.backgroundColor) ||
        !text.width || !text.height || text.left < Math.max(box.left,0)-1 ||
        text.top < Math.max(box.top,0)-1 || text.right > Math.min(box.right,innerWidth)+1 ||
        text.bottom > Math.min(box.bottom,innerHeight)+1) throw Error("Hidden or clipped text " + el.textContent);
    return el.textContent;
  }
  for (const el of bar.querySelectorAll("button,input")) {
    el.focus({preventScroll:true});
    const {x,y,width,height} = el.getBoundingClientRect();
    if (bar.contains(document.activeElement) ||
        (width && height && bar.contains(document.elementFromPoint(x+width/2,y+height/2))))
      throw Error("Dock accepted focus or pointer input during startup");
  }
  if (bar.querySelector("input").getClientRects().length) throw Error("Raw search input visible");
  return {story:readable(document.querySelector("h1")),
    labels:[...bar.querySelectorAll("[role=tab] span")].map(readable)};
}

// The inert dock and the interactive one share the same symbols and
// labels. A stationary hit box alone can hide a moving glyph or baseline.
function tabInk() {
  return [...document.querySelectorAll(".bar :is([role=tab],[role=tab] span,[role=tab] svg,[data-gl-search-field] svg)")]
    .map(el=>{
      const {x,y,width,height}=el.getBoundingClientRect();
      const {fontFamily,fontSize,fontWeight,lineHeight,letterSpacing,color}=getComputedStyle(el);
      return {x,y,width,height,fontFamily,fontSize,fontWeight,lineHeight,letterSpacing,color};
    });
}

// Model both viewport pan and an overlaid keyboard. The simulator check
// separately uses WebKit's own keyboard and accessibility coordinates.
async function shallowSearch(page,wide) {
  await page.setViewportSize({width:wide ? 874 : 667,height:402});
  await page.getByRole("button",{name:"Search",exact:true}).tap();
  const field = page.getByRole("searchbox",{name:"Find places"});
  await field.tap();
  await field.fill("Lake");
  const first = page.getByRole("button",{name:"Lake Cove",exact:true});
  // Simulate a keyboard shrinking the viewport, reporting an overlay
  // at the same time, and finally taking over with only an overlay event.
  for (const [top,mode] of [[0,"resize"],[121,"resize"],[0,"both"],[0,"overlay"]]) {
    await page.evaluate(({top,mode})=>{
      const viewport = window.visualViewport;
      const keys = navigator.virtualKeyboard;
      const overlay = mode==="overlay";
      const height = overlay ? innerHeight : 110;
      for (const [key,value] of Object.entries({offsetTop:top,pageTop:top,height}))
        Object.defineProperty(viewport,key,{configurable:true,value});
      keys.boundingRect = new DOMRect();
      if (overlay) {
        // First restore the full layout. A missing geometrychange
        // handler would otherwise retain the last 110px viewport.
        viewport.dispatchEvent(new Event("resize"));
        if (document.querySelector(".heading").getClientRects().length===0)
          throw Error("Heading stayed hidden after keyboard dismissal");
      }
      if (mode!=="resize") keys.boundingRect = new DOMRect(0,110,innerWidth,innerHeight-110);
      if (overlay) keys.dispatchEvent(new Event("geometrychange"));
      else viewport.dispatchEvent(new Event("resize"));
    },{top,mode});
    await page.waitForFunction(({wide,top})=>{
      const input = document.querySelector("#coast-query");
      const bar = input.closest(".bar");
      const box = input.getBoundingClientRect();
      return document.activeElement===input && input.value==="Lake" &&
        bar.hasAttribute("data-gl-search-wide")===wide && box.top>=top && box.bottom<=top+110;
    },{wide,top});
    const a = await field.boundingBox(), b = await first.boundingBox();
    assert(await first.evaluate(el=>{
      const {x,y,width,height} = el.getBoundingClientRect();
      return el.contains(document.elementFromPoint(x+width/2,y+height/2));
    }),"The transparent bar intercepts the result");
    assert(b.height>=44 && b.y>=top && b.y+b.height<=top+110,JSON.stringify({a,b,top}));
    assert(wide ? b.x+b.width<=a.x : b.y+b.height<=a.y,JSON.stringify({a,b,top}));
  }
  // Dismissing the keyboard at pointerdown moves the result out from
  // under a stationary finger. Models that keep the viewport fixed
  // until after click cannot expose this race.
  await field.evaluate(input=>input.addEventListener("blur",()=>{
    const keyboard = navigator.virtualKeyboard;
    keyboard.boundingRect = new DOMRect();
    keyboard.dispatchEvent(new Event("geometrychange"));
  },{once:true}));
  const lake = await first.boundingBox();
  await page.mouse.move(lake.x+lake.width/2,lake.y+lake.height/2);
  await page.mouse.down();
  assert(await field.evaluate(el=>document.activeElement===el && el.value==="Lake"),
    "Pressing a result dismissed the editor before release");
  await page.mouse.move(2,2);
  await page.mouse.up();
  assert.equal(await page.locator(".bar").getAttribute("data-gl-tab-search"),"editing");
  assert.deepEqual(await first.boundingBox(),lake,"Cancelled press moved the results");
  await field.fill("");
  const last = page.getByRole("button",{name:"Blue Point",exact:true});
  await last.evaluate(el=>el.scrollIntoView({block:"end"}));
  const box = await last.boundingBox();
  assert(box.y>=0 && box.y+box.height<=110,JSON.stringify(box));
  await page.touchscreen.tap(box.x+box.width/2,box.y+box.height/2);
  await page.getByRole("heading",{name:"Blue Point"}).waitFor();
  assert.equal(await page.locator(".bar").getAttribute("data-gl-tab-search"),"tabs");
}

// At the edge of the document Tab can move into browser chrome.
// WebKit can also blur to the document on a secondary result click.
// Neither path supplies a relatedTarget to tell Search where focus went.
async function tabletExits(page,reduced) {
  await page.emulateMedia({reducedMotion:reduced ? "reduce" : "no-preference"});
  await page.reload();
  await page.getByRole("button",{name:"Search",exact:true}).tap();
  const field = page.getByRole("searchbox",{name:"Find places"});
  await field.fill("Lake");
  const result = page.getByRole("button",{name:"Lake Cove",exact:true});
  const state = ()=>field.evaluate(el=>[el.closest(".bar").dataset.glTabSearch,
    document.activeElement===el,el.value,document.querySelector(".gl-destinations").inert]);

  // Right click within the editor must leave its own context menu alone.
  await field.click({button:"right"});
  assert.deepEqual(await state(),["editing",true,"Lake",true]);
  // A host can cancel Tab after the dock has received the event. Its
  // own blur must retain editing, just like an ordinary programmatic blur.
  await field.evaluate(el=>document.addEventListener("keydown",e=>{
    e.preventDefault();
    el.blur();
  },{once:true}));
  await page.keyboard.press("Tab");
  assert.deepEqual(await state(),["editing",false,"Lake",true]);

  // A composing Tab and a Tab that never moves focus cannot make
  // a subsequent programmatic blur dismiss the editor.
  for (const composing of [true,false]) {
    await field.evaluate(async (el,composing)=>{
      el.focus();
      if (composing) el.dispatchEvent(new CompositionEvent("compositionstart",{bubbles:true}));
      el.dispatchEvent(new KeyboardEvent("keydown",{key:"Tab",bubbles:true}));
      if (!composing) await new Promise(resolve=>setTimeout(resolve,0));
      el.blur();
      if (composing) el.dispatchEvent(new CompositionEvent("compositionend",{bubbles:true}));
    },composing);
    assert.deepEqual(await state(),["editing",false,"Lake",true]);
  }

  for (const action of ["context","Shift+Tab","Tab"]) {
    await field.focus();
    assert.deepEqual(await state(),["editing",true,"Lake",true]);
    if (action==="context") await result.click({button:"right"});
    else await page.keyboard.press(action);
    await page.waitForSelector(".bar[data-gl-tab-search=selected] .gl-destinations:not([inert])");
    assert.deepEqual(await state(),["selected",false,"Lake",false],action);
    assert(await result.isVisible(),"Lost the current suggestions on "+action);
  }
}

async function check(browser,folder,viewport,colorScheme) {
  const page = await browser.newPage({viewport,colorScheme,hasTouch:true});
  page.setDefaultTimeout(5000);
  const wide = viewport.width >= 700;
  const expected = wide ? {x:viewport.width/2+97,y:32,width:49,height:44} : {x:319,y:791,width:62,height:62};
  let resume;
  const gate = new Promise(resolve=>{resume=resolve;});
  try {
    await page.addInitScript(disableGlassAPIs);
    await page.addInitScript(()=>{
      const keyboard = new EventTarget();
      keyboard.boundingRect = new DOMRect();
      Object.defineProperty(navigator,"virtualKeyboard",{value:keyboard,configurable:true});
    });
    await page.route("http://localhost/**",async route=>{
      const path = new URL(route.request().url()).pathname;
      if (path === "/explore.mjs") await gate;
      await route.fulfill({path:join(folder,path)});
    });
    await Promise.all([page.waitForRequest("http://localhost/explore.mjs"),
      page.goto("http://localhost/explore.html",{waitUntil:"commit"})]);
    // A deferred module blocks DOMContentLoaded. Inspect the parsed page
    // after layout styles load without releasing that module.
    await page.waitForFunction(()=>document.readyState !== "loading" &&
      [...document.querySelectorAll('link[rel="stylesheet"]')].every(link=>link.sheet));
    const bar = page.locator(".bar");
    const before = await bar.locator(search).boundingBox();
    const ink = await page.evaluate(tabInk);
    assert.equal(ink.length,10);
    assert.equal(ink[0].fontSize,wide ? "17px" : "11px");
    assert.deepEqual(await page.evaluate(initial,wide),{story:"North Pier",labels:["Guide","Route","Saved"]});
    assert.deepEqual(before,expected,"Search before mount");
    if (wide) {
      const capsule = {x:viewport.width/2-150,y:32,width:300,height:44};
      assert.deepEqual(await bar.boundingBox(),capsule,"Tablet dock");
      assert.deepEqual(await bar.locator("[data-gl-tab-rail]").boundingBox(),capsule,"Tablet capsule");
    }
    assert(await bar.locator(search+" svg").isVisible(),"Missing Search icon");

    resume();
    await page.waitForLoadState();
    await page.waitForSelector(".bar[data-gl-tab-search=tabs]:not([inert])");
    assert.deepEqual(await bar.locator(search).boundingBox(),before,"Search moved during mount");
    assert.deepEqual(await page.evaluate(tabInk),ink,"Tab art or typography changed during mount");
    if (wide) {
      // The same rail must keep its wide layout through height-only
      // rotation even when the surrounding content selects a short layout.
      await page.setViewportSize({...viewport,height:viewport.height>560?402:1180});
      await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
      assert.deepEqual(await page.evaluate(tabInk),ink,"Wide dock collapsed into the phone layout");
    }
    await page.getByRole("tab",{name:"Route",exact:true}).tap();
    await page.waitForSelector("#route[aria-selected=true]");
    await page.getByRole("button",{name:"Search",exact:true}).tap();
    await page.waitForSelector(".bar[data-gl-tab-search=selected]");
    await page.getByRole("searchbox",{name:"Find places"}).tap();
    await page.waitForSelector(".bar[data-gl-tab-search=editing]");
    await page.getByRole("button",{name:"Sunset Bay",exact:true}).tap();
    await page.getByRole("heading",{name:"Sunset Bay"}).waitFor();
    assert.equal(await bar.getAttribute("data-gl-tab-search"),"tabs");
    assert.equal(await page.locator("#route").getAttribute("aria-selected"),"true");
    await shallowSearch(page,wide);
    if (wide) await tabletExits(page,viewport.width===874);
    assert.deepEqual(await page.pageErrors(),[]);
  } finally {
    resume();
    await page.close();
  }
}

async function run(engine,folder) {
  const browser = await engine.launch();
  try {
    for (const viewport of viewports) for (const scheme of ["light","dark"]) {
      try { await check(browser,folder,viewport,scheme); }
      catch (error) { throw new Error(engine.name()+" "+viewport.width+" "+scheme,{cause:error}); }
    }
    console.log(engine.name(),browser.version(),"delayed Coastline mount, touch and shallow search passed at three sizes in both appearances");
  } finally { await browser.close(); }
}

const supplied = process.env.GLASSLOOM_WEB_PACKAGE;
const scratch = supplied ? null : await mkdtemp(join(tmpdir(),"glassloom-coast-"));
try {
  const folder = supplied ? resolve(supplied) : join(scratch,"web");
  if (!supplied) execFileSync(process.execPath,[fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url)),folder]);
  const runs = await Promise.allSettled([chromium,firefox,webkit].map(engine=>run(engine,folder)));
  const failures = runs.filter(r=>r.status==="rejected").map(r=>r.reason);
  if (failures.length) throw new AggregateError(failures,"Coastline startup failed");
} finally {
  if (scratch) await rm(scratch,{recursive:true,force:true});
}
