import {disableGlassAPIs} from "./opaque-rendering.mjs";
import assert from "node:assert/strict";

export async function checkLayers(browser, backend) {
  const accelerated = backend !== "Opaque";
  const page = await browser.newPage({viewport: {width: 1000, height: 840}, deviceScaleFactor: 1.25});
  page.setDefaultTimeout(12000);
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  if (!accelerated) await page.addInitScript(disableGlassAPIs);
  if (backend === "WebGL 2") await page.addInitScript(() => {
    Object.defineProperty(navigator, "gpu", {value: {requestAdapter: async () => null}});
  });
  try {
    await page.goto(new URL("/showcase/layers/", process.env.SITE_URL || "http://localhost:4321").href);
    await page.waitForFunction(() => !document.querySelector("[data-mode]").textContent.startsWith("Checking"));
    assert((await page.locator("[data-mode]").textContent()).startsWith(backend), backend);
    const glass = page.locator("#lens");
    const opaque = page.locator("#opaque");
    const finish = page.locator("#finish");
    const scroll = page.getByRole("region", {name: "Scroll the backdrop"});
    const stage = page.locator(".lens-stage");
    const position = value => page.waitForFunction(expected =>
      document.querySelector("#position").textContent === expected, value);
    assert.equal(await glass.isVisible(), accelerated);
    assert.equal(await opaque.isEnabled(), accelerated);
    assert.equal(await finish.isEnabled(), accelerated);
    await page.locator("#offset").press("Home");
    await position("0%");
    const start = await stage.screenshot();
    await scroll.press("End");
    await position("100%");
    assert.equal(await page.locator("#offset").inputValue(), "100");
    assert(!start.equals(await stage.screenshot()), "Scrolling must repaint the backdrop");

    await page.locator("select").selectOption("stripes");
    const swap = page.locator("#swap");
    await swap.focus();
    const original = await stage.screenshot();
    await swap.press("Enter");
    assert.equal(await page.locator("#order").textContent(), "Left pair in front");
    assert(!original.equals(await stage.screenshot()), "The refracted overlap must change with paint order");
    await swap.press("Enter");
    assert(original.equals(await stage.screenshot()), "Swapping back must recover the original pixels");
    if (accelerated) {
      await finish.press("End");
      assert(!original.equals(await stage.screenshot()), "Frost must change the layered result");
      await opaque.check();
      await glass.waitFor({state: "hidden"});
      assert(await finish.isDisabled());
    }
    await page.locator("#gap").press("End");
    assert.equal(await page.locator("#distance").textContent(), "56 px");
    await page.locator("select").selectOption("photo");
    await page.setViewportSize({width: 320, height: 760});
    assert(await stage.evaluate(el => el.scrollWidth === el.clientWidth));
    if (accelerated) {
      await opaque.uncheck();
      await glass.waitFor();
      assert.equal(await finish.inputValue(), "100");
      assert(await glass.evaluate(el => el.width === Math.round(el.clientWidth * devicePixelRatio)));
    }
    const frames = page.locator(".frames");
    const first = await frames.screenshot();
    await page.locator("#step").press("End");
    assert.equal(await page.locator("#point").textContent(), "64 pt");
    const last = await frames.screenshot();
    assert(!first.equals(last), "The recorded comparison must follow the slider");
    await page.emulateMedia({colorScheme: "dark"});
    await page.locator(".frame").first().evaluate(async el => {
      const image = new Image();
      image.src = getComputedStyle(el).backgroundImage.match(/url\(["']?([^"')]+)/)[1];
      await image.decode();
    });
    assert(!last.equals(await frames.screenshot()));
    assert.equal(await glass.isVisible(), accelerated);
    assert.deepEqual(errors, []);
    console.log(browser.browserType().name(), backend, "scroll, overlap, reflow and recorded comparison passed");
  } finally {
    await page.close();
  }
}
