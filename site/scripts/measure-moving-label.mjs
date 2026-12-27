// From the repository root, pass two directories produced by ports/web/build.mjs.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {execFileSync} from "node:child_process";
import {readFile, readdir} from "node:fs/promises";
import {release} from "node:os";
import {join} from "node:path";
import {chromium, webkit} from "playwright";

const [before, after] = process.argv.slice(2);
assert(before && after, "Usage: node site/scripts/measure-moving-label.mjs <before> <after> > moving-label.json");

async function load(folder) {
  const versions = (await readdir(folder)).filter(n => /^glassloom-[a-f0-9]{16}$/.test(n));
  assert.equal(versions.length, 1, "Expected one Web module in " + folder);
  const [version] = versions;
  const files = new Map();
  for (const n of await readdir(join(folder, version))) files.set("/"+n, await readFile(join(folder, version, n)));
  return {version, files};
}

const html = `<!doctype html><link rel="stylesheet" href="/layout.css"><style>
body{margin:0;background:black}
canvas,main{position:fixed;inset:0;width:100%;height:100%}
div{position:absolute;left:16px;top:24px;width:240px;height:48px;border-radius:24px;
 font:600 17px/21px system-ui;white-space:nowrap}
span{position:absolute;left:36px;top:14px}
</style><body><canvas></canvas><canvas></canvas><main><div><span class="gl-legible">Glass</span></div></main>`;

async function trial(count) {
  const {mountSurface, shapeLayer, loadShader} = await import("/index.mjs");
  const [art, canvas] = document.querySelectorAll("canvas");
  const panel = document.querySelector("div"), label = panel.firstChild;
  const tick = () => new Promise(requestAnimationFrame);
  // Six small translations per side, crossing in one step. The whole
  // label stays on a single tone so the expected color is unambiguous.
  const left = i => (i%12 < 6 ? 18 : 156) + 3*(i%6);
  const expected = i => left(i) < 120 ? "white" : "black";
  let next = 0, polls = 0, reads = 0, moving = false, state;
  const moves = [];
  const proto = WebGL2RenderingContext.prototype;
  const get = proto.getBufferSubData, wait = proto.clientWaitSync;
  proto.getBufferSubData = function(...args) {
    const result = get.apply(this, args);
    if (moving && args[0] === this.PIXEL_PACK_BUFFER) reads++;
    return result;
  };
  proto.clientWaitSync = function(...args) {
    if (args[2] !== 0) throw Error("Non-zero WebGL wait");
    if (moving) polls++;
    return wait.apply(this, args);
  };

  const layer = {...shapeLayer(panel, () => ({strength:0})), needsFrame:() => moving && next < count};
  const surface = mountSurface({art, canvas, webgpu:false, layers:[layer], shader:loadShader,
    adaptiveForeground:[label], backdropKey:() => 0,
    paintBackdrop(art) {
      const c = art.getContext("2d");
      c.fillStyle = "black"; c.fillRect(0, 0, art.width/2, art.height);
      c.fillStyle = "white"; c.fillRect(art.width/2, 0, art.width/2, art.height);
    },
    onState(s) {
      state = s;
      if (!moving || !s.backend) return;
      if (moves.length+1 !== next) throw Error("Skipped a control step");
      if (label.hasAttribute("data-gl-contrast-backing")) throw Error("Unexpected backing over single tone");
      moves.push({expected:expected(next-1), seen:label.style.color});
      if (next === count) moving = false;
    }});

  // Schedule in control order. A control books its next step, then asks
  // for paint. The layer also requests paint while the gesture is active.
  function move() {
    label.style.left = left(next++) + "px";
    if (next < count) requestAnimationFrame(move);
    surface.invalidate();
  }
  try {
    const expire = performance.now()+20000;
    while (label.style.color !== "white") {
      if (state?.reason || performance.now() > expire) throw Error("No initial white label " + JSON.stringify(state));
      await tick();
    }
    await tick(); await tick();
    const box = label.getBoundingClientRect();
    if (!box.width || !box.height || box.width > 69 || box.height > 34) throw Error("Unexpected label size");
    if (state.backend !== "WebGL 2") throw Error(state.mode);
    moving = true;
    requestAnimationFrame(move);
    surface.invalidate();
    while (moving) {
      if (state?.reason || performance.now() > expire) throw Error("Motion stalled " + JSON.stringify(state));
      await tick();
    }
    let delay = 0;
    while (label.style.color !== expected(count-1)) {
      if (++delay > 120) throw Error("Did not settle");
      await tick();
    }
    const gl = canvas.getContext("webgl2"), info = gl.getExtension("WEBGL_debug_renderer_info");
    const device = gl.getParameter(info?.UNMASKED_RENDERER_WEBGL ?? gl.RENDERER);
    return {device, polls, reads, callbacksToLastChoice:delay,
      different:moves.filter(s => s.expected !== s.seen).length,
      choices:moves.map(s => s.seen[0]).join(""), expected:moves.map(s => s.expected[0]).join("")};
  } finally {
    surface.destroy();
    proto.getBufferSubData = get;
    proto.clientWaitSync = wait;
  }
}

const packages = await Promise.all([load(before), load(after)]);
const names = new Set(packages.flatMap(p => [...p.files.keys()]));
const changed = [...names].filter(k => !packages[1].files.has(k) || !packages[0].files.get(k)?.equals(packages[1].files.get(k)));
const viewport = {width:272, height:96}, deviceScaleFactor = 2, count = 48, results = [];
for (const entry of [chromium, webkit]) {
  const browser = await entry.launch({headless:false});
  try {
    for (const i of [0,1,1,0]) {
      const {version, files} = packages[i];
      const page = await browser.newPage({viewport, deviceScaleFactor, colorScheme:"light"});
      const errors = [];
      page.on("pageerror", error => errors.push(error.message));
      await page.route("**/*", r => {
        const path = new URL(r.request().url()).pathname;
        if (path === "/") return r.fulfill({contentType:"text/html", body:html});
        if (!files.has(path)) return r.abort();
        const contentType = path.endsWith(".mjs") ? "text/javascript" : path.endsWith(".css") ? "text/css" : "text/plain";
        return r.fulfill({contentType, body:files.get(path)});
      });
      await page.goto("http://127.0.0.1/");
      const result = await page.evaluate(trial, count);
      assert.deepEqual(errors, []);
      results.push({engine:entry.name(), browser:browser.version(), version, ...result});
      await page.close();
    }
  } finally { await browser.close(); }
}
const os = process.platform === "darwin" ? execFileSync("sw_vers", ["-productVersion"], {encoding:"utf8"}).trim()
  : process.platform + " " + release();
const modules = packages.map(({version, files}) => ({version,
  surface:createHash("sha256").update(files.get("/surface.mjs")).digest("hex")}));
console.log(JSON.stringify({os, viewport, deviceScaleFactor, count, changed, modules, results}, null, 2));
