// Run the actual watcher against position-only edits in a disposable copy.
// Count from before the file write, including filesystem delivery and debounce.
import assert from "node:assert/strict";
import {EventEmitter,on} from "node:events";
import {mkdir,mkdtemp,rm,writeFile} from "node:fs/promises";
import {cpus,tmpdir} from "node:os";
import {dirname,join} from "node:path";
import {setTimeout as delay} from "node:timers/promises";
import {fileURLToPath} from "node:url";
import {parseArgs} from "node:util";
import {sources} from "./inspect/package.mjs";
import {runSession} from "./inspect/session.mjs";

function summary(samples) {
  const sorted = samples.toSorted((a,b) => a-b);
  const mid = sorted.length/2;
  return {median:(sorted[mid-1]+sorted[mid])/2,p95:sorted[Math.ceil(.95*sorted.length)-1],max:sorted.at(-1)};
}

const {values:{adapter}} = parseArgs({options:{adapter:{type:"string",default:"software"}}});
if (!["hardware","software"].includes(adapter)) throw new Error("Expected --adapter software|hardware");
const input = await sources(fileURLToPath(new URL("../../",import.meta.url)));
const work = await mkdtemp(join(tmpdir(),"glassloom-feedback-"));
const options = {watch:true,backend:"web",scene:"audio/volume",scenario:"step-right",capture:"always",
  renderer:"webgpu",adapter,appearance:"light",reducedMotion:false,viewport:{width:390,height:520},scale:2};
const controller = new AbortController(), bus = new EventEmitter();
const lines = on(bus,"line",{signal:AbortSignal.timeout(180000)});
const next = async () => (await lines.next()).value[0];
const previewMs = [], replayMs = [];
let running;
try {
  for (const [name,bytes] of input.files) {
    const file = join(work,name);
    await mkdir(dirname(file),{recursive:true});
    await writeFile(file,bytes);
  }
  running = runSession(work,options,line => bus.emit("line",{line,at:performance.now()}),controller.signal);
  const {line:first} = await next();
  assert.equal(first.status,"passed",first.reason);
  if (adapter === "hardware") assert.equal(first.adapter?.isFallbackAdapter,false);
  const path = "ports/web/example/index.html";
  const html = input.files.get(path).toString();
  let previous = first;
  for (let index=0; index<30; index++) {
    await delay(60);
    const shift = index%2 ? 0 : 3;
    const edited = html.replace("</style>","label.gl-column { transform: translateY("+shift+"px); }</style>");
    const start = performance.now();
    await writeFile(join(work,path),edited);
    const fast = await next();
    assert.equal(fast.line.status,"preview");
    assert.equal(fast.line.failures.length,0);
    const clean = await next();
    assert.equal(clean.line.status,"passed");
    assert.deepEqual(fast.line.adapter,first.adapter);
    assert.deepEqual(clean.line.adapter,first.adapter);
    assert.equal(clean.line.generation,fast.line.generation);
    assert.equal(clean.line.matchesPreview,true);
    assert.notEqual(clean.line.build,previous.build);
    assert.notEqual(clean.line.artifacts[0].sha256,previous.artifacts[0].sha256);
    assert.equal(clean.line.observations.bounds.y,first.observations.bounds.y + shift);
    previewMs.push(Math.round(fast.at-start));
    replayMs.push(Math.round(clean.at-start));
    previous = clean.line;
  }
  console.log(JSON.stringify({schema:1,module:first.module,source:input.id,settings:first.settings,adapter:first.adapter,
    cpu:cpus()[0].model,node:process.version,matchingFrames:previewMs.length,
    previewMs,replayMs,preview:summary(previewMs),replay:summary(replayMs)},null,2));
} finally {
  controller.abort();
  await lines.return();
  try { await running; } finally { await rm(work,{recursive:true,force:true}); }
}
