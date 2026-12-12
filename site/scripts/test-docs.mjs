import assert from "node:assert/strict";
import { chromium, firefox, webkit } from "playwright";
import { groups } from "../src/docs/sidebar.mjs";

const origin = process.env.SITE_URL || "http://127.0.0.1:4321";
const topics = groups.flatMap(([, entries]) => entries.map(([slug]) => `/docs/${slug}/`));

for (const engine of [chromium, webkit, firefox]) {
  const browser = await engine.launch();
  try {
    const context = await browser.newContext({ baseURL: origin });
    const page = await context.newPage();
    await page.goto("/docs/");
    assert.equal(await page.getByText("Local Metal dependency", { exact: true }).count(), 0);
    const menu = page.getByRole("navigation", { name: "Main" });
    for (const url of topics) assert.equal(await menu.locator(`a[href="${url}"]`).count(), 1, url);

    await page.keyboard.press("ControlOrMeta+k");
    const search = page.getByRole("dialog", { name: "Search" });
    await search.getByRole("textbox").fill("GlassCheckbox");
    await search.getByRole("link", { name: /Add a checkbox/i }).first().click();
    assert.equal(new URL(page.url()).pathname, "/docs/add-a-checkbox/");
    await page.getByRole("heading", { name: "Add a checkbox", exact: true }).waitFor();
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await search.getByRole("textbox").fill("unlikelyglassloomxyz");
    await search.getByText(/no results/i).waitFor();
    await page.keyboard.press("Escape");
    assert.equal(await search.isVisible(), false);

    await page.setViewportSize({ width: 375, height: 812 });
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1));
    const pre = page.locator("pre").first();
    assert(await pre.evaluate(el => el.scrollWidth > el.clientWidth && getComputedStyle(el).overflowX === "auto"));
    await page.getByRole("button", { name: "Menu", exact: true }).click();
    await menu.locator('a[href="/docs/"]').click();
    await page.waitForURL("**/docs/");

    const staticPage = await (await browser.newContext({ baseURL: origin, javaScriptEnabled: false })).newPage();
    await staticPage.goto("/docs/");
    await staticPage.getByRole("link", { name: "Run your first app" }).click();
    assert.equal(await staticPage.locator("h1").innerText(), "Start a standalone app");
    await staticPage.locator('a[href="/docs/use-the-linux-wgpu-port/"]').filter({ hasText: "Vulkan" }).click();
    assert.equal(await staticPage.locator("h1").innerText(), "Use the Linux wgpu port");
    await staticPage.goto("/roadmap/#after-01");
    assert.equal(await staticPage.locator("#after-01").innerText(), "After 0.1");
    for (const anchor of ["replay-slider-motion", "replay-switch-motion", "measure-group-refraction", "compare-overlapping-toolbars", "tune-glass-by-appearance", "capture-a-native-layer-sweep"]) {
      const link = staticPage.locator(`a[href="/docs/give-users-an-appearance-setting/#${anchor}"]`);
      assert.equal(await link.count(), 1, anchor);
      await link.click();
      assert.equal(new URL(staticPage.url()).hash, "#" + anchor);
      assert.equal(await staticPage.locator("#" + anchor).count(), 1, anchor);
      await staticPage.goBack();
    }
    console.log(`${engine.name()} passed docs search, navigation, mobile code and no-script checks.`);
  } finally {
    await browser.close();
  }
}
