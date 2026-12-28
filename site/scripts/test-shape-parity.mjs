// Capture the actual showcase boards and their keyboard and accessibility hosts.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium, firefox, webkit} from "playwright";
import {tabKey} from "./tab-key.mjs";

const output = process.argv[2];
assert(output, "Give a directory for the captures");
const url = path => new URL("/showcase/" + path + "/", process.env.SITE_URL || "http://localhost:4321").href;
const points = (await readFile(new URL("../../reference/interaction/shapes.points", import.meta.url), "utf8"))
  .trim().split("\n").map(row => row.split(" ").map(Number));
const names = ["Rectangle", "Rounded rectangle", "Uneven corners", "Circle", "Ellipse", "Capsule"];
const shapes = ["rectangle", "rounded", "uneven", "circle", "ellipse", "capsule"];
const system = process.platform === "darwin" ? ["-productVersion", "-buildVersion"]
  .map(arg => execFileSync("sw_vers", [arg], {encoding:"utf8"}).trim()).join(" ") : process.platform;

async function settle(page) {
  await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
}

// Check Chromium's browser accessibility tree separately from the DOM snapshots.
async function accessibility(cdp, labels) {
  if (!cdp) return undefined;
  const {nodes} = await cdp.send("Accessibility.getFullAXTree");
  return nodes.filter(n => !n.ignored && labels.includes(n.name?.value)).map(n => [
    n.role.value, n.name.value, !!n.properties.find(p => p.name === "focusable")?.value.value,
  ]);
}

async function layout(page, folder, tab, cdp) {
  await page.goto(url("layout"));
  const frame = page.locator("#shapes");
  await page.waitForFunction(() => /^(WebGPU|WebGL 2|Opaque)/.test(document.querySelector("#shapes .backdrop").dataset.mode));
  // Pin the viewport, leaving the measured shapes at their native dimensions.
  await page.addStyleTag({content:".viewport:has(> #shapes){position:fixed;top:0;right:0;z-index:1}"});
  const mode = await frame.locator(".backdrop").getAttribute("data-mode");
  const status = page.locator("#shape-hit");
  const path = name => join(folder, "shapes", name + ".png");
  const groups = {};
  for (const state of ["wide", "tall", "border", "restored"]) {
    await page.locator("#style").selectOption(state === "restored" ? "wide" : state);
    await settle(page);
    await frame.screenshot({path:path(state)});
    groups[state] = await frame.locator("button").evaluateAll(items => {
      const host = document.querySelector("#shapes").getBoundingClientRect();
      return items.map(el => {
        const b = el.getBoundingClientRect();
        return [el.dataset.shape, b.x-host.x, b.y-host.y, b.width, b.height, getComputedStyle(el).direction];
      });
    });
  }
  const {x, y} = await frame.boundingBox();
  const hits = [];
  for (const [a,b] of points) {
    await page.mouse.click(x+a,y+b);
    const text = await status.textContent();
    const target = names.findIndex(name => name + " pressed" === text);
    assert(target >= 0 || text === "Background pressed", text);
    hits.push(shapes[target] ?? "background");
  }
  const taps = [];
  const tree = await frame.ariaSnapshot();
  await page.locator("#style").focus();
  await page.keyboard.press(tab);
  assert(await frame.locator("..").evaluate(el => el === document.activeElement));
  const keyboard = [];
  for (const [index,name] of names.entries()) {
    await page.keyboard.press(tab);
    const button = frame.getByRole("button", {name, exact:true});
    assert(await button.evaluate(el => el === document.activeElement && el.matches(":focus-visible")));
    const key = index%2 ? "Enter" : "Space";
    await page.keyboard.press(key);
    const text = await status.textContent();
    assert.equal(text, name + " pressed");
    keyboard.push([name,key,text]);
    if (![2,4].includes(index)) {
      // Align Firefox's fractional scroll offset after changing keyboard focus.
      await page.evaluate(() => window.scrollTo({top:0,behavior:"instant"}));
      await settle(page);
      await page.screenshot({clip:{x,y,width:520,height:352},path:path("focus-" + shapes[index])});
    }
  }
  await page.keyboard.press("Shift+" + tab);
  assert(await frame.getByRole("button",{name:"Ellipse"}).evaluate(el => el === document.activeElement));
  for (const name of names) {
    const button = frame.getByRole("button", {name, exact:true});
    await button.tap();
    taps.push(await status.textContent());
    assert.equal(taps.at(-1), name + " pressed");
  }
  return {mode, groups, hits, taps, keyboard, tree, backward:"Ellipse", ax:await accessibility(cdp,names)};
}

