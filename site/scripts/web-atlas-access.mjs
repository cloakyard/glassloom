import assert from "node:assert/strict";
import {setTimeout as wait} from "node:timers/promises";

export async function checkAtlasAccess({page, origin, x, key, step, engine}) {
  await page.goto(new URL("/showcase/atlas/", origin).href);
  const route = page.getByRole("tab", {name: "Route"});
  await route.waitFor();
  await wait(4100);
  const id = x("search", "--onlyvisible", "--name", "Atlas").split("\n").at(-1);
  x("windowfocus", "--sync", id);
  const focused = node => document.hasFocus() && node === document.activeElement;
  if (engine === "webkit") {
    for (let i = 0; i < 26; ++i) {
      key("Tab");
      await wait(320);
      if (await route.evaluate(focused)) break;
    }
  } else await route.focus();
  assert(await route.evaluate(focused));
  await wait(700);
  await step("sticky", () => x("keydown", "Insert", "key", "--delay", "140", "a", "a", "keyup", "Insert"),
    "#route", "Focus mode is sticky");
  await step("forecast", "Right", "#weather", "Weather");
  await step("tides", "Right", "#tides", "Tides");
  await step("wrap", "Right", "#notes", "Notes");
  await step("reverse", "Left", "#tides", "Tides");
  await step("accessory", "shift+Tab", "#next", "Next stop");
  await page.locator("#mini").evaluate(el => el.click());
  assert(await page.locator("#next").evaluate(focused));
  key("Return");
  await page.waitForFunction(() => document.querySelector("#stop").textContent === "2/3");
  await step("inline", "Tab", "#tides", "Tides");
  await step("first", "Home", "#notes", "Notes");
  await step("route", "Right", "#route", "Route");
  assert.equal(await page.locator("#route-page .coast strong").textContent(), "Blue cove");
  return {accessoryFocusRetained: true, stop: "Blue cove"};
}
