import {tabKey} from "./tab-key.mjs";
import {disableGlassAPIs} from "./opaque-rendering.mjs";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdir, mkdtemp, readFile, rm, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";

const url = new URL("/showcase/adaptive/", process.env.SITE_URL || "http://localhost:4321");
const source = name => new URL("../../" + name, import.meta.url);
const grader = fileURLToPath(source("scripts/verify-adaptive.py"));
const steps = (await readFile(source("reference/interaction/adaptive.steps"), "utf8")).trim()
  .split("\n").map(line => line.split(" ")[0]);

async function capture(page, folder) {
  await mkdir(folder);
  const board = page.locator("#board");
  await board.waitFor();
  // Align the comparison's window origin to a physical pixel. Do not
  // position the children or change the proposal being measured.
  await page.addStyleTag({content: ".viewport {position:fixed; left:0; top:0; width:584px; z-index:5; border-radius:0!important}"});
  await board.evaluate(el => {
    window.hits = [];
    el.addEventListener("click", e => { if (e.target.dataset.hit) window.hits.push(e.target.dataset.hit); });
  });
  for (const step of steps) {
    await page.locator("#step").selectOption(step);
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert.equal(await board.getByRole("button").count(), 3, "Only the active alternatives should be exposed");
    const clip = await board.boundingBox();
    assert.deepEqual(clip, {x: 0, y: 0, width: 584, height: 364});
    await page.screenshot({clip, path: join(folder, step + ".png")});
    // Same physical targets as AdaptiveReference.swift, including an edge
    // occupied only by the widest alternative.
    for (const [x, y] of [[292, 66], [152, 156], [432, 156], [396, 66]]) await page.mouse.click(x, y);
    if (step === "fallback") {
      assert.equal(await page.evaluate(() => document.elementFromPoint(325, 66).dataset.hit), "width-small");
    }
  }
  await writeFile(join(folder, "hits.txt"), (await page.evaluate(() => window.hits)).join("\n"));
}

async function changeWidth(page, width, expected) {
  await page.locator("#width").evaluate((node, width) => {
    node.value = String(width);
    node.dispatchEvent(new Event("input", {bubbles: true}));
  }, width);
  const bar = page.locator('#controls > :not([inert]) [data-view="' + expected + '"]');
  await bar.waitFor();
  assert.equal(await page.getByRole("button", {name: "Next photo"}).count(), 1);
  assert.equal(await page.evaluate(() => document.activeElement.dataset.fitFocus), "next", expected);
  assert.equal(await bar.evaluate(el => el.contains(document.activeElement)), true);
}

async function viewer(page, live) {
  await page.waitForFunction(() => /^(WebGPU|Opaque)/.test(document.querySelector("#renderer").textContent));
  const next = page.getByRole("button", {name: "Next photo"});
  await next.focus();
  await changeWidth(page, 252, "Title");
  await page.keyboard.press("Enter");
  assert.equal(await page.locator("#selected").textContent(), "Lagoon · 2 of 4");
  await changeWidth(page, 114, "Icons");
  await page.keyboard.press("Space");
  assert.equal(await page.locator("#selected").textContent(), "Larch · 3 of 4");
  await changeWidth(page, 520, "Full");
  assert.equal(await page.locator("[data-title]:visible").textContent(), "Larch");
  // Changing an intrinsic width without touching the parent must remeasure.
  const label = page.locator('[data-view="Full"] [data-fit-focus="next"] span');
  await label.evaluate(el => { el.textContent = "Zur nächsten Landschaft wechseln ".repeat(3); });
  await page.locator('[data-view="Title"]').waitFor();
  assert.equal(await page.evaluate(() => document.activeElement.dataset.fitFocus), "next");
  await label.evaluate(el => { el.textContent = "Next"; });
  await page.locator('[data-view="Full"]').waitFor();
  await page.keyboard.press(await tabKey(page));
  assert(await page.locator("#width").evaluate(el => el === document.activeElement));
  await page.keyboard.press("Home");
  await page.locator('[data-view="Icons"]').waitFor();
  assert(await page.locator("#width").evaluate(el => el === document.activeElement));
  await page.keyboard.press("End");
  await page.locator('[data-view="Full"]').waitFor();
  assert.equal(await page.locator(".scene canvas").last().isVisible(), live);
  if (live) {
    const counts = await page.evaluate(async () => {
      // Include stable invalidations as well as width changes. A retained
      // lower panel still has to be present under the active controls.
      for (let i = 0; i < 4; i++) {
        window.dispatchEvent(new Event("resize"));
        await new Promise(requestAnimationFrame);
      }
      return window.layerCounts;
    });
    assert(counts.length && counts.every(count => count === 3),
      "Expected one material and two lenses in each frame, saw " + counts.join(", "));
  }
  return {renderer: await page.locator("#renderer").textContent(), focus: "Full → Title → Icons → Full",
    selected: "Larch", intrinsicChange: "Title → Full", externalFocus: "Available width"};
}

