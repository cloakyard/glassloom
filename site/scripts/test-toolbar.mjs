import {tabKey} from "./tab-key.mjs";
import {disableGlassAPIs} from "./opaque-rendering.mjs";
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";

const url = new URL("/showcase/toolbar/", process.env.SITE_URL || "http://localhost:4321");
const recording = async name => JSON.parse(await readFile(new URL(
  "../../evidence/interaction/adaptive-toolbar/" + name + ".json", import.meta.url)));
const edge = (await recording("edge/results")).swiftui;
const sweep = await recording("resize/swiftui/light/resize");
assert.deepEqual(sweep, await recording("resize/swiftui/dark/resize"));
assert.equal(sweep.length, 406);
const direction = await recording("direction/mac/light/direction/tree");
const route = Object.fromEntries(direction.map(({step, controls}) => [step, controls.find(c => c.focused)?.label]));

// Replay the recorded widths in one task. These are layout and focus
// samples, not a measurement of presentation time or real window dragging.
async function compareWidths(page, rtl) {
  const sweepWidths = sweep.map(row => row.width);
  const edgeRows = Object.values(edge).flatMap(frames => Object.entries(frames)
    .filter(([key]) => key === "start" || key.startsWith("held-")).map(([, row]) => row));
  const actual = await page.evaluate(({rtl, sweepWidths, heldWidths}) => {
    const bar = document.getElementById("commands");
    const slider = document.getElementById("width"), toggle = document.getElementById("rtl");
    toggle.checked = rtl;
    toggle.dispatchEvent(new Event("change"));
    const groups = [...bar.querySelectorAll(".gl-control-group")];
    const more = bar.querySelector("[data-more]");
    function measure(width) {
      slider.valueAsNumber = width - Number(slider.dataset.minWidth);
      slider.dispatchEvent(new Event("input", {bubbles: true}));
      const visible = groups.filter(g => !g.hidden).flatMap(g => [...g.children]);
      const inline = visible.map(el => el.dataset.command);
      if (!more.hidden) visible.push(more);
      const box = bar.getBoundingClientRect();
      const centers = visible.map(el => {
        const {x, width} = el.getBoundingClientRect();
        const center = x + width / 2;
        return rtl ? box.right - center : center - box.x;
      });
      return {inline, centers, focus: document.activeElement.getAttribute("aria-label")};
    }
    const runs = {};
    for (const target of ["Next", "Share"]) {
      measure(640);
      bar.querySelector('[data-command="' + target + '"]').focus();
      runs[target] = sweepWidths.map(measure);
    }
    const contact = {bubbles:true, cancelable:true, pointerType:"touch", isPrimary:true, pointerId:23};
    slider.dispatchEvent(new PointerEvent("pointerdown", contact));
    runs.held = heldWidths.map(measure);
    slider.dispatchEvent(new PointerEvent("pointercancel", contact));
    measure(640);
    return runs;
  }, {rtl, sweepWidths, heldWidths: edgeRows.map(row => row.width)});
  for (const target of ["Next", "Share"]) {
    for (const [index, {inline, centers, focus}] of actual[target].entries()) {
      const reference = sweep[index];
      const step = target + " at " + reference.width + "px, sample " + index;
      assert.deepEqual(inline, reference.inline, step);
      assert.equal(focus, inline.includes(target) ? target : "More", step);
      assert(centers.every((x, i) => x >= 18 && x <= reference.width - 18 && (!i || x - centers[i - 1] >= 36)), step);
      assert.equal(centers.length, inline.length + Number(inline.length < 6), step);
    }
  }
  let maximum = 0;
  for (const [index, {inline, centers}] of actual.held.entries()) {
    const reference = edgeRows[index];
    assert.deepEqual(inline, reference.inline, "Held width " + reference.width);
    assert.equal(centers.length, reference.centers.length);
    for (const [i, x] of centers.entries()) maximum = Math.max(maximum, Math.abs(x - reference.centers[i]));
  }
  assert(maximum <= 2, "Action centers differ by " + maximum + " logical pixels");
  return {focusSamples: 2 * sweep.length, heldWidths: edgeRows.length, maxCenterError: maximum};
}

