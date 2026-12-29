// Node model benchmark. Pass the previous and current text-document.mjs paths.
import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";

const paths = process.argv.slice(2);
assert.equal(paths.length,2);
const [before,after] = await Promise.all(paths.map(p=>import(pathToFileURL(p).href)));
const line = "Lake 12 🌊 café — الميناء\n";
const source = n=>line.repeat(Math.ceil(n/line.length)).slice(0,n-2)+"..";
function trial(api,size,marked,count) {
  const model = api.createTextDocument(source(size));
  if (marked) {model.select(0,4);model.format("bold")}
  const start = performance.now();
  let runs = 0;
  for(let i=0;i<count;i++) {
    model.select(size-1,size);
    model.replace((i&1)?"B":"A");
    runs += model.runs().length;
  }
  const ns = 1e6*(performance.now()-start)/count;
  assert.equal(runs,marked?count:0);
  assert.equal(model.text.length,size);
  model.undo();
  assert(model.text.endsWith("A"));
  model.redo();
  assert(model.text.endsWith("B"));
  return ns;
}
function allocations(api,size) {
  const original = globalThis.Uint8Array;
  let bytes = 0;
  globalThis.Uint8Array = new Proxy(original,{construct(target,args){
    const arr = new target(...args);
    bytes += arr.byteLength;
    return arr;
  }});
  try {trial(api,size,false,80)} finally {globalThis.Uint8Array=original}
  return bytes;
}
const report = [];
for(const [size,marked,count] of [[128,false,16000],[65536,false,200],[65536,true,200]]) {
  const runs = [[],[]], apis = [before,after];
  for(let i=0;i<16;i++) {
    for(const idx of i%2?[1,0]:[0,1]) {
      const ns=trial(apis[idx],size,marked,count);
      if(i>=4) runs[idx].push(Math.round(ns));
    }
  }
  const medians = runs.map(r=>{
    const s = [...r].sort((a,b)=>a-b);
    return (s[5]+s[6])/2;
  });
  report.push({size,marked,count,runs,medians,styleBytesFor80Edits:marked?null:apis.map(api=>allocations(api,size))});
}
console.log(JSON.stringify({node:process.version,report},null,2));
