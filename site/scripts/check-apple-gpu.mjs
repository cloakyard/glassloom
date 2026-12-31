// Regrade the archived results on any host, without launching a browser.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {gradeFader} from "./web-fader-display.mjs";
import {fileURLToPath} from "node:url";

const folder = process.argv[2] ?? fileURLToPath(new URL("../../evidence/web/hardware/",import.meta.url));
const validationOnly = process.argv[3]==="--validation-only";
const display = process.argv[3]==="--display";
assert(process.argv.length<=4 && (!process.argv[3] || display || validationOnly));
const gpu = ["WebGPU","WebGL 2"];
// Only these archived ZIPs predate the two-ink material chart.
const beforeColors = new Set(["glassloom-d5206039bab890fe","glassloom-399bcba0e46238ad",
  "glassloom-fcdf8b319e714007","glassloom-10ab0f2a849e792b","glassloom-6c51160181dca8b9"]);
let identity;
for (const engine of [display ? "chrome" : "chromium","webkit"]) {
  async function load(phase) {
    const d = JSON.parse(await readFile(join(folder,engine+"-"+phase+".json"),"utf8"));
    assert.equal(d.engine,engine);
    assert.equal(d.phase,phase);
    const build = [d.version,d.checksumListSha256,d.macOS,d.build,d.processor];
    assert.match(d.version,/^glassloom-[0-9a-f]{16}$/);
    assert.match(d.checksumListSha256,/^[0-9a-f]{64}$/);
    assert.equal(d.input,undefined,"A local build cannot replace a ZIP check");
    identity ??= build;
    assert.deepEqual(build,identity);
    if (engine!=="webkit") {
      assert.deepEqual([d.webgpu,d.webgl],["enabled","enabled"]);
      assert(d.device.deviceString.includes("ANGLE Metal Renderer: "+d.processor));
    }
    const expected = phase!=="validation" ? {[phase]:[...gpu,"Solid"]}
      : {order:gpu,opaque:["Solid"],loss:gpu,budget:gpu,recovery:gpu};
    if (phase==="validation" && (d.materialColors!==undefined || !beforeColors.has(d.version))) {
      const cases = gpu.flatMap(backend=>["light","dark"].flatMap(colorScheme=>
        [false,true].map(stress=>({backend,colorScheme,stress}))));
      expected["material colors"] = cases.map(c=>c.backend);
      assert.deepEqual(d.materialColors.map(({minima,...c})=>c),cases);
      for (const {minima} of d.materialColors) {
        assert.deepEqual(minima.map(m=>m.name),["ultraThin","thin","regular","thick","ultraThick"]);
        for (const {primary,secondary} of minima) {
          assert(Number.isFinite(primary) && Number.isFinite(secondary));
          assert(secondary>=4.5 && primary>secondary && primary<=21,"Invalid protected ink contrast");
        }
      }
    }
    assert.deepEqual(d.observed.map(x=>[x.stage,x.backend]),
      Object.entries(expected).flatMap(([stage,backends])=>backends.map(b=>[stage,b])));
    for (const row of d.observed) {
      assert.deepEqual(row.bad,[]);
      assert.equal(row.devices>0,row.backend==="WebGPU");
      assert.equal(row.contexts>0,row.backend==="WebGL 2");
      if (row.devices) {
        assert.equal(row.adapter.vendor,"apple");
        assert.equal(row.adapter.isFallbackAdapter,false);
        assert.match(row.adapter.architecture,engine==="webkit" ? /^apple$/ : /^metal-/);
      }
      if (row.contexts) assert.match(row.renderer,engine==="webkit" ? /^Apple GPU$/ : /ANGLE Metal Renderer: Apple M\d/);
    }
    return d;
  }

  const v = await load("validation");
  assert.equal(v.opaque,"51%");
  assert.deepEqual(v.startup,{devices:2,stalePipelineIgnored:true,opaqueVolume:"51%"});
  assert.deepEqual(v.webglLoss,{automaticRestores:1,manualRestores:2,volume:"53%"});
  for (const backend of gpu) {
    const order = v.orderTests[backend];
    const ratios = order.cases.map(c=>c.ratio);
    // The two 2026 archives predate the additional 1.25× pass.
    const legacy = ["glassloom-d5206039bab890fe","glassloom-399bcba0e46238ad"].includes(v.version);
    assert.deepEqual(ratios,legacy && !display && ratios.length===5
      ? ["auto",1,1.5,2,"auto"] : ["auto",1,1.25,1.5,2,"auto"]);
    for (const c of order.cases) {
      const scale = c.ratio==="auto" ? order.devicePixelRatio : c.ratio;
      assert.deepEqual([c.width,c.height],[168*scale,96*scale]);
      assert(c.changed>=100);
    }
    assert.deepEqual(v.scale[backend],{peakPixels:16384,restoredScale:2});
    const r = v.recovery[backend];
    assert.deepEqual([r.frames,r.errors,r.shaderRequests],[150,[],1]);
    assert.deepEqual([r.rotations,r.resumes,r.tabRestores,r.pageRestores],[100,100,100,100]);
    if (engine!=="webkit") {
      const samples = v.memory.filter(s=>s.backend===backend);
      assert.deepEqual(samples.map(s=>s.phase),["active","rotated","panel-restored","suspended","tab-restored","page-restored","destroyed"]);
      assert.deepEqual(samples.flatMap(s=>s.firstFrameMs ? [s.firstFrameMs.samples] : []),[200,100,100,100]);
      const storage = s => [s.bufferBytes,s.textureBytes];
      assert(storage(samples[0]).every(n=>n>0));
      for (const s of samples) {
        assert(s.gpuProcessRssBytes>0 && s.rendererRssBytes>0);
        assert.deepEqual(storage(s),["suspended","destroyed"].includes(s.phase) ? [0,0] : storage(samples[0]));
        if (s.firstFrameMs) assert(s.firstFrameMs.max<=5000 && !s.lateFramesMs.length);
      }
    }
  }

  if (validationOnly) {
    console.log(v.version,engine,v.engineVersion,"verified 1,000 restores without timing");
    continue;
  }
  if (display) {
    const d = await load("display");
    assert.equal(d.engineVersion,v.engineVersion);
    assert.deepEqual(d.samples.map(s=>s.backend),[...gpu,"Solid"]);
    for (const sample of d.samples) console.log(engine,sample.backend,gradeFader(sample));
  }
  const t = await load("timing");
  assert.equal(t.engineVersion,v.engineVersion);
  assert.deepEqual(t.study,{frames:60,scale:2,overlay:true});
  assert.equal(t.scenes.length,26);
  for (const backend of [...gpu,"Solid"]) for (const width of [1920,3840]) for (const count of [1,8,24]) {
    const solid = backend==="Solid";
    for (const layout of solid ? ["opaque"] : count===1 ? ["individual"] : ["individual","shared"]) {
      const s = t.scenes.find(d=>d.backend===backend && d.width===width && d.count===count && d.layout===layout);
      assert.deepEqual([s.height,s.paints,s.submissions,s.idleDraws,s.idlePaints],[width*9/16,60,solid ? 0 : 60,0,0]);
      // The backdrop moves but these layers have constant blur depth.
      // Archived traces predate the texture call counters.
      const calls = s.webglCallsPerFrame;
      if (backend==="WebGL 2" && calls?.bindTexture) {
        assert(calls.bindTexture.p95<=1, "Repeated snapshot bind");
        assert.equal(calls.texParameteri.p95,0,"Repeated texture parameter change");
      }
      for (const value of solid ? [s.intervalMs] : [s.intervalMs,s.updateToCompletionMs]) {
        assert(value.median>0 && value.median<=value.p95 && Number.isFinite(value.p95));
      }
    }
  }
  console.log(v.version,engine,v.engineVersion,"verified 1,000 restores and 26 timing cases");
}
