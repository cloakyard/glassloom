import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {setTimeout as wait} from "node:timers/promises";

export async function checkToolbarAccess({page, origin, x, key, step, engine}) {
  await page.goto(new URL("/showcase/toolbar/", origin).href);
  const next = page.locator('[data-command="Next"]');
  await next.waitFor();
  // Let Orca finish reading the page before sending the focus-mode chord.
  await wait(12000);
  const id = x("search", "--onlyvisible", "--name", "Adaptive toolbar").split("\n").at(-1);
  x("windowfocus", "--sync", id);
  const focused = node => document.hasFocus() && node === document.activeElement;
  if (engine === "webkit") {
    for (let i = 0; i < 20; i++) {
      key("Tab");
      await wait(320);
      if (await next.evaluate(focused)) break;
    }
  } else await next.focus();
  assert(await next.evaluate(focused));
  await wait(700);
  await step("sticky", () => x("keydown", "Insert", "key", "--delay", "140", "a", "a", "keyup", "Insert"),
    '[data-command="Next"]', "Focus mode is sticky");
  const resize = width => () => page.locator("#width").evaluate((slider, width) => {
    slider.valueAsNumber = width - Number(slider.dataset.minWidth);
    slider.dispatchEvent(new Event("input"));
  }, width);
  const share = '[data-command="Share"]';
  await step("pin", "Tab", '[data-command="Pin"]', "Pin");
  await step("share", "Tab", share, "Share");
  await step("collapse", resize(360), "[data-more]", "More");
  await step("open", "space", '[role="menu"] > :first-child', "Navigation");
  assert(await page.locator("[data-more]").evaluate(el =>
    document.getElementById(el.getAttribute("aria-controls")) === document.querySelector("dialog[open]")));
  await step("organize", "Down", '[role="menu"] > :nth-child(2)', "Organize");
  const menuFocus = {};
  async function changeLevel(name, direction, label) {
    const selector = direction === "Right" ? '[role="menuitemcheckbox"][aria-checked="false"]' : '[role="menu"] > :nth-child(2)';
    await step(name, direction, selector, label);
    if (engine !== "chromium") return;
    // Orca sometimes omits the first name after Chromium changes menu
    // levels. Record the actual utterances and require AT-SPI focus too.
    const items = JSON.parse(execFileSync(process.env.ATSPI_PYTHON || "python3", ["-c", `
import json
from atspi_fixture import Atspi, descendants
print(json.dumps([dict(name=node.get_name(), role=node.get_role_name())
    for node in descendants(Atspi.get_desktop(0))
    if node.get_state_set().contains(Atspi.StateType.FOCUSED)
    and node.get_role() in (Atspi.Role.MENU, Atspi.Role.MENU_ITEM, Atspi.Role.CHECK_MENU_ITEM)]))
`], {cwd: new URL("../../ports/linux/", import.meta.url), encoding: "utf8", timeout: 10000}));
    assert.deepEqual(items.map(item => item.name), [label]);
    menuFocus[name] = items[0];
  }
  await changeLevel("enter", "Right", "Pin");
  assert(await page.getByRole("menuitem", {name: "Copy"}).isDisabled());
  await step("skip-disabled", "Down", '[role="menu"] > :last-child', "Share");
  await changeLevel("back", "Left", "Organize");
  await changeLevel("return", "Right", "Pin");
  await step("select", "Down", '[role="menu"] > :last-child', "Share");
  await step("invoke", "Return", "[data-more]", "More");
  assert.equal(await page.locator("#last").innerText(), "Share · Lake");
  assert.equal(await page.getByRole("dialog").count(), 0);
  await step("restore", resize(640), share, "Share");
  await step("width", () => page.locator("#width").focus(), "#width", "640 pixels");
  await step("narrow", "Left", "#width", "639 pixels");
  assert.equal(await page.locator("#size").innerText(), "639 px");
  if (engine === "chromium") return {menuFocus, limitation: "AT-SPI focus required at each change of level. Orca can omit the first name after the menu changes."};
}
