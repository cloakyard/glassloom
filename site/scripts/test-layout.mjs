import {disableGlassAPIs} from "./opaque-rendering.mjs";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp, readFile, rm, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";

const url = new URL("/showcase/layout/", process.env.SITE_URL || "http://localhost:4321");
const grader = name => fileURLToPath(new URL("../../scripts/verify-" + name + ".py", import.meta.url));
const points = (await readFile(new URL("../../reference/interaction/shapes.points", import.meta.url), "utf8"))
  .trim().split("\n").map(row => row.split(" ").map(Number));
const reference = async path => JSON.parse(await readFile(new URL("../../evidence/interaction/" + path, import.meta.url)));
const stacks = await reference("stacks/results.json");

// Check logical geometry before rasterization. Intersect the oversize
// buttons with their clipping parent. The pixel test also checks occlusion.
export async function boxes(frame) {
  return frame.evaluate(root => {
    const origin = root.getBoundingClientRect();
    const bounds = {};
    const regions = {spacers: ".elastic", aligned: ".aligned", separated: ".separated", column: ":scope > .gl-column", layers: ".clipped"};
    for (const [name, selector] of Object.entries(regions)) {
      const region = root.querySelector(selector);
      const clip = region.getBoundingClientRect();
      for (const tile of region.querySelectorAll(".blue,.coral,.mint")) {
        const b = tile.getBoundingClientRect();
        bounds[name + "-" + tile.className] = [Math.max(clip.left, b.left) - origin.x, Math.max(clip.top, b.top) - origin.y,
          Math.min(clip.right, b.right) - origin.x, Math.min(clip.bottom, b.bottom) - origin.y];
      }
    }
    return bounds;
  });
}

async function record(page, name, theme, replay, opaque = false) {
  const frame = page.locator("#" + name);
  const folder = await mkdtemp(join(tmpdir(), "glassloom-" + name + "-"));
  // Pin only the surrounding scroll viewport to avoid capturing a partial
  // device pixel of the article above it. Leave the specimen untouched.
  const pin = await page.addStyleTag({content: ".viewport:has(> #" + name + ") {position:fixed; right:0; top:0; z-index:1}"});
  try {
    const hits = await replay(frame, async state => {
      // Firefox can scroll to a fractional CSS pixel when focusing controls.
      // Normalize the screenshot origin without changing the pinned frame.
      await page.evaluate(() => window.scrollTo({top: 0, behavior: "instant"}));
      const {x, y, width, height} = await frame.boundingBox();
      assert.deepEqual([width, Math.round(height)], [520, 352]);
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      await page.screenshot({clip: {x: Math.round(x), y: Math.round(y), width, height: 352}, path: join(folder, state + ".png")});
    });
    await writeFile(join(folder, "hits.txt"), hits.join("\n"));
    return JSON.parse(execFileSync(process.env.PYTHON || "python3", [grader(name), folder, opaque ? "--opaque" : "--web", theme]));
  } finally {
    await pin.evaluate(el => el.remove());
    await rm(folder, {recursive: true, force: true});
  }
}

async function compareShapes(page, theme, accelerated) {
  const style = page.locator("#style");
  return record(page, "shapes", theme, async (frame, capture) => {
    for (const state of ["wide", "tall", "border", "restored"]) {
      await style.selectOption(state === "restored" ? "wide" : state);
      await capture(state);
    }
    await frame.evaluate(root => {
      window.shapeHits = [];
      root.addEventListener("click", e => window.shapeHits.push(e.target.dataset.shape ?? "background"));
    });
    const {x, y} = await frame.boundingBox();
    for (const [dx, dy] of points) await page.mouse.click(x + dx, y + dy);
    return page.evaluate(() => window.shapeHits);
  }, !accelerated);
}

