// Run from the checkout root. Both copies need the same Web and Inbox inputs.
import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {readFileSync} from "node:fs";

const before = process.argv[2];
// With no argument, replay just the current checkout.
const input = readFileSync(new URL("../replay.jsonl",import.meta.url));
let fingerprint;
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
    fingerprint ??= {build,browser,module};
    assert.deepEqual({build,browser,module},fingerprint);
    if (hardware) assert.equal(adapter.isFallbackAdapter,false);
    const strokes = data.filter(row=>row.op==="touchStroke").map(row=>{
      assert(row.touch.matched);
      assert.equal(row.touch.pointerEnd,"pointerup");
      assert(row.tree.nodes.find(n=>n.id==="iris").expanded);
      const {motion,rows} = row.trace;
      const target = motion.targets[0];
      return {elapsedMs:row.elapsedMs,gap:motion.gaps.max.gapMs,late:motion.gaps.delayed,
        step:target.max.stepPx,stepGap:target.max.gapMs,over:target.overLimit,
        events:motion.events.map(e=>[e.type,e.ms,e.observedMs,e.nextRow]),
        rows:rows.map(r=>[r.ms,r.bounds[0][0]])};
    });
    assert.equal(strokes.length,3);
    console.log(JSON.stringify({round,mode,version,module,build,browser,backend,adapter,elapsedMs,startup,strokes}));
    console.error(round,mode,version,elapsedMs,startup?.waitMs,strokes.map(s=>[s.gap,s.step]));
  }
}
