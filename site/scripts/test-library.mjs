import {tabKey} from "./tab-key.mjs";
import {disableGlassAPIs} from "./opaque-rendering.mjs";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const url = new URL("/showcase/library/", process.env.SITE_URL || "http://localhost:4321");
const load = async file => JSON.parse(await readFile(new URL("../../evidence/interaction/" + file, import.meta.url)));
const windows = (await load("library-actions/windows/light/results.json")).outcomes;
const button = (page, name) => page.getByRole("button", {name, exact: true});
const row = (page, name) => page.getByRole("option", {name, exact: true});
const find = page => page.getByRole("searchbox", {name: "Find places"});
const list = page => page.getByRole("listbox", {name: "Places"});
const focused = locator => locator.evaluate(el => document.activeElement === el);
const names = frame => new Set((frame.text || frame.elements).flatMap(el => el.names));

async function selection(page, frame) {
  const state = await page.locator(".library").evaluate(root => {
    const list = root.querySelector('[role="listbox"]');
    const selected = list.querySelector('[aria-selected=true]');
    const visible = [...list.querySelectorAll('[role="option"]')].filter(row => row.getClientRects().length);
    return {
      title: root.querySelector("[data-title]").innerText,
      count: root.querySelector("[data-count]").innerText,
      places: visible.map(row => row.getAttribute("aria-label")),
      active: list.getAttribute("aria-activedescendant"),
      selected: selected?.id ?? null, label: selected?.getAttribute("aria-label") ?? "No selection",
    };
  });
  const native = names(frame);
  assert(native.has("Selected: " + state.title) && native.has(state.count), frame.state);
  assert.equal(state.active, state.selected, frame.state);
  assert.equal(state.title, state.label, frame.state);
  assert.equal(parseInt(state.count), state.places.length);
  return {title: state.title, count: state.count};
}

async function navigation(page, theme) {
  const {states} = await load("library/" + theme + "/swiftui/observations.json");
  const trace = {};
  async function record(step, tab = page) {
    const frame = states[Object.keys(trace).length];
    assert.equal(frame.state, step);
    assert.equal(page.context().pages().length, frame.windows);
    const selected = await selection(tab, frame);
    const enabled = {};
    for (const name of ["Previous", "Next"]) {
      enabled[name] = await button(tab, name).isEnabled();
      assert.equal(enabled[name], frame.buttons[name].enabled, step + " " + name);
    }
    trace[step] = {...selected, ...enabled};
  }
  const group = page.getByRole("group", {name: "Place navigation"});
  const checkGroup = async () => {
    assert.deepEqual(await group.getByRole("button").evaluateAll(nodes => nodes.map(n => n.getAttribute("aria-label"))),
      ["Previous", "Next", "Place actions"]);
    const bounds = await group.boundingBox();
    assert(bounds && bounds.x >= 0 && bounds.x + bounds.width <= page.viewportSize().width);
  };
  await checkGroup();
  await record("wide");
  await button(page, "Next").click();
  await record("next");
  await row(page, "Larch").click();
  await record("row");
  await page.keyboard.press("ArrowDown");
  await record("down");
  await button(page, "Previous").click();
  await record("previous");
  await page.setViewportSize({width: 500, height: 890});
  await checkGroup();
  await record("narrow");
  await find(page).focus();
  await page.keyboard.press("p");
  assert(await focused(find(page)));
  await record("filtered");
  await page.keyboard.press(await tabKey(page));
  assert(await focused(list(page)));
  await record("tab");
  await button(page, "Next").click();
  await record("pine");
  const [other] = await Promise.all([
    page.context().waitForEvent("page"), page.getByRole("link", {name: "New library tab"}).press("Enter"),
  ]);
  await list(other).waitFor();
  await record("second", other);
  await button(other, "Next").click();
  await button(other, "Next").click();
  await record("second-changed", other);
  await other.close();
  await page.bringToFront();
  assert.equal(await find(page).inputValue(), "p");
  await record("restored");
  await page.setViewportSize({width: 1180, height: 960});
  await record("wide-again");
  assert.equal(Object.keys(trace).length, states.length);
  return trace;
}