export async function checkAdaptive(browser, accelerated) {
  const folder = await mkdtemp(join(tmpdir(), "glassloom-adaptive-"));
  const errors = [];
  const report = {version: browser.version(), proposals: steps};
  try {
    for (const colorScheme of ["light", "dark"]) {
      for (const deviceScaleFactor of [1, 2]) {
        const page = await browser.newPage({viewport: {width: 1240, height: 880}, colorScheme, deviceScaleFactor});
        page.setDefaultTimeout(10000);
        page.on("pageerror", e => errors.push(e.message));
        const interact = colorScheme === "light" && deviceScaleFactor === 1;
        const live = accelerated && interact;
        if (!live) await page.addInitScript(disableGlassAPIs);
        else await page.addInitScript(() => {
          // Count glass draws and the draws carried by a full snapshot
          // restore. A new source upload discards the previous composition.
          const device = GPUDevice.prototype, create = device.createRenderPipelineAsync;
          const pass = GPURenderPassEncoder.prototype, {setPipeline, draw} = pass;
          const queue = GPUQueue.prototype, {submit,copyExternalImageToTexture} = queue;
          const encoder = GPUCommandEncoder.prototype, {copyTextureToTexture} = encoder;
          const context = GPUCanvasContext.prototype, {getCurrentTexture} = context;
          const glass = new WeakSet(), active = new WeakMap();
          const snapshots = new WeakMap();
          let layers = 0, frame;
          window.layerCounts = [];
          device.createRenderPipelineAsync = async function (desc) {
            const pipeline = await create.call(this, desc);
            if (desc.fragment?.entryPoint === "fragment") glass.add(pipeline);
            return pipeline;
          };
          pass.setPipeline = function (pipeline) {
            active.set(this, glass.has(pipeline));
            return setPipeline.call(this, pipeline);
          };
          pass.draw = function (...args) {
            if (active.get(this)) layers++;
            return draw.apply(this, args);
          };
          context.getCurrentTexture = function () {
            return frame = getCurrentTexture.call(this);
          };
          queue.copyExternalImageToTexture = function (source, dest, extent) {
            snapshots.delete(dest.texture);
            return copyExternalImageToTexture.call(this, source, dest, extent);
          };
          encoder.copyTextureToTexture = function (source, dest, extent) {
            if (extent.width === frame.width && extent.height === frame.height) {
              if (source.texture === frame) snapshots.set(dest.texture, layers);
              if (dest.texture === frame) layers = snapshots.get(source.texture) ?? 0;
            } else snapshots.delete(dest.texture);
            return copyTextureToTexture.call(this, source, dest, extent);
          };
          queue.submit = function (...args) {
            window.layerCounts.push(layers);
            layers = 0;
            return submit.apply(this, args);
          };
        });
        try {
          await page.goto(url.href);
          if (interact) report.viewer = await viewer(page, live);
          await capture(page, join(folder, colorScheme + "-" + deviceScaleFactor));
        } finally { await page.close(); }
      }
    }
    assert.deepEqual(errors, []);
    report.scores = JSON.parse(execFileSync(process.env.PYTHON || "python3", [grader, folder, "--web"]));
    console.log(browser.browserType().name(), "adaptive choices, nested coordinates, focus and 1×/2× pixel checks passed");
    return report;
  } finally { await rm(folder, {recursive: true, force: true}); }
}
