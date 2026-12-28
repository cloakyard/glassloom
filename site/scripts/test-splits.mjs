import {disableGlassAPIs} from "./opaque-rendering.mjs";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdir, mkdtemp, readFile, rm, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";

const url = new URL("/showcase/splits/", process.env.SITE_URL || "http://localhost:4321");
const file = path => new URL("../../" + path, import.meta.url);
const grader = fileURLToPath(file("scripts/verify-splits.py"));
const steps = (await readFile(file("reference/interaction/splits.steps"), "utf8")).trim().split("\n");
const keys = {up: "ArrowUp", "wrong-axis": "ArrowLeft", end: "End", home: "Home",
  tab: "Shift+Tab", left: "ArrowLeft", right: "ArrowRight"};

export async function measure(page, folder, sample) {
  await mkdir(folder);
  const board = page.locator("#benchmark");
  await board.scrollIntoViewIfNeeded();
  await board.evaluate(el => {
    // Firefox can stop at a fractional scroll limit. Align the document
    // and the rule to the same pixel grid before capturing the board.
    window.scrollTo({top:Math.floor(window.scrollY),behavior:"instant"});
    const {x, y} = el.getBoundingClientRect();
    el.style.position = "relative";
    el.style.left = Math.round(x) - x + "px";
    el.style.top = Math.round(y) - y + "px";
  });
  const clip = await board.boundingBox();
  assert.deepEqual([clip.width, clip.height], [448, 352]);
  const points = (x, y) => page.mouse.move(clip.x + x, clip.y + y);
  const controls = {};
  const dividers = board.getByRole("separator");
  for (const [name, axis, min, max] of [["Column width", "vertical", 88, 287], ["Row height", "horizontal", 48, 143]]) {
    const element = board.getByRole("separator", {name});
    assert.deepEqual(await element.evaluate(el => [el.ariaOrientation, +el.ariaValueMin, +el.ariaValueMax,
      document.getElementById(el.getAttribute("aria-controls")) === el.previousElementSibling]), [axis, min, max, true]);
  }
  async function record(state) {
    controls[state] = await dividers.evaluateAll(els => els.map(el => [Number(el.ariaValueNow), el === document.activeElement]));
    assert.equal(controls[state].length, 2);
    await page.screenshot({clip, path: join(folder, state + ".png")});
  }
  for (const line of steps) {
    const [state, ...args] = line.split(" ");
    if (args.length) {
      const [x, y, endX, endY] = args.map(Number);
      await points(x, y);
      await page.mouse.down();
      await points((x + endX)/2, (y + endY)/2);
      if (sample) await sample(state,"half",dividers);
      await points(endX, endY);
      if (sample) await sample(state,"full",dividers);
      await page.mouse.up();
    }
    await record(state);
  }
  for (const [state, key] of Object.entries(keys)) {
    await page.keyboard.press(key);
    await record(state);
  }
  // The desktop AX steps are absolute changes. Drive the browser host's
  // numeric fields without stealing focus from the current separator.
  for (const [id, state, value] of [["width", "ax-column", 156], ["height", "ax-row", 120]]) {
    await page.locator("#" + id).evaluate((field, value) => {
      field.valueAsNumber = value;
      field.dispatchEvent(new Event("change"));
    }, value);
    await record(state);
  }
  await writeFile(join(folder, "controls.json"), JSON.stringify(controls));
  await points(180, 58);
  await page.mouse.down();
  await points(438, 58);
  assert.equal(await dividers.first().getAttribute("aria-valuenow"), "287");
  await points(190, 58);
  assert.equal(await dividers.first().getAttribute("aria-valuenow"), "166");
  await page.keyboard.press("Escape");
  await page.mouse.up();
  assert.equal(await dividers.first().getAttribute("aria-valuenow"), "156");
}

async function notebook(page, live) {
  const divider = page.getByRole("separator", {name: "View list width"});
  const editor = page.locator("#note");
  await editor.fill("First light");
  await page.locator("#next").click();
  assert.equal(await editor.inputValue(), "");
  await page.locator(".view").first().click();
  assert.equal(await editor.inputValue(), "First light");
  await page.locator("#mirror").check();
  await divider.press("ArrowLeft");
  await page.getByRole("separator", {name: "Preview height"}).press("ArrowDown");
  await page.locator("#save").click();
  await page.locator("#reset").click();
  assert.notEqual(await divider.getAttribute("aria-valuenow"), "204");
  await page.locator("#restore").click();
  await page.waitForFunction(() => {
    const el = document.querySelector("#preview canvas");
    return el.height === 304 && el.width === el.clientWidth;
  });
  assert.equal(await divider.getAttribute("aria-valuenow"), "204");
  assert.equal(await page.locator("#preview canvas").last().isVisible(), live);
  assert.equal(await editor.inputValue(), "First light");
  return {renderer: await page.locator("#renderer").innerText(), restored: [204, 304]};
}

export async function checkSplits(browser, accelerated) {
  const dir = await mkdtemp(join(tmpdir(), "glassloom-splits-"));
  const errors = [], report = {version: browser.version()};
  try {
    for (const colorScheme of ["light", "dark"]) {
      for (const deviceScaleFactor of [1, 2]) {
        const page = await browser.newPage({viewport: {width: 1200, height: 1120}, colorScheme, deviceScaleFactor});
        const interact = colorScheme === "light" && deviceScaleFactor === 1;
        const live = accelerated && interact;
        page.on("pageerror", e => errors.push(e.message));
        page.setDefaultTimeout(12000);
        if (!live) await page.addInitScript(disableGlassAPIs);
        try {
          await page.goto(url.href);
          await page.waitForFunction(() => /^(WebGPU|Opaque)/.test(document.querySelector("#renderer").textContent));
          await measure(page, join(dir, colorScheme + "-" + deviceScaleFactor));
          if (interact) report.notebook = await notebook(page, live);
        } finally { await page.close(); }
      }
    }
    assert.deepEqual(errors, []);
    report.scores = JSON.parse(execFileSync(process.env.PYTHON || "python3", [grader, dir, "--web"]));
    console.log(browser.browserType().name(), "split grabs, misses, limits, focus, host values and restoration passed");
    return report;
  } finally { await rm(dir, {recursive: true, force: true}); }
}