async function navigation(page, rtl) {
  const key = key => page.keyboard.press(key);
  const setWidth = width => page.locator("#width").evaluate((el, value) => {
    el.valueAsNumber = value - Number(el.dataset.minWidth);
    el.dispatchEvent(new Event("input"));
  }, width);
  const flip = () => page.locator("#rtl").evaluate(el => el.click());
  let positions = 0;
  async function expectFocus(step) {
    const actual = await page.evaluate(() => document.activeElement.getAttribute("aria-label") || document.activeElement.textContent.trim().slice(0, 42));
    const names = {"Previous / Next": "Navigation", "Pin / Copy / Share": "Organize"};
    assert.equal(actual, names[route[step]] ?? route[step], step);
    positions++;
  }
  const press = async (action, step) => { await key(action); await expectFocus(step); };
  const into = rtl ? "ArrowLeft" : "ArrowRight", out = rtl ? "ArrowRight" : "ArrowLeft";
  const bar = page.locator("#commands");
  // Escape during a real drag restores the width and the inline commands.
  const slider = page.locator("#width");
  await slider.scrollIntoViewIfNeeded();
  const track = await slider.boundingBox();
  const y = track.y + track.height / 2;
  await page.mouse.move(track.x + track.width - 8, y);
  await page.mouse.down();
  await page.mouse.move(track.x + 8, y);
  assert(await bar.locator("[data-more]").isVisible());
  await page.keyboard.press("Escape");
  await page.mouse.up();
  assert.equal(await slider.getAttribute("aria-valuetext"), "640 pixels");
  assert.equal((await bar.boundingBox()).width, 640);
  assert(await bar.locator("[data-more]").isHidden());
  await bar.getByRole("button", {name: "Next"}).focus();
  await expectFocus("start");
  const tab = await tabKey(page);
  await press(tab, "tab");
  await press(tab, "tab-again");
  await press("Shift+" + tab, "backtab");
  await press(tab, "forward");
  await setWidth(532);
  await expectFocus("tight");
  await setWidth(360);
  await expectFocus("collapsed");
  await press("Space", "all");
  await press("ArrowDown", "tools");
  await press(into, "pin");
  assert(await page.getByRole("menuitem", {name: "Copy"}).isDisabled());
  await press("ArrowDown", "share");
  await press(out, "back");
  await press(into, "reenter");
  await press("ArrowDown", "selected");
  await flip();
  await expectFocus("ltr");
  await flip();
  await expectFocus("rtl");
  await press("Enter", "invoke");
  assert.match(await page.locator("#last").innerText(), /^Share/);
  await press("Space", "again");
  await press(into, "first");
  await press("ArrowDown", "second");
  await press("Enter", "next");
  assert.match(await page.locator("#last").innerText(), /^Next/);
  await press("Space", "show");
  await press("ArrowDown", "organize");
  await press(into, "enter-group");
  await press("ArrowDown", "choose-share");
  await setWidth(640);
  await expectFocus("promoted");
  assert(!await page.getByRole("dialog").isVisible());
  await press("Space", "chosen-action");
  await setWidth(520);
  await expectFocus("partial");
  await bar.getByRole("button", {name: "More"}).click();
  await expectFocus("more");
  await press("ArrowDown", "add");
  await press("Enter", "created");
  assert.match(await page.locator("#last").innerText(), /^Add/);
  await setWidth(640);
  await expectFocus("wide");

  const box = await bar.boundingBox();
  const commands = [];
  await bar.evaluate(root => {
    window.commands = [];
    root.addEventListener("click", event => {
      const action = event.target.closest("[data-command]");
      if (action) window.commands.push(action.dataset.command);
    });
  });
  for (const x of [376, 421, 473, 518, 562, 614]) {
    await page.mouse.click(box.x + (rtl ? box.width - x : x), box.y + 26);
  }
  commands.push(...await page.evaluate(() => window.commands));
  assert.deepEqual(commands, ["Previous", "Next", "Pin", "Share", "Add"]);
  await setWidth(360);
  const compact = await bar.boundingBox();
  await page.mouse.click(compact.x + (rtl ? 26 : 334), compact.y + 26);
  await expectFocus("press-more");
  await press("ArrowDown", "pointer-tools");
  await press(into, "pointer-pin");
  await press("ArrowDown", "pointer-share");
  await press("Enter", "pointer-invoke");
  await key("Space");
  await key(into);
  await key("Escape");
  assert.equal(await page.getByRole("menu").getAttribute("aria-label"), "More");
  await key("Escape");
  await page.locator("dialog").waitFor({state: "hidden"});
  assert(await bar.locator("[data-more]").evaluate(el => document.activeElement === el));
  await setWidth(640);
  return {focusPositions: positions, actions: commands, dismissed: true};
}

export async function checkToolbar(browser, accelerated) {
  const report = {version: browser.version()};
  for (const rtl of [false, true]) {
    const page = await browser.newPage({viewport: {width: 1120, height: 920}, colorScheme: rtl ? "dark" : "light"});
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    page.setDefaultTimeout(10000);
    const live = accelerated && !rtl;
    if (!live) await page.addInitScript(disableGlassAPIs);
    try {
      await page.goto(url.href);
      await page.waitForFunction(() => /^(WebGPU|Opaque)/.test(document.querySelector("#renderer").textContent));
      const sizes = await compareWidths(page, rtl);
      const menu = await navigation(page, rtl);
      assert.equal(await page.locator(".scene canvas").last().isVisible(), live);
      assert.deepEqual(errors, []);
      report[rtl ? "rtl" : "ltr"] = {renderer: await page.locator("#renderer").textContent(), ...sizes, ...menu};
      console.log(browser.browserType().name(), rtl ? "RTL" : "LTR", sizes.focusSamples, "toolbar samples and menu actions passed");
    } finally { await page.close(); }
  }
  return report;
}