async function actions(page, theme) {
  const {states} = await load("library-actions/" + theme + "/swiftui/observations.json");
  const trace = {};
  const key = value => page.keyboard.press(value);
  const open = (name = "Larch") => row(page, name).click({button: "right"});
  async function choose(command, name) {
    await open(name);
    await page.getByRole("menuitem", {name: command}).click();
  }
  async function record(step) {
    const frame = states[Object.keys(trace).length];
    assert.equal(frame.state, step);
    const expected = windows[step];
    const {title, count} = await selection(page, frame);
    assert.equal(title, expected.selection);
    assert.equal(parseInt(count), expected.places);
    const receipts = await page.locator("[data-totals]").innerText();
    assert(names(frame).has(receipts), step);
    const panel = await page.evaluate(() => {
      const dlg = document.querySelector("dialog[open]");
      if (dlg) return dlg.getAttribute("role") === "alertdialog" ? "alert" : "confirmation";
      return document.querySelector('[role=menu]').hidden ? "list" : "menu";
    });
    assert.equal(panel, expected.panel, step);
    if (panel === "menu") {
      assert(await focused(page.getByRole("menu", {name: title}).getByRole("menuitem").first()));
      assert.deepEqual(await page.getByRole("menuitem").allInnerTexts(), ["Mark for review…", "Remove place…"]);
    } else if (panel === "list") {
      assert(await focused(list(page)), step + " lost list focus");
    } else {
      const review = panel === "alert";
      const question = (review ? "Review " : "Remove ") + expected.command_target + "?";
      // The recorded SwiftUI outline did not open a menu on Shift+F10.
      if (step !== "keyboard-result") assert(names(frame).has(question));
      const modal = page.getByRole(review ? "alertdialog" : "dialog", {name: question});
      assert(await modal.evaluate(el => el.matches(":modal") && el.contains(document.activeElement)));
      assert.deepEqual(await modal.getByRole("button").allInnerTexts(), ["Cancel", review ? "Mark reviewed" : "Remove"]);
    }
    trace[step] = {title, panel, receipts, target: expected.command_target,
      focus: await page.evaluate(() => document.activeElement.getAttribute("role") || document.activeElement.localName)};
  }
  await row(page, "Larch").click();
  await record("selected");
  await choose("Mark for review…", "Lagoon");
  await record("other-alert");
  await key("Escape");
  await record("other-cancel");
  await open();
  await record("menu");
  await key("Escape");
  await record("menu-cancel");
  await key("Shift+F10");
  await record("keyboard-menu");
  await key("Enter");
  await record("keyboard-result");
  await key("Escape");
  await choose("Mark for review…");
  await record("alert");
  await key("Escape");
  await record("alert-cancel");
  await choose("Mark for review…");
  await key("Enter");
  await record("reviewed");
  await choose("Remove place…");
  await record("confirmation");
  await page.mouse.click(12, 12);
  await record("outside");
  await key("Escape");
  await record("confirmation-cancel");
  await choose("Remove place…");
  await key("Enter");
  await record("confirmation-return");
  await key("Escape");
  await choose("Remove place…");
  await button(page, "Remove").click();
  await record("removed");
  assert.equal(await row(page, "Larch").count(), 0);
  await key("ArrowDown");
  await record("navigate");
  assert.equal(Object.keys(trace).length, states.length);
  return trace;
}

