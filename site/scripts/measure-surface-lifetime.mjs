// Compare JavaScript and DOM work on two extracted builds in one browser.
// Each timed section is synchronous. No frames, compositor work or reads of
// layout and pixels are included. Reverse the order on each successive pair.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {basename, join, resolve} from "node:path";
import {chromium, firefox, webkit} from "playwright";

const paths = process.argv.slice(2).map(p => resolve(p));
assert(paths.length === 2 && paths[0] !== paths[1], "Pass previous and current module folders");
const files = await Promise.all(paths.map(async dir => new Set(await readdir(dir))));
const repeats = {present:4096, reorder:8192}, layers = 24, pairs = 12;
const input = {repeats,layers,pairs};

async function measure(browser) {
  const page = await browser.newPage();
  await page.route("**/*", route => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/") return route.fulfill({body:"<!doctype html><body>",contentType:"text/html"});
    const [,id,name] = path.split("/");
    if (!files[id]?.has(name) || !name.endsWith(".mjs")) return route.abort();
    return route.fulfill({path:join(paths[id],name),contentType:"text/javascript"});
  });
  await page.goto("http://127.0.0.1/");
  return page.evaluate(async ({repeats,layers:count,pairs}) => {
    const apps = [];
    for (let v=0;v<2;v++) {
      const {defaultGlassLayer,mountSurface} = await import("/"+v+"/index.mjs");
      const el = tag => document.body.appendChild(document.createElement(tag));
      const art = el("canvas"), canvas = el("canvas");
      const layers = Array.from({length:count}, () => defaultGlassLayer(el("button")));
      const surface = mountSurface({art,canvas,layers,webgpu:false,webgl:false,paintBackdrop() {}});
      const states = layers.map((_,i) => ({layers:layers.slice(i).concat(layers.slice(0,i))}));
      apps.push({
        present(n) {
          for (let i=0;i<n;i++) for (const layer of layers) layer.present();
        },
        reorder(n) {
          for (let i=0;i<n;i++) surface.setLayout(states[i%count]);
        },
        destroy() { surface.destroy(); },
      });
    }
    const out = {};
    for (const [method,n] of Object.entries(repeats)) {
      for (const app of apps) app[method](n/4);
      out[method] = [];
      for (let i=0;i<pairs;i++) {
        const pair = [];
        for (const index of i%2 ? [1,0] : [0,1]) {
          const start = performance.now();
          apps[index][method](n);
          pair[index] = +(performance.now()-start).toFixed(3);
        }
        out[method].push(pair);
      }
    }
    for (const app of apps) app.destroy();
    return out;
  }, input);
}

const runs = [];
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    runs.push({engine:engine.name(),version:browser.version(),...await measure(browser)});
  } finally { await browser.close(); }
}
console.log(JSON.stringify({modules:paths.map(p => basename(p)),unit:"ms",...input,runs},null,2));
