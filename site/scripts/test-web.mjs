import {tabKey} from "./tab-key.mjs";
import {disableGlassAPIs} from "./opaque-rendering.mjs";
import { checkLibrary } from "./test-library.mjs";
import { checkLayers } from "./test-layers.mjs";
import { checkNavigation } from "./test-navigation.mjs";
import { checkLayout } from "./test-layout.mjs";
import { checkFolders } from "./test-folders.mjs";
import { checkDrawing } from "./test-drawing.mjs";
import { checkMaterial } from "./test-material.mjs";
import { checkPalette } from "./test-palette.mjs";
import { checkSearch } from "./test-search.mjs";
import { checkAdaptive } from "./test-adaptive.mjs";
import { checkToolbar } from "./test-toolbar.mjs";
import { checkCollections } from "./test-collections.mjs";
import { checkScrollBars } from "./test-scroll-bars.mjs";
import { checkSplits } from "./test-splits.mjs";
import { checkAtlas } from "./test-atlas.mjs";
import { checkTable } from "./test-table.mjs";
import { checkAlmanac } from "./test-almanac.mjs";
import { checkTouch } from "./test-touch.mjs";
import { checkPaths } from "./test-paths.mjs";
import { checkDaybreak } from "./test-daybreak.mjs";
import { checkFolio } from "./test-folio.mjs";
import { checkQuill } from "./test-quill.mjs";
import { checkNotebook } from "./test-notebook.mjs";
import { checkStudio } from "./test-studio.mjs";
import { checkShapes } from "./test-shapes.mjs";
import { checkDispatch } from "./test-dispatch.mjs";
import { checkLightbox, checkPostcard } from "./test-device-actions.mjs";
import assert from "node:assert/strict";
import { chromium, firefox, webkit } from "playwright";
import { mkdir, readFile, writeFile } from "node:fs/promises";

const url = new URL("/showcase/web/", process.env.SITE_URL || "http://localhost:4321");
const path = file => new URL("../../" + file, import.meta.url);
const steps = (await readFile(path("ports/preferences-availability.steps"), "utf8")).trim().split("\n");
const mac = JSON.parse(await readFile(path("evidence/interaction/preferences-availability/mac/observations.json")));
assert.deepEqual(steps.map(line => line.split(":")[0]), mac.map(row => row.state));
const results = {};
const library = {};
const navigation = {};
const layout = {};
const folders = {};
const drawing = {};
const materials = {};
const palette = {};
const search = {};
const adaptive = {};
const toolbar = {};
const collections = {};
const scrollBars = {};
const splits = {};
const atlas = {};
const table = {};
const almanac = {};
const touch = {};
const paths = {};
const daybreak = {};
const folio = {};
const quill = {};
const notebook = {};
const studio = {};
const shapes = {};
const dispatch = {};
const lightbox = {};
const postcard = {};
const gpu = process.argv.includes("--webgpu");
const flags = ["--enable-unsafe-webgpu", "--use-angle=swiftshader", "--enable-features=Vulkan", "--use-vulkan=swiftshader"];

