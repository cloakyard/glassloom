import {disableGlassAPIs} from "./opaque-rendering.mjs";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp, readFile, rm, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";

const url = new URL("/showcase/folders/", process.env.SITE_URL || "http://localhost:4321");
const file = path => new URL("../../" + path, import.meta.url);
const lines = async path => (await readFile(file(path), "utf8")).trim().split("\n");
const reference = async path => JSON.parse(await readFile(file("evidence/interaction/" + path)));
const sidebar = await reference("sidebar/results.json");
const names = ["", "Inbox", "Saved", "Local", "Recent", "Archive", "Projects", "Design", "Icons", "Notes", "Shared"];
const badges = {1: "12", 4: "5", 8: "3", 10: "103"};
const arrows = {down: "ArrowDown", up: "ArrowUp", left: "ArrowLeft", right: "ArrowRight"};

// Replay the recorded clicks in CSS points. The title reports the bound
// selection independently of the highlighted and active rows in the tree.
async function walk(page, theme, short = false) {
  const steps = await lines("reference/interaction/sidebar" + (short ? "-scroll" : "") + ".steps");
  const saved = await lines("evidence/interaction/sidebar/" + (short ? "scroll-215/light" : theme) + "/swiftui/state.txt");
  const tree = page.getByRole("tree", {name: "Folders"});
  const savedRow = await tree.getByRole("treeitem", {name: "Saved"}).elementHandle();
  const trace = [];
  assert.equal(steps.length, saved.length);
  for (const [index, step] of steps.entries()) {
    const [state, key, y] = step.split(":");
    if (y) await tree.click({position: {x: +key, y: +y}});
    else if (arrows[key]) await tree.press(arrows[key]);
    else if (key) await page.locator(key === "m" ? "#move" : "#insert").click();
    const [name, selection, local] = saved[index].split(" ");
    assert.equal(name, state);
    assert.equal(await page.locator("#title").innerText(), names[selection], state);
    const view = await tree.evaluate(root => {
      const area = root.getBoundingClientRect();
      const all = selector => [...root.querySelectorAll(selector)].filter(el => el.getClientRects().length);
      const selected = root.querySelector('[aria-selected="true"]');
      const [active] = root.querySelectorAll('[role=treeitem][tabindex="0"]');
      const box = selected?.getBoundingClientRect();
      return {
        active: active?.getClientRects().length ? active.dataset.key : null,
        selected: selected?.dataset.key, scroll: root.scrollTop, height: root.clientHeight,
        center: box ? Math.round(box.top - area.top + box.height / 2) : null,
        local: root.querySelector('[data-key="3"]').getAttribute("aria-expanded"),
        rows: all(".gl-section-title, .gl-item").map(el => +el.dataset.key || 0),
        badges: Object.fromEntries(all(".gl-badge").map(el => [el.parentElement.dataset.key, el.innerText])),
      };
    });
    assert.equal(view.local, String(Boolean(+local)), state);
    assert(view.active, state);
    assert.equal(view.height, short ? 215 : 352);
    const shown = view.rows.includes(+selection);
    assert.equal(view.selected, shown ? selection : undefined, state);
    if (shown) {
      assert.equal(view.active, selection);
      assert(view.center >= 16 && view.center <= view.height - 16, state);
    }
    if (!short) {
      const native = sidebar[theme].swiftui.states[state];
      assert.deepEqual(view.rows, native.rows, state);
      assert.equal(view.center, native.highlight_y, state);
      assert.deepEqual(view.badges, Object.fromEntries(Object.entries(badges).filter(([id]) => native.rows.includes(+id))));
      assert(await savedRow.evaluate(node => node.isConnected), "Saved must retain identity through edits");
    }
    trace.push([name, +selection, view.center, view.scroll]);
  }
  if (short) assert(trace.some(row => row[3] > 0));
  return trace;
}

