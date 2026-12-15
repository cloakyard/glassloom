import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";

const url = new URL("/showcase/search/", process.env.SITE_URL || "http://localhost:4321");
const read = name => readFile(new URL("../../" + name, import.meta.url), "utf8");
const lines = async name => (await read(name)).trim().split("\n");
const search = "evidence/interaction/search/";
const states = await lines(search + "linux/light/x11-1/states.txt");
const swift = await lines(search + "light/swiftui/states.txt");
const librarySteps = await lines("reference/interaction/search.steps");
const toolbarSteps = await lines("ports/toolbar_search.steps");
const toolbar = JSON.parse(await read("evidence/interaction/adaptive-toolbar/search/linux/x11/1/tree.json"));
const keys = {enter: "Enter", escape: "Escape", backspace: "Backspace", "shift-left": "Shift+ArrowLeft",
  up: "ArrowUp", down: "ArrowDown", "ctrl-pageup": "Control+PageUp", "ctrl-pagedown": "Control+PageDown"};

function snapshot() {
  const get = selector => document.querySelector(selector);
  const input = get("#query"), list = get("#suggestions");
  const id = input.getAttribute("aria-activedescendant");
  const cursor = id && document.getElementById(id);
  const query = input.value, scope = [...document.querySelectorAll("[name=scope]")].findIndex(node => node.checked);
  const active = document.activeElement === input;
  const count = get("#results").childElementCount;
  const presented = !get("[data-scopes]").hidden;
  const items = [...list.children];
  const box = list.getBoundingClientRect(), row = cursor?.getBoundingClientRect();
  return {
    state: "query=" + query + " scope=" + scope + " count=" + count + " presented=" + presented,
    active, query, scope, options: items.map(node => node.textContent),
    selected: items.filter(node => node.ariaSelected === "true").map(node => node.textContent),
    expanded: input.getAttribute("aria-expanded"), highlight: cursor?.textContent,
    visible: !id || !!row && row.top >= box.top - 1 && row.bottom <= box.bottom + 1,
    selection: input.selectionStart === input.selectionEnd ? [] : [[input.selectionStart, input.selectionEnd]],
    scrolled: list.scrollTop > 0, empty: !get("[data-unavailable]").hidden,
    fits: document.documentElement.scrollWidth <= innerWidth,
  };
}

async function library(page, accelerated) {
  const highlights = {};
  const sky = () => page.locator(".scene canvas").first().evaluate(async canvas => {
    // Wait for the coalesced surface draw before sampling the source art.
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    return [...canvas.getContext("2d").getImageData(2, 2, 1, 1).data];
  });
  const lake = await sky();
  assert.equal(librarySteps.length, states.length);
  for (const [i, line] of librarySteps.entries()) {
    const [step, key] = line.split(" ");
    if (["focus", "refocus"].includes(step)) await page.locator("#query").click();
    else if (step === "water") await page.locator("label").getByText("Water", {exact: true}).click();
    else if (step === "clear") await page.getByRole("button", {name: "Clear search"}).click();
    else if (key) await page.keyboard.press(keys[key] ?? key);
    const shot = await page.evaluate(snapshot);
    const label = step + " " + shot.state;
    for (const trace of [swift, states]) assert.equal(label, trace[i].replace(/ submits=\d+/, ""));
    assert.equal(shot.active, shot.state.endsWith("true"), step + " focus");
    assert.equal(shot.empty, step === "miss");
    if (shot.highlight) highlights[step] = shot.highlight;
    if (step === "second") {
      assert.notDeepEqual(await sky(), lake, "Lagoon should preview before submission");
      const transparent = await page.locator("#suggestions").evaluate(el =>
        getComputedStyle(el).backgroundColor === "rgba(0, 0, 0, 0)");
      assert.equal(transparent, accelerated, "The list must reveal the live material or use an opaque fallback");
    }
    if (step === "previous") assert.deepEqual(await sky(), lake, "Returning to Lake should restore the original art");
    if (step === "miss") {
      const region = page.getByRole("region", {name: "No results for “laz”"});
      assert(await region.getByRole("button", {name: "Show places"}).isVisible());
    }
  }
  assert.deepEqual(highlights, {next: "Lake", second: "Lagoon", previous: "Lake", again: "Lagoon"});
  return {states: states.length, highlights, compared: "query, scope, result count and presentation against SwiftUI and Linux X11"};
}

