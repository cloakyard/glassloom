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
  await page.keyboard.press("Tab");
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
      assert(await focused(page.getByRole("menu", {name: title})));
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
  await key("ArrowDown");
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

async function mobile(page) {
  await page.setViewportSize({width: 375, height: 812});
  await row(page, "Lagoon").tap();
  await button(page, "Place actions").tap();
  await page.getByRole("menuitem", {name: "Remove place…"}).tap();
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
  await page.getByRole("menuitem", {name: "Mark for review…"}).tap();
  await button(page, "Mark reviewed").tap();
  assert.equal(await page.locator("[data-totals]").innerText(), "Reviews: 1 · Removed: 0");
  assert(await focused(list(page)));
  await page.keyboard.press("Tab");
  assert(await focused(page.getByRole("link", {name: "New library tab"})));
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
      if (!gpu) await context.addInitScript(() => Object.defineProperty(navigator, "gpu", {value: undefined}));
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
      await mobile(page);
      assert.deepEqual(errors, []);
      if (!result.navigation) Object.assign(result, {navigation: nav, actions: rows});
      else {
        assert.deepEqual(nav, result.navigation);
        assert.deepEqual(rows, result.actions);
      }
      result[colorScheme] = {deviceScaleFactor, touchEmulation: true, syntheticComposition: true, enlargedTextWidth: 320};
      console.log(browser.browserType().name(), colorScheme, "13 Library states, 16 row actions and mobile checks passed");
    } finally {
      await context.close();
    }
  }
  return result;
}
