import {execFileSync} from "node:child_process";
import assert from "node:assert/strict";
import {setTimeout as wait} from "node:timers/promises";

export async function checkSearchAccess({page, origin, x, key, step, webkit}) {
  await page.goto(new URL("/showcase/search/", origin).href);
  const editor = page.getByRole("combobox", {name: "Find places"});
  await editor.waitFor();
  await wait(3500);
  const id = x("search", "--onlyvisible", "--name", "Place search").split("\n").at(-1);
  x("windowfocus", "--sync", id);
  if (webkit) {
    for (let i = 0; i < 20; i++) {
      key("Tab");
      await wait(320);
      if (await editor.evaluate(node => document.hasFocus() && node === document.activeElement)) break;
    }
  } else await editor.focus();
  assert(await editor.evaluate(node => document.hasFocus() && node === document.activeElement));
  await wait(700);
  await step("sticky", () => x("keydown", "Insert", "key", "--delay", "140", "a", "a", "keyup", "Insert"),
    "#query", "Focus mode is sticky");
  const places = () => page.locator("#results strong").allTextContents();
  const selected = () => page.locator("#suggestions").getByRole("option", {selected: true}).textContent();
  await step("filtered", "l", "#query", webkit ? "expanded" : "3 places");
  assert.deepEqual(await places(), ["Lake", "Lagoon", "Larch"]);
  await step("first", "Down", "#query", "Lake");
  assert.equal(await selected(), "Lake");
  await step("next", "Down", "#query", "Lagoon");
  assert.equal(await selected(), "Lagoon");
  // A desktop browser can reserve Control+Page Down for changing tabs.
  // Exercise the native radio group on the real keyboard path.
  const radios = [];
  async function scopeKey(name, action, label) {
    const selector = label === "Water" ? "label:last-child input:checked" : "label:first-child input:checked";
    if (!webkit) return step(name, action, selector, label);
    // WebKitGTK can be silent while the radio itself has focus. Check
    // the actual AT-SPI node here, then require speech back on the field.
    key(action);
    await page.waitForFunction(selector => document.activeElement.matches(selector), selector);
    await wait(650);
    const selected = JSON.parse(execFileSync(process.env.ATSPI_PYTHON || "python3", ["-c", `
import json
from atspi_fixture import Atspi, descendants
print(json.dumps([dict(label=node.get_name(), checked=node.get_state_set().contains(Atspi.StateType.CHECKED))
    for node in descendants(Atspi.get_desktop(0)) if node.get_role() == Atspi.Role.RADIO_BUTTON
    and node.get_state_set().contains(Atspi.StateType.FOCUSED)]))
`], {cwd: new URL("../../ports/linux/", import.meta.url), encoding: "utf8", timeout: 10000}));
    assert.deepEqual(selected, [{label, checked: true}]);
    radios.push(selected[0]);
  }
  async function changeScope(name, direction, label) {
    key("Escape");
    await wait(550);
    assert.equal(await editor.getAttribute("aria-expanded"), "false");
    await step(name + "-clear", "Tab", "#clear", "Clear search");
    await scopeKey(name + "-group", "Tab", label === "Water" ? "All" : "Water");
    await scopeKey(name, direction, label);
    key("shift+Tab");
    await wait(640);
    await step(name + "-field", "shift+Tab", "#query", webkit ? (label === "Water" ? "2 places · Water" : "3 places · All") : "Find places");
  }
  await changeScope("water", "Right", "Water");
  assert.deepEqual(await places(), ["Lake", "Lagoon"]);
  await step("last", "Up", "#query", "Lagoon");
  key("End"); // Tab can select the whole field on return. Append to the existing query.
  await wait(450);
  await step("miss", "z", "#query", "No results");
  assert.equal(await editor.inputValue(), "lz");
  assert.deepEqual(await places(), []);
  assert.equal(await editor.getAttribute("aria-activedescendant"), null);
  await step("delete", "BackSpace", "#query", webkit ? "expanded" : "2 places");
  assert.deepEqual(await places(), ["Lake", "Lagoon"]);
  await changeScope("all", "Left", "All");
  assert.deepEqual(await places(), ["Lake", "Lagoon", "Larch"]);
  await step("bottom", "Up", "#query", "Larch");
  await step("accept", "Return", "#query", webkit ? "collapsed" : "Larch");
  assert.equal(await editor.inputValue(), "Larch");
  assert.equal(await editor.getAttribute("aria-expanded"), "false");
  await step("clear", "Tab", "#clear", "Clear search");
  await step("restore", "space", "#query", "4 places");
  assert.equal(await editor.inputValue(), "");
  assert.deepEqual(await places(), ["Lake", "Lagoon", "Larch", "Pine"]);
  if (webkit) return {radios, limitation: "AT-SPI radio focus and selection, spoken scope on field return. Expansion and collapse speech do not confirm typed counts or acceptance by name."};
}
