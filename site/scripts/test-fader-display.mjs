// Corrupt one property at a time without launching a browser on the CI host.
import assert from "node:assert/strict";
import {gradeFader} from "./web-fader-display.mjs";

function replay() {
  const presses = Array.from({length:24},(_,i)=>i*150);
  const frames = [[-50,230,159]];
  for (const [i,t] of presses.entries())
    frames.push(i%2 ? [t+15,230,159] : [t+15,52,206]);
  return {backend:"WebGPU",clear:"Home",clockBoundMs:.1,presses,frames};
}
function corrupt(edit) {
  const data = replay();
  edit(data);
  assert.throws(()=>gradeFader(data));
}
assert.equal(gradeFader(replay()).sameFrame,24);
const late = replay();
late.frames.splice(1,0,[10,52,159]);
assert.equal(gradeFader(late).sameFrame,23);
const solid = replay();
solid.backend = "Solid";
for (const row of solid.frames) row[2]=255;
assert.equal(gradeFader(solid).rail.p95,15);
corrupt(data=>data.clockBoundMs=2);
corrupt(data=>data.backend="Solid");
corrupt(data=>data.frames.splice(1,1));
corrupt(data=>data.frames.splice(2,0,[40,230,159]));
corrupt(data=>data.frames[3][2]=159);
corrupt(data=>data.frames.at(-1)[1]=52);
corrupt(data=>data.frames.splice(2,0,[14,52,206]));
corrupt(data=>data.frames[0][2]=0);
corrupt(data=>data.presses.pop());
console.log("Verified paired, delayed and solid display samples and rejected nine corrupt traces.");
