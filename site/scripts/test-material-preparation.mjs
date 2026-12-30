// Compare the shared WebGPU / WebGL CPU preparation path against an earlier checkout.
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {readFileSync} from "node:fs";
import {chromium, firefox, webkit} from "playwright";

const baseline = process.argv.slice(2).find(arg => !arg.startsWith("-")) ?? "29aed9b5d";
const timed = process.argv.includes("--time");
const files = ["glass.mjs", "profiles.mjs", "parameters.mjs", "material.mjs"];
const modules = {}, hashes = {};
for (const side of ["before", "after"]) {
  hashes[side] = {};
  for (const file of files) {
    const path = "ports/web/" + file;
    const source = side === "before"
      ? execFileSync("git", ["show", baseline + ":" + path]) : readFileSync(path);
    modules["/" + side + "/" + file] = source;
    hashes[side][file] = createHash("sha256").update(source).digest("hex");
  }
}

async function study({timed, legacyMenus}) {
  const [before, after, profile] = await Promise.all([
    import("/before/glass.mjs"), import("/after/glass.mjs"), import("/after/profiles.mjs"),
  ]);
  const calibrated = new profile.GlassProfiles();
  calibrated.set("group.saturation.scale", 1.4, "dark");
  calibrated.set("frost.active.regular", 6, "light");
  calibrated.set("refraction.scale", .8);
  const rows = [
    {role:"slider", controlBevel:"track", strength:0},
    {role:"switch", strength:0},
    {role:"button"},
    {role:"menu"},
    {role:"surface"},
    {role:"surface", group:{members:2, spacing:20}},
    {role:"pull-sheet"},
    {standard:{thickness:"regular"}},
  ];
  const scenes = [1,24].map(count => Array.from({length:64}, (_,frame) =>
    Array.from({length:count}, (_,i) => {
      const progress = ((frame + i*3) % 32) / 31;
      return {x:10+147*(i%6)+progress*38, y:30+102*Math.floor(i/6),
        width:60+12*progress, height:36, radius:18, scale:2,
        dark:frame>=32, pressed:frame%3===0, lift:progress, active:true,
        profiles:calibrated, ...rows[i%rows.length]};
    })));
  const prepare = (lib, frame) => lib.prepareLayers(frame, 1920, 1080, true);
  // Keep the raw float32 bits, including the two signs of zero.
  const encode = plan => JSON.stringify(plan, (_,v) => v instanceof Float32Array
    ? [...new Uint32Array(v.buffer, v.byteOffset, v.length)] : v);
  let uniforms = 0, plans = 0, menuUpdates = 0;
  function compare(frame) {
    const a = prepare(before, frame), b = prepare(after, frame);
    if (legacyMenus) {
      // The original planner reserved slot 14 for joins. For each known
      // single menu predict its new value from the prior packed blur and
      // strength. Keep comparing every other bit and the complete plan.
      const layers = a.batches.flatMap(batch => batch.layers);
      if (layers.length !== frame.length) throw new Error("Unexpected clipped layer");
      frame.forEach(({role, scale}, i) => {
        if (role !== "menu") return;
        const {values} = layers[i];
        if (!Object.is(values[14], 0)) throw new Error("Expected a pre-diffusion baseline");
        if (!values[10]) values[14] = Math.min(scale, values[7] / 8) * Math.min(1, 2 * (1 - values[8]));
        if (values[14]) menuUpdates++;
      });
    }
    if (encode(a) !== encode(b)) throw new Error("Batch or packed float mismatch at plan " + plans);
    uniforms += b.batches.reduce((n, batch) => n + batch.layers.length, 0);
    plans++;
  }
  for (const scene of scenes) for (const frame of scene) compare(frame);
  for (let flags = 0; flags < 64; flags++) {
    const frame = scenes[1][flags].map((lens, i) => ({
      ...lens, profiles:flags & 1 ? undefined : calibrated,
      contrast:!!(flags & 2), active:!!(flags & 4), refracts:!!(flags & 8),
      scale:[.75,1,1.5,3][flags%4], x:i*9-8, y:i*8,
      strength:lens.role === "pull-sheet" ? 0 : [0,.2,.5,1][i%4],
      group:lens.group && (flags & 16) ? {vertical:true} : lens.group,
      width:lens.group && (flags & 16) ? 18 : lens.width,
    }));
    compare(frame);
  }
  // Live profiles can change or run application code on any read. Check
  // getter order, validation and that an older frame remains independent.
  function live(lib) {
    const reads = [];
    const values = {...calibrated.forAppearance(false)};
    const profiles = {forAppearance(dark) {
      reads.push(dark);
      return new Proxy(values, {get(target, key) { reads.push(key); return target[key]; }});
    }};
    const lens = {...scenes[0][1][0], profiles};
    const old = lib.lensParameters(lens), saved = encode(old);
    values["slider.refraction"] += 1;
    const changed = lib.lensParameters(lens);
    if (encode(changed) === saved || encode(old) !== saved) throw new Error("Stale or aliased uniform");
    for (const row of scenes[1][7]) lib.lensParameters({...row, profiles});
    const errors = [];
    for (const edit of [{lift:NaN}, {role:"unknown"}, {radius:-1}, {width:0}, {lensOpacity:2}]) {
      try { lib.lensParameters({...lens, ...edit}); }
      catch (e) { errors.push([e.name, e.message]); continue; }
      throw new Error("Invalid material was accepted");
    }
    return encode({reads, old, changed, errors});
  }
  if (live(before) !== live(after)) throw new Error("Profile reads or validation changed");
  const result = {plans, uniforms, menuUpdates};
  if (!timed) return result;
  // The prepared batches escape through the loop below. Read a rotating
  // float and the computed footprint of each layer to consume both paths.
  function sample(lib, scene, iterations) {
    let sum = 0;
    const start = performance.now();
    for (let i = 0; i < iterations; i++) {
      const plan = prepare(lib, scene[i%scene.length]);
      for (const batch of plan.batches) {
        // Slot 14 is verified above but intentionally differs between
        // revisions. Consume an unchanged field in its place for timing.
        const slot = i%28;
        for (const layer of batch.layers) sum += layer.values[slot === 14 ? 13 : slot] + layer.read.width;
      }
    }
    return {ms: performance.now()-start, sum};
  }
  const median = arr => {
    const sorted = arr.toSorted((a,b) => a-b);
    return (sorted[sorted.length/2-1]+sorted[sorted.length/2])/2;
  };
  result.timing = [];
  for (const scene of scenes) {
    const layers = scene[0].length;
    const iterations = 64512/layers;
    const pairs = [];
    for (let i = -2; i < 8; i++) {
      const reversed = i%2 !== 0;
      const first = sample(reversed ? after : before, scene, iterations);
      const second = sample(reversed ? before : after, scene, iterations);
      if (first.sum !== second.sum || !Number.isFinite(first.sum)) throw new Error("Workload differs");
      if (i >= 0) pairs.push({first:reversed ? "after" : "before",
        beforeMs:reversed ? second.ms : first.ms, afterMs:reversed ? first.ms : second.ms, sum:first.sum});
    }
    const beforeMs = median(pairs.map(p=>p.beforeMs)), afterMs = median(pairs.map(p=>p.afterMs));
    result.timing.push({layers, iterations, beforeMs, afterMs, pairs});
  }
  return result;
}

const results = {};
for (const engine of [chromium, firefox, webkit]) {
  const browser = await engine.launch({headless:true});
  try {
    const page = await browser.newPage();
    await page.route("http://fixture.test/**", route => {
      const path = new URL(route.request().url()).pathname;
      return route.fulfill(path === "/" ? {contentType:"text/html", body:"<!doctype html>"}
        : {contentType:"text/javascript", body:modules[path]});
    });
    await page.goto("http://fixture.test/");
    const data = await page.evaluate(study, {timed,
      legacyMenus:baseline.startsWith("29aed9b5d") || process.argv.includes("--pre-diffusion")});
    results[engine.name()] = {version:browser.version(), ...data};
    console.error(engine.name(), data.plans, data.uniforms,
      data.timing?.map(r => [r.beforeMs, r.afterMs, r.pairs.filter(p => p.afterMs<p.beforeMs).length]));
  } finally {
    await browser.close();
  }
}
console.log(JSON.stringify({baseline, hashes, results}, null, 2));
