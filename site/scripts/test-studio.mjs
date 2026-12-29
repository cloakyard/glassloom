import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const url = new URL("/showcase/studio/",process.env.SITE_URL || "http://localhost:4321");
const file = path => readFile(new URL("../../"+path, import.meta.url),"utf8");
const steps = (await file("ports/studio.steps")).trim().split("\n").map(row => row.split(":"));
const linux = JSON.parse(await file("evidence/interaction/studio/linux/x11/1/observations.json"));
const mac = JSON.parse(await file("evidence/interaction/studio/mac/results.json"));
assert.equal(steps.length,mac.frames);
assert.equal(steps.length,linux.length);
const home = "Writing Desk";

function observe() {
  const field = document.activeElement;
  const scene = field.closest(".gl-window");
  return {
    scene: scene?.getAttribute("aria-label") ?? "Writing Desk",
    focus: field.getAttribute("aria-label") ?? field.textContent.trim().slice(0,32),
    value: field.type === "range" ? field.valueAsNumber : field.tagName === "INPUT" ? field.value : undefined,
    selection: field.selectionEnd > field.selectionStart ? [field.selectionStart,field.selectionEnd] : null,
  };
}

async function replay(page, detached) {
  const context = page.context();
  const windows = new Map([[home,page]]), ids = new Map(), history = [];
  let active = page;
  const actions = {"110,96":"new","270,96":"tools","430,96":"review"};
  // Enter the scene explicitly so loading the page never steals browser focus.
  await page.locator("#new").focus();
  for (const [index,[state,title,total,command]] of steps.entries()) {
    const reference = linux[index];
    assert.deepEqual([reference.state,reference.title,reference.windows],[state,title,Number(total)]);
    const before = active;
    const opening = detached && !windows.has(title);
    const closing = detached && Number(total) < windows.size;
    const changed = opening ? context.waitForEvent("page") : closing ? before.waitForEvent("close") : null;
    if (actions[command]) await page.locator("#"+actions[command]).click();
    else if (command) {
      const key = command.split("-").map(k => k === "ctrl" ? "Control" : k[0].toUpperCase()+k.slice(1)).join("+");
      // The close handler can dispose of the page before Playwright sends keyup.
      try { await active.keyboard.press(key); }
      catch (error) {
        if (!closing || !/closed/i.test(error.message)) throw error;
      }
    }
    if (opening) {
      const child = await changed;
      await child.locator(".gl-window").waitFor();
      await child.waitForFunction(() => document.activeElement !== document.body);
      assert.equal(await child.title(),title);
      windows.set(title,child);
    } else if (closing) {
      await changed;
      await page.waitForFunction(() => document.activeElement.id === "new");
      for (const [key,win] of windows) if (win === before) windows.delete(key);
    }
    active = detached ? windows.get(title) : page;
    const count = context.pages().length + await page.locator(".gl-window").count();
    assert.equal(count,Number(total),state);
    const actual = await active.evaluate(observe);
    if (state==="draft") {
      // Leave a process key and a shortcut during composition to the
      // active draft, even if the window is inside the desk.
      const marked = await active.getByRole("textbox",{name:"Title"}).evaluate(field=>{
        const key = init=>field.dispatchEvent(new KeyboardEvent("keydown",{bubbles:true,cancelable:true,...init}));
        const cut = key({ctrlKey:true,key:"x",keyCode:229});
        field.dispatchEvent(new CompositionEvent("compositionstart",{bubbles:true}));
        const save = key({metaKey:true,key:"s"}), desk = key({ctrlKey:true,key:"l"});
        field.dispatchEvent(new CompositionEvent("compositionend",{bubbles:true}));
        return [cut,save,desk,field===document.activeElement,field.value];
      });
      assert.deepEqual(marked,[true,true,true,true,actual.value]);
    }
    const expected = reference.controls.find(c => c.focused);
    assert.equal(actual.scene,title,state);
    assert.equal(actual.focus,expected.name,state);
    assert.equal(actual.value,expected.value,state);
    assert.deepEqual(actual.selection,expected.selection ?? null,state);
    const instance = await active.evaluate(() => {
      const el = document.activeElement.closest(".gl-window") ?? document.querySelector("#studio");
      return el.dataset.instance ??= crypto.randomUUID();
    });
    if (!ids.has(instance)) ids.set(instance,reference.window);
    assert.equal(ids.get(instance),reference.window,state);
    assert.equal(ids.size,new Set(ids.values()).size,state);
    const controls = await page.locator("#studio").evaluate(root =>
      ["new","tools","review","open1","open2","all"].map(id => {
        const el = root.querySelector("#"+id);
        return [el.getAttribute("aria-label") ?? el.innerText,!el.disabled];
      }));
    assert.deepEqual(controls,reference.controls.slice(0,6).map(c => [c.name,c.enabled]),state);
    if (state in mac.strengthFillPt) {
      assert.equal(Number(await page.locator("#strength").inputValue()),actual.value*100);
      assert(Math.abs(actual.value - mac.strengthFillPt[state]/mac.strengthFillPt.maximum) < .025);
    }
    history.push({state,title,count,selection:actual.selection,...(actual.value !== undefined ? {value: actual.value} : {})});
  }
  assert.equal(Math.max(...history.map(row => row.count)),mac.maximumWindows);
  assert.equal(await page.locator("#status").innerText(),"Reviewed 1 · Cancelled 2 · Glass 100%");
  assert.equal(await page.locator("#saved2").innerText(),"North");
  return {steps:history.length,distinct:ids.size,maximum:mac.maximumWindows,
    selections:history.filter(r => r.selection).map(r => r.state),
    tools:history.filter(r => r.title === "Desk Tools").map(r => r.value),
    saved:await page.locator("#saved2").innerText(),summary:await page.locator("#status").innerText()};
}