async function edits(page) {
  const tree = page.locator("#tree"), filter = page.getByRole("searchbox");
  const saved = page.getByRole("textbox", {name: "Saved note"});
  await saved.fill("Cliff walk");
  await page.locator("#move").click();
  await page.locator("#insert").click();
  assert.equal(await saved.inputValue(), "Cliff walk");
  await tree.getByRole("treeitem", {name: "Shared 103"}).click();
  await page.locator("#insert").click();
  assert.equal(await page.locator("#title").innerText(), "Saved");
  await filter.fill("icons");
  assert.deepEqual(await tree.getByRole("treeitem").allInnerTexts().then(rows => rows.map(text => text.split(/\s/)[0])),
    ["Projects", "Design", "Icons"]);
  await tree.getByRole("treeitem", {name: "Icons 3"}).click();
  await filter.fill("no folder");
  assert(await page.getByText("No matching folders").isVisible());
  assert.equal(await tree.getAttribute("tabindex"), "0");
  assert.equal(await tree.locator('[tabindex="0"]').count(), 0);
  await filter.clear();
  assert.equal(await page.locator("#title").innerText(), "Icons");
  assert.equal(await tree.getByRole("treeitem", {selected: true}).count(), 0);
  await tree.press("ArrowRight");
  assert.equal(await tree.getByRole("treeitem", {selected: true}).count(), 1);
  assert.equal(await tree.locator('[tabindex="0"]').count(), 1);
  assert(await tree.getByRole("treeitem", {name: "Icons 3"}).evaluate(el => el === document.activeElement));
  await tree.evaluate(node => node.dir = "rtl");
  await tree.press("ArrowRight");
  assert.equal(await page.locator("#title").innerText(), "Design");
  await tree.evaluate(node => node.dir = "ltr");
}

export async function forms(page, theme) {
  const folder = await mkdtemp(join(tmpdir(), "glassloom-forms-"));
  const marker = page.locator("#markers");
  const layout = page.locator("#arrangement");
  // The outer details element fades in. The desktop fixtures compare
  // settled form layouts, including exact restoration of the dark fill.
  const motion = await page.addStyleTag({content: "#folders details::details-content {transition:none}"});
  await page.locator("#folders summary").click();
  const pin = await page.addStyleTag({content: "#folders .frame {position:fixed; top:0; right:0; margin:0; z-index:1}"});
  try {
    for (const state of ["wide", "compact", "mirrored", "restored"]) {
      await layout.selectOption(state === "restored" ? "wide" : state);
      await page.evaluate(() => window.scrollTo({top: 0, behavior: "instant"}));
      await marker.screenshot({path: join(folder, state + ".png")});
    }
    const {x, y} = await marker.boundingBox();
    await marker.evaluate(el => {
      window.hits = [];
      el.addEventListener("click", event => {
        if (event.target.matches("button")) window.hits.push(event.target.getAttribute("aria-label"));
      });
    });
    for (const point of await lines("reference/interaction/forms.points")) {
      const [dx, dy] = point.split(" ").map(Number);
      await page.mouse.click(x + dx, y + dy);
    }
    const hits = await page.evaluate(() => window.hits);
    await writeFile(join(folder, "hits.txt"), hits.join("\n"));
    return JSON.parse(execFileSync(process.env.PYTHON || "python3",
      [fileURLToPath(file("scripts/verify-forms.py")), folder, "--web", theme]));
  } finally {
    await motion.evaluate(el => el.remove());
    await pin.evaluate(el => el.remove());
    await rm(folder, {recursive: true, force: true});
  }
}

async function sheet(page, theme) {
  const native = await reference("sheet/" + theme + "/swiftui/events.json");
  const opener = page.locator("#reset"), dialog = page.getByRole("dialog", {name: "Reset view?"});
  const filter = page.getByRole("searchbox");
  const keys = {tab: "Tab", wrap: "Tab", back: "Shift+Tab", escape: "Escape", reopen: "Space",
    return: "Enter", "space-open": "Space", "space-cancel": "Space", "space-again": "Space",
    "space-tab": "Tab", "space-reset": "Space"};
  let opens = 0, applied = 0, cancelled = 0, open = false;
  const focus = [];
  for (const event of native.events) {
    const {name} = event;
    if (!open) {
      await filter.fill("Saved");
      await opener.focus();
    }
    if (keys[name]) await page.keyboard.press(keys[name]);
    else if (name === "outside") await page.mouse.click(20, 20);
    else if (name === "cancel" || name === "reset") await page.locator(name === "cancel" ? "#cancel" : "#confirm").click();
    else if (name !== "rest") await opener.click();
    await dialog.waitFor({state: event.open ? "visible" : "hidden"});
    const next = await dialog.isVisible();
    if (next && !open) opens++;
    if (open && !next) {
      const action = await page.locator("#folders dialog").evaluate(node => node.returnValue);
      if (action === "confirm") applied++;
      else cancelled++;
      assert.equal(await filter.inputValue(), action === "confirm" ? "" : "Saved");
      assert.equal(await page.getByRole("textbox", {name: "Saved note"}).inputValue(), "Cliff walk");
    }
    open = next;
    const current = await page.evaluate(() => ["", "reset", "cancel", "confirm"].indexOf(document.activeElement.id));
    assert.deepEqual([current, opens, applied, cancelled], [event.focus, event.opens, event.applied, event.cancelled], name);
    focus.push(current);
  }
  return {focus, opens, applied, cancelled};
}

