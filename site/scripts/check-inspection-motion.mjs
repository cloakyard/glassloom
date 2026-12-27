// Compare the same gestures across sampling rates, motion settings and renderers.
// Only the interaction contract and geometry are portable across GPU backends.
import assert from "node:assert/strict";
import {cpus,release} from "node:os";
import {fileURLToPath} from "node:url";
import {parseArgs} from "node:util";
import {catalog,launch,openScene,inspectScene} from "./inspect/browser.mjs";
import {build,sha256,sources} from "./inspect/package.mjs";

const {values:{hardware}} = parseArgs({options:{hardware:{type:"boolean"}}});
const root = fileURLToPath(new URL("../../",import.meta.url));
const bundle = await build(await sources(root));
const settings = {viewport:{width:390,height:520},scale:2,appearance:"light",capture:"frames"};
const rates = [60,120];
const report = {module:bundle.version,build:bundle.id,cpu:cpus()[0].model,os:process.platform+" "+release(),
  settings,rates,paths:[],samples:{}};
const baseline = new Map();

async function run(browser,options,path) {
  const {scene,scenario,reducedMotion} = options;
  const host = await openScene(browser,options,bundle,bundle.id);
  try {
    const result = await inspectScene(host,options,async () => {});
    assert.deepEqual(result.failures,[]);
    const points = result.observations.checkpoints;
    assert.deepEqual([...result.images.keys()],points.map(p => p.phase));
    assert(new Set([...result.images.values()].map(sha256)).size>1,"No visible transition");
    if (result.adapter) {
      path.device ??= result.adapter;
      assert.deepEqual(result.adapter,path.device);
    }
    path.replays++;
    path.frames += points.length;
    path.checks += result.checked;
    const key = [scene,scenario,reducedMotion ? "reduced" : "standard"].join("/");
    if (!baseline.has(key)) {
      baseline.set(key,points);
      report.samples[key] = points.map(({phase,ms,value,width,height,center,lift}) =>
        ({phase,ms,value,width,height,center,lift}));
      return;
    }
    const expected = baseline.get(key);
    assert.equal(points.length,expected.length);
    for (const [i,p] of points.entries()) {
      for (const prop of ["phase","ms","value","events","bounds"]) assert.deepEqual(p[prop],expected[i][prop]);
      for (const prop of ["width","height","center","lift"]) {
        const delta = Math.abs(p[prop]-expected[i][prop]);
        assert(delta<=(prop==="lift" ? .001 : .05),key+" "+p.phase+" "+prop+" differs by "+delta);
        path.maxDelta[prop] = Math.max(path.maxDelta[prop],delta);
      }
    }
  } finally { await host.context.close(); }
}

for (const adapter of hardware ? ["hardware","software"] : ["software"]) {
  const browser = await launch(adapter);
  try {
    report.chromium = browser.version();
    for (const renderer of adapter==="hardware" ? ["webgpu"] : ["webgpu","webgl","opaque"]) {
      const path = {adapter,renderer,replays:0,frames:0,checks:0,maxDelta:{width:0,height:0,center:0,lift:0}};
      for (const [scene,definition] of Object.entries(catalog)) {
        if (!definition.virtual) continue;
        for (const scenario of definition.scenarios) {
          for (const reducedMotion of [false,true]) for (const hz of rates)
            await run(browser,{...settings,scene,scenario,renderer,adapter,reducedMotion,hz},path);
        }
      }
      assert(path.replays>0);
      report.paths.push(path);
    }
  } finally { await browser.close(); }
}
console.log(JSON.stringify(report,null,2));
