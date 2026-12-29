// Measure only the toolbar layout calculation. No DOM layout, style or paint.
// Run in a full checkout of dev with the previous revision in local history.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFile} from "node:fs/promises";
import {arch,platform,release} from "node:os";
import {performance} from "node:perf_hooks";

const base = "c250f3dd7ee0c23b171e6a49573ee7b61ffcd478";
const file = "ports/web/toolbar.mjs";
async function layout(source) {
  // Load just the private, DOM-independent solver, with its own defaults.
  const start = source.indexOf("const defaults ="), end = source.indexOf("function label(");
  assert(start >= 0 && start < end);
  const code = source.slice(start,end) + "\nexport {arrange,defaults};";
  const {arrange,defaults} = await import("data:text/javascript," + encodeURIComponent(code));
  return (width, slots, trailing, previous, live) =>
    arrange(width, slots, 72, trailing, previous, defaults, live);
}
const before = await layout(execFileSync("git",["show",base+":"+file],{encoding:"utf8"}));
const after = await layout(await readFile(file,"utf8"));
let seed = 71;
const random = n => ((seed = (Math.imul(seed,1664525) + 1013904223) >>> 0) >>> 8) % n;
function slot(i) {
  const flexible = random(3) === 0;
  return {i,width:36 + 45*random(4), flexible, gap:flexible ? 14 : random(65)/2, priority:random(6)-3};
}
let layouts = 0, lostStretch = 0, invalidShare = 0;
for (let n=0;n<96;n++) {
  const slots = Array.from({length:n},(_,i)=>slot(i));
  for (const trailing of [false,true]) for (const live of [false,true]) {
    let previous = null;
    const widths = Array.from({length:64},()=>36+random(240*n+256)/2);
    for (const width of widths) {
      const a = before(width,slots,trailing,previous,live);
      const b = after(width,slots,trailing,previous,live);
      assert.deepEqual([...a.visible],[...b.visible]);
      assert.equal(a.collapsedAt,b.collapsedAt);
      if (a.leading!==b.leading) {
        assert(!a.visible.size && !trailing && a.moreGap>0);
        assert.equal(b.moreGap,0);
        assert.equal(b.leading,a.leading+a.moreGap);
        lostStretch++;
      } else {
        assert.equal(a.moreGap,b.moreGap);
        if (Number.isNaN(a.extra)) {
          assert(!trailing && (!a.visible.size || a.visible.has(slots.at(-1))) && a.collapsedAt);
          assert(Number.isFinite(b.extra));
          invalidShare++;
        } else assert.equal(a.extra,b.extra);
      }
      layouts++;
      previous = a.collapsedAt;
    }
  }
}
assert(lostStretch>0 && invalidShare>0);

const results = [];
for (const groups of [3,12,48,192]) {
  const slots = Array.from({length:groups},(_,i)=>({...slot(i),priority:0}));
  function reads(layout) {
    let count = 0;
    const measured = slots.map(slot=>({...slot,get width() { count++; return slot.width; }}));
    assert.equal(layout(100,measured,true,null,false).visible.size,0);
    return count;
  }
  const loops = Math.ceil(60000/groups);
  function time(layout) {
    const start = performance.now();
    let check = 0;
    for (let i=0;i<loops;i++) {
      const plan = layout(100+i%11,slots,true,null,true);
      check += plan.moreGap + plan.visible.size;
    }
    assert.equal(check,0);
    return Number(((performance.now()-start)*1e6/loops).toFixed(1));
  }
  const pairs = [];
  for (let i=0;i<12;i++) {
    const pair = i%2 ? [after,before].map(time).reverse() : [before,after].map(time);
    if (i>=3) pairs.push(pair);
  }
  const medianNs = [0,1].map(i=>pairs.map(p=>p[i]).sort((a,b)=>a-b)[4]);
  const widthReads = [before,after].map(reads);
  assert(widthReads[1]<=2*groups);
  results.push({groups,loops,widthReads,medianNs,pairs});
}
console.log(JSON.stringify({base,platform:platform(),os:release(),arch:arch(),node:process.version,
  layouts,lostStretch,invalidShare,results},null,2));
