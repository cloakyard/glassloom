import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp, rm, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const url = new URL("/showcase/paths/", process.env.SITE_URL || "http://localhost:4321");
const grader = fileURLToPath(new URL("../../scripts/verify-paths.py", import.meta.url));

async function replay(page, folder, theme, scale, live) {
  await page.goto(url.href);
  const art = page.locator("#drawing"), hit = page.locator("#hit");
  await art.waitFor();
  const hits = [];
  for (const state of ["standard","offset","reversed","restored"]) {
    const value = state === "restored" ? "standard" : state;
    await page.locator('input[name="drawing"][value="' + value + '"]').press("Space");
    await page.waitForFunction(v => document.querySelector("input[name=drawing]:checked").value === v, value);
    const image = await art.evaluate(async el => {
      await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
      return el.toDataURL().split(",")[1];
    });
    await writeFile(join(folder, state + ".png"), Buffer.from(image, "base64"));
    // Firefox can lose precision when Playwright subtracts fractional
    // corner coordinates. Read the layout dimensions directly.
    const b = await art.evaluate(el => el.getBoundingClientRect().toJSON());
    assert.deepEqual([b.width, b.height], [560, 360]);
    async function probe(x, y) {
      await page.mouse.click(b.x + x, b.y + y);
      return hit.getAttribute("data-result");
    }
    for (const x of [32,56,104,152,208,232,280,328]) {
      const name = x < 200 ? "winding" : "even";
      const result = await probe(x,260);
      assert(["outside", name].includes(result), result);
      hits.push(name + (result === name ? "-inside" : "-outside"));
    }
    assert.equal(await probe(464,250), state === "reversed" ? "blue" : "green");
    assert.equal(await probe(392,238), "outside", "Hit target escaped its clip");
    await page.locator("#winding").press("Enter");
    assert.equal(await hit.getAttribute("data-result"), state === "reversed" ? "outside" : "winding");
  }
  await writeFile(join(folder, "hits.txt"), hits.join("\n")+"\n");
  const result = JSON.parse(execFileSync(process.env.PYTHON || "python3",
    [grader, folder, "--web", theme, String(scale)], {encoding: "utf8"}));
  if (live) {
    await page.locator("#inspect").check();
    const lens = page.locator("#picture canvas").last();
    await lens.waitFor();
    const before = await lens.screenshot();
    await page.locator("#position").press("End");
    assert(!before.equals(await lens.screenshot()), "Lens must follow position changes");
    await page.locator("#inspect").uncheck();
    await lens.waitFor({state: "hidden"});
  }
  await page.setViewportSize({width: 370, height: 810});
  await art.scrollIntoViewIfNeeded();
  const b = await art.boundingBox();
  for (const [x, expected] of [[104, "winding"], [280, "outside"]]) {
    await page.touchscreen.tap(b.x + x*b.width/560, b.y + 260*b.height/360);
    assert.equal(await hit.getAttribute("data-result"), expected, "Scaled hit mismatch");
  }
  return {score: result.score, states: result.states, touchProbes: 2, liveLens: live};
}

export async function checkPaths(browser, accelerated) {
  const results = {version: browser.version()}, errors = [];
  for (const colorScheme of ["light","dark"]) for (const deviceScaleFactor of [1,2]) {
    const live = accelerated && deviceScaleFactor === 1;
    const folder = await mkdtemp(join(tmpdir(), "glassloom-paths-"));
    const page = await browser.newPage({viewport: {width: 1060, height: 1000}, colorScheme, deviceScaleFactor, hasTouch: true});
    try {
      page.setDefaultTimeout(9000);
      page.on("pageerror", e => errors.push(e.message));
      if (!live) await page.addInitScript(disableGlassAPIs);
      const key = colorScheme + deviceScaleFactor + "x";
      results[key] = await replay(page, folder, colorScheme, deviceScaleFactor, live);
      console.log(browser.browserType().name(), key, "Paths passed");
    } finally {
      await page.close();
      await rm(folder, {recursive: true, force: true});
    }
  }
  assert.deepEqual(errors, []);
  return results;
}
