import {tabKey} from "./tab-key.mjs";
import {disableGlassAPIs} from "./opaque-rendering.mjs";
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";

const url = new URL("/showcase/navigation/", process.env.SITE_URL || "http://localhost:4321");
const recording = path => readFile(new URL("../../evidence/interaction/navigation/" + path, import.meta.url), "utf8");
const reference = JSON.parse(await recording("results.json"));
const button = (page, name) => page.getByRole("button", {name, exact: true});
const tab = (page, name) => page.getByRole("tab", {name, exact: true});
const focused = el => el.evaluate(node => document.activeElement === node);
const wide = {width: 1024, height: 860};

// Read the visible destination and control states independently of the
// session snapshot. A hidden tab still has to preserve its path.
async function state(page) {
  return page.locator(".browser").evaluate(root => {
    const selected = root.querySelector('[role=tab][aria-selected=true]');
    const all = selector => [...root.querySelectorAll(selector)];
    const visible = el => el.getClientRects().length > 0;
    const panel = all("[role=tabpanel]").filter(visible);
    const title = all("h2").filter(visible);
    const path = history.state.photos.stack.path;
    const folder = root.querySelector("[data-folder]:disabled").dataset.folder;
    const sidebar = root.querySelector("[data-sidebar]");
    const tab = Number(selected.id === "folders");
    const captions = {root: "Library", album: "Landscapes", photo: "Alpine lake"};
    const route = tab ? (folder === "favorites" ? "photo" : "album") : path.at(-1) ?? "root";
    const split = sidebar.hidden ? "detail" : "all";
    const line = "tab=" + tab + " path=" + path.map(key => ({album: 1, photo: 2})[key]).join("/") +
      " folder=" + Number(folder === "favorites") + " split=" + split;
    return {
      line, title: title.map(el => el.innerText),
      expected: captions[route],
      tabs: all("[role=tab]").filter(el => el.tabIndex === 0).map(el => el.id),
      panel: panel.map(el => el.getAttribute("aria-labelledby")),
      selected: selected.id, controls: selected.getAttribute("aria-controls"), visible: panel.map(el => el.id),
      expanded: root.querySelector("[data-toggle-sidebar]").getAttribute("aria-expanded"),
      sidebar: visible(sidebar), focus: document.activeElement?.closest(".browser") ? document.activeElement.innerText : "",
    };
  });
}

async function compare(page, directory) {
  const lines = (await recording(directory + "/states.txt")).trim().split("\n");
  const samples = {};
  return async (step, last = false) => {
    const observed = await state(page);
    assert.equal(step + " " + observed.line, lines[Object.keys(samples).length]);
    assert.deepEqual(observed.panel, [observed.selected]);
    assert.deepEqual(observed.tabs, observed.panel);
    assert.deepEqual(observed.visible, [observed.controls]);
    assert.deepEqual(observed.title, [observed.expected]);
    if (observed.selected === "folders") assert.equal(observed.expanded, String(observed.sidebar));
    samples[step] = observed.line;
    if (last) assert.equal(Object.keys(samples).length, lines.length);
    return {samples, focus: observed.focus};
  };
}

async function pointer(page, theme) {
  const record = await compare(page, theme + "/swiftui");
  const swift = reference[theme].swiftui;
  const click = name => button(page, name).click();
  const center = async el => {
    await el.scrollIntoViewIfNeeded();
    const box = await el.boundingBox();
    return [box.x + box.width / 2, box.y + box.height / 2];
  };
  const disabled = async name => {
    const el = button(page, name);
    assert(await el.isDisabled());
    await page.mouse.click(...await center(el));
  };
  await record("root");
  await disabled("Back");
  await record("disabled-back");
  await page.mouse.move(...await center(button(page, "Open album")));
  await page.mouse.down();
  await page.mouse.move(12, 18, {steps: 4});
  await page.mouse.up();
  await record("cancel");
  for (const [name, step] of [["Open album", "album"], ["View photo", "photo"]]) {
    await click(name);
    await record(step);
  }
  await disabled("End of album");
  await record("disabled-link");
  for (const [name, step] of [["Back", "back"], ["View photo", "reopen"], ["Home", "home"], ["Restore", "restore"]]) {
    await click(name);
    await record(step);
  }
  await tab(page, "Folders").click();
  await record("folders");
  await click("Favorites");
  await record("favorites");
  const heading = page.getByRole("heading", {name: "Alpine lake"});
  const [before] = await center(heading);
  await click("Hide sidebar");
  await record("collapsed");
  const [after] = await center(heading);
  assert(Math.abs(before - after - swift.shift_pt) <= .5);
  await click("Show sidebar");
  await record("expanded");
  await tab(page, "Folders").click();
  await record("reselect");
  await tab(page, "Library").click();
  await record("library");
  await tab(page, "Folders").click();
  const {samples} = await record("retained", true);
  const changes = await page.evaluate(() => window.changes);
  assert.deepEqual(changes, swift.events);
  return {samples, events: changes.length, shift: before - after};
}

