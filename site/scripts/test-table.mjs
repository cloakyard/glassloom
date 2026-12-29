import {checkTableTouch} from "./test-table-touch.mjs";
import {disableGlassAPIs} from "./opaque-rendering.mjs";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {cp, mkdtemp, readFile, rm, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";

const url = new URL("/showcase/table/", process.env.SITE_URL || "http://localhost:4321");
const file = path => new URL("../../" + path, import.meta.url);
const grader = fileURLToPath(file("scripts/verify-table.py"));
const read = async path => (await readFile(file(path), "utf8")).trim().split("\n").map(line => line.split(":"));
const steps = await read("reference/interaction/table.steps");
steps.push(["thumb-top", "thumb", "94"], ["thumb-bottom", "thumb", "326"],
  ["range", "shift-up"], ["unextend", "shift-down"]);
const edits = await read("ports/table_edits.steps");
const keys = {right: "ArrowRight", left: "ArrowLeft", up: "ArrowUp", down: "ArrowDown",
  "shift-up": "Shift+ArrowUp", "shift-down": "Shift+ArrowDown", home: "Home", "shift-f10": "Shift+F10",
  "alt-up": "Alt+ArrowUp", "alt-down": "Alt+ArrowDown", escape: "Escape", enter: "Enter"};

function observe(host, state) {
  const grid = host.querySelector('[role="treegrid"]');
  const focus = document.activeElement.closest('[role="treegrid"], [role="menu"]');
  const attr = (node, key) => node?.getAttribute("aria-" + key);
  const label = el => attr(el, "label");
  const headers = [...grid.querySelectorAll('[role="columnheader"]')];
  const sorted = headers.find(cell => attr(cell, "sort"));
  const rows = [...grid.querySelectorAll('[role="rowgroup"] [role="row"]')];
  const commands = [...host.querySelectorAll('[role="menuitem"]')];
  const retained = window.cascade;
  return {state, selection: Number(host.dataset.selection), ids: host.dataset.order.split(",").map(Number),
    grid: [label(grid), Number(attr(grid, "rowcount")), Number(attr(grid, "colcount"))],
    column: sorted?.dataset.key ?? "manual", descending: attr(sorted, "sort") === "descending",
    widths: headers.map(el => el.getBoundingClientRect().width),
    headers: headers.map(el => label(el) + (el === sorted ? ", " + attr(el, "sort") : "")),
    cells: rows.map(el => {
      const cells = el.querySelectorAll('[role="gridcell"]');
      return [label(el), cells[0].textContent, cells.length, Number(attr(el, "rowindex")),
        Number(attr(el, "level")), attr(el, "selected") === "true", attr(cells[0].querySelector("button"), "expanded") ?? null];
    }),
    active: label(document.getElementById(attr(grid, "activedescendant"))) ?? null,
    focus: focus?.getAttribute("role") ?? null,
    buttons: [...grid.querySelectorAll('[role="rowgroup"] button')].map(label),
    menu: commands.map(el => el.textContent), enabled: commands.map(el => !el.disabled),
    moves: window.requests.length,
    retained: retained && [retained.isConnected && label(retained),
      (retained.getBoundingClientRect().top - grid.getBoundingClientRect().top) * devicePixelRatio]};
}

async function replay(page, folder, theme, scale, live) {
  await page.goto(url.href);
  await page.waitForFunction(() => /^(WebGPU|Opaque)/.test(document.querySelector("#renderer").textContent));
  const board = page.locator("#specimen"), host = page.locator("#releases");
  const lens = board.locator("canvas").last();
  assert.equal(await lens.isVisible(), live);
  await board.evaluate(el => {
    // Measure the whole rectangular table, including the scroll gutter.
    // The page's rounded clip blends its outermost pixels with the shadow
    // differently when Chromium switches scroll compositing layers.
    el.closest(".viewport").style.borderRadius = "0";
    const {x, y} = el.getBoundingClientRect();
    el.style.position = "relative";
    el.style.left = Math.round(x) - x + "px";
    el.style.top = Math.round(y) - y + "px";
    window.requests = [];
    el.querySelector("#releases").addEventListener("tablemove", event => window.requests.push(event.detail));
  });
  const clip = await board.boundingBox();
  const xy = (x, y) => [clip.x + Number(x), clip.y + Number(y)];
  const conditions = {};
  async function capture(state) {
    const name = state + ".png";
    conditions[name] = await board.boundingBox();
    await page.screenshot({clip, path: join(folder, name)});
  }
  const settle = () => page.evaluate(() =>
    new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  async function play([state, action, ...points]) {
    const mouse = page.mouse;
    if (keys[action]) await page.keyboard.press(keys[action]);
    else if (action === "right-click") await mouse.click(...xy(...points), {button: "right"});
    else if (action === "invoke") await page.getByRole("menuitem", {name: points[0]}).click();
    else if (action === "thumb") {
      const box = await host.locator(".gl-table-thumb").boundingBox();
      await mouse.move(box.x + 5, box.y + box.height / 2);
      await mouse.down();
      await mouse.move(...xy(551, points[0]));
      await mouse.up();
    } else if (action === "release" || action === "cancel-release") {
      if (action === "cancel-release") await page.keyboard.press("Escape");
      await mouse.up();
    } else if (action) {
      const [x, y, endX, endY] = ["hold", "cancel-drag"].includes(action) ? points : [action, ...points];
      if (!endX) await mouse.click(...xy(x, y));
      else {
        await mouse.move(...xy(x, y));
        await mouse.down();
        await mouse.move(...xy(endX, endY));
        if (action === "hold") {
          await page.waitForFunction(top => {
            const body = document.querySelector('[role="rowgroup"]');
            return top ? body.scrollTop === 0 : body.scrollTop + body.clientHeight === body.scrollHeight;
          }, state === "edge-top");
        } else {
          if (action === "cancel-drag") await page.keyboard.press("Escape");
          await mouse.up();
        }
      }
    }
    if (state === "next") await host.evaluate(el => { window.cascade = el.querySelector('[aria-label="Cascade"]'); });
    if (action === "shift-f10" || action === "right-click") {
      // A fast ArrowDown must reveal the focused row immediately at any
      // display cadence, including a menu opened from a point anchor.
      assert(await page.getByRole("menu").evaluate(menu =>
        getComputedStyle(menu).clipPath==="none" && !menu.getAnimations().length));
    }
    const result = await host.evaluate(observe, state);
    await capture(state);
    if (["edge-drop", "edge-return", "drag", "nested", "branch"].includes(state)) {
      await settle();
      await capture(state + "-idle");
      if (state === "edge-drop" && scale === 2 && page.context().browser().browserType().name() === "chromium") {
        // Keep the natural first/idle pair above. Moving the paint layer from
        // the viewport to its tracks also exposed a one-level corner flicker.
        for (const [layer, selector] of [["body", ".gl-table-body"], ["tracks", ".gl-tracks"]]) {
          const style = await page.addStyleTag({content: `#releases ${selector} { will-change: transform }`});
          try {
            await settle();
            await capture(state + "-" + layer);
          } finally {
            await style.evaluate(el => el.remove());
          }
        }
      }
    }
    return result;
  }
  async function save(name, value) {
    await writeFile(join(folder, name + ".json"), JSON.stringify(value));
  }
  for (const [name, sequence] of [["states", steps], ["edits", edits]]) {
    const rows = [];
    for (const entry of sequence) rows.push(await play(entry));
    await save(name, rows);
  }
  await save("moves", await page.evaluate(() => window.requests));
  await save("conditions", conditions);
  const renderer = await page.locator("#renderer").innerText();
  if (live) {
    const before = await lens.screenshot();
    await page.getByRole("slider").press("End");
    await page.waitForFunction(() => document.querySelector("#percent").textContent === "100%");
    assert(!before.equals(await lens.screenshot()), "Glass strength did not change the toolbar");
    await page.locator("#opaque").check();
    await lens.waitFor({state: "hidden"});
    assert.equal(await host.getAttribute("data-selection"), "2");
  }
  return {renderer, ...JSON.parse(execFileSync(process.env.PYTHON || "python3",
    [grader, "--web", folder, theme, String(scale)]))};
}

export async function checkTable(browser, accelerated) {
  const result = {version: browser.version()}, errors = [];
  for (const colorScheme of ["light", "dark"]) for (const deviceScaleFactor of [1, 2]) {
    const live = accelerated && deviceScaleFactor === 1 && colorScheme === "light";
    const page = await browser.newPage({viewport: {width: 1200, height: 1100}, deviceScaleFactor, colorScheme});
    const folder = await mkdtemp(join(tmpdir(), "glassloom-table-"));
    try {
      page.setDefaultTimeout(12000);
      page.on("pageerror", error => errors.push(error.message));
      if (!live) await page.addInitScript(disableGlassAPIs);
      result[colorScheme + deviceScaleFactor + "x"] = await replay(page, folder, colorScheme, deviceScaleFactor, live);
    } catch (error) {
      // Preserve the first frame and the idle sample for exact pixel failures.
      if (process.env.GLASSLOOM_TABLE_FAILURES) {
        const key = [browser.browserType().name(), colorScheme, deviceScaleFactor + "x"].join("-");
        const output = join(process.env.GLASSLOOM_TABLE_FAILURES, key);
        await cp(folder, output, {recursive: true, force: false, errorOnExist: true})
          .catch(reason => console.warn("Could not save table captures", reason));
      }
      throw error;
    } finally {
      await page.close();
      await rm(folder, {recursive: true, force: true});
    }
  }
  assert.deepEqual(errors, []);
  result.touch = await checkTableTouch(browser);
  console.log(browser.browserType().name(), "table selection, sorting, clipping, column edits and moves passed");
  return result;
}
