import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {setTimeout as wait} from "node:timers/promises";

// Use only a synthetic sample on the disposable accessibility bus. Never
// include field contents, raw AT-SPI text or the reader log in evidence.
const sample = "marzipan";
export function checkMaskedSpeech(words) {
  assert(!words.join("").toLowerCase().replace(/[^a-z]/g, "").includes(sample), "Orca exposed the test code");
}

export async function checkFolderAccess({page, origin, x, key, step, webkit}) {
  await page.goto(new URL("/showcase/folders/", origin).href);
  const search = page.getByRole("searchbox", {name: "Filter folders"});
  await search.waitFor();
  await wait(3500);
  const id = x("search", "--onlyvisible", "--name", "Folder browser").split("\n").at(-1);
  x("windowfocus", "--sync", id);
  if (webkit) {
    for (let i = 0; i < 20; i++) {
      key("Tab");
      await wait(320);
      if (await search.evaluate(el => document.hasFocus() && document.activeElement === el)) break;
    }
    assert(await search.evaluate(el => document.hasFocus() && document.activeElement === el));
  } else await search.focus();
  await wait(700);
  // In browse mode Orca can consume End before the tree receives it.
  await step("sticky", () => x("keydown", "Insert", "key", "--delay", "140", "a", "a", "keyup", "Insert"),
    "input[type=search]", "Focus mode is sticky");
  const tree = '#tree [role=treeitem][tabindex="0"]';
  const active = () => page.locator(tree).evaluate(row => {
    return [row.querySelector(".gl-name").textContent, row.getAttribute("aria-expanded"), row.getAttribute("aria-selected")];
  });
  await step("tree", "Tab", tree, "Inbox");
  await step("projects", "End", tree, "Projects");
  assert.deepEqual(await active(), ["Projects", "false", "true"]);
  // GTK reports the updated name, while Chromium and Firefox also emit
  // the expanded state. Require spoken disclosure on every route.
  await step("expand", "Right", tree, webkit ? "2 subfolders visible" : "expanded");
  assert.deepEqual(await active(), ["Projects", "true", "true"]);
  await step("design", "Down", tree, "Design");
  await step("parent", "Left", tree, "Projects");
  await step("collapse", "Left", tree, webkit ? "2 subfolders hidden" : "collapsed");
  assert.deepEqual(await active(), ["Projects", "false", "true"]);
  await step("filter", "shift+Tab", "input[type=search]", "Filter folders");
  await search.fill("Notes");
  await wait(700);
  await step("filtered", "Tab", tree, "Projects");
  assert.deepEqual(await active(), ["Projects", "true", "true"]);
  await step("child", "Down", tree, "Notes");
  assert.deepEqual(await active(), ["Notes", null, "true"]);
  await step("move", "Tab", "#move", "Reverse favorites");
  await step("add", "Tab", "#insert", "Add Shared");
  await step("reset", "Tab", "#reset", "Reset view");
  await step("sheet", "space", "#cancel", "Cancel");
  await step("return", "Escape", "#reset", "Reset view");
  assert.equal(await search.inputValue(), "Notes");
  await step("reopen", "space", "#cancel", "Cancel");
  await step("confirm", "Tab", "#confirm", "Reset");
  await step("accepted", "space", "#reset", "Reset view");
  assert.equal(await search.inputValue(), "");
  assert.deepEqual(await active(), ["Inbox", null, "true"]);

  const field = page.getByLabel("Test code");
  await step("masked", () => field.focus(), "input[type=password]", "Test code");
  await field.fill(sample);
  await wait(850);
  const mask = JSON.parse(execFileSync(process.env.ATSPI_PYTHON || "python3", ["-c", `
from atspi_fixture import Atspi, descendants
import json
fields = [node for node in descendants(Atspi.get_desktop(0))
          if node.get_role() == Atspi.Role.PASSWORD_TEXT and node.get_state_set().contains(Atspi.StateType.FOCUSED)]
assert len(fields) == 1, "Expected one focused masked editor"
node = fields[0]
assert node.get_name() == "Test code", "Unexpected name on masked editor"
text = node.get_text_iface()
value = (Atspi.Text.get_text(text, 0, -1) or "") if text else ""
assert set(value) <= set("•●*"), "Unexpected AT-SPI text in masked editor"
print(json.dumps(dict(role=node.get_role_name(), textInterface=bool(text), maskLength=len(value))))
`], {cwd: new URL("../../ports/linux/", import.meta.url), encoding: "utf8", timeout: 10000}));
  assert([0, sample.length].includes(mask.maskLength));
  await field.clear();
  return mask;
}