async function keyboard(page, theme) {
  const directory = "focus/keyboard-on/" + theme + "/swiftui";
  const record = await compare(page, directory);
  const focus = {};
  const key = chord => page.keyboard.press(chord);
  const next = await tabKey(page);
  async function step(name, expected, last = false) {
    const swift = JSON.parse(await recording(directory + "/" + name + ".json"));
    const observed = await record(name, last);
    const labels = swift.controls.filter(el => el.role === "AXButton");
    const buttons = page.locator(".browser").getByRole("button");
    assert.deepEqual(await buttons.evaluateAll(nodes => nodes.map(el => [el.innerText.trim(), !el.disabled])),
      labels.map(el => [el.name, el.enabled]), name);
    const active = swift.controls.find(el => el.selected);
    assert.equal(await page.getByRole("tab", {selected: true}).innerText(), active.name);
    assert.equal(observed.focus, expected ?? swift.focused.name, name);
    focus[name] = observed.focus;
  }
  await step("root");
  await tab(page, "Library").focus();
  await key(next);
  await step("focused-open");
  await key("Space");
  await step("opened-space");
  await key(next);
  await step("focused-back");
  await key("Space");
  // Move to an enabled link when Back becomes disabled at the root.
  await step("back-space", "Open album");
  await key("Enter");
  await step("reopen", "View photo");
  await key(next);
  await key("Shift+" + next);
  await step("focused-photo");
  await key("Space");
  await step("photo-space");
  await key("Shift+" + next);
  await key("ArrowRight");
  await step("folders", "Folders");
  await key(next);
  await key("Space");
  await step("favorites", "Hide sidebar");
  await tab(page, "Folders").press("Home");
  await step("library", "Library");
  await key("End");
  await step("retained", "Folders");
  await key("Space");
  await step("reselect", "Folders", true);
  await key("ArrowRight");
  assert(await focused(tab(page, "Library")));
  await page.locator("[role=tablist]").evaluate(el => el.dir = "rtl");
  await key("ArrowRight");
  assert(await focused(tab(page, "Folders")));
  return focus;
}

async function historyAndCompact(page) {
  const readout = page.locator("[data-location]");
  await page.goBack();
  assert.equal(await readout.innerText(), "Library / Landscapes / Alpine lake");
  await page.goForward();
  assert.equal(await readout.innerText(), "Folders / Favorites");
  await page.reload();
  await tab(page, "Folders").waitFor();
  assert.equal(await readout.innerText(), "Folders / Favorites");
  await button(page, "Landscapes").focus();
  await page.setViewportSize({width: 375, height: 790});
  const show = button(page, "Show sidebar");
  await show.waitFor();
  assert(await focused(show));
  await show.tap();
  await button(page, "Landscapes").tap();
  assert(await show.isVisible());
  assert.equal(await readout.innerText(), "Folders / Landscapes");
  await page.setViewportSize(wide);
  await button(page, "Hide sidebar").waitFor();
  await tab(page, "Library").tap();
  await button(page, "Back").tap();
  assert.equal(await readout.innerText(), "Library / Landscapes");
  await button(page, "Restore").tap();
  assert.equal(await readout.innerText(), "Library / Landscapes / Alpine lake");
  await page.setViewportSize({width: 320, height: 800});
  await page.evaluate(() => { document.documentElement.style.fontSize = "32px"; });
  const fits = () => page.locator(".browser").evaluate(el => el.scrollWidth <= el.clientWidth + 1);
  assert(await fits());
  await tab(page, "Folders").tap();
  await show.tap();
  assert(await fits());
}

export async function checkNavigation(browser, gpu, {webgl=false}={}) {
  const results = {version: browser.version(), surface: webgl ? "WebGL 2" : gpu ? "WebGPU" : "opaque"};
  for (const colorScheme of ["light", "dark"]) {
    const page = await browser.newPage({viewport: wide, colorScheme, hasTouch: true});
    const errors = [];
    page.on("pageerror", err => errors.push(err.message));
    page.setDefaultTimeout(8000);
    try {
      if (webgl) await page.addInitScript(()=>Object.defineProperty(navigator,"gpu",{value:undefined}));
      else if (!gpu) await page.addInitScript(disableGlassAPIs);
      await page.addInitScript(() => {
        window.changes = [];
        const push = history.pushState.bind(history);
        history.pushState = (state, ...args) => {
          push(state, ...args);
          const {tab, stack, split} = state.photos;
          const path = stack.path.map(key => key === "album" ? 1 : 2).join("/");
          window.changes.push("tab=" + Number(tab === "folders") + " path=" + path +
            " folder=" + Number(split.folder === "favorites") + " split=" + (split.collapsed ? "detail" : "all"));
        };
      });
      await page.goto(url.href);
      await page.waitForFunction(webgl => (webgl ? /^WebGL 2/ : /^(WebGPU|Opaque)/)
        .test(document.querySelector("[data-mode]").textContent),webgl);
      assert.equal(await page.locator("#lens").isVisible(), gpu);
      const trace = await pointer(page, colorScheme);
      if (gpu) {
        const lens = page.locator("#lens");
        await page.emulateMedia({forcedColors: "active"});
        await lens.waitFor({state: "hidden"});
        assert(await focused(tab(page, "Folders")));
        assert.equal((await state(page)).line, trace.samples.retained);
        await page.emulateMedia({forcedColors: "none"});
        await lens.waitFor();
      }
      await historyAndCompact(page);
      await page.setViewportSize(wide);
      await page.goto(url.href + "?keyboard");
      await tab(page, "Library").waitFor();
      const focus = await keyboard(page, colorScheme);
      assert.deepEqual(errors, []);
      results[colorScheme] = {...trace, focus, reload: true, history: true, emulatedTouch: true};
      console.log(browser.browserType().name(), colorScheme, "17 navigation states, 13 keyboard states, history and reflow passed");
    } finally {
      await page.close();
    }
  }
  return results;
}
