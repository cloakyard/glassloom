import {disableGlassAPIs} from "./opaque-rendering.mjs";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdir, mkdtemp, rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";

const url = new URL("/showcase/drawing/", process.env.SITE_URL || "http://localhost:4321");
const grader = fileURLToPath(new URL("../../scripts/verify-web-drawing.py", import.meta.url));

export async function checkDrawing(browser, accelerated) {
  const report = {version: browser.version(), surface: accelerated ? "WebGPU" : "opaque", scale: 2};
  for (const colorScheme of ["light", "dark"]) {
    const page = await browser.newPage({viewport: {width: 1240, height: 940}, deviceScaleFactor: 2, colorScheme});
    const folder = await mkdtemp(join(tmpdir(), "glassloom-drawing-"));
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    page.setDefaultTimeout(12000);
    if (!accelerated) await page.addInitScript(disableGlassAPIs);
    try {
      await page.goto(url.href);
      await page.waitForFunction(() => /^(WebGPU|Opaque)/.test(document.querySelector("#mode").textContent));
      assert.equal(await page.locator(".board canvas").last().isVisible(), accelerated);
      // Align the canvas origin to the same device grid as the reference.
      await page.addStyleTag({content: ".board {position:fixed!important;left:0;top:0;width:560px!important;z-index:1}"});
      const board = page.getByRole("img", {name: /gradient fills/});
      await board.waitFor();
      async function capture(study, state) {
        await page.locator(".board[data-painted]").waitFor();
        await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
        await page.locator(".board").screenshot({path: join(folder, study, state + ".png")});
      }
      await mkdir(join(folder, "gradients"));
      for (const state of ["standard", "shifted", "translucent", "restored"]) {
        await page.locator("#stops").selectOption(state === "restored" ? "standard" : state);
        await capture("gradients", state);
      }
      await mkdir(join(folder, "images"));
      await page.getByRole("radio", {name: "Image"}).check();
      await page.getByRole("img", {name: /Coastal image/}).waitFor();
      for (const state of ["center", "start", "end", "overflow", "glass", "restored"]) {
        await page.locator("#alignment").selectOption(["start", "end"].includes(state) ? state : "center");
        await page.locator("#clip").setChecked(state !== "overflow");
        await page.locator("#glass").setChecked(state === "glass");
        await capture("images", state);
        assert.equal(await page.locator("#strength").isEnabled(), accelerated && state === "glass");
      }
      report[colorScheme] = JSON.parse(execFileSync(process.env.PYTHON || "python3", [grader, folder, colorScheme]));
      await page.getByRole("button", {name: "Restore defaults"}).click();
      await board.waitFor();
      assert(await page.locator("#clip").isChecked());
      assert.equal(await page.locator("#stops").inputValue(), "standard");
      assert.deepEqual(errors, []);
      console.log(browser.browserType().name(), colorScheme, "image crops, tint and gradient comparisons passed");
    } finally {
      await page.close();
      await rm(folder, {recursive: true, force: true});
    }
  }
  return report;
}
