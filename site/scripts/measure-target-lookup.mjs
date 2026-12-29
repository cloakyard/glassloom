// Paired, end-to-end lookup timings including Playwright and handle disposal.
import assert from "node:assert/strict";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {chromium,firefox,webkit} from "playwright";
import * as after from "./inspect/tree.mjs";

if (!process.argv[2]) throw new Error("Provide the baseline inspect/tree.mjs path");
const before = await import(pathToFileURL(resolve(process.argv[2])));
const dense = process.argv.includes("--dense");
const pairs = Number(process.argv.find(arg=>arg.startsWith("--pairs="))?.slice(8) ?? 30);
assert(Number.isSafeInteger(pairs) && pairs > 0 && pairs % 2 === 0,
  "Use an even --pairs count to balance first and second runs");
function summarize(times) {
  const sorted = times.toSorted((a,b)=>a-b), half = sorted.length/2;
  return {median:(sorted[half-1]+sorted[half])/2,p95:sorted[Math.ceil(sorted.length*.95)-1]};
}
const results = [];
for (const engine of [chromium,webkit,firefox]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:2});
    await page.setContent(`<!doctype html><style>
      body{margin:0} button,button span{display:block;width:170px;height:52px}
      button{border:none;padding:0}</style><main>
      <button data-gl-inspect="buy"><span>Buy</span></button>` +
      Array.from({length:1000},(_,i)=>
        `<article id="private-${i}"><h2>Item</h2><p>Text</p>`+
        `<button${dense ? ` data-gl-inspect="row.${i}"` : ""}>Details</button></article>`).join("")+
      "</main>");
    const nodes = await page.locator("body, body *").count();
    const hit = await before.diagnoseHit(page,"buy");
    assert.deepEqual(await after.diagnoseHit(page,"buy"),hit);
    assert.equal(hit.reachable,true);
    assert.equal(hit.actual,"n3");
    for (const api of [before,after]) {
      const handle = await api.targetHandle(page,"buy");
      assert(await handle.evaluate(el=>el===document.querySelector("main > button")));
      await handle.dispose();
    }
    const cases = {
      handle:async api=>{
        const handle = await api.targetHandle(page,"buy");
        await handle.dispose();
      },
      probe:async api=>assert.deepEqual(await api.diagnoseHit(page,"buy"),hit),
      anonymous:async api=>assert.deepEqual(await api.diagnoseHit(page,"n3"),{...hit,target:"n3"})
    };
    for (const [operation,run] of Object.entries(cases)) {
      const times = {before:[],after:[]};
      for (let i=-6;i<pairs;i++) {
        for (const key of i%2 ? ["after","before"] : ["before","after"]) {
          const start = performance.now();
          await run(key==="before" ? before : after);
          if (i>=0) times[key].push(Math.round((performance.now()-start)*1000));
        }
      }
      const summary = Object.fromEntries(Object.entries(times).map(([key,t])=>[key,summarize(t)]));
      console.error(engine.name(),operation,summary);
      results.push({engine:engine.name(),version:browser.version(),nodes,aliases:dense ? 1001 : 1,operation,summary,microseconds:times});
    }
  } finally {
    await browser.close();
  }
}
console.log(JSON.stringify(results,null,2));