async function settings(page, theme, gpu) {
  const {states} = await load("library-settings/" + theme + "/swiftui/observations.json");
  const trace = {};
  const trigger = tab => button(tab, "Open Settings");
  const modal = tab => tab.getByRole("dialog", {name: "Library Settings"});
  const summary = tab => tab.locator(".settings-bar [data-summary]");
  const input = tab => modal(tab).getByRole("textbox", {name: "Profile"});
  async function record(name, tab = page) {
    const frame = states[Object.keys(trace).length];
    assert.equal(frame.state, name);
    const open = await modal(tab).isVisible();
    assert.equal(open, frame.title !== "Place Library");
    assert.equal(tab.context().pages().length + Number(open), frame.windows);
    const value = await (open ? modal(tab).locator("[data-summary]") : summary(tab)).textContent();
    assert(frame.labels.includes(value), name + ": " + value);
    const focus = await tab.evaluate(() => document.activeElement.getAttribute("name") ||
      document.activeElement.getAttribute("role") || document.activeElement.localName);
    if (open) {
      assert(await modal(tab).evaluate(el => el.matches(":modal") && el.contains(document.activeElement)));
      // Role queries may include inert nodes. Exercise actual focus isolation.
      assert(await tab.locator('[type=search]').evaluate(el => {
        const active = document.activeElement;
        el.focus();
        return active === document.activeElement;
      }));
    } else {
      assert(frame.labels.includes(await tab.locator("[data-count]").textContent()));
      assert.equal(await tab.locator(".place-preview").isVisible(), frame.labels.includes("Still water"));
    }
    trace[name] = {value, focus, open};
  }
  await list(page).focus();
  await record("library");
  const before = await row(page, "Lake").evaluate(el => parseFloat(getComputedStyle(el).fontSize));
  const glass = page.locator("#lens");
  // Compare only the toolbar, excluding changed labels and the dialog.
  const crop = () => page.getByRole("group", {name: "Place navigation"}).screenshot();
  const original = gpu && await crop();
  await list(page).press("Control+,");
  assert(await focused(input(page)));
  assert(await input(page).evaluate(el => el.selectionStart === 0 && el.selectionEnd === el.value.length));
  await record("opened");
  await page.keyboard.press("Control+,");
  await record("reused");
  const tab = await tabKey(page);
  await page.keyboard.type("atlas");
  await page.keyboard.press(tab);
  assert(await focused(modal(page).getByRole("switch", {name: "Show previews"})));
  await page.keyboard.press("Space");
  await page.keyboard.press(tab);
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Escape");
  const medium = modal(page).getByRole("radio", {name: "Medium", checked: true});
  assert(await focused(medium), "Escape cancelled the size preview without leaving Settings");
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Space");
  await page.keyboard.press(tab);
  const strength = modal(page).getByRole("slider", {name: "Glass strength", exact: true});
  assert(await focused(strength));
  await strength.press("End");
  for (let n = 0; n < 25; n++) await strength.press("ArrowLeft");
  assert.equal(await strength.getAttribute("aria-valuetext"), "75%");
  await record("tracking");
  await strength.press("End");
  await record("edited");
  await page.keyboard.press("Escape");
  assert(await focused(list(page)));
  await record("returned");
  assert(await row(page, "Lake").evaluate((el, size) => parseFloat(getComputedStyle(el).fontSize) > size, before));
  if (gpu) {
    assert(await glass.isVisible());
    assert(!original.equals(await crop()), "The live glass must respond to the strength setting");
  }
  await page.keyboard.press("p");
  await record("typed");
  assert.equal(await find(page).inputValue(), "");
  await find(page).press("p");
  await record("refocused");
  await trigger(page).press("Enter");
  await record("linked");
  await button(page, "Done").press("Enter");
  assert(await focused(trigger(page)));
  await record("closed");
  const [other] = await Promise.all([
    page.context().waitForEvent("page"), page.getByRole("link", {name: "New library tab"}).press("Enter"),
  ]);
  const synced = async (tab, value) => tab.waitForFunction(expected =>
    document.querySelector(".settings-bar [data-summary]")?.textContent === expected, value);
  await synced(other, trace.edited.value);
  await record("second", other);
  await trigger(other).press("Enter");
  await record("second-link", other);
  await other.keyboard.press("Escape");
  assert(await focused(trigger(other)));
  await record("second-return", other);
  assert.equal(Object.keys(trace).length, states.length);

  // An edit in a second tab reaches the original without leaking selection or interim IME text.
  await other.setViewportSize({width: 320, height: 480});
  await other.evaluate(() => { document.documentElement.style.fontSize = "32px"; });
  await trigger(other).click();
  assert(await modal(other).evaluate(el => el.scrollWidth <= el.clientWidth + 1));
  await input(other).evaluate(el => {
    el.dispatchEvent(new CompositionEvent("compositionstart"));
    el.value = "unfinished";
    el.dispatchEvent(new InputEvent("input", {isComposing: true}));
  });
  assert.equal(await summary(other).textContent(), trace.edited.value);
  await input(other).evaluate(el => {
    el.value = "東京";
    el.dispatchEvent(new CompositionEvent("compositionend"));
  });
  await synced(page, trace.edited.value.replace("atlas", "東京"));
  assert.equal(await find(page).inputValue(), "p");
  assert.equal(await find(other).inputValue(), "");
  await other.close();
  await page.bringToFront();
  return trace;
}