async function adaptive(page) {
  const input = page.locator("#query");
  await page.locator("#collection").selectOption({label: "Toolbar"});
  await input.focus();
  const widths = {middle: 520, compact: 360, narrow: 240, restored: 1060, tiny: 210, shrink: 240, wide: 1060};
  const skipped = ["more", "all", "dismiss", "return", "tab", "back"];
  const accepted = [];
  let compared = 0;
  assert.equal(toolbarSteps.length, toolbar.length);
  for (const [i, line] of toolbarSteps.entries()) {
    const [step, key] = line.split(":");
    assert.equal(toolbar[i].step, step);
    if (skipped.includes(step)) continue; // Toolbar overflow and menu traversal belong to a separate control.
    if (widths[step]) {
      await page.setViewportSize({width: widths[step], height: 880});
      // A viewport change can finish before the surface paints. Check each
      // backing store at the new size before sampling focus or clicking again.
      await page.waitForFunction(width => innerWidth === width &&
        [...document.querySelectorAll(".scene canvas:not([hidden])")].every(canvas => {
          const rect = canvas.getBoundingClientRect();
          return canvas.width === Math.round(rect.width * devicePixelRatio) &&
            canvas.height === Math.round(rect.height * devicePixelRatio);
        }), widths[step]);
    } else if (step === "reopen" || step === "refocus") await input.click();
    else if (step === "water") await page.getByRole("radio", {name: "Water"}).click();
    else if (step === "pointer") await page.getByRole("option", {name: "Lake"}).click();
    else if (step === "act-all") await page.getByRole("radio", {name: "All", exact: true}).evaluate(el => el.click());
    else if (step === "act-lake") await page.getByRole("option", {name: "Lake"}).evaluate(el => el.click());
    else if (key) await page.keyboard.press(keys[key] ?? key);
    const shot = await page.evaluate(snapshot);
    const controls = toolbar[i].controls ?? toolbar[i].early;
    const options = controls.filter(row => row.role === "list item");
    const scope = controls.filter(row => row.role === "radio button").findIndex(row => row.chosen);
    assert.equal(shot.active, scope !== -1, step + " editor focus");
    if (scope !== -1) assert.equal(shot.scope, scope, step);
    assert.equal(shot.query, controls[0].value, step);
    if (controls[0].selections.length) assert.deepEqual(shot.selection, controls[0].selections, step);
    assert.deepEqual(shot.options, options.map(row => row.label), step);
    assert.equal(shot.expanded, String(options.length > 0), step);
    assert.deepEqual(shot.selected, options.filter(row => row.chosen).map(row => row.label), step);
    assert.equal(shot.highlight, shot.selected[0], step);
    assert(shot.visible, step + " active descendant outside popup");
    if (["bottom", "eighth"].includes(step)) assert(shot.scrolled, step);
    if (["accept", "last", "pointer", "act-lake"].includes(step)) accepted.push(shot.query);
    compared++;
  }
  return {compared, skipped, widths, accepted, activation: "keyboard, pointer and DOM click"};
}

export async function checkSearch(browser, accelerated) {
  const touch = await touchSearch(browser);
  const page = await browser.newPage({viewport: {width: 1060, height: 880}});
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.setDefaultTimeout(7000);
  if (!accelerated) await page.addInitScript(() => Object.defineProperty(navigator, "gpu", {value: undefined}));
  try {
    await page.goto(url.href);
    await page.locator("#finder").waitFor();
    await page.waitForFunction(() => /^(WebGPU|Opaque)/.test(document.querySelector("#renderer").textContent));
    const report = {version: browser.version(), renderer: await page.locator("#renderer").textContent()};
    report.library = await library(page, accelerated);
    await page.goto("about:blank");
    await page.goto(url.href);
    await page.locator("#finder").waitFor();
    report.toolbar = await adaptive(page);
    const editor = page.locator("#query");
    await editor.fill("la");
    await page.keyboard.press("Escape");
    assert.equal(await editor.inputValue(), "la");
    assert.equal(await editor.getAttribute("aria-expanded"), "false");
    await page.keyboard.press("Escape");
    assert.equal(await editor.inputValue(), "");
    await page.setViewportSize({width: 320, height: 800});
    await page.emulateMedia({colorScheme: "dark"});
    await page.addStyleTag({content: "html { font-size: 32px !important; }"});
    const term = "<b>لا نتائج</b>" + "水".repeat(40) + "x".repeat(55);
    await editor.fill(term);
    assert.equal(await page.locator("[data-query]").textContent(), term);
    assert((await page.evaluate(snapshot)).fits);
    await page.getByRole("button", {name: "Show places"}).click();
    const recovered = await page.evaluate(snapshot);
    assert(recovered.active && !recovered.empty && recovered.query === "");
    assert.equal(await page.locator("#results li").count(), 8);
    assert.equal(await page.locator(".scene canvas").last().isVisible(), accelerated);
    assert.deepEqual(errors, []);
    console.log(browser.browserType().name(), "search passed", report.library.states, report.toolbar.compared);
    return {...report, touch, recovery: "320px dark, 200% text, mixed scripts and literal markup, restore focus and all eight results"};
  } finally { await page.close(); }
}

async function touchSearch(browser) {
  const page = await browser.newPage({viewport: {width: 390, height: 840}, hasTouch: true, deviceScaleFactor: 2});
  page.setDefaultTimeout(7000);
  try {
    await page.addInitScript(() => Object.defineProperty(navigator, "gpu", {value: undefined}));
    await page.goto(url.href);
    const input = page.getByRole("combobox", {name: "Find places"});
    await input.tap();
    await page.keyboard.insertText("l");
    await page.locator("label").getByText("Water", {exact: true}).tap();
    const filtered = await page.evaluate(snapshot);
    assert(filtered.active && filtered.scope === 1 && filtered.query === "l");
    assert.deepEqual(filtered.options, ["Lake", "Lagoon"]);
    await page.getByRole("option", {name: "Lagoon"}).tap();
    assert.equal(await input.inputValue(), "Lagoon");
    assert.equal(await input.getAttribute("aria-expanded"), "false");
    await page.getByRole("button", {name: "Clear search"}).tap();
    await page.keyboard.insertText("zz");
    await page.getByRole("button", {name: "Show places"}).tap();
    const result = await page.evaluate(snapshot);
    assert(result.active && result.scope === 1 && result.query === "" && !result.empty);
    assert.deepEqual(await page.locator("#results strong").allTextContents(), ["Lake", "Lagoon"]);
    return "Emulated touch at 390px and 2×, opaque. Scope label, Lagoon completion, clear and recovery with Water preserved.";
  } finally { await page.close(); }
}
