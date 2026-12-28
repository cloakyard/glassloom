// Run from the repository root. Compare inspector calls in a warm, idle browser.
import assert from "node:assert/strict";
import {launch,openScene,ready,receipt,settle} from "./inspect/browser.mjs";
import {build,sources} from "./inspect/package.mjs";
import {diagnoseHit,verifyTargets} from "./inspect/tree.mjs";

const targets = ["reset","adjust","expand","sample","scene-1","scene-2","scene-3",
  "clear","regular","frosted","circle","tile","capsule","play"].map(id=>"aperture."+id);
const options = {scene:"app/aperture",renderer:"webgl",adapter:"software",
  viewport:{width:390,height:844},scale:2,appearance:"light"};
const source = await sources(process.cwd(),"aperture");
const bundle = await build(source,AbortSignal.timeout(15000));
const browser = await launch(options.adapter);
try {
  const host = await openScene(browser,options,bundle,"edges-"+source.id);
  const {page} = host;
  assert.equal(await ready(page,"/inspect.html"),"WebGL 2");
  await settle(page);
  const centers = () => verifyTargets(page,targets);
  const edges = () => verifyTargets(page,targets,undefined,{edges:true});
  const {tree,hits,passed} = await edges();
  assert(passed && hits.length===5*targets.length);
  const points = hits.map(({sample,...hit})=>hit);
  const expected = {
    centers:points.filter((_,i)=>hits[i].sample==="center"),
    edges:hits,
    probes:points
  };
  // Give standalone probes the exact coordinates up front. No tree
  // lookup or delay for a CLI request is counted against them.
  async function probes() {
    const hits = [];
    for (const {target,point} of points) hits.push(await diagnoseHit(page,target,point));
    return {hits};
  }
  const times = {centers:[],edges:[],probes:[]};
  for (let i=-6;i<30;i++) {
    for (const run of i%2 ? [centers,edges,probes] : [probes,edges,centers]) {
      const start = performance.now();
      const result = await run();
      const elapsed = Math.round((performance.now()-start)*1000);
      assert.deepEqual(result.hits,expected[run.name]);
      if (result.tree) assert.deepEqual(result.tree,tree);
      if (i>=0) times[run.name].push(elapsed);
    }
  }
  assert((await receipt(host,"/inspect.html")).lens);
  const summary = Object.fromEntries(Object.entries(times).map(([name,samples])=>{
    const sorted = samples.toSorted((a,b)=>a-b);
    return [name,{median:(sorted[14]+sorted[15])/2,p95:sorted[28]}];
  }));
  console.log(JSON.stringify({browser:browser.version(),options,targets,nodes:tree.nodes.length,
    input:source.id,build:bundle.id,summary,microseconds:times},null,2));
} finally {
  await browser.close();
}
