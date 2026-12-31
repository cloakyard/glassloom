// Use an extracted Web package or the development entry point. Run with
// --baseline after the module directory to retain a failing historical run.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

const baseline = process.argv.includes("--baseline");
const dir = process.argv[2] ? resolve(process.argv[2]) : fileURLToPath(new URL("../../ports/web/",import.meta.url));
const {outputFiles} = await build({entryPoints:[join(dir,"library.mjs")],
  bundle:true,write:false,format:"iife",globalName:"gl"});
const css = await readFile(join(dir,"layout.css"),"utf8");

async function install(page) {
  await page.evaluate(()=>window.library?.destroy());
  await page.setContent(`<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">
    <style>${css}
      body { margin:16px; color-scheme:light dark; }
      [role=option], button { min-height:44px; }
      [role=menu] { position:fixed; width:224px; padding:6px; }
      [role=menuitem] { display:block; width:100%; }
      dialog { max-width:300px }
    </style><main>
    <input type=search aria-label="Find places">
    <div role=listbox tabindex=0 aria-label="Places">
    ${["Lake","Lagoon","Larch","Pine"].map((name,index)=>
      `<div id="${name}" role=option aria-label="${name}" data-preview="${name}" aria-selected="${index===0}">${name}</div>`).join("")}
    </div>
    <span data-empty>No matches</span><span data-count></span><span data-title></span>
    <span data-description></span><span data-totals role=status></span>
    <button data-previous>Previous</button><button data-next>Next</button>
    <button data-actions aria-haspopup=menu aria-expanded=false>Actions</button>
    <div role=menu hidden><button role=menuitem tabindex=-1 data-review>Mark for review…</button>
    <button role=menuitem tabindex=-1 data-remove>Remove place…</button></div>
    <template data-confirmation><dialog aria-labelledby=question aria-describedby=prompt>
      <h2 id=question tabindex=-1></h2><p id=prompt data-prompt></p>
      <button data-cancel>Cancel</button><button data-accept></button>
    </dialog></template></main>`);
  await page.addScriptTag({content:outputFiles[0].text});
  await page.evaluate(()=>{window.library=gl.mountLibrary(document.querySelector("main"))});
}

const key = (page,name)=>page.keyboard.press(name);
const open = (page,name="Larch")=>page.locator("#"+name).click({button:"right"});
async function ask(page,remove=false,name="Larch") {
  await open(page,name);
  await page.locator(remove?"[data-remove]":"[data-review]").click();
}
async function snapshot(page) {
  return page.evaluate(()=>{
    const get = selector=>document.querySelector(selector);
    const dialog=get("dialog:modal"), menu=get('[role=menu]:not([hidden])');
    const panel = dialog ? dialog.getAttribute("role")==="alertdialog" ? "alert" : "confirmation" : menu ? "menu" : "list";
    const selection=get("[data-title]").textContent;
    const id=get("[role=listbox]").getAttribute("aria-activedescendant");
    const focused=document.activeElement;
    if (id!==get('[aria-selected=true]')?.id && (id || get('[aria-selected=true]'))) throw Error("Invalid active row");
    return {panel,selection,places:get('[role=listbox]').querySelectorAll('[role=option]:not([hidden])').length,
      target:dialog?.querySelector("h2").textContent ?? menu?.getAttribute("aria-label") ?? null,
      focus:focused.getAttribute("role") || focused.localName,
      receipts:get("[data-totals]").textContent.match(/\d+/g).map(Number)};
  });
}

async function states(page) {
  const views={};
  async function record(name) {
    const r=views[name]=await snapshot(page);
    if (r.panel==="list") assert.equal(r.focus,"listbox");
    else if (r.panel==="menu") {
      assert.equal(r.focus,"menuitem");
      assert.deepEqual(await page.getByRole("menu",{name:"Larch"}).getByRole("menuitem").allInnerTexts(),
        ["Mark for review…","Remove place…"]);
    } else {
      const alert=r.panel==="alert";
      const modal=page.getByRole(alert?"alertdialog":"dialog",{name:r.target});
      assert.deepEqual(await modal.getByRole("button").allInnerTexts(),["Cancel",alert?"Mark reviewed":"Remove"]);
      assert(await modal.evaluate(el=>el.contains(document.activeElement)));
    }
  }
  await page.locator("#Larch").click();
  await record("selected");
  await ask(page,false,"Lagoon");
  await record("other-alert");
  await key(page,"Escape");
  await record("other-cancel");
  await open(page);
  await record("menu");
  await key(page,"Escape");
  await record("menu-cancel");
  await key(page,"Shift+F10");
  await record("keyboard-menu");
  await key(page,"Enter");
  await record("keyboard-result");
  await key(page,"Escape");
  await ask(page);
  await record("alert");
  await key(page,"Escape");
  await record("alert-cancel");
  await ask(page);
  await key(page,"Enter");
  await record("reviewed");
  await ask(page,true);
  await record("confirmation");
  await page.mouse.click(12,12);
  await record("outside");
  await key(page,"Escape");
  await record("confirmation-cancel");
  await ask(page,true);
  await key(page,"Enter");
  await record("confirmation-return");
  await key(page,"Escape");
  await ask(page,true);
  await page.getByRole("button",{name:"Remove",exact:true}).click();
  await record("removed");
  await key(page,"ArrowDown");
  await record("navigate");
  return views;
}

