import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {disableGlassAPIs} from "./opaque-rendering.mjs";
import {waitForPresentation} from "./presentation-ready.mjs";

const url = new URL("/showcase/notebook/", process.env.SITE_URL || "http://localhost:4321");
const file = path => readFile(new URL("../../"+path, import.meta.url),"utf8");
const steps = (await file("ports/notebook.steps")).trim().split("\n").map(line => line.split(":"));
const canonical = name => ["Hide Sidebar","Show Sidebar"].includes(name) ? "Toggle Sidebar" : name;
const actions = (await file("ports/notebook-mac.steps")).trim().split("\n").map(line => line.split(":"));
const linux = JSON.parse(await file("evidence/interaction/notebook/linux/x11/1/tree.json"));
const mac = JSON.parse(await file("evidence/interaction/notebook/mac/results.json")).light;
assert.deepEqual(steps.map(([name]) => name), linux.map(row => row.step));

function observe() {
  const get = id => document.getElementById(id);
  const focus = document.activeElement;
  const menu = document.querySelector(".gl-command-popup");
  const text = el => el.getAttribute("aria-label") ?? el.labels?.[0]?.textContent.trim() ?? el.textContent.trim();
  return {
    focus: text(focus),
    menu: [...menu.querySelectorAll("button")].map(el => [text(el),!el.disabled]),
    fields: ["title","location"].map(id => {
      const el = get(id);
      return [el.value,el.selectionEnd > el.selectionStart ? [el.selectionStart,el.selectionEnd] : null];
    }),
    shelf: !get("shelf").hidden, inspector: !get("inspector").hidden, tools: !get("tools").hidden,
    custom: !get("custom").hidden, pin: get("pin").hidden ? null : text(get("pin")),
    top: get("card").getBoundingClientRect().top - get("card").closest(".gl-doc-board").getBoundingClientRect().top,
  };
}

async function replay(page, live) {
  await page.goto(url.href);
  await page.locator("#notebook").waitFor();
  await page.waitForFunction(() => /^(WebGPU|Opaque)/.test(document.querySelector("#renderer").textContent));
  assert.equal(await page.locator(".gl-doc-board canvas").last().isVisible(),live);
  const trigger = label => page.locator("#commands").getByRole("button",{name:label,exact:true});
  const clicks = {notebook:"Notebook",enabled:"Notebook",file:"File",view:"View",unavailable:"View",
    configure:"View",edit:"Edit",history:"Edit"};
  const press = {down:"ArrowDown",home:"Home",end:"End",enter:"Enter",escape:"Escape",tab:"Tab"};
  // The recorded desktop steps use Ctrl. Field Notes also declares three
  // distinct Apple shortcuts in the View menu.
  if (process.platform === "darwin") Object.assign(press, {
    "ctrl-shift-s":"Control+Meta+s", "ctrl-shift-i":"Control+Meta+i", "ctrl-shift-t":"Meta+Alt+t",
  });
  const result = {live, states:steps.length, preview:{}, focus:{}};
  for (const [i,[step,key]] of steps.entries()) {
    if (step in clicks) await trigger(clicks[step]).click();
    else if (step === "removed") await page.locator("#change").click();
    else if (step === "done") await page.locator("#finish").click();
    else if (step === "title") await page.locator("#title").click();
    else if (key) await page.keyboard.press(press[key] ?? key.replace("ctrl-","ControlOrMeta+").replace("shift-","Shift+"));
    const controls = linux[i].controls;
    const actual = await page.evaluate(observe);
    const has = name => controls.some(c => c.name === name);
    assert.equal(canonical(actual.focus),controls.find(c => c.focused).name,step + " focus");
    assert.deepEqual(actual.menu.map(([name,active]) => [canonical(name),active]),controls.filter(c => c.role === "menu item").map(c => [c.name,c.enabled]),step);
    const fields = controls.filter(c => ["Title","Location"].includes(c.name));
    assert.deepEqual(actual.fields,fields.map(c => [c.value,c.selection ?? null]),step + " selections");
    assert.deepEqual([actual.shelf,actual.inspector,actual.tools,actual.custom],
      [has("Field Notes"),has("Glass strength"),has("Details"),has("Remove Pin Note") || has("Add Pin Note")],step);
    if (actual.tools) assert.equal(actual.pin, controls.find(c => c.role === "button" && ["Pin Note","Unpin"].includes(c.name))?.name ?? null,step);
    if (step in mac.previewTopPt) {
      assert.equal(actual.top,mac.previewTopPt[step],step);
      result.preview[step] = actual.top;
    }
    if (["archived","disabled","append"].includes(step)) assert.equal(await page.locator("#archive").innerText(),
      "Archive · " + ({archived:1,disabled:0,append:2})[step]);
    if (["snapshot","append"].includes(step)) assert.equal(await page.locator("#snapshot").innerText(),"Snapshot · North · Lake");
    if (step === "repin") assert.equal(await page.locator("#subtitle").innerText(),"Pinned · North");
    if (["pinned","inspect","close","removed","cut","undo","paste","restore-text"].includes(step)) result.focus[step] = actual.focus;
  }

  // Inspect all four menus before each action, with the same target as AppKit.
  const available = {};
  for (const [step,,label] of actions) {
    const enabled = [];
    let owner;
    for (const name of ["File","Edit","View","Notebook"]) {
      await trigger(name).click();
      for (const [title,active] of (await page.evaluate(observe)).menu) {
        if (active) enabled.push(title);
        if (title === label) owner = name;
      }
      await page.keyboard.press("Escape");
    }
    assert.deepEqual(enabled.map(canonical),mac.nativeAvailable[step],step);
    available[step] = enabled.length;
    assert(owner,step+" missing "+label);
    if (enabled.includes(label)) {
      await trigger(owner).click();
      await page.getByRole("menuitem",{name:label,exact:true}).click();
    } else await page.keyboard.press("ControlOrMeta+Shift+k");
    if (canonical(label)==="Toggle Sidebar") {
      assert.equal(await page.locator("#shelf").isVisible(),label==="Show Sidebar");
    }
  }
  assert.equal(await page.locator("#archive").innerText(),"Archive · 3");
  assert.equal(await page.locator("#location").inputValue(),"North");
  await page.locator("#opaque").focus();
  await trigger("Edit").click();
  const onOption = await page.evaluate(observe);
  assert.equal(onOption.menu.length,6);
  assert(onOption.menu.every(([,enabled]) => !enabled));
  await page.keyboard.press("Escape");
  assert.equal(await page.evaluate(() => document.activeElement.id),"opaque");
  return {...result,available};
}