async function masked(page, theme) {
  const states = await lines("evidence/interaction/fields/" + theme + "/swiftui/states.txt");
  const input = page.getByLabel("Test code");
  // Use the host's editing shortcuts. Control+A can move the caret to the
  // start on macOS, leaving nothing selected for the copy and cut checks.
  const keys = {mask: "x", more: "y", three: "z", select: "ControlOrMeta+a", "blocked-copy": "ControlOrMeta+c",
    "blocked-cut": "ControlOrMeta+x", replace: "v", append: "w", erase: "Backspace", submit: "Enter"};
  const trace = [];
  await input.focus();
  for (const [state, key] of Object.entries({password: null, ...keys})) {
    if (key) await input.press(key);
    const line = states.find(line => line.startsWith(state + " "));
    const [, count, start, length] = /masked=(\d+) focus=password selection=(\d+)\+(\d+)/.exec(line);
    const row = await input.evaluate(el => [el.type, document.activeElement === el,
      el.value.length, el.selectionStart, el.selectionEnd - el.selectionStart]);
    assert.deepEqual(row, ["password", true, +count, +start, +length], state);
    trace.push([state, ...row.slice(2)]);
  }
  await input.clear();
  return trace;
}

async function indicators(page, theme) {
  const path = "indicators/" + theme + "/swiftui/";
  const {levels} = await reference(path + "input.json");
  const slider = page.getByRole("slider", {name: /Level/});
  const panel = page.locator(".meters");
  assert.equal(await panel.getByRole("progressbar").count(), 2);
  assert.equal(await panel.getByRole("meter").count(), 2);
  for (const [i, level] of levels.entries()) {
    const native = await reference(path + "ax-" + i + ".json");
    await slider.fill(String(level));
    const values = await panel.locator("meter, progress").evaluateAll(controls => controls.map(el => ({
      name: el.getAttribute("aria-label"), min: el.min ?? 0, max: el.max, value: el.value,
      ring: el.closest(".gl-ring")?.style.getPropertyValue("--gl-progress") || null,
    })));
    assert.equal(await page.locator("#percent").innerText(), level + "%");
    for (const {name, min, max, value, ring} of values) {
      const ref = native[name];
      assert.deepEqual([min, max, value], [ref.min, ref.max, ref.value], name);
      if (name === "Sync" || name === "Reserve") assert(Math.abs(parseFloat(ring) - level) < .001);
    }
  }
  return {levels, controls: 4};
}