// Use another field as an ordered marker on the same BroadcastChannel.
// This tests both preview isolation and supersession without sleep timers.
export async function sharedSettings(page) {
  const peer = await page.context().newPage();
  const field = tab => tab.locator("#glass-strength");
  const send = (type, fraction) => field(page).evaluate((el, [type, fraction]) => {
    const box = el.getBoundingClientRect();
    el.dispatchEvent(new PointerEvent(type, {pointerType:"pen",pointerId:5,isPrimary:true,
      bubbles:true,cancelable:true,clientX:box.x+box.width*fraction,clientY:box.y+box.height/2}));
    return el.getAttribute("aria-valuetext");
  },[type,fraction]);
  const sync = async (from,to) => {
    const checked = await from.locator("[name=previews]").evaluate(el => { el.click(); return el.checked; });
    await to.waitForFunction(value => document.querySelector("[name=previews]").checked === value, checked);
  };
  try {
    await peer.goto(url.href);
    await page.goto(url.href);
    await button(page, "Open Settings").click();
    await send("pointerdown",.5);
    assert.equal(await send("pointermove",1),"100%");
    await sync(page,peer);
    const isolated = await field(peer).inputValue();
    assert.equal(isolated,"50","A live preview leaked to the other tab");
    await sync(peer,page);
    assert.equal(await field(page).inputValue(),"100","An unrelated edit displaced the preview");
    assert.equal(await send("pointercancel",1),"50%");

    // Another tab commits the exact value under this tip. A late move
    // or cancellation must not undo that commit or steal the next edit.
    await send("pointerdown",.5);
    await send("pointermove",1);
    await field(peer).evaluate(el => {
      el.value = "100";
      for (const type of ["input","change"]) el.dispatchEvent(new Event(type,{bubbles:true}));
    });
    await sync(peer,page);
    assert.equal(await send("pointermove",.2),"100%");
    assert.equal(await send("pointercancel",.2),"100%");
    const remote = await field(page).inputValue();
    assert.equal(remote,"100");
    await send("pointerdown",1);
    await send("pointermove",0);
    await send("pointerup",0);
    await sync(page,peer);
    const committed = await field(peer).inputValue();
    assert.equal(committed,"0");

    // An IME restores the pre-edit text when the user cancels. Keep any
    // intervening profile update and let a subsequent composition commit.
    const profile = tab => tab.locator("[name=profile]");
    const compose = () => profile(page).evaluate(el => {
      el.dispatchEvent(new CompositionEvent("compositionstart"));
      el.value = "unfinished";
      el.dispatchEvent(new InputEvent("input",{isComposing:true}));
    });
    const finish = text => profile(page).evaluate((el,text) => {
      el.value = text;
      el.dispatchEvent(new CompositionEvent("compositionend"));
      el.dispatchEvent(new InputEvent("input"));
    },text);
    const before = await profile(page).inputValue();
    await compose();
    await profile(peer).evaluate(el => {
      el.value = "Studio";
      el.dispatchEvent(new InputEvent("input"));
    });
    await sync(peer,page);
    assert.equal(await profile(page).inputValue(),"unfinished");
    await finish(before);
    const cancelled = await profile(page).inputValue();
    assert.equal(cancelled,"Studio","Cancelling composition lost the other tab's profile");
    await sync(page,peer);
    assert.equal(await profile(peer).inputValue(),cancelled);
    await compose();
    await finish("東京");
    await sync(page,peer);
    const saved = await profile(peer).inputValue();
    assert.equal(saved,"東京");
    return {strength:{isolated,remote,committed},profile:{cancelled,saved}};
  } finally { await peer.close(); }
}

// A new tap on an invisible row is deliberately ignored during the reveal.
// Wait on the actual effect so reduced motion and keyboard handoff stay immediate.
async function tapCommand(page,name) {
  const item = page.getByRole("menuitem",{name});
  await item.evaluate(el=>Promise.allSettled(el.closest('[role="menu"]').getAnimations().map(a=>a.finished)));
  await item.tap();
}

