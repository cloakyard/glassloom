import {disableGlassAPIs} from "./opaque-rendering.mjs";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdir, mkdtemp, rm, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";

const url = new URL("/showcase/collections/", process.env.SITE_URL || "http://localhost:4321");
const grader = fileURLToPath(new URL("../../scripts/verify-collections.py", import.meta.url));

async function capture(page, folder) {
  await mkdir(folder);
  const board = page.locator("#board");
  // Register the viewport at the same origin as CollectionReference.swift.
  const style = await page.addStyleTag({content:
    ".viewport {position:fixed;left:0;top:0;width:520px;z-index:5;border-radius:0!important}"});
  const clip = await board.boundingBox();
  assert.deepEqual(clip, {x: 0, y: 0, width: 520, height: 352});
  const captureStage = async stage => {
    await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
    await page.screenshot({clip, path: join(folder, stage + ".png")});
  };
  await board.evaluate(el => {
    window.hits = [];
    el.addEventListener("click", event => {
      const {target} = event;
      window.hits.push(target.closest("[data-gl-scroll]")?.id + " " + target.dataset.glIndex);
    });
  });
  const mounted = [];
  for (const stage of ["initial", "center", "end", "leading", "restored"]) {
    await page.locator("#stage").selectOption(stage);
    await captureStage(stage);
    const nodes = await board.evaluate(el => [...el.querySelectorAll('[role="option"]')].map(node =>
      node.closest("[data-gl-scroll]").id + " " + node.dataset.glIndex));
    assert.equal(new Set(nodes).size, nodes.length);
    mounted.push(...nodes.map(node => stage + " " + node));
    for (const [x, y] of [[44, 164], [152, 164], [372, 56], [372, 160]]) await page.mouse.click(x, y);
  }
  await writeFile(join(folder, "hits.txt"), (await page.evaluate(() => window.hits)).join("\n"));
  await writeFile(join(folder, "built.txt"), mounted.join("\n"));
  for (const delta of [48, -48]) {
    for (const [x, y, id] of [[152, 164, "vg"], [372, 160, "hg"]]) {
      await page.mouse.move(x, y);
      await page.mouse.wheel(id === "hg" ? delta : 0, id === "vg" ? delta : 0);
      await page.waitForFunction(({id, delta}) => {
        const root = document.getElementById(id);
        return root.scrollTop + root.scrollLeft === (delta > 0 ? 48 : 0)
          && root.querySelector("[role=option]").dataset.glIndex === (delta > 0 ? "3" : "0");
      }, {id, delta});
    }
    await captureStage(delta > 0 ? "wheel" : "reverse");
  }
  await style.evaluate(node => node.remove());
}

async function browse(page, live) {
  const grid = page.getByRole("listbox", {name: "Swatches"});
  const label = () => page.locator("#number").innerText();
  const selected = () => grid.getByRole("option", {selected: true});
  const focused = () => selected().evaluate(el => document.activeElement.getAttribute("aria-activedescendant") === el.id);
  const art = () => page.locator(".scene canvas").first().evaluate(async canvas => {
    await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
    return [...canvas.getContext("2d").getImageData(4, 4, 1, 1).data];
  });
  assert.equal(await label(), "Color 24");
  const first = await art();
  await page.locator("#next").click();
  assert.equal(await label(), "Color 25");
  assert.notDeepEqual(await art(), first);
  await page.locator("#previous").click();
  assert.deepEqual(await art(), first);
  await page.locator("#jump").fill("819");
  await page.locator("#jump").press("Enter");
  assert(await focused());
  const name = await selected().getAttribute("aria-label");
  assert.match(name, /^Color 819, /);
  await page.locator("#order").selectOption("hue");
  assert.equal(await selected().getAttribute("aria-label"), name);
  assert.notEqual(await selected().getAttribute("aria-posinset"), "819");
  await page.locator("#order").selectOption("number");
  await grid.focus();
  await page.keyboard.press("End");
  assert(await focused());
  assert.equal(await label(), "Color 1250");
  await page.keyboard.press("Home");
  await page.keyboard.press("ArrowRight");
  assert.equal(await label(), "Color 2");
  await grid.getByRole("option", {name: /^Color 5,/}).click();
  assert.equal(await label(), "Color 5");
  assert(await focused());
  assert.equal(await page.locator(".scene canvas").last().isVisible(), live);
  return {renderer: await page.locator("#renderer").innerText(), reordered: name, keyboardEnd: 1250,
    pointer: 5, restoredArt: true};
}

export async function checkCollections(browser, accelerated) {
  const folder = await mkdtemp(join(tmpdir(), "glassloom-collections-"));
  const report = {version: browser.version()};
  const errors = [];
  try {
    for (const colorScheme of ["light", "dark"]) {
      for (const deviceScaleFactor of [1, 2]) {
        const interact = colorScheme === "light" && deviceScaleFactor === 1;
        const live = accelerated && interact;
        const page = await browser.newPage({viewport: {width: 1180, height: 960}, colorScheme, deviceScaleFactor});
        page.setDefaultTimeout(10000);
        page.on("pageerror", error => errors.push(error.message));
        if (!live) await page.addInitScript(disableGlassAPIs);
        try {
          await page.goto(url.href);
          await page.waitForFunction(() => /^(WebGPU|Opaque)/.test(document.querySelector("#renderer").textContent));
          await capture(page, join(folder, colorScheme + "-" + deviceScaleFactor));
          if (interact) report.browser = await browse(page, live);
        } finally { await page.close(); }
      }
    }
    assert.deepEqual(errors, []);
    report.scores = JSON.parse(execFileSync(process.env.PYTHON || "python3", [grader, folder, "--web"]));
    console.log(browser.browserType().name(), "collection identity, pixels, hit targets, spans and wheel reversal passed");
    return report;
  } finally { await rm(folder, {recursive: true, force: true}); }
}