async function drawing(page, folder, tab, cdp) {
  await page.goto(url("drawing"));
  await page.waitForFunction(() => /^(WebGPU|WebGL 2|Opaque)/.test(document.querySelector("#mode").textContent));
  await page.addStyleTag({content:".board{position:fixed!important;left:0;top:0;width:560px!important;z-index:1}"});
  const mode = await page.locator("#mode").textContent();
  const board = page.locator(".board");
  const trees = {}, focus = [], ax = {};
  async function capture(study,state) {
    await page.locator(".board[data-painted]").waitFor();
    await settle(page);
    await board.screenshot({path: join(folder,study,state+".png")});
    assert.equal(await page.locator("#mode").textContent(),mode);
  }
  const controls = page.getByRole("radio");
  await controls.first().focus();
  for (const study of ["gradients","images"]) {
    const image = study === "images";
    if (image) await page.keyboard.press("ArrowRight");
    await page.getByRole("img",{name:image ? /Coastal image/ : /gradient fills/}).waitFor();
    assert(await controls.nth(Number(image)).evaluate(el => el.checked && el === document.activeElement));
    await page.keyboard.press(tab);
    const active = await page.evaluate(() => document.activeElement.id);
    assert.equal(active, image ? "alignment" : "stops");
    focus.push(active);
    trees[study] = await board.ariaSnapshot();
    ax[study] = await accessibility(cdp,[await board.getAttribute("aria-label")]);
    assert(await board.evaluate(el => el.tabIndex === -1 && !!document.getElementById(el.getAttribute("aria-describedby")).textContent));
    if (!image) {
      for (const state of ["standard", "shifted", "translucent", "restored"]) {
        await page.locator("#stops").selectOption(state === "restored" ? "standard" : state);
        await capture(study,state);
      }
      await controls.first().focus();
    } else {
      for (const state of ["center","start","end","overflow","glass","restored"]) {
        await page.locator("#alignment").selectOption(["start","end"].includes(state) ? state : "center");
        await page.locator("#clip").setChecked(state !== "overflow");
        await page.locator("#glass").setChecked(state === "glass");
        await capture(study,state);
      }
    }
  }
  await page.locator("#reset").tap();
  await page.getByRole("img",{name:/gradient fills/}).waitFor();
  assert.equal(await board.ariaSnapshot(), trees.gradients);
  assert.equal(await page.locator("#stops").inputValue(),"standard");
  assert(await page.locator("#clip").isChecked());
  return {mode,trees,focus,ax,reset:true};
}

for (const [engine, surface] of [[chromium,"WebGPU"],[firefox,"WebGL 2"],[webkit,"WebGPU"]]) {
  const browser = await engine.launch(engine === chromium ? {args:["--enable-unsafe-webgpu","--use-angle=swiftshader",
    "--enable-features=Vulkan","--use-vulkan=swiftshader"]} : {});
  try {
    for (const colorScheme of ["light","dark"]) {
      const folder = join(output,engine.name(),colorScheme);
      await mkdir(folder,{recursive:true});
      const page = await browser.newPage({viewport:{width:1240,height:960},deviceScaleFactor:2,colorScheme,hasTouch:true});
      page.setDefaultTimeout(15000);
      const errors = [];
      page.on("pageerror",error => errors.push(error.message));
      const tab = await tabKey(page);
      const cdp = engine === chromium ? await page.context().newCDPSession(page) : null;
      const geometry = await layout(page,folder,tab,cdp);
      const artwork = await drawing(page,folder,tab,cdp);
      assert(geometry.mode.startsWith(surface) && artwork.mode.startsWith(surface), [geometry.mode,artwork.mode].join(", "));
      assert.deepEqual(errors, []);
      await writeFile(join(folder,"trace.json"),JSON.stringify({system,version:browser.version(),tab,geometry,artwork},null,2)+"\n");
      console.log(engine.name(),colorScheme,geometry.mode,artwork.mode);
      await page.close();
    }
  } finally {
    await browser.close();
  }
}
