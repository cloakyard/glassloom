import {disableGlassAPIs} from "./opaque-rendering.mjs";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {cp, mkdtemp, readFile, rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";

const url = new URL("/showcase/materials/", process.env.SITE_URL || "http://localhost:4321");
const grader = fileURLToPath(new URL("../../scripts/verify-web-material.py", import.meta.url));
const steps = (await readFile(new URL("../../ports/material.steps", import.meta.url), "utf8")).trim().split("\n");

export async function record(browser, live, scale, {setup, output, surface = "WebGPU", inspect} = {}) {
  const dir = await mkdtemp(join(tmpdir(), "glassloom-material-"));
  const page = await browser.newPage({viewport: {width: 1230, height: 970}, deviceScaleFactor: scale, colorScheme: "light"});
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  page.setDefaultTimeout(10000);
  try {
    if (setup) await setup(page);
    if (!live) await page.addInitScript(disableGlassAPIs);
    await page.goto(url.href);
    await page.waitForFunction(() => /^(WebGPU|WebGL 2|Opaque)/.test(document.querySelector("#mode").textContent));
    if (live) assert((await page.locator("#mode").textContent()).startsWith(surface));
    const chart = page.locator(".chart");
    const canvas = chart.locator("canvas").last();
    assert.equal(await canvas.isVisible(), live);
    if (inspect) await inspect(page, canvas);
    // The recorder samples the bare backdrop at (5, 4). Square the outer
    // frame only, retaining all five rounded surfaces and the page's grid.
    await page.addStyleTag({content: ".chart {position:fixed!important;left:0;top:0;width:640px;z-index:1;border-radius:0!important}"});
    const capture = async name => {
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      await chart.screenshot({path: join(dir, name + ".png")});
    };
    let dark = false;
    for (const row of steps) {
      const [name, , , key] = row.split(":");
      const [theme, state] = name.split("-", 2);
      if (!live && !["normal", "bare", "visible", "shift", "restored"].includes(state)) continue;
      if (key === "d") {
        dark = !dark;
        const colorScheme = dark ? "dark" : "light";
        await page.emulateMedia({colorScheme});
        await page.getByRole("heading", {name: "Adjust " + colorScheme + " materials"}).waitFor();
      } else if (key === "r") await page.locator("#restore").click();
      else if (["b", "s", "o"].includes(key)) await page.locator({b: "#bare", s: "#swap", o: "#solid"}[key]).click();
      else if (key) {
        const [id, value] = {c: ["saturation", 0], u: ["blurScale", 0], t: ["tintScale", 50],
          p: ["brightness", dark ? 24 : -24]}[key];
        await page.locator("#" + id).fill(String(value));
      }
      await capture(name);
      assert.equal(await canvas.isVisible(), live && !state.startsWith("opaque"));
      assert.equal(await page.locator("#blurScale").isEnabled(), live && state !== "bare" && state !== "opaque");
      if (live ? state !== "live" : state !== "restored") continue;
      if (output) {
        const protect = page.locator("#protect");
        assert(await protect.isEnabled());
        await protect.check();
        await capture("text/" + theme + "-protected");
        if (live) {
          await page.locator("#swap").check();
          await capture("text/" + theme + "-protected-shift");
          await page.locator("#swap").uncheck();
          await page.locator("#solid").check();
          await capture("text/" + theme + "-opaque");
          assert(await protect.isEnabled());
          await protect.uncheck();
          await capture("text/" + theme + "-plain-opaque");
          await protect.check();
          await page.locator("#solid").uncheck();
          await capture("text/" + theme + "-protected-return");
          await page.evaluate(() => globalThis.requestMaterialContrast(true));
          await capture("text/" + theme + "-contrast-protected");
          await page.evaluate(() => globalThis.requestMaterialContrast(false));
        }
        await page.locator("#restore").click();
        assert(!(await protect.isChecked()));
        await capture("text/" + theme + "-default");
        // Developer override exercises the live GPU route, while the
        // platform preference below lets the chart bypass it completely.
        await page.evaluate(() => globalThis.requestMaterialContrast(true));
        await capture(theme + "-developer");
        assert.equal(await canvas.isVisible(), live);
        await page.locator("#swap").check();
        await capture(theme + "-developer-shift");
        await page.locator("#swap").uncheck();
        await page.evaluate(() => globalThis.requestMaterialContrast(false));
        await capture(theme + "-developer-reset");
      }
      await page.emulateMedia({contrast: "more"});
      if (await page.evaluate(() => matchMedia("(prefers-contrast: more)").matches)) {
        await capture(theme + "-contrast");
        assert(await page.locator("#saturation").isDisabled());
        assert(await page.locator("#solid").isDisabled());
        await page.locator("#swap").check();
        await capture(theme + "-contrast-shift");
        await page.locator("#swap").uncheck();
        await capture(theme + "-contrast-return");
      }
      await page.emulateMedia({contrast: "no-preference"});
      await capture(theme + "-contrast-reset");
      if (live) {
        const session = await page.context().newCDPSession(page);
        const media = value => session.send("Emulation.setEmulatedMedia", {features: [
          {name: "prefers-color-scheme", value: theme}, {name: "prefers-reduced-transparency", value},
        ]});
        await media("reduce");
        await canvas.waitFor({state: "hidden"});
        await capture(theme + "-reduced");
        assert(await page.locator("#solid").isDisabled());
        await page.locator("#swap").check();
        await capture(theme + "-reduced-shift");
        await page.locator("#swap").uncheck();
        await media("no-preference");
        await canvas.waitFor({state: "visible"});
        assert.equal(await page.locator("#theme").textContent(), theme);
        await capture(theme + "-reduced-reset");
        // Detaching resets the emulated color scheme as well as transparency.
        await session.detach();
      }
    }
    assert.deepEqual(errors, []);
    if (output) {
      return await cp(dir, output, {recursive: true, force: false, errorOnExist: true});
    }
    return JSON.parse(execFileSync(process.env.PYTHON || "python3", [grader, dir, String(scale), ...(live ? ["--live"] : [])]));
  } finally {
    await page.close();
    await rm(dir, {recursive: true, force: true});
  }
}

export async function checkMaterial(browser, accelerated) {
  const report = {version: browser.version(), surface: accelerated ? "WebGPU" : "opaque"};
  for (const scale of accelerated ? [1, 2] : [1]) {
    report[scale + "x"] = await record(browser, accelerated, scale);
    console.log(browser.browserType().name(), scale + "x", "standard materials, adaptive ink and restoration passed");
  }
  return report;
}
