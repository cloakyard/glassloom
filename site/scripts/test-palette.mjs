import {tabKey} from "./tab-key.mjs";
import {disableGlassAPIs} from "./opaque-rendering.mjs";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp, readFile, rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";

const url = new URL("/showcase/palette/", process.env.SITE_URL || "http://localhost:4321");
const file = path => new URL("../../" + path, import.meta.url);
const grader = fileURLToPath(file("scripts/verify-web-palette.py"));
const steps = (await readFile(file("ports/palette.steps"), "utf8")).trim().split("\n").map(line => line.split(":")[0]);
const record = async path => JSON.parse(await readFile(file("evidence/interaction/palette/" + path)));

async function replay(page, theme, dir) {
  const desktop = await record("linux/wayland/" + theme + "/1/tree.json");
  const native = await record("swiftui/" + theme + "/frames.json");
  assert.deepEqual(steps, desktop.map(row => row.step));
  const anchors = Object.fromEntries(native.filter(row => row.content).map(row => [row.step, row.content]));
  const positions = {...anchors, mirrored: anchors.left, ltr: anchors.left, flip: anchors.above,
    corner: [8, 121, 264, 216], again: anchors.below, reopened: anchors.below};
  // The dialog traps plain Tab at its ends. Between the channel
  // sliders, the browser handles native keyboard navigation.
  const tab = await tabKey(page);
  const keys = {dismiss: "Escape", "wrap-back": "Shift+Tab", wrap: "Tab", red: "End", green: tab,
    blue: tab, opacity: tab, clear: "Home", cancel: "Escape", "red-again": "End", undo: "Home",
    "cancel-edit": "Home", closed: "Escape"};
  await page.goto(url.href);
  const board = page.locator(".board");
  await board.waitFor();
  await page.addStyleTag({content: ".studio {position:fixed!important;left:0;top:0;width:1100px;z-index:1}"});
  const details = page.locator("#details");
  const dialog = page.getByRole("dialog");
  const result = {anchors: {}, channelStates: 0, focusStates: 0};
  let commits = 0, resets = 0;
  for (const {step, controls} of desktop) {
    if (keys[step]) await page.keyboard.press(keys[step]);
    else if (["below", "again", "reopened"].includes(step)) await details.click();
    else if (["mirrored", "ltr"].includes(step)) await details.evaluate((el, dir) => el.dir = dir, step === "ltr" ? "ltr" : "rtl");
    else if (step in positions) await page.locator("#anchor").selectOption(step);
    else if (step === "origin") await page.locator("#anchor").evaluate(el => {
      el.value = "below";
      el.dispatchEvent(new Event("change"));
    });
    else if (step === "outside" || step === "rollback") await page.mouse.click(660, 450);
    else if (step === "removed" || step === "restore") await details.evaluate((el, hide) => el.hidden = hide, step === "removed");
    else if (["edit", "reopen", "saved", "cancel-open", "rgb"].includes(step)) await page.locator("#edit").click();
    else if (step === "half") await dialog.getByRole("slider", {name: "Opacity"}).fill("128");
    else if (step === "accept" || step === "cancel-button") {
      if (step === "accept") commits++;
      await dialog.getByRole("button", {name: step === "accept" ? "Done" : "Cancel"}).click();
    } else if (step === "reset") {
      await page.locator("#reset").click();
      resets++;
    } else if (step === "rgb-mode") await page.locator("#alpha").uncheck();
    else assert.equal(step, "start");
    const title = controls.find(control => control.role === "dialog")?.name;
    await dialog.waitFor({state: title ? "visible" : "hidden"});
    if (title) assert.equal(await dialog.getAttribute("aria-label"), title);
    if (step in positions) {
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      const rect = await dialog.boundingBox();
      const values = [rect.x, rect.y, rect.width, rect.height];
      assert.deepEqual(values, positions[step], step + " panel " + values);
      result.anchors[step] = values;
      assert.equal(await dialog.getByRole("slider", {name: "Glass strength"}).inputValue(), "50");
    } else if (title) {
      const sliders = controls.filter(control => control.role === "slider");
      assert.equal(await dialog.getByRole("slider").count(), sliders.length);
      for (const {name, value} of sliders) {
        assert.equal(await dialog.getByRole("slider", {name}).inputValue(), String(value), step);
      }
      result.channelStates++;
    }
    // The anchor selector and opacity checkbox are explicit Web controls.
    if (!["start", "rgb-mode"].includes(step)) {
      const focus = await page.evaluate(() => document.activeElement.getAttribute("aria-label") || document.activeElement.innerText);
      assert.equal(focus, controls.find(control => control.focused).name, step);
      result.focusStates++;
    }
    assert.equal(await page.locator("#totals").textContent(), "Saved " + commits + " · Reset " + resets, step);
    if (["start", "red", "half", "clear", "cancel", "accept", "undo", "rollback", "cancel-button", "reset"].includes(step)) {
      await board.screenshot({path: join(dir, step + ".png")});
    }
  }
  return {...result, ...JSON.parse(execFileSync(process.env.PYTHON || "python3", [grader, dir, theme]))};
}

export async function checkPalette(browser, accelerated) {
  const report = {version: browser.version(), scale: 1};
  for (const colorScheme of ["light", "dark"]) {
    const page = await browser.newPage({viewport: {width: 1250, height: 900}, colorScheme});
    const dir = await mkdtemp(join(tmpdir(), "glassloom-palette-"));
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    page.setDefaultTimeout(7000);
    if (!accelerated) await page.addInitScript(disableGlassAPIs);
    try {
      report[colorScheme] = await replay(page, colorScheme, dir);
      await page.locator("#glass").check();
      await page.waitForFunction(() => /^(WebGPU|Opaque)/.test(document.querySelector("#mode").textContent));
      assert.equal(await page.locator(".board canvas").last().isVisible(), accelerated);
      assert.deepEqual(errors, []);
      console.log(browser.browserType().name(), colorScheme, steps.length, "popover, tint, focus and rollback states passed");
    } finally {
      await page.close();
      await rm(dir, {recursive: true, force: true});
    }
  }
  return report;
}
