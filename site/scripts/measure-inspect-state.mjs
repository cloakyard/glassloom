// Compare full redacted trees and focused observations on the same live page.
import assert from "node:assert/strict";
import {chromium,firefox,webkit} from "playwright";
import {checkState,inspectTree} from "./inspect/tree.mjs";

const results = [];
const viewport = {width:390,height:844};
const expect = {save:{pressed:false,minHeight:44,visible:true},last:{pressed:true,visible:false}};

function summarize(samples) {
  const sorted = samples.toSorted((a,b)=>a-b);
  return {median:(sorted[14]+sorted[15])/2,p95:sorted[28]};
}

for (const engine of [chromium,webkit,firefox]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport,deviceScaleFactor:2});
    for (const count of [36,1000]) {
      await page.setContent(`<!doctype html>
        <style>body {margin:0} button {display:block;width:100%;height:44px}</style>
        <main><button data-gl-inspect="save" aria-pressed="false"><span>Save</span></button>`+
        Array.from({length:count},(_,i)=>
          `<article id="private-${i}"><h2>Item</h2><p>Text</p>
            <button data-gl-inspect="${i===count-1 ? "last" : "row."+i}" aria-pressed="true">Details</button>
          </article>`).join("")+"</main>");
      const calls = {full:()=>inspectTree(page),focused:()=>checkState(page,expect)};
      const full = await calls.full(), focused = await calls.focused();
      assert.equal(full.nodes.length,4+4*count);
      assert(focused.passed);
      const selected = new Set(["n0","n1","save","n"+(4*count),"last"]);
      assert.deepEqual(focused.observed.nodes,full.nodes.filter(n=>selected.has(n.id)));
      assert.equal(focused.observed.nodes.length,5);
      assert.doesNotMatch(JSON.stringify(focused),/private-|Details|Save/);
      const times = {full:[],focused:[]};
      for (let i=-6;i<30;i++) {
        for (const key of i%2 ? ["focused","full"] : ["full","focused"]) {
          const start = performance.now();
          const actual = await calls[key]();
          const elapsed = Math.round((performance.now()-start)*1000);
          assert.deepEqual(actual,key==="full" ? full : focused);
          if (i>=0) times[key].push(elapsed);
        }
      }
      const bytes = value=>Buffer.byteLength(JSON.stringify(value));
      const summary = {full:summarize(times.full),focused:summarize(times.focused)};
      results.push({engine:engine.name(),version:browser.version(),nodes:full.nodes.length,
        bytes:{full:bytes(full),focused:bytes(focused)},summary,microseconds:times});
      console.error(engine.name(),full.nodes.length,summary);
    }
  } finally {
    await browser.close();
  }
}
console.log(JSON.stringify(results,null,2));
