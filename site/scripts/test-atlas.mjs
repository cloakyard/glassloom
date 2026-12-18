import {disableGlassAPIs} from "./opaque-rendering.mjs";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp, readFile, rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";

const url = new URL("/showcase/atlas/", process.env.SITE_URL || "http://localhost:4321");
const file = path => new URL("../../" + path, import.meta.url);
const grader = fileURLToPath(file("scripts/verify-atlas.py"));
const steps = (await readFile(file("ports/atlas.steps"), "utf8")).trim().split("\n").map(row => row.split(":"));
const tour = steps.slice(steps.findIndex(([step]) => step === "route"), steps.findIndex(([step]) => step === "expand"));
const keys = {right: "ArrowRight", left: "ArrowLeft", home: "Home", end: "End"};
const buttons = {hide: "hide", restore: "hide", reorder: "swap", order: "swap", narrow: "slim", wide: "slim",
  cover: "overlay", stack: "overlay", mirror: "flip", beside: "flip", mini: "mini", clear: "mini", collapsed: "mini", frost: "frost"};

async function replay(page, folder, scale, live) {
  const board = page.locator("#atlas");
  await page.goto(url.href);
  await page.waitForFunction(() => /^(WebGPU|Opaque)/.test(document.querySelector("#renderer").textContent));
  assert.equal(await page.locator("#glass").isVisible(), live);
  await board.evaluate(el => {
    const {x, y} = el.getBoundingClientRect();
    el.style.left = Math.round(x) - x + "px";
    el.style.top = Math.round(y) - y + "px";
  });
  const clip = await board.boundingBox();
  const journal = page.locator("#journal");
  await page.locator("#notes").click();
  await journal.fill("North pier\nCheck the forecast 🌊");
  await journal.evaluate(el => el.setSelectionRange(2, 15));
  const onFrame = () => page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))));
  let stop = 0;
  for (const [state, , , action] of tour) {
    if (keys[action]) await page.keyboard.press(keys[action]);
    else if (buttons[state]) await page.locator("#" + buttons[state]).click();
    else {
      const [x, y] = action.split(",").map(Number);
      await page.mouse.click(clip.x + x, clip.y + y);
    }
    await onFrame();
    const selected = board.locator('[role=tab][aria-selected=true]:visible');
    assert.equal(await selected.count(), 1, state);
    const panel = await selected.getAttribute("aria-controls");
    assert.equal(await board.getByRole("tabpanel").getAttribute("id"), panel, state);
    if (keys[action]) assert(await selected.evaluate(el => el === document.activeElement), state);
    if (state === "hide") {
      assert.equal(await board.getByRole("tablist").count(), 1);
      assert.equal(panel, "log");
    }
    if (state === "restore") assert.equal(panel, "tides-page");
    if (["inline", "next", "roundtrip"].includes(state)) {
      stop = (stop + 1) % 3;
      assert.equal(await board.locator(".chart:visible .coast strong").textContent(),
        ["North pier", "Blue cove", "South steps"][stop], state);
    }
    if (["cover", "mirror", "mini"].includes(state)) {
      const overlay = await board.locator(".info:visible").evaluate(el => {
        const {x, y, width, height} = el.getBoundingClientRect();
        return el.contains(document.elementFromPoint(x + width / 2, y + height / 2));
      });
      assert(overlay, state);
    }
    await page.screenshot({clip, path: join(folder, state + ".png")});
  }
  assert.deepEqual(await journal.evaluate(el => [el.value, el.selectionStart, el.selectionEnd]),
    ["North pier\nCheck the forecast 🌊", 2, 15]);
  await page.locator("#next").focus();
  await page.locator("#mini").evaluate(el => el.click());
  assert(await page.locator("#next").evaluate(el => el === document.activeElement));
  return {renderer: await page.locator("#renderer").innerText(), journalSelection: [2, 15], stopChanges: 3,
    ...JSON.parse(execFileSync(process.env.PYTHON || "python3", [grader, "--web", folder, String(scale)]))};
}

export async function checkAtlas(browser, accelerated) {
  const result = {version: browser.version()}, errors = [];
  for (const deviceScaleFactor of [1, 2]) {
    const live = accelerated && deviceScaleFactor === 1;
    const page = await browser.newPage({viewport: {width: 1200, height: 1040}, deviceScaleFactor, colorScheme: "light"});
    const folder = await mkdtemp(join(tmpdir(), "glassloom-atlas-"));
    try {
      page.setDefaultTimeout(12000);
      page.on("pageerror", error => errors.push(error.message));
      if (!live) await page.addInitScript(disableGlassAPIs);
      result[deviceScaleFactor + "x"] = await replay(page, folder, deviceScaleFactor, live);
    } finally {
      await page.close();
      await rm(folder, {recursive: true, force: true});
    }
  }
  assert.deepEqual(errors, []);
  console.log(browser.browserType().name(), "Atlas chart edges, section selection, accessory and journal passed");
  return result;
}
