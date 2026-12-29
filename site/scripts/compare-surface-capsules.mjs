// Render the old and new builds in separate, equal-sized regions on the same
// page. Compare every pixel of each frame through reorder, resize and return.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readdir} from "node:fs/promises";
import {basename, join, resolve} from "node:path";
import {chromium} from "playwright";
import sharp from "sharp";

const paths = process.argv.slice(2).map(p => resolve(p));
assert(paths.length === 2 && paths[0] !== paths[1], "Pass previous and current module folders");
const files = await Promise.all(paths.map(async dir => new Set(await readdir(dir))));
const html = `<!doctype html><style>
body{margin:0}main{position:relative;width:256px;height:128px}
canvas{position:absolute;inset:0;width:100%;height:100%}
button{position:absolute;appearance:none;background:transparent;border:none}
button:first-of-type{width:136px;height:56px;top:16px;left:32px}
button:last-of-type{width:124px;height:72px;top:38px;left:104px}
</style><body>`;
const actions = ["initial","reorder","compact","tall","replace","return"];

async function check(browser,backend,deviceScaleFactor,colorScheme) {
  const page = await browser.newPage({viewport:{width:256,height:256},colorScheme,deviceScaleFactor});
  await page.route("**/*", route => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/") return route.fulfill({body:html,contentType:"text/html"});
    const [,id,name] = path.split("/");
    if (!files[id]?.has(name)) return route.abort();
    return route.fulfill({path:join(paths[id],name),contentType:name.endsWith(".mjs")?"text/javascript":"text/plain"});
  });
  await page.goto("http://127.0.0.1/");
  await page.evaluate(async backend => {
    window.rows = [];
    for (let i=0;i<2;i++) {
      const {mountSurface,defaultGlassLayer,loadShader} = await import("/"+i+"/index.mjs");
      const host = document.body.appendChild(document.createElement("main"));
      host.innerHTML = '<canvas></canvas><canvas hidden></canvas><button aria-label="First"></button><button aria-label="Second"></button>';
      const [art,canvas,a,b] = host.children;
      const front = () => defaultGlassLayer(a,() => ({strength:.18}));
      const back = defaultGlassLayer(b,() => ({strength:1}));
      const row = {a,canvas,back,front,first:front()};
      row.surface = mountSurface({art,canvas,layers:[row.first,back],shader:loadShader,
        webgpu:backend==="WebGPU",webgl:backend==="WebGL 2",
        paintBackdrop(node) {
          const ctx = node.getContext("2d");
          for (let x=0;x<256;x+=8) {
            ctx.fillStyle = x%16 ? "#123679" : "#ffd070";
            ctx.fillRect(x*devicePixelRatio,0,8*devicePixelRatio,node.height);
          }
        },
        onState(state) {row.state = state;},
      });
      rows.push(row);
    }
  },backend);
  const hashes = [];
  for (const action of actions) {
    await page.evaluate(action => {
      if (action === "initial") return;
      for (const r of rows) {
        r.state = null;
        if (action === "compact" || action === "tall") {
          r.a.style.width = action === "tall" ? "56px" : "76px";
          r.a.style.height = action === "tall" ? "90px" : "72px";
          continue;
        }
        if (action === "replace") r.first = r.front();
        if (action === "return") r.a.style.width = r.a.style.height = "";
        r.surface.setLayout({layers:action === "return" ? [r.first,r.back] : [r.back,r.first]});
      }
    },action);
    await page.waitForFunction(() => rows.every(r => r.state?.reason || r.state?.backend));
    assert.deepEqual(await page.evaluate(() => rows.map(r => r.state.backend)), [backend,backend]);
    const pixels = await sharp(await page.screenshot()).ensureAlpha().raw().toBuffer();
    const half = 256*128*deviceScaleFactor**2*4;
    assert.equal(pixels.length,half*2);
    assert(pixels.subarray(0,half).equals(pixels.subarray(half)),action);
    hashes.push(createHash("sha256").update(pixels.subarray(0,half)).digest("hex"));
  }
  assert.equal(new Set(hashes).size,4);
  assert.equal(hashes[0],hashes.at(-1));
  assert.equal(hashes[3],hashes[4]);
  const adapter = await page.evaluate(async backend => {
    if (backend === "WebGPU") {
      const {info} = await navigator.gpu.requestAdapter();
      return [info.vendor,info.architecture,info.isFallbackAdapter];
    }
    const gl = rows[0].canvas.getContext("webgl2");
    return gl.getParameter(gl.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL);
  },backend);
  await page.close();
  return {backend,deviceScaleFactor,colorScheme,adapter,hashes};
}

const browser = await chromium.launch({args:["--enable-gpu"]});
const runs = [];
try {
  for (const backend of ["WebGPU","WebGL 2"]) {
    for (const [scale,theme] of [[1,"light"],[2,"dark"]]) runs.push(await check(browser,backend,scale,theme));
  }
} finally { await browser.close(); }
console.log(JSON.stringify({modules:paths.map(p=>basename(p)),version:browser.version(),actions,runs},null,2));
