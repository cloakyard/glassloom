// Run from the checkout root. Both checkouts need the directional inspector and the same Inbox.
import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {readFileSync} from "node:fs";

const before = process.argv[2];
// With no argument, replay just the current checkout.
const requests = readFileSync(new URL("../../inspection-motion/replay.jsonl",import.meta.url),"utf8")
  .trim().split("\n").map(line=>JSON.parse(line));
for (const request of requests) {
  if (request.trace) Object.assign(request.trace.motion,{direction:"left",reversePx:.5});
}
const input = requests.map(request=>JSON.stringify(request)+"\n").join("");
const fingerprints = new Map();
let engine;
for (const round of [1,2]) {
  const modes = ["opaque","webgpu","hardware","webgl"];
  const versions = before ? ["before","after"] : ["current"];
  if (round===2) { modes.reverse(); versions.reverse(); }
  for (const mode of modes) for (const version of versions) {
    const hardware = mode==="hardware";
    const {status,stdout,stderr} = spawnSync(process.execPath,[
      "site/scripts/inspect.mjs","drive","app/inbox","--renderer",hardware ? "webgpu" : mode,
      "--adapter",hardware ? "hardware" : "software","--viewport","390x520","--capture","never"
    ],{cwd:version==="before" ? before : ".",encoding:"utf8",input,timeout:45000});
    assert.equal(status,0,stderr+" "+stdout.slice(-360));
    const data = stdout.trim().split("\n").map(line=>JSON.parse(line));
    assert.equal(data.length,11);
    const {module,build,browser,adapter,backend,elapsedMs,startup} = data[0];
    engine ??= browser;
    assert.deepEqual(browser,engine);
    if (!fingerprints.has(version)) fingerprints.set(version,{build,module});
    assert.deepEqual({build,module},fingerprints.get(version));
    if (hardware) assert.equal(adapter.isFallbackAdapter,false);
    const strokes = data.filter(row=>row.op==="touchStroke").map(row=>{
      assert(row.touch.matched);
      assert.equal(row.touch.pointerEnd,"pointerup");
      assert(row.tree.nodes.find(n=>n.id==="iris").expanded);
      const {motion,rows} = row.trace;
      const target = motion.targets[0];
      if (version!=="before") assert.equal(target.reverse.count,0,JSON.stringify(target));
      return {reverse:target.reverse,elapsedMs:row.elapsedMs,gap:motion.gaps.max.gapMs,late:motion.gaps.delayed,
        step:target.max.stepPx,stepGap:target.max.gapMs,over:target.overLimit,
        events:motion.events.map(e=>[e.type,e.ms,e.observedMs,e.nextRow]),
        rows:rows.map(r=>[r.ms,r.bounds[0][0]])};
    });
    assert.equal(strokes.length,3);
    console.log(JSON.stringify({round,mode,version,module,build,browser,backend,adapter,elapsedMs,startup,strokes}));
    console.error(round,mode,version,elapsedMs,startup?.waitMs,strokes.map(s=>[s.gap,s.step]));
  }
}
