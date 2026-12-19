import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {setTimeout as wait} from "node:timers/promises";

const focused = node => document.hasFocus() && node === document.activeElement;

async function start({page, origin, x, key, step, engine}, route, title, selector) {
  const url = new URL("/showcase/" + route + "/", origin).href;
  if (page.url() !== url) await page.goto(url, {timeout: 45000});
  const first = page.locator(selector);
  // First paint includes startup with an active accessibility tree.
  // Use the navigation allowance here and the normal deadline per key.
  await first.waitFor({timeout: 45000});
  // Let the longer page summaries finish before setting keyboard focus.
  await wait(["almanac", "waypoints", "table"].includes(route) ? 12000 : 5300);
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

export async function checkInteractionAccess(context) {
  const {page, step} = context;
  await start(context, "interaction", "Glass in motion", "#position");
  await step("frost", "Tab", "#frost", "Frosted");
  await step("position", "shift+Tab", "#position", "Sun position");
  await step("increase", "Right", "#position", "51");
  assert.equal(await page.locator("#position").inputValue(), "51");
  await step("restore", "Left", "#position", "50");
  await step("return", "Tab", "#frost", "Frosted");
  await step("frosted", "space", "#frost:checked", "on");
  await step("clear", "space", "#frost:not(:checked)", "off");
  // The range is reused. A stale name or value would cause someone
  // navigating by speech to move a different part of the scene.
  async function scene(target, position, commits) {
    const state = JSON.parse(await page.locator("#report").inputValue());
    const {slider,paintedPosition,sun,lens,frosted} = state;
    assert.deepEqual([state.target,slider,paintedPosition,sun,lens,frosted,state.commits],
      [target,position,position,50,target === "lens" ? position : 80,false,commits]);
    return {target:state.target,slider,paintedPosition,frosted,commits:state.commits};
  }
  const initial = await scene("sun",50,2);
  await step("sunSlider","shift+Tab","#position","Sun position");
  await step("chooseMotion","shift+Tab","#sun:checked","Sun");
  await step("chooseLens","Right","#lens:checked","Lens");
  await step("lensSlider","Tab","#position","Lens position");
  await scene("lens",80,2);
  await step("lensLeft","Left","#position","79");
  const moved = await scene("lens",79,3);
  await step("lensRestore","Right","#position","80");
  await scene("lens",80,4);
  await step("backToLens","shift+Tab","#lens:checked","Lens");
  // Chromium can omit the repeated radio name when returning to the
  // same selection. Inspect what the desktop exposes before leaving it.
  const returning = JSON.parse(execFileSync(process.env.ATSPI_PYTHON || "python3", ["-c", `
import json
from atspi_fixture import Atspi, descendants
print(json.dumps([dict(name=n.get_name(), checked=n.get_state_set().contains(Atspi.StateType.CHECKED))
    for n in descendants(Atspi.get_desktop(0)) if n.get_role() == Atspi.Role.RADIO_BUTTON
    and n.get_state_set().contains(Atspi.StateType.FOCUSED)]))
`], {cwd:new URL("../../ports/linux/",import.meta.url),encoding:"utf8",timeout:10000}));
  assert.deepEqual(returning,[{name:"Lens",checked:true}]);
  await step("chooseSun","Left","#sun:checked","Sun");
  await step("backToSun","Tab","#position","Sun position");
  return {initial,moved,returningRadio:returning[0],restored:await scene("sun",50,4)};
}

export async function checkAlmanacAccess(context) {
  const {page, step} = context;
  await start(context, "almanac", "Almanac", "#term");
  const nativeFocus = {};
  async function control(name, chord, selector, label, pressed) {
    await step(name, chord, pressed == null ? selector : selector + "[aria-pressed=" + pressed + "]", label);
    // Page changes replace the day buttons. Inspect the newly focused
    // native object as well as Orca's speech, including on a repeated date.
    const nodes = JSON.parse(execFileSync(process.env.ATSPI_PYTHON || "python3", ["-c", `
import json
from atspi_fixture import Atspi, descendants
print(json.dumps([dict(name=n.get_name(), role=n.get_role_name(),
                       pressed=n.get_state_set().contains(Atspi.StateType.PRESSED))
    for n in descendants(Atspi.get_desktop(0))
    if n.get_state_set().contains(Atspi.StateType.FOCUSED)
    and n.get_role() in (Atspi.Role.PUSH_BUTTON, Atspi.Role.TOGGLE_BUTTON)]))
`], {cwd: new URL("../../ports/linux/", import.meta.url), encoding: "utf8", timeout: 10000}));
    const target = await page.locator(selector).getAttribute("aria-label");
    assert.deepEqual(nodes.map(n => [n.name, n.pressed]), [[target, pressed ?? false]], JSON.stringify(nodes));
    nativeFocus[name] = nodes[0];
  }
  await step("menu", "space", '[role=menuitemradio][aria-checked=true]', "Winter studio");
  await step("find", "s", '[role=menuitemradio][aria-checked=false]', "Spring studio");
  await step("title", "Escape", "#term", "Winter studio");
  await step("density", "Tab", "#density", "Desktop");
  await step("help", "Tab", "#help", "Calendar help");
  await step("done", "Return", "#done", "Done");
  await step("dismiss", "Escape", "#help", "Calendar help");
  await step("next", "Tab", "#arrival .gl-calendar-forward", "Next month");
  await control("leap", "Return", '#arrival [data-date="2024-02-29"]', "February 29, 2024", false);
  const date = '#arrival [data-date="2024-02-27"]';
  await step("skip", "Left", date, "February 27, 2024");
  await control("choose", "Return", date, "pressed", true);
  assert.equal(await page.locator("#arrival-date").innerText(), "2024-02-27");
  await step("previous", "Tab", "#sessions .gl-calendar-back", "Previous month");
  await control("forward", "Tab", "#sessions .gl-calendar-forward", "Next month");
  const session = '#sessions [data-date="2024-02-06"]';
  await control("session", "Tab", session, "February 6, 2024", true);
  await control("remove", "space", session, "not pressed", false);
  assert.equal(await page.locator("#sessions").getAttribute("data-selection"), "2024-02-21");
  return {arrival: "2024-02-27", remainingSessions: ["2024-02-21"], nativeFocus};
}

async function focusedRange(handle) {
  const nodes = JSON.parse(execFileSync(process.env.ATSPI_PYTHON || "python3", ["-c", `
import json
from atspi_fixture import Atspi, descendants
items = []
for node in descendants(Atspi.get_desktop(0)):
    if node.get_role() in (Atspi.Role.SEPARATOR, Atspi.Role.SPIN_BUTTON) and node.get_state_set().contains(Atspi.StateType.FOCUSED):
        value = node.get_value_iface()
        items.append(dict(name=node.get_name(), current=value.get_current_value(),
                          min=value.get_minimum_value(), max=value.get_maximum_value()))
print(json.dumps(items))
`], {cwd: new URL("../../ports/linux/", import.meta.url), encoding: "utf8", timeout: 30000}));
  const expected = await handle.evaluate(el => el.type === "number" ? {
    name: el.labels[0].textContent, current: el.valueAsNumber, min: +el.min, max: +el.max,
  } : ({name: el.getAttribute("aria-label"),
    current: +el.ariaValueNow, min: +el.ariaValueMin, max: +el.ariaValueMax}));
  assert.deepEqual(nodes, [expected]);
  return nodes[0];
}

export async function checkWaypointsAccess(context) {
  const {page, step, engine} = context;
  await start(context, "waypoints", "Waypoints", '[data-book="2"]');
  const sidebar = '#columns > [aria-label="Resize journals"]';
  const pages = '#columns > [aria-label="Resize pages"]';
  // Replacing the same renderer label can suppress a simultaneous width
  // announcement in Firefox. Track the text node across all three redraws.
  const renderer = await page.locator("#renderer").evaluateHandle(el => el.firstChild);
  const ranges = {};
  async function change(name, chord, selector, width, label) {
    const text = label + " width " + width + " pixels";
    await step(name, chord, selector, engine === "webkit" ? "vertical splitter" : text);
    const handle = page.locator(selector);
    assert.equal(await page.locator("#pane-size").textContent(), text);
    assert(await renderer.evaluate(node => node?.isConnected), "Renderer label replaced on " + name);
    assert.equal(await handle.evaluate(el => el.previousElementSibling.offsetWidth), width);
    const range = await focusedRange(handle);
    assert.equal(range.current, width);
    ranges[name] = range;
  }
  await step("sidebar", "Tab", sidebar, "Resize journals");
  await change("wider", "Right", sidebar, 189, "Journals");
  await change("minimum", "Home", sidebar, 159, "Journals");
  await page.locator('[data-index="0"] [data-page="2"]').focus();
  await wait(engine === "webkit" ? 2400 : 500);
  await step("pages", "Tab", pages, "Resize pages");
  await change("pageWidth", "Right", pages, 247, "Pages");
  await renderer.dispose();
  await page.locator('[data-book="1"]').focus();
  await wait(engine === "webkit" ? 2400 : 500);
  // WebKitGTK can drop speech when a different journal becomes visible.
  // Check the actual focused accessible on each side of the transition.
  const nativeFocus = {};
  async function navigate(name, chord, selector, label, role) {
    await step(name, chord, selector, label);
    if (engine !== "webkit") return;
    const nodes = JSON.parse(execFileSync(process.env.ATSPI_PYTHON || "python3", ["-c", `
import json
from atspi_fixture import Atspi, descendants
print(json.dumps([dict(name=n.get_name() or n.get_text_iface().get_text(0, -1),
                       role="heading" if n.get_role() == Atspi.Role.HEADING else "button")
    for n in descendants(Atspi.get_desktop(0))
    if n.get_state_set().contains(Atspi.StateType.FOCUSED)
    and n.get_role() in (Atspi.Role.PUSH_BUTTON, Atspi.Role.HEADING)]))
`], {cwd: new URL("../../ports/linux/", import.meta.url), encoding: "utf8", timeout: 10000}));
    assert.equal(nodes.length, 1, JSON.stringify(nodes));
    assert.equal(nodes[0].role, role);
    assert(nodes[0].name.includes(label), JSON.stringify(nodes));
    nativeFocus[name] = nodes[0];
  }
  await navigate("highlands", "Return", '[data-index="1"] [data-page="0"]', "Blue hour", "button");
  await navigate("choose", "Tab", '[data-index="1"] [data-page="1"]', "Juniper pass", "button");
  await navigate("note", "Return", "#title", "Juniper pass", "heading");
  if (engine === "webkit") return {ranges, nativeFocus,
    limitation: "AT-SPI exposes the focused controls and separator values. Orca can omit the sizes and names after switching journals."};
  return {ranges};
}

export async function checkInspectorAccess(context) {
  const {page, step, engine} = context;
  await start(context, "scroll-bars", "Glass at the scroll edge", "#details");
  const divider = page.locator("#divider"), layout = page.locator("#layout");
  const ranges = {};
  await step("open", "Return", "#done", "Done");
  await step("focus", () => divider.focus(), "#divider", "Resize inspector");
  for (const [name, key, width] of [["wider","Left",208], ["minimum","Home",164], ["grow","Left",172]]) {
    const text = "Inspector width " + width + " pixels";
    await step(name, key, "#divider", engine === "webkit" ? "vertical splitter" : text);
    assert.equal(await page.locator("#pane-size").textContent(), text);
    assert.equal((await page.locator("#panel").boundingBox()).width, width);
    ranges[name] = await focusedRange(divider);
    assert.equal(ranges[name].current, width);
  }
  // A request for the exact size should read the actual selection, even
  // if the engine only spoke the orientation for a separator change.
  const field = page.locator("#inspector-width");
  for (const [name, key, value] of [["readWidth","Return",172], ["increment","Up",173], ["decrement","Down",172]]) {
    await step(name, key, "#inspector-width", String(value));
    assert.equal(await field.inputValue(), String(value));
    assert.equal(await divider.getAttribute("aria-valuenow"), String(value));
    assert.equal((await page.locator("#panel").boundingBox()).width, value);
  }
  await step("returnToDivider", "Escape", "#divider", "Resize inspector");
  await step("compact", () => layout.evaluate(el => el.style.width = "320px"), "#done", "Done");
  assert(await field.isDisabled());
  assert(await page.locator("#frame").isHidden());
  assert(await divider.isHidden());
  await step("dismiss", "Escape", "#details", "Details");
  await step("reopen", "Return", "#done", "Done");
  await layout.evaluate(el => el.style.removeProperty("width"));
  await divider.waitFor();
  assert.equal((await page.locator("#panel").boundingBox()).width, 172);
  assert(await page.locator("#done").evaluate(focused));
  return {ranges, restored:172};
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
    ranges[name] = await focusedRange(handle);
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

async function focusedPosition(field, engine, index) {
  const name = "Position of Albums";
  assert.deepEqual(await field.evaluate(el => [+el.min, el.valueAsNumber, +el.max]), [1, index, 13]);
  if (engine !== "webkit") {
    const range = await focusedRange(field);
    assert.deepEqual(range, {name, current:index, min:1, max:13});
    return range;
  }
  // WebKitGTK exposes input[type=number] as a text entry. Read the live
  // text through AT-SPI without attributing the DOM limits to the reader.
  const entries = JSON.parse(execFileSync(process.env.ATSPI_PYTHON || "python3", ["-c", `
import json
from atspi_fixture import Atspi, descendants
print(json.dumps([dict(name=node.get_name(), text=Atspi.Text.get_text(node, 0, -1))
    for node in descendants(Atspi.get_desktop(0))
    if node.get_role() == Atspi.Role.ENTRY and node.get_state_set().contains(Atspi.StateType.FOCUSED)
    and node.get_attributes().get("id") == "position"]))
`], {cwd: new URL("../../ports/linux/", import.meta.url), encoding:"utf8", timeout:30000}));
  assert.deepEqual(entries, [{name, text:String(index)}]);
  return entries[0];
}

export async function checkTableAccess(context) {
  const {page, step, engine} = context;
  const grid = '#releases [role="treegrid"]';
  await start(context, "table", "Music library", grid);
  const nativeRows = {};
  const selected = async (name, chord, label, speech = label) => {
    await step(name, chord, grid, speech);
    const current = await page.locator(grid).evaluate(el => {
      const row = document.getElementById(el.getAttribute("aria-activedescendant"));
      return [row?.getAttribute("aria-label"), row?.getAttribute("aria-selected")];
    });
    const suffix = ["open", "parent"].includes(name) ? ", expanded" : ", collapsed";
    assert.deepEqual(current, [label === "Albums" ? label + suffix : label, "true"]);
    const disclosure = engine === "webkit" && ["open", "close"].includes(name);
    const jump = engine !== "webkit" && ["last", "return"].includes(name);
    if (!disclosure && !jump) return;
    // A virtualized jump can expose the new selection without an Orca
    // utterance. WebKitGTK can defer a disclosure until focus returns.
    const native = JSON.parse(execFileSync(process.env.ATSPI_PYTHON || "python3", ["-c", `
import json
from atspi_fixture import Atspi, descendants
print(json.dumps([dict(name=node.get_name(), role=node.get_role_name(),
                       selected=node.get_state_set().contains(Atspi.StateType.SELECTED),
                       expanded=node.get_state_set().contains(Atspi.StateType.EXPANDED))
    for node in descendants(Atspi.get_desktop(0))
    if node.get_role() in (Atspi.Role.TABLE_ROW, Atspi.Role.PUSH_BUTTON)
    and ("Albums" in (node.get_name() or "") or node.get_name() == "Wind")]))
`], {cwd: new URL("../../ports/linux/", import.meta.url), encoding: "utf8", timeout: 30000}));
    if (jump) {
      const selected = native.filter(node => node.selected);
      assert.deepEqual(selected.map(node => node.name), [current[0]], JSON.stringify(native));
      nativeRows[name] = selected;
    } else {
      const expanded = name === "open";
      assert.deepEqual(native.map(node => node.name), [current[0], (expanded ? "Collapse" : "Expand") + " Albums"]);
      assert.equal(native[1].expanded, expanded);
      nativeRows[name] = native;
    }
  };
  await selected("first", "Home", "Albums");
  await selected("open", "Right", "Albums", "expanded");
  await selected("child", "Down", "Blue Hour");
  await selected("parent", "Left", "Albums", "Albums, expanded");
  await selected("close", "Left", "Albums", "collapsed");
  await selected("next", "Down", "Cascade");
  await selected("last", "End", "Wind");
  await selected("previous", "Up", "Surf");
  await selected("return", "Home", "Albums", "Albums, collapsed");
  await step("header", "Tab", grid + " [role=columnheader] button", "Title");
  await step("divider", "Tab", grid + " [role=separator]", "Resize Title");
  // Jump an entire folder to the end. Verify the submitted order, the
  // remounted active row, then read its new position through native AT.
  await page.locator("#manual").click();
  await page.locator(grid).focus();
  await wait(1600);
  const field = page.locator("#position");
  const positions = [];
  for (const [name, index] of [["position", 1], ["readBack", 13]]) {
    await step(name, "Return", "#position", "Position of Albums");
    positions.push(await focusedPosition(field, engine, index));
    if (index === 13) break;
    context.x("key", "--clearmodifiers", "ctrl+a", "1", "3");
    await wait(900);
    assert.equal(await field.inputValue(), "13");
    await step("move", "Return", grid, "Albums");
    assert.equal(await page.locator("#moved").textContent(), "Albums moved to 13 of 13");
    assert.equal(await page.locator(grid).evaluate(el => {
      const row = document.getElementById(el.getAttribute("aria-activedescendant"));
      return row?.ariaSelected === "true" && row.dataset.key === "1" && row.ariaPosInSet === "13";
    }), true);
  }
  await step("leavePosition", "Escape", grid, "Albums");
  return {selectedRowNames: 9, viewportCrossings: 2, nativeRows, positions,
    limitation: engine === "webkit" ? "Orca can defer the disclosure state until returning to the row."
      : "Orca can omit a row name after a jump. AT-SPI must expose the new selection."};
}