async function replay(page) {
  const tab = await tabKey(page);
  const keys = {tab, "shift-tab": "Shift+" + tab, escape: "Escape", left: "ArrowLeft",
    right: "ArrowRight", space: "Space"};
  const form = page.getByRole("form", {name: "Preferences"});
  const radio = name => form.getByRole("radio", {name});
  const previews = form.getByRole("switch", {name: mac[0].controls[0].name});
  const repeats = form.getByRole("spinbutton", {name: "Repeat alerts"});
  const volume = form.getByRole("slider", {name: "Alert volume"});
  await form.waitFor();
  for (const el of [previews, repeats, volume, form.getByRole("radiogroup", {name: "Notification sound"})]) {
    assert.equal(await el.count(), 1);
  }
  const exits = [], committed = {}, focused = {};
  let previous;
  for (const [index, line] of steps.entries()) {
    const [name, , , action] = line.split(":");
    const expected = mac[index];
    if (action === "1") await previews.focus();
    else if (action === "3") await form.locator('[role=radio][tabindex="0"]').focus();
    else if (/^(press|click|release)-/.test(action)) {
      const [kind, target] = action.split("-");
      const button = radio(target);
      await button.scrollIntoViewIfNeeded();
      const {x, y, width, height} = await button.boundingBox();
      await page.mouse.move(x + width / 2, y + height / 2);
      if (kind !== "release") await page.mouse.down();
      if (kind !== "press") await page.mouse.up();
    } else if (action) {
      await page.keyboard.press(keys[action] ?? action);
      if (["wrap-back", "wrap-forward", "section-back", "section-forward"].includes(name)) {
        // A web form must let Tab leave it. Check the exit, then re-enter from the opposite end.
        assert(await form.evaluate(el => !el.contains(document.activeElement)), name);
        exits.push(name);
        if (action === "shift-tab") await volume.focus();
        else if (name === "wrap-forward") await repeats.focus();
        else await radio("Drop").focus();
      }
    }
    const state = await form.evaluate(el => {
      const buttons = [...el.querySelectorAll("[role=radio]")];
      const fields = [el.elements.previews, el.elements.repeats, el.querySelector("[role=radiogroup]"), ...buttons, el.elements.volume];
      return {
        active: fields.indexOf(document.activeElement),
        values: fields.map(field => field.matches("button") ? Number(field.getAttribute("aria-checked") === "true")
          : field.type === "checkbox" ? Number(field.checked) : field.valueAsNumber ?? null),
        enabled: fields.map(field => !field.disabled && field.getAttribute("aria-disabled") !== "true"),
        pressed: buttons.filter(b => b.hasAttribute("data-pressed")).map(b => b.textContent),
        selected: el.elements.sound.value,
      };
    });
    assert.deepEqual(state.values, expected.controls.map(c => c.value ?? null), name + " values");
    assert.deepEqual(state.enabled, expected.controls.map(c => c.enabled), name + " availability");
    assert.deepEqual(state.pressed, ["hold", "drag"].includes(name) ? ["Ping"] : [], name + " press");
    const focus = expected.controls[state.active]?.name ?? null;
    assert.equal(focus, index ? expected.focused.name : null, name + " focus");
    assert.equal(state.selected, expected.controls.find(c => c.role === "AXRadioButton" && c.value).name);
    if (previous && previous !== state.selected) committed[name] = state.selected;
    previous = state.selected;
    focused[name] = focus;
  }
  assert.deepEqual(committed, {"choose-ping": "Ping", "choose-drop": "Drop"});
  await previews.focus();
  await page.keyboard.press("Space");
  assert.equal(await previews.isChecked(), false);
  await page.keyboard.press(tab);
  await page.keyboard.press("ArrowUp");
  assert.equal(await repeats.inputValue(), "2");
  await volume.focus();
  await page.keyboard.press("ArrowRight");
  assert.equal(await volume.inputValue(), "0.6");
  assert.equal(await form.locator("[name=percent]").innerText(), "60%");
  return {exits, committed, focused, edits: {previews: false, repeats: 2, volume: 0.6}};
}

// Destroy real test devices. Delay delivery of the replacement so the opaque
// interval can be exercised without relying on the speed of the GPU.
function observeDevices() {
  const request = GPUAdapter.prototype.requestDevice;
  const submit = GPUQueue.prototype.submit;
  window.devices = [];
  window.submits = 0;
  GPUQueue.prototype.submit = function (...args) {
    window.submits++;
    return submit.apply(this, args);
  };
  GPUAdapter.prototype.requestDevice = async function (...args) {
    const device = await request.apply(this, args);
    window.devices.push(device);
    if (window.devices.length === 2) await new Promise(resolve => { window.resumeGPU = resolve; });
    return device;
  };
}

async function checkRecovery(page, lens) {
  const volume = page.getByRole("slider", {name: "Alert volume"});
  const settings = () => page.locator("#preferences-web").evaluate(form => ({
    focus: document.activeElement?.name, volume: form.elements.volume.value,
    repeats: form.elements.repeats.value, sound: form.elements.sound.value,
    previews: form.elements.previews.checked,
  }));
  const before = await settings();
  assert.equal(before.focus, "volume");
  await page.evaluate(() => window.devices[0].destroy());
  await page.waitForFunction(() => !!window.resumeGPU);
  assert(await lens.isHidden());
  assert.deepEqual(await settings(), before);
  await page.keyboard.press("ArrowRight");
  assert.equal(await volume.inputValue(), "0.7");
  const edited = {...before, volume: "0.7"};
  const count = await page.evaluate(() => { window.resumeGPU(); return window.submits; });
  await lens.waitFor();
  assert.deepEqual(await settings(), edited);
  const idle = await page.evaluate(async () => {
    const start = window.submits;
    for (let i = 0; i < 6; i++) await new Promise(requestAnimationFrame);
    return {start, extra: window.submits - start};
  });
  assert(idle.start > count, "Replacement device must render");
  assert.equal(idle.extra, 0, "Idle frames must not resubmit the glass pass");
  await page.evaluate(() => window.devices[1].destroy());
  await page.getByText("Opaque · WebGPU unavailable", {exact: true}).waitFor();
  assert(await lens.isHidden());
  assert.deepEqual(await settings(), edited);
  assert.equal(await page.evaluate(() => window.devices.length), 2);
  await page.keyboard.press("ArrowLeft");
  assert.deepEqual(await settings(), before);
  return {deviceLosses: 2, replacements: 1, editedWhileOpaque: true, idleFrames: 6, idleSubmissions: idle.extra};
}

