import {tabKey} from "./tab-key.mjs";
import {disableGlassAPIs} from "./opaque-rendering.mjs";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp, readFile, rm, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";

const url = new URL("/showcase/almanac/", process.env.SITE_URL || "http://localhost:4321");
const file = path => new URL("../../" + path, import.meta.url);
const grader = fileURLToPath(file("scripts/verify-almanac.py"));
const steps = (await readFile(file("ports/almanac.steps"), "utf8")).trim().split("\n").map(line => line.split(":"));

function observe(board, state) {
  const name = el => el.getAttribute("aria-label") ?? el.textContent.trim();
  const pressed = el => el.getAttribute("aria-pressed") === "true";
  const controls = [...board.querySelectorAll(".gl-calendar-day")];
  const help = board.querySelector("#instructions");
  return {state, arrival: board.querySelector("#arrival-date").textContent,
    sessions: board.querySelector("#sessions").dataset.selection.split(",").filter(Boolean),
    desktop: pressed(board.querySelector("#density")), title: board.querySelector("#term").textContent,
    todayButtons: board.querySelectorAll(".gl-calendar-today:not([hidden])").length,
    grids: [...board.querySelectorAll('[role="group"]')].map(group =>
      [name(group), group.querySelectorAll('.gl-calendar-day:enabled[tabindex="0"]').length]),
    days: controls.map(el => [name(el), !el.disabled, pressed(el)]),
    dialog: help.open ? name(help) : null,
    menu: [...board.querySelectorAll('dialog[open] [role="menuitemradio"]')].map(name),
    focus: board.contains(document.activeElement) ? name(document.activeElement) : null};
}

async function replay(page, folder, scale, live) {
  const tab = await tabKey(page);
  const keys = {left: "ArrowLeft", right: "ArrowRight", pageup: "PageUp", pagedown: "PageDown",
    home: "Home", end: "End", tab, "shift-tab": "Shift+" + tab, space: "Space", enter: "Enter", s: "s", escape: "Escape"};
  const board = page.locator("#board");
  await page.goto(url.href);
  await page.waitForFunction(() => /^(WebGPU|Opaque)/.test(document.querySelector("#renderer").textContent));
  assert.equal(await board.locator(":scope > canvas").last().isVisible(), live);
  const renderer = await page.locator("#renderer").innerText();
  await board.evaluate(el => {
    const {x, y} = el.getBoundingClientRect();
    el.style.left = Math.round(x) - x + "px";
    el.style.top = Math.round(y) - y + "px";
  });
  const clip = await board.boundingBox();
  assert.deepEqual([clip.width, clip.height], [688, 484]);
  await page.locator("#term").focus();
  const states = [];
  for (const [state, , , action] of steps) {
    if (keys[action]) await page.keyboard.press(keys[action]);
    else if (action) {
      const [x, y] = action.split(",").map(Number);
      await page.mouse.click(clip.x + x, clip.y + y);
    }
    if (["help", "dismiss", "keyboard", "outside", "menu", "cancel", "reopen", "spring",
         "clear", "frost", "reset", "desktop", "expand"].includes(state)) {
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    }
    // Two frames can still leave Help transparent during entry or
    // covering selected dates during return. Compare the settled images.
    if (state === "help" || state === "keyboard") {
      await page.waitForFunction(() => {
        const panel = document.querySelector("#instructions");
        return panel.open && getComputedStyle(panel).opacity === "1";
      });
    } else if (state === "dismiss" || state === "outside") {
      await board.locator("#instructions").waitFor({state: "hidden"});
    }
    if (state === "menu" || state === "reopen") {
      const output = board.locator("dialog.gl-title-menu canvas").last();
      await output.waitFor({state: "attached"});
      if (live) await output.waitFor({state: "visible"});
      assert.equal(await output.isVisible(), live);
    }
    states.push(await board.evaluate(observe, state));
    await page.screenshot({clip, path: join(folder, state + ".png")});
  }
  await writeFile(join(folder, "observations.json"), JSON.stringify(states));
  const measured = JSON.parse(execFileSync(process.env.PYTHON || "python3",
    [grader, "--web", folder, String(scale), live ? "webgpu" : "opaque"], {encoding: "utf8"}));
  if (live) {
    await page.locator("#opaque").check();
    await board.locator(":scope > canvas").last().waitFor({state: "hidden"});
    assert.equal(await board.locator("[data-live]").count(), 0);
    assert.equal(await board.locator('[aria-pressed="true"].gl-calendar-day').count(), 2);
  }
  return {renderer, ...measured};
}

export async function checkAlmanac(browser, accelerated) {
  const result = {version: browser.version()}, errors = [];
  for (const colorScheme of ["light", "dark"]) for (const deviceScaleFactor of [1, 2]) {
    const live = accelerated && deviceScaleFactor === 1 && colorScheme === "light";
    const folder = await mkdtemp(join(tmpdir(), "glassloom-almanac-"));
    const page = await browser.newPage({viewport: {width: 1200, height: 1140}, deviceScaleFactor, colorScheme});
    try {
      page.setDefaultTimeout(16000);
      page.on("pageerror", e => errors.push(e.message));
      if (!live) await page.addInitScript(disableGlassAPIs);
      result[colorScheme + deviceScaleFactor + "x"] = await replay(page, folder, deviceScaleFactor, live);
    } finally {
      await page.close();
      await rm(folder, {recursive: true, force: true});
    }
  }
  assert.deepEqual(errors, []);
  console.log(browser.browserType().name(), "Almanac dates, focus, title, help and SwiftUI selection centres passed");
  return result;
}