async function mobileControls(page) {
  const title = () => page.locator("[data-title]").innerText();
  await button(page, "Next").tap();
  assert.equal(await title(), "Lagoon");
  await button(page, "Previous").tap();
  assert.equal(await title(), "Lake");
  await row(page, "Lagoon").tap();

  // Open actions on another place. The original release, compatibility
  // click and cancellation must all leave Lagoon selected.
  const pine = row(page, "Pine");
  await pine.scrollIntoViewIfNeeded();
  const box = await pine.boundingBox();
  const x = box.x + box.width / 2, y = box.y + box.height / 2;
  const chromium = page.context().browser().browserType().name() === "chromium";
  const menu = page.getByRole("menu", {name: "Pine"});
  if (chromium) {
    const session = await page.context().newCDPSession(page);
    await session.send("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [{x, y}]});
    await menu.waitFor();
    await session.send("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []});
    await session.detach();
  } else {
    const contact = {pointerType: "touch", pointerId: 42, isPrimary: true, clientX: x, clientY: y};
    await pine.dispatchEvent("pointerdown", contact);
    await menu.waitFor();
    await pine.dispatchEvent("pointerup", contact);
    await pine.dispatchEvent("click");
  }
  assert.equal(await title(), "Lagoon");
  await tapCommand(page,"Remove place…");
  assert(await page.getByRole("dialog", {name: "Remove Pine?"}).isVisible());
  await button(page, "Cancel").tap();
  assert(await focused(list(page)));
  assert.equal(await title(), "Lagoon");
  assert.equal(await page.getByRole("option").count(), 4);

  const opener = button(page, "Open Settings");
  const settings = page.getByRole("dialog", {name: "Library Settings"});
  const preview = settings.getByRole("switch");
  const large = settings.getByRole("radio", {name: "Large"});
  const slider = settings.getByRole("slider");
  await opener.tap();
  await preview.tap();
  await large.tap();
  const rollback = await slider.evaluate(el => {
    const b = el.getBoundingClientRect();
    const send = (type, x) => {
      el.dispatchEvent(new PointerEvent(type, {pointerType: "touch", pointerId: 61,
        isPrimary: true, bubbles: true, cancelable: true, clientX: x, clientY: b.y + b.height / 2}));
      return el.getAttribute("aria-valuetext");
    };
    const middle = b.x + b.width / 2;
    return [send("pointerdown", middle), send("pointermove", b.right - 2), send("pointercancel", middle)];
  });
  assert.deepEqual(rollback, ["50%", "100%", "50%"]);
  assert.match(await settings.locator("[data-summary]").innerText(), /50%$/);
  const track = await slider.boundingBox();
  await slider.tap({position: {x: track.width - 3, y: track.height / 2}});
  await button(page, "Done").tap();
  await settings.waitFor({state: "hidden"});
  assert(await focused(opener));
  const summary = await page.locator(".settings-bar [data-summary]").innerText();
  assert.equal(summary, "Home · Previews off · Large · 100%");
  assert.equal(await title(), "Lagoon");
  assert(await page.locator(".place-preview").isHidden());
  await opener.tap();
  assert.equal(await preview.isChecked(), false);
  assert.equal(await large.getAttribute("aria-checked"), "true");
  assert.equal(await slider.getAttribute("aria-valuetext"), "100%");
  await button(page, "Done").tap();
  return {hold: chromium ? "CDP touch" : "pointer events", cancelledRemoval: "Pine",
    selection: await title(), rollback, reopened: summary};
}

async function mobile(page) {
  await page.setViewportSize({width: 375, height: 812});
  const controls = await mobileControls(page);
  await button(page, "Place actions").tap();
  await tapCommand(page,"Remove place…");
  await button(page, "Cancel").tap();
  assert(await focused(list(page)));
  assert.equal(await page.locator("[data-title]").innerText(), "Lagoon");
  await find(page).evaluate(el => {
    el.dispatchEvent(new CompositionEvent("compositionstart"));
    el.value = "z";
    el.dispatchEvent(new InputEvent("input", {isComposing: true}));
  });
  assert.equal(await page.getByRole("option").count(), 4);
  await find(page).dispatchEvent("compositionend");
  assert.equal(await page.getByRole("option").count(), 0);
  for (const label of ["Previous", "Next", "Place actions"]) assert(await button(page, label).isDisabled());
  await find(page).fill("LA");
  assert.equal(await page.getByRole("option").count(), 3);
  assert.equal(await page.locator("[data-title]").innerText(), "Lagoon");
  await page.setViewportSize({width: 320, height: 740});
  await page.evaluate(() => { document.documentElement.style.fontSize = "32px"; });
  assert(await page.locator(".split").evaluate(el => el.scrollWidth <= el.clientWidth + 1));
  await button(page, "Place actions").tap();
  const menu = page.getByRole("menu");
  // Firefox can deliver the scroll that revealed the button after the tap.
  // Also move it deliberately. A visible trigger should keep its menu.
  await page.evaluate(() => {
    window.scrollBy(0, 12);
    return new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
  });
  const bounds = await menu.boundingBox();
  assert(bounds && bounds.x >= 0 && bounds.x + bounds.width <= 320 && bounds.y >= 0 && bounds.y + bounds.height <= 740);
  await tapCommand(page,"Mark for review…");
  await button(page, "Mark reviewed").tap();
  assert.equal(await page.locator("[data-totals]").innerText(), "Reviews: 1 · Removed: 0");
  assert(await focused(list(page)));
  await page.keyboard.press(await tabKey(page));
  assert(await focused(page.getByRole("link", {name: "New library tab"})));
  await button(page, "Place actions").tap();
  await tapCommand(page,"Remove place…");
  const removal = page.getByRole("dialog", {name: "Remove Lagoon?"});
  await removal.getByRole("button", {name: "Remove", exact: true}).tap();
  assert(await focused(list(page)));
  assert.equal(await page.getByRole("option").count(), 2);
  assert.equal(await page.locator("[data-title]").innerText(), "No selection");
  const totals = await page.locator("[data-totals]").innerText();
  assert.equal(totals, "Reviews: 1 · Removed: 1");
  return {...controls, totals};
}

export async function checkLibrary(browser, gpu) {
  const result = {version: browser.version(), surface: gpu ? "WebGPU" : "opaque"};
  for (const colorScheme of ["light", "dark"]) {
    const deviceScaleFactor = colorScheme === "light" ? 1.5 : 2;
    const context = await browser.newContext({colorScheme, hasTouch: true, deviceScaleFactor,
      viewport: {width: 1180, height: 960}});
    try {
      const errors = [];
      context.setDefaultTimeout(8000);
      context.on("weberror", e => errors.push(e.error().message));
      if (!gpu) await context.addInitScript(disableGlassAPIs);
      const page = await context.newPage();
      await page.goto(url.href);
      await page.waitForFunction(() => !document.querySelector("[data-renderer]").textContent.startsWith("Checking"));
      assert.equal(await page.locator("#lens").isVisible(), gpu);
      if (gpu) {
        assert(await page.locator("#lens").evaluate(el => el.width === Math.round(el.getBoundingClientRect().width * devicePixelRatio)));
        await page.emulateMedia({forcedColors: "active"});
        await page.locator("#lens").waitFor({state: "hidden"});
        await page.emulateMedia({forcedColors: "none"});
        await page.locator("#lens").waitFor();
      }
      const nav = await navigation(page, colorScheme);
      await page.reload();
      const rows = await actions(page, colorScheme);
      await page.reload();
      const controls = await mobile(page);
      await page.goto(url.href);
      await page.setViewportSize({width: 1180, height: 960});
      if (gpu) await page.locator("#lens").waitFor();
      const edits = await settings(page, colorScheme, gpu);
      if (colorScheme === "dark") {
        await page.goto("about:blank");
        result.sharedSettings = await sharedSettings(page);
      }
      assert.deepEqual(errors, []);
      if (!result.navigation) Object.assign(result, {navigation: nav, actions: rows, settings: edits});
      else {
        assert.deepEqual(nav, result.navigation);
        assert.deepEqual(rows, result.actions);
        assert.deepEqual(edits, result.settings);
      }
      result[colorScheme] = {deviceScaleFactor, touchEmulation: true, controls, syntheticComposition: true, enlargedTextWidth: 320};
      console.log(browser.browserType().name(), colorScheme, "13 Library states, 16 row actions, 13 Settings states and mobile checks passed");
    } finally {
      await context.close();
    }
  }
  return result;
}
