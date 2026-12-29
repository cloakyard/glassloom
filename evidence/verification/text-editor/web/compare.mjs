// Compare command behavior and every available text run on the public model.
import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";
const paths = process.argv.slice(2);
assert.equal(paths.length,2);
const [baseline,preview] = await Promise.all(paths.map(async p=>(await import(pathToFileURL(p).href)).createTextDocument));
let seed = 20261229;
function choose(items) {
  seed = (Math.imul(1664525, seed)+1013904223)>>>0;
  return items[Math.floor((seed/4294967296)*items.length)];
}
for(let run=0;run<500;run++) {
  const docs = [baseline,preview].map(api=>api("Bay 🌊\r\nLake\ncafé · الميناء 12",{historyLimit:8}));
  for(let i=0;i<90;i++) {
    const text = docs[0].text;
    const offsets = Array.from({length:text.length+1},(_,i)=>i);
    const [a,b] = [choose(offsets),choose(offsets)].sort((x,y)=>x-y);
    const command = choose(["select","select","select","replace","replace","replaceAll","replaceAll","format","find","undo","redo","align","save","reset"]);
    const word = choose(["A","🌊","Lake","","é","ب","\n","abc"]);
    const args = {
      select:[a,b, choose(["forward","backward"])],
      replace:[word],
      replaceAll:[choose(["abc","Lake","🌊","\n","é","ب"]),word],
      find:[word,choose([true,false])],
      format:[choose(["bold","italic","underline"])],
      align:[choose(["left","right","center"])]
    }[command]||[];
    const state = d=>[d[command](...args),d.text,d.selection,d.dirty,d.canUndo,d.canRedo,d.alignment,d.runs(),d.marked("italic")];
    assert.deepEqual(state(docs[0]),state(docs[1]));
  }
}
console.log('All 45,000 model states matched')