async function touch(page) {
  await page.goto(url.href);
  await page.locator("#notebook").waitFor();
  await page.locator("#pin").tap();
  assert.equal(await page.locator("#pin").innerText(),"Unpin");
  await page.locator("#entry").tap();
  // Tap the actual centers on the narrow command bar. Waiting for a
  // locator to become reachable would hide an overlapping command row.
  const bar = page.locator("#commands");
  await bar.scrollIntoViewIfNeeded();
  const points = await bar.locator("button").evaluateAll(buttons=>buttons.map(button=>{
    const {x,y,width,height} = button.getBoundingClientRect();
    return [x+width/2,y+height/2];
  }));
  for (const i of [0,1,2]) {
    await page.touchscreen.tap(...points[i]);
    const panel = page.getByRole("menu");
    await waitForPresentation(panel);
    assert.equal(await panel.getAttribute("aria-label"),["File","Edit","View"][i]);
    assert(await bar.locator("button").evaluateAll((buttons,points)=>
      points.every(([x,y],j)=>buttons[j].contains(document.elementFromPoint(x,y))),points));
  }
  await page.getByRole("menuitem",{name:"Toggle Inspector"}).tap();
  assert(await page.locator("#desk").evaluate(el => el.hasAttribute("data-gl-inspector-only")));
  assert(!await page.locator("#main-note").isVisible());
  // Verify focus from the touch before exercising the range by keyboard.
  assert(await page.locator("#tune").evaluate(el => document.activeElement === el));
  await page.keyboard.press("End");
  assert.equal(await page.locator("#strength").inputValue(),"100");
  await page.locator("#done").tap();
  assert.equal(await page.evaluate(() => document.activeElement.id),"title");
  await page.locator("#commands button").last().tap();
  await page.keyboard.press("a");
  assert.equal((await page.evaluate(observe)).focus,"Archive Copy");
  await page.keyboard.press("Escape");
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth+1));
  return {inspectorOnly:true, typeahead:true, restored:"Title"};
}

export async function checkNotebook(browser,accelerated) {
  const result = {version:browser.version()}, errors = [];
  for (const colorScheme of ["light","dark"]) {
    const live = accelerated && colorScheme === "light";
    const page = await browser.newPage({viewport:{width:1150,height:960},colorScheme,hasTouch:false});
    try {
      page.setDefaultTimeout(6000);
      page.on("pageerror", error => errors.push(error.message));
      if (!live) await page.addInitScript(disableGlassAPIs);
      result[colorScheme] = await replay(page,live);
      if (live) {
        const phone = await browser.newPage({viewport:{width:375,height:812},colorScheme,hasTouch:true});
        phone.setDefaultTimeout(6000);
        phone.on("pageerror", error => errors.push(error.message));
        try { result.touch = await touch(phone); }
        finally { await phone.close(); }
      }
      console.log(browser.browserType().name(),colorScheme,"Field Notes passed");
    } finally { await page.close(); }
  }
  assert.deepEqual(errors,[]);
  return result;
}