export async function compareStacks(page, theme) {
  const compact = page.locator("#compact");
  const native = stacks[theme].swiftui;
  return record(page, "stacks", theme, async (frame, capture) => {
    for (const state of ["wide", "compact", "restored"]) {
      await compact.setChecked(state === "compact");
      const tiles = await boxes(frame);
      const expected = Object.fromEntries(Object.entries(native.states[state].tiles).map(([key, t]) => [key, t.bounds]));
      assert.deepEqual(tiles, expected, state);
      await capture(state);
    }
    await frame.evaluate(root => {
      window.tileHits = [];
      root.addEventListener("click", e => {
        if (e.target.matches("button")) window.tileHits.push(e.target.getAttribute("aria-label").toLowerCase());
      });
    });
    const {x, y} = await frame.boundingBox();
    // Both overflow strips would be clickable without the nested layer clip.
    for (const [dx, dy, count] of [[260,270,1], [244,270,2], [228,270,3], [214,270,3], [260,230,3], [260,270,4]]) {
      await page.mouse.click(x + dx, y + dy);
      assert.deepEqual(await page.evaluate(() => window.tileHits), native.hits.slice(0, count));
      assert.equal((await page.locator("#hit").innerText()).toLowerCase(), native.hits[count - 1] + " pressed");
    }
    return page.evaluate(() => window.tileHits);
  });
}

async function checkLabels(page, theme) {
  const mac = "links/navigation/" + theme + "/swiftui/";
  const [first, disabled, changed] = await Promise.all(["first", "disabled", "changed"].map(name => reference(mac + name + "-ax.json")));
  const bounds = (await reference("links/navigation/results.json"))[theme].swiftui.labelBoundsPt;
  const labels = page.locator(".labels");
  const names = first.slice(1).map(row => row.name);
  assert((await labels.ariaSnapshot()).includes(names.join(" ")));
  const styles = await labels.locator(".gl-label").evaluateAll(items => items.map(item => {
    const icon = item.querySelector("svg").getBoundingClientRect();
    const text = item.querySelector("span");
    const rect = text.getBoundingClientRect();
    return {name: text.textContent, icon: [icon.width, icon.height], title: rect.width > 1,
      gap: icon.width && rect.width > 1 ? rect.left - icon.right : null};
  }));
  for (const [i, label] of styles.entries()) {
    assert.equal(label.name, names[i]);
    const rect = bounds[label.name + "Icon"];
    assert.deepEqual(label.icon, rect ? [rect[1] - rect[0], rect[3] - rect[2]] : [0, 0]);
    assert.equal(label.title, !!bounds[label.name + "Title"]);
  }
  assert.equal(styles[0].gap, 8);

  // Use local fragments instead of opening the external SwiftUI test URLs.
  // Verify the browser's actual location, including cancellation and Back.
  const link = page.getByRole("link", {name: first[0].name, exact: true});
  const select = page.locator("#destination");
  const hash = () => new URL(page.url()).hash;
  assert.equal(await link.isEnabled(), first[0].enabled);
  await link.hover();
  await page.mouse.down();
  await page.mouse.move(20, 20, {steps: 5});
  await page.mouse.up();
  assert.equal(hash(), "");
  await link.focus();
  await page.keyboard.press("Space");
  assert.equal(hash(), "");
  await page.keyboard.press("Enter");
  await page.waitForURL("**/#lakeside");
  assert(await page.locator("#lakeside").isVisible());
  await page.goBack();
  assert.equal(hash(), "");
  await select.selectOption("");
  assert.equal(await link.isEnabled(), disabled[0].enabled);
  assert.equal(await link.getAttribute("href"), null);
  await link.scrollIntoViewIfNeeded();
  const box = await link.boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await link.evaluate(el => { el.focus(); el.click(); });
  assert(await link.evaluate(el => document.activeElement !== el));
  assert.equal(hash(), "");
  await select.selectOption("#ridge");
  assert.equal(await link.isEnabled(), changed[0].enabled);
  await link.click();
  await page.waitForURL("**/#ridge");
  assert(await page.locator("#ridge").isVisible());
  assert(!await page.locator("#lakeside").isVisible());
  const phases = (await reference(mac + "links.json")).phases;
  const activated = key => {
    const i = phases.findIndex(p => p.name === key);
    return phases[i].actions > phases[i - 1].actions;
  };
  return {styles, link: {name: first[0].name, swiftui: {space: activated("space"), enter: activated("return")},
    web: {space: false, enter: true, disabledHref: null, destinations: ["#lakeside", "#ridge"]}}};
}