async function folderActions(browser) {
  const page = await browser.newPage({viewport: {width: 390, height: 844}, hasTouch: true});
  page.setDefaultTimeout(6000);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  try {
    await page.addInitScript(disableGlassAPIs);
    await page.goto(url.href);
    const tree = page.getByRole("tree", {name: "Folders"});
    const row = id => tree.locator('[data-key="' + id + '"]');
    const selected = () => tree.locator('[aria-selected="true"]').getAttribute("data-key");
    const menu = page.getByRole("menu");
    const move = menu.getByRole("menuitem", {name: "Move to top"});
    await row(2).scrollIntoViewIfNeeded();
    const point = async node => {
      const box = await node.boundingBox();
      return {x: Math.round(box.x + box.width / 2), y: Math.round(box.y + box.height / 2)};
    };
    const press = async node => {
      const {x, y} = await point(node);
      const pointer = {pointerType: "touch", pointerId: 12, isPrimary: true, clientX: x, clientY: y};
      await node.dispatchEvent("pointerdown", pointer);
      return () => node.dispatchEvent("pointerup", pointer);
    };
    // Reuse the keyed nodes during an active hold. Neither the old target
    // nor the row now under the contact should receive a menu.
    const end = await press(row(2));
    await page.locator("#move").evaluate(button => button.click());
    await page.waitForTimeout(600);
    await end();
    assert(await menu.isHidden());
    assert.equal(await selected(), "1");
    await page.locator("#move").evaluate(button => button.click());

    const chromium = browser.browserType().name() === "chromium";
    if (chromium) {
      const session = await page.context().newCDPSession(page);
      await session.send("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [await point(row(2))]});
      await menu.waitFor();
      await session.send("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []});
    } else {
      const release = await press(row(2));
      await menu.waitFor();
      await release();
      await row(2).dispatchEvent("click");
    }
    assert.equal(await menu.getAttribute("aria-label"), "Saved");
    assert.equal(await selected(), "1");
    const height = (await move.boundingBox()).height;
    assert(height >= 44);
    await move.tap();
    assert(await menu.isHidden());
    assert.equal(await tree.getByRole("treeitem").first().getAttribute("data-key"), "2");
    assert.equal(await selected(), "1");
    await row(2).click({button: "right"});
    assert(await move.isDisabled());
    await page.keyboard.press("Escape");
    assert(await row(1).evaluate(node => node === document.activeElement));
    await page.keyboard.press("Shift+F10");
    assert.equal(await menu.getAttribute("aria-label"), "Inbox");
    await page.keyboard.press("End");
    await page.keyboard.press("Enter");
    assert.equal(await tree.getByRole("treeitem").first().getAttribute("data-key"), "1");
    await row(3).locator(".gl-disclosure").tap();
    await row(4).tap();
    assert.equal(await selected(), "4");
    // Deliver a scroll already queued when the menu opened, then move the
    // same scrollport again. Only the second event moves the anchor.
    await row(2).evaluate(node => {
      node.closest('[role="tree"]').scrollTop = 0;
      node.dispatchEvent(new MouseEvent("contextmenu", {bubbles: true, cancelable: true}));
    });
    await page.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))));
    assert(await menu.isVisible());
    await tree.evaluate(el => { el.scrollTop = 18; });
    await menu.waitFor({state: "hidden"});
    await row(2).click({button: "right"});
    await menu.getByRole("menuitem", {name: "Select Saved"}).tap();
    assert.equal(await selected(), "2");
    assert.deepEqual(errors, []);
    return {input: chromium ? "CDP touch" : "pointer events", height, moved: "Saved", selected: await selected()};
  } finally {
    await page.close();
  }
}

export async function checkFolders(browser, accelerated) {
  const report = {version: browser.version(), surface: accelerated ? "WebGPU" : "opaque",
    columns: ["state", "selection", "highlightCenter", "scrollTop"]};
  for (const colorScheme of ["light", "dark"]) {
    const page = await browser.newPage({viewport: {width: 1210, height: 940}, colorScheme, deviceScaleFactor: 2});
    const errors = [];
    page.setDefaultTimeout(10000);
    page.on("pageerror", e => errors.push(e.message));
    if (!accelerated) await page.addInitScript(disableGlassAPIs);
    try {
      await page.goto(url.href);
      await page.waitForFunction(() => /^(WebGPU|Opaque)/.test(document.querySelector("#renderer").textContent));
      assert.equal(await page.locator(".scene canvas").last().isVisible(), accelerated);
      const states = await walk(page, colorScheme);
      await edits(page);
      const confirmation = await sheet(page, colorScheme);
      const field = await masked(page, colorScheme);
      const meters = await indicators(page, colorScheme);
      const geometry = await forms(page, colorScheme);
      report[colorScheme] = {states, geometry, confirmation, field, meters};
      if (colorScheme === "light") {
        await page.setViewportSize({width: 390, height: 850});
        await page.goto(url.href);
        report.scroll = await walk(page, colorScheme, true);
        await page.setViewportSize({width: 320, height: 860});
        await page.evaluate(() => document.documentElement.style.fontSize = "32px");
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      }
      assert.deepEqual(errors, []);
      console.log(browser.browserType().name(), colorScheme, "sidebar edits, sheet, masked field, indicators and form alignment passed");
    } finally {
      await page.close();
    }
  }
  report.actions = await folderActions(browser);
  return report;
}
