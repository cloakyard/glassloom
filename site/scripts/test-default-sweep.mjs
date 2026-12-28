// Sample the live nine-lens board on every animation callback, including the return sweep.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {mkdir, writeFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium, firefox, webkit} from "playwright";
import {tabKey} from "./tab-key.mjs";

const folder = process.argv[2];
assert(folder, "Supply a fresh output directory");
await mkdir(folder);
const url = new URL("/showcase/shapes/", process.env.SITE_URL || "http://localhost:4321");
const scripts = new Set();
const os = process.platform === "darwin" ? execFileSync("sw_vers", [], {encoding:"utf8"}).trim() : process.platform;

async function sweep() {
  const slider = document.querySelector("#shift");
  const canvas = document.querySelector("#swatch canvas:last-of-type");
  const renderer = document.querySelector("#renderer").textContent;
  const {width, height} = canvas;
  const scale = width / 520;
  if (height !== 352*scale || scale !== devicePixelRatio) throw Error(`Unexpected canvas ${width} × ${height} at ${devicePixelRatio}×`);
  const rows = [12, 64, 138, 154, 172, 190, 205, 288];
  const offsets = Array.from({length:33}, (_, i) => 40 - Math.abs(16-i)*5);
  const read = document.createElement("canvas");
  read.width = width;
  read.height = height;
  const ctx = read.getContext("2d", {willReadFrequently:true});
  const cuts = document.createElement("canvas");
  cuts.width = width;
  cuts.height = offsets.length*rows.length;
  const strips = cuts.getContext("2d");
  const samples = [];
  const digests = [];
  await new Promise(requestAnimationFrame);
  for (const [i, offset] of offsets.entries()) {
    // Use each native range step exactly once. The real input handler queues
    // the renderer before our readback callback in the same animation frame.
    if (i > 0 && i <= 16) slider.stepUp();
    if (i > 16) slider.stepDown();
    slider.dispatchEvent(new Event("input", {bubbles:true}));
    const time = await new Promise(requestAnimationFrame);
    if (document.activeElement !== slider || slider.valueAsNumber !== offset ||
        canvas.hidden || document.querySelector("#renderer").textContent !== renderer ||
        document.querySelector("#size").textContent !== `Continuous · 9 lenses · Offset ${offset} px`) {
      throw Error(`Stale or unavailable board at ${offset}`);
    }
    ctx.drawImage(canvas, 0, 0);
    const frame = ctx.getImageData(0, 0, width, height);
    digests.push(crypto.subtle.digest("SHA-256", frame.data));
    for (const [j, y] of rows.entries()) {
      const pixel = y*scale;
      strips.putImageData(frame, 0, i*rows.length+j-pixel, 0, pixel, width, 1);
    }
    samples.push({offset, ms:time});
  }
  for (const [i, digest] of (await Promise.all(digests)).entries()) {
    samples[i].sha256 = Array.from(new Uint8Array(digest), v => v.toString(16).padStart(2,"0")).join("");
  }
  return {renderer, width, height, rows, samples, pixels:cuts.toDataURL().split(",")[1]};
}

for (const engine of [chromium, firefox, webkit]) {
  const browser = await engine.launch(engine === chromium ? {args:["--enable-unsafe-webgpu",
    "--use-angle=swiftshader", "--enable-features=Vulkan", "--use-vulkan=swiftshader"]} : {});
  try {
    for (const theme of ["light","dark"]) for (const scale of [1,2]) {
      const name = engine.name();
      const page = await browser.newPage({viewport:{width:1060,height:1060}, colorScheme:theme,
        hasTouch:true, deviceScaleFactor:scale});
      const errors = [], tab = await tabKey(page);
      page.setDefaultTimeout(12000);
      page.on("pageerror", error => errors.push(error.message));
      page.on("response", r => { if (r.request().resourceType() === "script") scripts.add(r.url()); });
      await page.goto(url.href);
      await page.waitForFunction(() => /^(WebGPU|WebGL 2|Opaque)/.test(document.querySelector("#renderer").textContent));
      await page.evaluate(() => document.fonts.ready);
      await page.getByRole("button", {name:"All nine"}).tap();
      await page.locator("#circular").press(tab);
      await page.keyboard.press("Home");
      await page.waitForFunction(() => document.querySelector("#size").textContent === "Continuous · 9 lenses · Offset -40 px");
      const {pixels, ...trace} = await page.evaluate(sweep);
      assert.deepEqual(errors, []);
      assert.match(trace.renderer, /^(WebGPU|WebGL 2)/);
      const focus = await page.locator("#shift").ariaSnapshot();
      assert.equal(focus, '- slider "Move color boundary": "-40"');
      const prefix = join(folder, [name, theme, scale].join("-"));
      await writeFile(prefix+".png", Buffer.from(pixels, "base64"));
      await writeFile(prefix+".json", JSON.stringify({name, version:browser.version(), theme,
        scale, tab, focus, ...trace}, null, 2)+"\n");
      console.log(name, theme, scale, trace.renderer, new Set(trace.samples.map(s => s.sha256)).size, "distinct frames");
      await page.close();
    }
  } finally { await browser.close(); }
}
const sha256 = {};
for (const src of [...scripts].sort()) {
  assert.equal(new URL(src).origin, url.origin);
  const res = await fetch(src);
  assert(res.ok);
  sha256[new URL(src).pathname] = createHash("sha256").update(Buffer.from(await res.arrayBuffer())).digest("hex");
}
await writeFile(join(folder,"environment.json"), JSON.stringify({os,sha256}, null, 2)+"\n");
