// Compare guard time and exact byte maps with the previous package reader.
import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";
import * as after from "./inspect/package.mjs";

if (!process.argv[2]) throw new Error("Provide the baseline inspect/package.mjs path");
const before = await import(pathToFileURL(process.argv[2]));
const rows = [];
for (const app of [undefined,"dispatch","inbox","aperture"]) {
  const times = {before:[],after:[]}, modules = {before,after};
  const ref = await before.sources(process.cwd(),app);
  for (let i=-6;i<30;i++) {
    for (const key of i%2 ? ["before","after"] : ["after","before"]) {
      const start = performance.now();
      const result = await modules[key].sources(process.cwd(),app);
      const elapsed = Math.round((performance.now()-start)*1000);
      assert.deepEqual(result,ref,"The source changed during measurement");
      if (i>=0) times[key].push(elapsed);
    }
  }
  const summary = Object.fromEntries(Object.entries(times).map(([key,samples])=>{
    const sorted = samples.toSorted((a,b)=>a-b);
    return [key,{median:(sorted[14]+sorted[15])/2,p95:sorted[28]}];
  }));
  console.error(app,summary);
  rows.push({app:app??null,files:ref.files.size,id:ref.id,summary,microseconds:times});
}
console.log(JSON.stringify(rows,null,2));