export async function checkStudio(browser,accelerated) {
  const result = {version:browser.version()}, errors = [];
  for (const detached of [true,false]) {
    const context = await browser.newContext({viewport:{width:detached ? 1160 : 375,height:920},
      colorScheme:detached ? "light":"dark",hasTouch:!detached});
    try {
      context.setDefaultTimeout(5500);
      context.on("page",p => p.on("pageerror",error => errors.push(error.message)));
      if (!accelerated || !detached) await context.addInitScript(disableGlassAPIs);
      if (!detached) await context.addInitScript(() => {
        window.blocked = 0;
        window.open = () => { window.blocked++; return null; };
      });
      const page = await context.newPage();
      await page.goto(url.href);
      await page.locator("#studio").waitFor();
      await page.waitForFunction(live => document.querySelector("#renderer").textContent.includes(
        live ? "Shared glass shader" : "unavailable"),accelerated && detached);
      if (!detached) assert(!await page.locator("#detached").isChecked());
      await page.locator("#detached").check();
      result[detached ? "windows" : "blocked"] = await replay(page,detached);
      if (detached) {
        const opened = context.waitForEvent("page");
        await page.locator("#tools").click();
        const child = await opened;
        await child.getByRole("slider").waitFor();
        assert.equal(await child.evaluate(() => window.opener),null);
        await child.close();
        await page.waitForFunction(() => document.querySelector("#tools").innerText === "Show Tools");
        assert.equal(await page.locator("#tools").getAttribute("aria-expanded"),"false");
        result.externalClose = true;
      } else {
        assert.equal(await page.evaluate(() => window.blocked),result.blocked.distinct-1);
        await page.locator("#detached").uncheck();
        await page.locator("#clear").tap();
        const alert = page.getByRole("alertdialog");
        await alert.getByRole("button",{name:"Clear",exact:true}).tap();
        assert.match(await page.locator("#status").innerText(),/^Reviewed 0 · Cancelled 2/);
        await page.locator("#new").tap();
        const field = page.getByRole("textbox",{name:"Title"});
        await field.fill("Cedar");
        await page.getByRole("button",{name:"Save",exact:true}).tap();
        await field.fill("Discard me");
        await page.getByRole("button",{name:"Close",exact:true}).tap();
        await page.locator("#all").selectOption("3");
        assert.equal(await field.inputValue(),"Cedar");
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth+1));
        result.touch = {width:375,explicitClear:true,reopened:await field.inputValue()};
      }
      console.log(browser.browserType().name(),detached ? "windows" : "blocked","Writing Desk passed");
    } finally { await context.close(); }
  }
  assert.deepEqual(errors,[]);
  return result;
}