// Preserve an old command reference, cancel the review, then deliver a stale
// click while a different row is waiting for an explicit destructive choice.
async function interrupts(page) {
  await page.locator("#Larch").click();
  await ask(page,false,"Pine");
  const old = await page.locator("[data-accept]").elementHandle();
  await key(page,"Escape");
  await ask(page,true,"Lagoon");
  const entrance = await page.locator("dialog").evaluate(el=>
    el.getAnimations().map(a=>a.effect.getTiming().duration));
  await old.evaluate(el=>el.click());
  const late = await snapshot(page);
  await key(page,"Escape");
  await key(page,"Shift+F10");
  await page.keyboard.down("Enter");
  await page.keyboard.down("Enter");
  await page.keyboard.up("Enter");
  const held = await snapshot(page);
  await key(page,"Escape");
  if (!baseline) {
    assert.equal(late.target,"Remove Lagoon?");
    assert.deepEqual(late.receipts,[0,0]);
    assert.equal(held.target,"Review Larch?");
    assert.deepEqual(held.receipts,[0,0]);
  }
  return {entrance,late,held};
}

async function hold(page) {
  const row=page.locator("#Pine");
  const box=await row.boundingBox();
  const contact={pointerType:"touch",pointerId:42,isPrimary:true,buttons:1,
    clientX:Math.round(box.x+box.width*.25),clientY:Math.round(box.y+box.height*.5)};
  await row.dispatchEvent("pointerdown",contact);
  const menu=page.getByRole("menu",{name:"Pine"});
  // Sample the first visible frame in the browser. Locator retries can
  // outlast the entire reveal when several engines run concurrently.
  const frame=await page.waitForFunction(()=>{
    const el=document.querySelector('[role=menu]:not([hidden])');
    if (!el) return;
    const effect=el.getAnimations().find(a=>a.effect.getKeyframes().some(f=>f.clipPath));
    return {effect,
      duration:effect?.effect.getTiming().duration ?? 0,
      point:el.hasAttribute("data-touch"),
      heights:[...el.children].map(b=>b.getBoundingClientRect().height),
    };
  });
  const reveal=await frame.evaluate(async ({effect,...data})=>{
    await effect?.finished;
    return data;
  });
  await frame.dispose();
  const item=await menu.getByRole("menuitem").last().boundingBox();
  const end={...contact,clientX:Math.round(item.x+item.width*.5),clientY:Math.round(item.y+item.height*.5)};
  await row.dispatchEvent("pointermove",end);
  await row.dispatchEvent("pointerup",{...end,buttons:0});
  const lift=await snapshot(page);
  await key(page,"Escape");
  const restored=await snapshot(page);
  if (!baseline) {
    assert(reveal.point && reveal.heights.every(v=>v>=44));
    assert.equal(lift.target,"Remove Pine?");
    assert.equal(restored.focus,"listbox");
    assert.deepEqual(restored.receipts,[0,0]);
  }
  return {reveal,lift,restored};
}

// An application can close a native dialog directly. There is one task
// between close() and the close event when the old button can still exist.
async function nativeClose(page) {
  await ask(page,true,"Pine");
  await page.locator("dialog").evaluate(dialog=>{
    const command=dialog.querySelector("[data-accept]");
    dialog.close();
    command.click();
  });
  const closed=await snapshot(page);
  if (!baseline) {
    assert.equal(closed.focus,"listbox");
    assert.deepEqual(closed.receipts,[0,0]);
  }
  return closed;
}

async function tablet(page) {
  await page.setViewportSize({width:820,height:1180});
  const trigger=page.locator("[data-actions]");
  const menu=page.getByRole("menu");
  const record=async()=>{
    const direct=await menu.evaluate(el=>el.hasAttribute("data-touch"));
    await page.keyboard.press("Escape");
    return direct;
  };
  await trigger.tap();
  const tap=await record();
  await trigger.click();
  const mouse=await record();
  const box=await trigger.boundingBox();
  const touch={pointerType:"touch",pointerId:52,isPrimary:true,buttons:1,
    clientX:Math.round(box.x+10),clientY:Math.round(box.y+10)};
  await trigger.dispatchEvent("pointerdown",touch);
  await trigger.dispatchEvent("pointerup",{...touch,buttons:0});
  await trigger.dispatchEvent("click",{detail:1});
  const delayed=await record();
  if (!baseline) {
    await trigger.dispatchEvent("pointerdown",touch);
    await menu.waitFor();
    await trigger.dispatchEvent("pointerup",{...touch,buttons:0});
  }
  const held=baseline ? null : await record();
  await trigger.press("Enter");
  const keyboard=await record();
  const inputs={tap,mouse,delayed,held,keyboard};
  if (!baseline) assert.deepEqual(inputs,{tap:true,mouse:false,delayed:false,held:true,keyboard:false});
  return inputs;
}

async function run(engine) {
  const browser=await engine.launch();
  const results={version:browser.version()};
  try {
    for (const colorScheme of ["light","dark"]) {
      const reducedMotion=colorScheme==="light"?"no-preference":"reduce";
      const page=await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:2,hasTouch:true,
        colorScheme,reducedMotion});
      page.setDefaultTimeout(4500);
      const errors=[];
      page.on("pageerror",e=>errors.push(e.message));
      await install(page);
      const views=await states(page);
      await install(page);
      const slide=await hold(page);
      const interrupt=await interrupts(page);
      await install(page);
      const closed=await nativeClose(page);
      await install(page);
      const opener=await tablet(page);
      if (!baseline) {
        assert.equal(slide.reveal.duration,colorScheme==="light"?400:0);
        assert.deepEqual(interrupt.entrance,colorScheme==="light"?[400]:[]);
      }
      assert.deepEqual(errors,[]);
      results[colorScheme]={views,slide,interrupt,closed,opener};
      await page.close();
    }
    return results;
  } finally {await browser.close()}
}
const [c,f,w]=await Promise.all([chromium,firefox,webkit].map(run));
console.log(JSON.stringify({chromium:c,firefox:f,webkit:w},null,2));
