import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {setTimeout as wait} from "node:timers/promises";

const focused = node => document.hasFocus() && node === document.activeElement;

async function start({page, origin, x, key, step, engine}, route, title, selector) {
  await page.goto(new URL("/showcase/" + route + "/", origin).href);
  const first = page.locator(selector);
  await first.waitFor();
  await wait(5300);
  const id = x("search", "--onlyvisible", "--name", title).split("\n").at(-1);
  x("windowfocus", "--sync", id);
  if (engine === "webkit") {
    for (let i = 0; i < 26; ++i) {
      key("Tab");
      await wait(320);
      if (await first.evaluate(focused)) break;
    }
  } else await first.focus();
  assert(await first.evaluate(focused));
  await wait(1200);
  await step("sticky", () => x("keydown", "Insert", "key", "--delay", "140", "a", "a", "keyup", "Insert"),
    selector, "Focus mode is sticky");
}

export async function checkSplitAccess(context) {
  const {page, step, engine} = context;
  await start(context, "splits", "Split workspace", "#next");
  const column = '#workspace > [role="separator"]', row = '#detail > [role="separator"]';
  const ranges = {};
  async function change(name, key, divider, value) {
    const webkit = engine === "webkit";
    const orientation = divider === column ? "vertical" : "horizontal";
    await step(name, key, divider, webkit ? orientation + " splitter" : value + " pixels");
    const handle = page.locator(divider);
    assert.equal(await handle.getAttribute("aria-valuenow"), String(value));
    assert((await page.locator("#status").innerText()).includes(value + " pixels"));
    if (!webkit) return;
    // Orca repeats the orientation in WebKitGTK. Read the actual focused
    // separator from the private accessibility bus before the next key.
    const nodes = JSON.parse(execFileSync(process.env.ATSPI_PYTHON || "python3", ["-c", `
import json
from atspi_fixture import Atspi, descendants
items = []
for node in descendants(Atspi.get_desktop(0)):
    if node.get_role() == Atspi.Role.SEPARATOR and node.get_state_set().contains(Atspi.StateType.FOCUSED):
        value = node.get_value_iface()
        items.append(dict(name=node.get_name(), current=value.get_current_value(),
                          min=value.get_minimum_value(), max=value.get_maximum_value()))
print(json.dumps(items))
`], {cwd: new URL("../../ports/linux/", import.meta.url), encoding: "utf8", timeout: 10000}));
    const expected = await handle.evaluate(el => ({name: el.getAttribute("aria-label"),
      current: +el.ariaValueNow, min: +el.ariaValueMin, max: +el.ariaValueMax}));
    assert.deepEqual(nodes, [expected]);
    ranges[name] = nodes[0];
  }
  await step("column", "shift+Tab", column, "View list width");
  await change("wider", "Right", column, 204);
  await step("next", "Tab", "#next", "Next view");
  await step("row", "Tab", row, "Preview height");
  await change("taller", "Down", row, 304);
  await change("min", "Home", row, 142);
  await change("max", "End", row, 353);
  if (engine === "webkit") return {ranges,
    limitation: "AT-SPI exposes the focused separator and numeric range. Orca announced the orientation without the updated size."};
  return {source: "Named separators and a polite status on committed resize"};
}

export async function checkAtlasAccess(context) {
  const {page, key, step} = context;
  await start(context, "atlas", "Atlas", "#route");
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
