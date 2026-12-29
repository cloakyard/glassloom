// Save the actual defaultGlassLayer board. No synthetic lens or screenshot overlay.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {mkdir, writeFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium, firefox, webkit} from "playwright";
import {tabKey} from "./tab-key.mjs";

const folder = process.argv[2];
assert(folder, "Specify a fresh destination");
const url = new URL("/showcase/shapes/", process.env.SITE_URL || "http://localhost:4321");
const os = process.platform === "darwin" ? execFileSync("sw_vers", [], {encoding:"utf8"}).trim() : process.platform;
const scripts = new Set();
await mkdir(folder);

async function capture(page, dir, engine, theme, scale) {
  const tab = await tabKey(page), errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("response", r => { if (r.request().resourceType() === "script") scripts.add(r.url()); });
  await page.goto(url.href);
  await page.waitForFunction(() => /^(WebGPU|WebGL 2|Opaque)/.test(document.querySelector("#renderer").textContent));
  await page.evaluate(() => document.fonts.ready);
  const renderer = await page.locator("#renderer").innerText();
  assert.match(renderer, /^(WebGPU|WebGL 2)/);
  const swatch = page.locator("#swatch");
  async function shot(name) {
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
    assert.equal(await page.locator("#renderer").innerText(), renderer);
    const {x,y,width,height} = await swatch.boundingBox();
    const clip = {x:Math.round(x), y:Math.round(y), width, height};
    await page.screenshot({path:join(dir, name + ".png"), clip});
  }
  // Firefox rounds fractional bounds outward on resize. Align each layout
  // to the device grid before capture without resampling the output.
  async function align() {
    await swatch.evaluate(el => {
      el.style.left = el.style.top = "0px";
      const {x, y} = el.getBoundingClientRect();
      el.style.left = Math.round(x)-x+"px";
      el.style.top = Math.round(y)-y+"px";
    });
  }
  const sizes = page.getByRole("radiogroup", {name:"Lens size"});
  for (const state of ["wide", "tall", "restored", "compact", "all nine"]) {
    const control = sizes.getByRole("radio", {name:state === "restored" ? "Wide" : state});
    await control.tap();
    assert.equal(await control.getAttribute("aria-checked"), "true");
    await align();
    if (state !== "all nine") await shot(state);
  }
  assert.equal(await swatch.locator("[data-compact]:visible").count(), 3);
  const artwork = await swatch.ariaSnapshot();
  assert.equal(artwork, "");
  const shift = page.locator("#shift");
  await page.locator("#circular").press(tab);
  const steps = [];
  for (const [index, offset] of [-40,-20,0,20,40,-40].entries()) {
    for (const key of offset === -40 ? ["Home"] : Array(4).fill("ArrowRight")) await page.keyboard.press(key);
    assert(await shift.evaluate(el => el === document.activeElement));
    assert.equal(Number(await shift.inputValue()), offset);
    steps.push({offset, focus:await shift.ariaSnapshot()});
    await shot("shift-" + index);
  }
  assert.deepEqual(errors, []);
  return {engine, version:page.context().browser().version(), renderer, theme, scale, tab, artwork, steps};
}

for (const browserType of [chromium, firefox, webkit]) {
  const browser = await browserType.launch(browserType === chromium ? {args:["--enable-unsafe-webgpu",
    "--use-angle=swiftshader","--enable-features=Vulkan","--use-vulkan=swiftshader"]} : {});
  try {
    for (const theme of ["light","dark"]) for (const scale of [1,2]) {
      const dir = join(folder, browserType.name(), theme+"-"+scale);
      await mkdir(dir, {recursive:true});
      const page = await browser.newPage({viewport:{width:1060,height:1060}, colorScheme:theme,
        hasTouch:true, deviceScaleFactor:scale});
      page.setDefaultTimeout(12000);
      const trace = await capture(page, dir, browserType.name(), theme, scale);
      await writeFile(join(dir, "trace.json"), JSON.stringify(trace, null, 2)+"\n");
      console.log(browserType.name(), theme, scale, trace.renderer);
      await page.close();
    }
  } finally { await browser.close(); }
}
const sha256 = {};
for (const src of [...scripts].sort()) {
  const res = await fetch(src);
  assert(res.ok && new URL(src).origin === url.origin);
  sha256[new URL(src).pathname] = createHash("sha256").update(Buffer.from(await res.arrayBuffer())).digest("hex");
}
await writeFile(join(folder,"environment.json"), JSON.stringify({os,sha256},null,2)+"\n");
