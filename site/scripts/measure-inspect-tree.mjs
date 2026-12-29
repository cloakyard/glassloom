// Compare complete inspector calls on the same live page in alternating order.
import assert from "node:assert/strict";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {chromium,firefox,webkit} from "playwright";
import * as after from "./inspect/tree.mjs";

if (!process.argv[2]) throw new Error("Provide the baseline inspect/tree.mjs path");
const before = await import(pathToFileURL(resolve(process.argv[2])));
const versions = {before,after};
function summarize(samples) {
  const sorted = samples.toSorted((a,b)=>a-b);
  return {median:(sorted[14]+sorted[15])/2,p95:sorted[28]};
}

// A failed drive preflight must still contain the entire previous diagnostic,
// including anonymous blockers. Keep these comparisons outside the timing loop.
async function checkFailures(page) {
  await page.setContent(`<!doctype html>
    <style>button,aside{position:absolute;left:4px;top:4px;width:94px;height:60px}</style>
    <main><button data-gl-inspect="buy"><span>Buy</span></button><aside></aside>
    <button data-gl-inspect="inert" inert></button><div hidden data-gl-inspect="hidden"></div>
    <span data-gl-inspect="duplicate"></span><span data-gl-inspect="duplicate"></span></main>`);
  for (const id of ["buy","hidden","inert","duplicate","n3","missing","n33"]) {
    const expected = await before.verifyTargets(page,[id]);
    assert.equal(expected.passed,false);
    assert.deepEqual(await after.preflightInput(page,id),expected);
  }
  await page.locator("aside").evaluate(el=>el.remove());
  const point = (await before.verifyTargets(page,["buy"])).hits[0].point;
  const ok = await after.preflightInput(page,"buy",point);
  assert(ok.passed && !ok.tree);
  await page.locator("button").first().evaluate(el=>el.style.left="150px");
  const moved = await after.preflightInput(page,"buy",point);
  assert.deepEqual(moved,await before.verifyTargets(page,["buy"],point));
  assert.equal(moved.hits[0].reason,"outside-target");
}

const results = [];
for (const engine of [chromium,webkit,firefox]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:2});
    for (const count of process.argv.includes("--failures-only") ? [] : [36,1000]) {
      await page.setContent(`<!doctype html><style>
        body{margin:0} button,button span{display:block;width:170px;height:52px}
        button{border:none;padding:0}</style><main>
        <button data-gl-inspect="buy"><span>Buy</span></button>`+
        Array.from({length:count},(_,i)=>
          `<article id="private-${i}"><h2>Item</h2><p>Text</p><button>Details</button></article>`).join("")+
        "</main>");
      const nodes = 4+4*count;
      const tree = await before.inspectTree(page);
      assert.equal(tree.nodes.length,nodes);
      assert.doesNotMatch(JSON.stringify(tree),/private-|Details|Buy/);
      const cases = {
        tree:api=>api.inspectTree(page),
        // Drive only consumes the hit and status before a successful action.
        preflight:async api=>{
          const {passed,hits} = api.preflightInput ? await api.preflightInput(page,"buy") :
            await api.verifyTargets(page,["buy"]);
          assert(passed);
          return {passed,hits};
        },
        edges:api=>api.verifyTargets(page,["buy","n3"],undefined,{edges:true})
      };
      for (const [operation,run] of Object.entries(cases)) {
        const expected = await run(before);
        if (operation==="edges") {
          assert.deepEqual(expected.tree,tree);
          assert.equal(expected.hits.length,10);
          assert(expected.passed);
        }
        const times = {before:[],after:[]};
        for (let i=-6;i<30;i++) {
          for (const key of i%2 ? ["after","before"] : ["before","after"]) {
            const start = performance.now();
            const result = await run(versions[key]);
            const elapsed = Math.round((performance.now()-start)*1000);
            assert.deepEqual(result,expected);
            if (i>=0) times[key].push(elapsed);
          }
        }
        const summary = {before:summarize(times.before),after:summarize(times.after)};
        console.error(engine.name(),nodes,operation,summary);
        results.push({engine:engine.name(),version:browser.version(),nodes,operation,summary,microseconds:times});
      }
    }
    await checkFailures(page);
    console.error(engine.name(),"eight blocked diagnostics matched");
  } finally {
    await browser.close();
  }
}
console.log(JSON.stringify(results,null,2));
