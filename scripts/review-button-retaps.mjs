// Build a single offline file from the original simulator crops and two
// spring implementations. Use model widths so rounding in the browser's
// layout engine does not change a sample when zooming the review.
import assert from "node:assert/strict";
import {readFile,writeFile} from "node:fs/promises";
import {basename,join} from "node:path";
import {pathToFileURL} from "node:url";
import {buttonLift} from "../ports/web/spring.mjs";

const [folder,baseline,output] = process.argv.slice(2);
assert(output && process.argv.length===5,
  "Expected the extracted frame folder, earlier spring.mjs and output HTML path");
const {buttonLift:previous} = await import(pathToFileURL(baseline));
const {sequences} = JSON.parse(await readFile(join(folder,"index.json"),"utf8"));
const groups = sequences.some(s=>s.taps.length!==3) ? [0,1,2,3,4,5,6,7,8] : [2,5,8];
const seen = new Set();
let count = 0;
for (const s of sequences) {
  const {family,appearance,group,rest,taps,frames,atlas} = s;
  const key = [family,appearance,group].join("-");
  assert(["phone","tablet"].includes(family) && ["light","dark"].includes(appearance));
  assert(groups.includes(group) && !seen.has(key) && taps.length===group%3+1 && rest>0);
  seen.add(key);
  assert.equal(basename(atlas),atlas);
  const image = await readFile(join(folder,atlas));
  assert.equal(image.readUInt32BE(16),s.columns*s.cellWidth);
  assert.equal(image.readUInt32BE(20),s.rows*s.cellHeight);
  s.image = "data:image/png;base64,"+image.toString("base64");
  const models = {earlier:previous(),current:buttonLift()};
  let last = -1, index = 0;
  for (const [i,{down,up}] of taps.entries()) {
    assert(down>last && up>down && (i || down===0));
    for (const model of Object.values(models)) model.press(down);
    last = up;
    for (const [phase,start] of [["press",down],["release",up]]) {
      if (phase==="release")
        for (const model of Object.values(models)) model.release(up,false,undefined,true);
      while (frames[index]?.tap===i+1 && frames[index].phase===phase) {
        const frame = frames[index];
        const at = start+frame.elapsedMs;
        assert(frame.width>0 && frame.elapsedMs>=0 && Math.abs(frame.atMs-at)<.001);
        assert(at<=(phase==="press" ? up : taps[i+1]?.down ?? Infinity));
        assert(!index || frames[index-1].atMs<frame.atMs);
        for (const [name,model] of Object.entries(models))
          frame[name] = rest+16*model.sample(at).lift;
        index++;
      }
    }
  }
  assert(index && frames[0].phase==="press" && frames.at(-1).phase==="release" && index===frames.length,"Incomplete sequence "+key);
  count += frames.length;
}
assert.equal(seen.size,4*groups.length);
const template = await readFile(new URL("button-retaps.html",import.meta.url),"utf8");
const data = JSON.stringify(sequences).replaceAll("<","\\u003c");
await writeFile(output,template.replace("/*MEASUREMENTS*/",()=>data));
console.log(seen.size+" sequences, "+count+" stamped frames");
