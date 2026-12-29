// Count actual observer registrations while the child follows one stable path.
// No GPU is necessary for the DOM hit target or the layer's observation logic.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {basename, join, resolve} from "node:path";
import {chromium, firefox, webkit} from "playwright";

const [source, flag] = process.argv.slice(2);
assert(source && (!flag || flag === "--baseline"), "Expected glassloom-HASH [--baseline]");
const folder = resolve(source), files = new Set(await readdir(folder));
const html = `<!doctype html>
<style>body {margin:0}
main, section, div, canvas {position:absolute; inset:0; width:160px; height:160px}
section {border-radius:38px}
section.pressed {border-radius:42px}
button {position:absolute; inset:8px; height:144px; width:144px; border:none}
</style>
<main><canvas></canvas><canvas hidden></canvas>
<section data-gl-container><div><button>Share</button></div></section></main>`;

async function replay(browser) {
  const page = await browser.newPage();
  await page.route("**/*", route => {
    const name = new URL(route.request().url()).pathname.slice(1);
    if (!name) return route.fulfill({body:html,contentType:"text/html"});
    if (!files.has(name) || !name.endsWith(".mjs")) return route.abort();
    return route.fulfill({path:join(folder,name),contentType:"text/javascript"});
  });
  await page.goto("http://127.0.0.1/");
  const result = await page.evaluate(async () => {
    const {concentricLayer,mountSurface} = await import("/index.mjs");
    const [art,canvas,host] = document.querySelector("main").children;
    const wrapper = host.firstElementChild, button = wrapper.firstElementChild;
    const counts = {resize:0, mutation:0}, readings = [];
    for (const [type,name] of [[ResizeObserver,"resize"], [MutationObserver,"mutation"]]) {
      const observe = type.prototype.observe;
      type.prototype.observe = function(node,options) {
        if (node === host || node === wrapper || node === button) counts[name]++;
        return observe.call(this,node,options);
      };
    }
    const next = () => new Promise(requestAnimationFrame);
    const surface = mountSurface({
      art,canvas,layers:[concentricLayer(button)],webgpu:false,webgl:false,
      paintBackdrop() {},
      onState() { readings.push(parseFloat(getComputedStyle(button).borderTopLeftRadius)); },
    });
    for (let i=0; i<5; i++) await next();
    const initial = {...counts};
    counts.resize = counts.mutation = readings.length = 0;
    for (let i=0; i<32; i++) {
      host.classList.toggle("pressed");
      // A mutation delivered after this script callback schedules a later frame.
      await next();
      await next();
    }
    for (let i=0; i<5; i++) await next();
    surface.destroy();
    return {initial,counts,readings};
  });
  assert(result.initial.resize && result.initial.mutation);
  assert.deepEqual(result.readings,Array.from({length:32},(_,i) => i%2 ? 30 : 34));
  if (!flag) assert.deepEqual(result.counts,{resize:0,mutation:0});
  return result;
}

const runs = [];
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    runs.push({engine:engine.name(), version:browser.version(), ...await replay(browser)});
  } finally { await browser.close(); }
}
console.log(JSON.stringify({module:basename(folder),runs},null,2));