async function checkText(page, theme) {
  const native = (await reference("library/" + theme + "/swiftui/observations.json")).states[0].text;
  const heading = page.locator(".heading .gl-text");
  const measurements = await heading.evaluateAll(nodes => nodes.map(node => {
    const marker = document.createElement("span");
    marker.style.display = "inline-block";
    node.append(marker);
    const baseline = marker.getBoundingClientRect().top;
    marker.remove();
    const {width, height} = node.getBoundingClientRect();
    return {text: node.textContent, baseline, width, height};
  }));
  assert.equal(measurements[0].baseline, measurements[1].baseline);
  const metrics = measurements.map(({text, width, height}) => {
    const ref = native.find(row => row.names.includes(text));
    assert.equal(height, ref.rect[3]);
    assert(Math.abs(width - ref.rect[2]) < 10, text);
    return {text, height, swiftuiWidth: ref.rect[2], webWidth: +width.toFixed(2)};
  });
  const rtl = page.locator("#rtl");
  const order = () => heading.evaluateAll(([title, count]) => title.getBoundingClientRect().left < count.getBoundingClientRect().left);
  assert(await order());
  await rtl.check();
  assert(!await order());
  await rtl.uncheck();
  const excerpt = page.locator("#excerpt");
  const lines = () => excerpt.evaluate(el => Math.round(el.getBoundingClientRect().height / parseFloat(getComputedStyle(el).lineHeight)));
  const wide = await lines();
  await page.locator("#measure").press("Home");
  const narrow = await lines();
  assert(narrow > wide);
  await page.locator("#truncate").check();
  assert.equal(await lines(), 1);
  assert(await excerpt.evaluate(el => el.scrollWidth > el.clientWidth && getComputedStyle(el).textOverflow === "ellipsis"));
  await excerpt.selectText();
  assert.equal(await page.evaluate(() => getSelection().toString()), await excerpt.textContent());
  await page.locator("#truncate").uncheck();
  assert.equal(await lines(), narrow);
  await page.setViewportSize({width: 320, height: 820});
  await page.evaluate(() => document.documentElement.style.fontSize = "32px");
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth &&
    [...document.querySelectorAll("article, article .gl-row, #excerpt")].every(node => node.scrollWidth <= node.clientWidth + 1)));
  assert((await page.locator(".labels").ariaSnapshot()).includes("Favorites"));
  return {metrics, lines: {wide, narrow, truncated: 1, doubledAt320: await lines()}};
}

export async function checkLayout(browser, accelerated) {
  const report = {version: browser.version(), surface: accelerated ? "WebGPU" : "opaque", scale: 2};
  for (const colorScheme of ["light", "dark"]) {
    const page = await browser.newPage({viewport: {width: 1240, height: 960}, deviceScaleFactor: 2, colorScheme});
    const errors = [];
    page.setDefaultTimeout(12000);
    page.on("pageerror", e => errors.push(e.message));
    if (!accelerated) await page.addInitScript(disableGlassAPIs);
    try {
      await page.goto(url.href);
      // Each example warms independently as it approaches the viewport.
      for (const selector of [".scene","#stacks .backdrop","#shapes .backdrop"]) {
        const host = page.locator(selector);
        await host.scrollIntoViewIfNeeded();
        await page.waitForFunction(({selector,accelerated}) => {
          const el = document.querySelector(selector);
          return el.dataset.mode && !el.dataset.mode.startsWith("Checking") &&
            el.querySelector("canvas").width > 1 &&
            el.querySelectorAll("canvas:not([hidden])").length === (accelerated ? 2 : 1);
        },{selector,accelerated});
      }
      const shapes = await compareShapes(page, colorScheme, accelerated);
      const geometry = await compareStacks(page, colorScheme);
      const labels = await checkLabels(page, colorScheme);
      const text = await checkText(page, colorScheme);
      report[colorScheme] = {geometry, shapes, ...labels, ...text};
      assert.deepEqual(errors, []);
      console.log(browser.browserType().name(), colorScheme, "stack and shape masks, hits, links, labels and text passed");
    } finally {
      await page.close();
    }
  }
  return report;
}