for (const engine of [chromium, firefox, webkit]) {
  const accelerated = gpu && engine === chromium;
  const browser = await engine.launch(accelerated ? {args: flags} : {});
  try {
    const page = await browser.newPage({viewport: {width: 1200, height: 960}});
    page.setDefaultTimeout(8000);
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    if (accelerated) await page.addInitScript(observeDevices);
    else await page.addInitScript(disableGlassAPIs);
    await page.goto(url.href);
    const lens = page.locator("#lens");
    await page.waitForFunction(() => !document.querySelector("#render-status").textContent.startsWith("Checking"));
    assert.equal(await lens.isVisible(), accelerated);
    if (accelerated) {
      const image = await lens.screenshot();
      await page.locator("#strength").press("End");
      await page.getByText("Frosted", {exact: true}).waitFor();
      const frost = await lens.screenshot();
      assert(!image.equals(frost));
      await page.locator("#shift").check();
      assert(!frost.equals(await lens.screenshot()));
      await page.locator("#opaque").check();
      await lens.waitFor({state: "hidden"});
      await page.locator("#opaque").uncheck();
      await lens.waitFor();
      await page.emulateMedia({forcedColors: "active"});
      await lens.waitFor({state: "hidden"});
      assert(await page.locator("#strength").isDisabled());
      await page.emulateMedia({forcedColors: "none"});
      await lens.waitFor();
    }
    const recording = await replay(page);
    if (accelerated) recording.recovery = await checkRecovery(page, lens);
    for (const width of [375, 320]) {
      await page.setViewportSize({width, height: 740});
      await page.emulateMedia({colorScheme: "dark", reducedMotion: "reduce"});
      assert(await page.locator(".web-trial").evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      assert(await page.getByRole("slider", {name: "Alert volume"}).evaluate(el => el === document.activeElement));
    }
    // A fresh activation must work after the click generated by a cancelled drag.
    const ping = page.getByRole("radio", {name: "Ping"});
    await ping.evaluate(el => el.click());
    assert.equal(await ping.getAttribute("aria-checked"), "true");
    await page.keyboard.press("ArrowLeft");
    const tab = await tabKey(page);
    await page.keyboard.press(tab);
    await page.keyboard.press("Shift+" + tab);
    assert(await ping.evaluate(el => el === document.activeElement));
    assert.deepEqual(errors, []);
    results[engine.name()] = {version: browser.version(), surface: accelerated ? "WebGPU" : "opaque", ...recording};
    console.log(engine.name(), steps.length, "Settings states, edits, narrow reflow passed");
    library[engine.name()] = await checkLibrary(browser, accelerated);
    navigation[engine.name()] = await checkNavigation(browser, accelerated);
    layout[engine.name()] = await checkLayout(browser, accelerated);
    folders[engine.name()] = await checkFolders(browser, accelerated);
    drawing[engine.name()] = await checkDrawing(browser, accelerated);
    materials[engine.name()] = await checkMaterial(browser, accelerated);
    palette[engine.name()] = await checkPalette(browser, accelerated);
    search[engine.name()] = await checkSearch(browser, accelerated);
    adaptive[engine.name()] = await checkAdaptive(browser, accelerated);
    toolbar[engine.name()] = await checkToolbar(browser, accelerated);
    collections[engine.name()] = await checkCollections(browser, accelerated);
    scrollBars[engine.name()] = await checkScrollBars(browser, accelerated);
    splits[engine.name()] = await checkSplits(browser, accelerated);
    atlas[engine.name()] = await checkAtlas(browser, accelerated);
    table[engine.name()] = await checkTable(browser, accelerated);
    almanac[engine.name()] = await checkAlmanac(browser, accelerated);
    touch[engine.name()] = await checkTouch(browser);
    paths[engine.name()] = await checkPaths(browser, accelerated);
    daybreak[engine.name()] = await checkDaybreak(browser, accelerated);
    folio[engine.name()] = await checkFolio(browser, accelerated);
    quill[engine.name()] = await checkQuill(browser, accelerated);
    notebook[engine.name()] = await checkNotebook(browser, accelerated);
    studio[engine.name()] = await checkStudio(browser, accelerated);
    shapes[engine.name()] = await checkShapes(browser, accelerated);
    dispatch[engine.name()] = await checkDispatch(browser, accelerated);
    lightbox[engine.name()] = await checkLightbox(browser, accelerated);
    postcard[engine.name()] = await checkPostcard(browser, accelerated);
    await checkLayers(browser, accelerated ? "WebGPU" : "Opaque");
    if (accelerated) await checkLayers(browser, "WebGL 2");
  } finally {
    await browser.close();
  }
}
if (process.argv.includes("--write")) {
  assert(gpu, "Record with --webgpu to include both render paths");
  await mkdir(path("evidence/web"), {recursive:true});
  await writeFile(path("evidence/web/preferences.json"), JSON.stringify(results, null, 2) + "\n");
  await writeFile(path("evidence/web/library.json"), JSON.stringify(library, null, 2) + "\n");
  await writeFile(path("evidence/web/navigation.json"), JSON.stringify(navigation, null, 2) + "\n");
  await writeFile(path("evidence/web/layout.json"), JSON.stringify(layout, null, 2) + "\n");
  await writeFile(path("evidence/web/folders.json"), JSON.stringify(folders, null, 2) + "\n");
  await writeFile(path("evidence/web/drawing.json"), JSON.stringify(drawing, null, 2) + "\n");
  await writeFile(path("evidence/web/material.json"), JSON.stringify(materials, null, 2) + "\n");
  await writeFile(path("evidence/web/palette.json"), JSON.stringify(palette, null, 2) + "\n");
  await writeFile(path("evidence/web/search.json"), JSON.stringify(search, null, 2) + "\n");
  await writeFile(path("evidence/web/adaptive.json"), JSON.stringify(adaptive, null, 2) + "\n");
  await writeFile(path("evidence/web/toolbar.json"), JSON.stringify(toolbar, null, 2) + "\n");
  await writeFile(path("evidence/web/collections.json"), JSON.stringify(collections, null, 2) + "\n");
  await writeFile(path("evidence/web/scroll-bars.json"), JSON.stringify(scrollBars, null, 2) + "\n");
  await writeFile(path("evidence/web/splits.json"), JSON.stringify(splits, null, 2) + "\n");
  await writeFile(path("evidence/web/atlas.json"), JSON.stringify(atlas, null, 2) + "\n");
  await writeFile(path("evidence/web/table.json"), JSON.stringify(table, null, 2) + "\n");
  await writeFile(path("evidence/web/almanac.json"), JSON.stringify(almanac, null, 2) + "\n");
  await writeFile(path("evidence/web/touch.json"), JSON.stringify(touch, null, 2) + "\n");
  await writeFile(path("evidence/web/paths.json"), JSON.stringify(paths, null, 2) + "\n");
  await writeFile(path("evidence/web/daybreak.json"), JSON.stringify(daybreak, null, 2) + "\n");
  await writeFile(path("evidence/web/folio.json"), JSON.stringify(folio, null, 2) + "\n");
  await writeFile(path("evidence/web/quill.json"), JSON.stringify(quill, null, 2) + "\n");
  await writeFile(path("evidence/web/notebook.json"), JSON.stringify(notebook, null, 2) + "\n");
  await writeFile(path("evidence/web/studio.json"), JSON.stringify(studio, null, 2) + "\n");
  await writeFile(path("evidence/web/shapes.json"), JSON.stringify(shapes, null, 2) + "\n");
  await writeFile(path("evidence/web/dispatch.json"), JSON.stringify(dispatch, null, 2) + "\n");
  await writeFile(path("evidence/web/lightbox.json"), JSON.stringify(lightbox, null, 2) + "\n");
  await writeFile(path("evidence/web/postcard.json"), JSON.stringify(postcard, null, 2) + "\n");
}
