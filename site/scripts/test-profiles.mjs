// Run from the repository root. --native compares the browser uniforms
// against calibration.rs on Linux, including both directions of file IO.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFileSync} from "node:fs";
import "../../ports/web/profile-schema.mjs";
import {GlassProfiles} from "../../ports/web/profiles.mjs";
import {glassParameters} from "../../ports/web/parameters.mjs";
import {lensParameters, prepareLayers} from "../../ports/web/glass.mjs";
import {materialLayer} from "../../ports/web/surface.mjs";

const v1 = "glassloom-calibration-v1\n";
const v2 = "glassloom-calibration-v2\n";
const pair = new GlassProfiles();
let paints = 0;
const stop = pair.subscribe(() => paints++);
pair.load(v2 + "light.group.edge.filter=.75\r\ndark.surface.refraction=4.5e1\r\n");
pair.set("group.edge.filter", .75, "light");
assert.equal(paints, 1);
const prior = pair.toString();
for (const invalid of [
  v1 + "light.brightness=1", v1 + "brightness=NaN", v2 + "dark.brightness=0x1",
  v2 + "frost.scale=0\nlight.frost.scale=1", v2 + "dark.frost.scale=1\nfrost.scale=0",
  v2 + "surface.refraction=1\nlight.rim.width.scale=.24", v1 + "missing=0",
]) {
  assert.throws(() => pair.load(invalid), {name: /SyntaxError|RangeError/});
  assert.equal(pair.toString(), prior);
}
assert.equal(paints, 1);
stop();
pair.reset();
assert.equal(paints, 1);
assert.equal(pair.toString(), new GlassProfiles().toString());
const tuned = GlassProfiles.parse(v2 + [
  "frost.scale=1.5", "group.frost.scale=1.8", "refraction.scale=0.7", "inactive.refraction.scale=1.4",
  "dark.surface.refraction=25.5", "light.rim.width.scale=.3", "group.rim.width.scale=.4",
  "dark.group.saturation.scale=.9", "dark.saturation=1.25", "group.shadow=.4",
  "group.edge.diffusion=.3", "group.edge.filter=.7", "group.edge.falloff=.9",
  "button.dark.press=30", "button.inactive.brightness=-7", "switch.refraction=6",
  "sheet.depth=6.25", "dark.sheet.dispersion=.35",
  "menu.frost.scale=.875", "light.menu.refraction.scale=1.8", "menu.saturation.scale=2",
  "material.tint.scale=.5", "material.blur.scale=1.2", "light.material.brightness=-12",
].join("\n"));
const box = {x: 15, y: 24, width: 126, height: 42, radius: 21, scale: 1.25};
for (const scale of [.75, 1, 1.25, 2, 3]) {
  const menu = {...box, role:"menu", scale};
  for (const [strength, expected] of [[.5, 1], [.75, .5], [1, 0]]) {
    assert.equal(lensParameters({...menu, strength})[14], expected * scale);
  }
  assert.equal(lensParameters({...menu, continuous:true})[14], -scale);
  assert.equal(lensParameters({...menu, active:false})[14], 0);
  assert.equal(lensParameters({...box, scale})[14], 0);
  for (const factor of [0, .25, .5, 2]) {
    const profiles = new GlassProfiles();
    profiles.set("menu.frost.scale", factor);
    assert.equal(lensParameters({...menu, profiles})[14], Math.min(1, factor) * scale);
  }
}
const sheet = {...box, role:"pull-sheet", width:402, height:874, scale:2};
assert.deepEqual([...lensParameters(sheet).slice(16,19)],[40,0,-50]);
assert.equal(prepareLayers(sheet,1024,2000).depth,0);
assert.equal(lensParameters({...sheet,contrast:true})[16],0);
assert.equal(lensParameters({...sheet,height:12})[18],-6);
for (const invalid of [{group:{}},{standard:{}},{strength:.5},{bend:5}])
  assert.throws(()=>lensParameters({...sheet,...invalid}), RangeError);
const clear = new GlassProfiles();
clear.set("frost.active.clear",0);
for (const role of ["slider","switch"]) {
  const raised = {...box,role,lift:1,magnification:1.5};
  assert.equal(lensParameters(raised)[18],Math.fround(1-1/1.5));
  assert.equal(lensParameters({...raised,lensOpacity:.25})[17],.75);
  const optical = {...raised,strength:0,profiles:clear,dispersion:.1};
  assert.equal(lensParameters(optical)[16],.125);
  // Only a raised tab can use the otherwise empty single-member slot.
  // The two edges share the overhang equally, independent of screen scale.
  const tab = {...optical,controlBevel:"tab",plateHeight:44,bend:-7};
  for (const scale of [1,1.25,2,3]) {
    for (const [height,support] of [[38,1],[46,1],[49,.5],[52,0],[74,0]]) {
      const lens = {...tab,height,scale};
      const expected = lensParameters({...lens,plateHeight:undefined});
      expected[14] = support;
      assert.deepEqual(lensParameters(lens),expected);
    }
  }
  // A horizontal pull can project either shoulder, or both on a
  // narrow plate. Width and center shift use CSS pixels at any scale.
  for (const scale of [1,1.25,2,3]) {
    for (const [plateWidth,plateOffsetX,left,right] of [
      [316,0,0,0],[316,95,0,0],[316,97.5,.5,0],[316,101,1,0],
      [316,-97.5,0,.5],[316,-101,0,1],[121,undefined,.5,.5],
    ]) {
      const expected = lensParameters({...tab,scale});
      expected[25] = left;
      expected[26] = right;
      assert.deepEqual(lensParameters({...tab,scale,plateWidth,plateOffsetX}),expected);
    }
  }
  for (const invalid of [NaN,Infinity,-1,0,"100",null])
    assert.throws(()=>lensParameters({...tab,plateWidth:invalid}),RangeError);
  for (const invalid of [NaN,Infinity,"30",null])
    assert.throws(()=>lensParameters({...tab,plateWidth:316,plateOffsetX:invalid}),RangeError);
  assert.throws(()=>lensParameters({...tab,plateOffsetX:5}),RangeError);
  assert.throws(()=>lensParameters({...tab,plateHeight:undefined,plateWidth:316}),RangeError);
  for (const option of [{height:74},{contrast:true},{active:false},{refracts:false},{profiles:tuned}])
    assert.deepEqual(lensParameters({...tab,...option,plateWidth:110}),lensParameters({...tab,...option}));
  for (const plateHeight of [NaN,Infinity,-1,0,"44",null])
    assert.throws(()=>lensParameters({...tab,plateHeight}),RangeError);
  for (const option of [{continuous:true},{controlBevel:"track"},{controlBevel:"selection"},{controlBevel:undefined}])
    assert.throws(()=>lensParameters({...tab,...option}),RangeError);
  for (const option of [{contrast:true},{active:false},{refracts:false},{profiles:tuned}])
    assert.deepEqual(lensParameters({...tab,...option}),lensParameters({...tab,...option,plateHeight:undefined}));
  // The touch bevel works even at unit zoom, with a single sharp
  // backdrop. Never replace the contrast or custom frost finish.
  for (const controlBevel of ["track","selection","tab"]) {
    const touch = {...optical,controlBevel,magnification:1};
    assert.equal(lensParameters(touch)[16],.125);
    assert.equal(prepareLayers(touch,320,180).depth,0);
    for (const override of [{contrast:true},{active:false},{lift:0},{refracts:false},
                            {profiles:tuned},{strength:.5}]) {
      const lens = {...touch,...override};
      assert.deepEqual(lensParameters(lens),lensParameters({...lens,controlBevel:undefined}));
    }
  }
  for (const off of [{contrast:true},{magnification:1},{active:false},{refracts:false},{lift:0}])
    assert.deepEqual(lensParameters({...optical,...off}),lensParameters({...optical,...off,dispersion:0}));
  for (const dispersion of [-.1,1.1,NaN]) assert.throws(()=>lensParameters({...optical,dispersion}),RangeError);
  for (const lensOpacity of [-.1,1.1,NaN]) assert.throws(()=>lensParameters({...raised,lensOpacity}),RangeError);
  for (const off of [{lift:0},{active:false},{refracts:false}]) {
    assert.deepEqual(lensParameters({...raised,...off}),lensParameters({...raised,...off,magnification:1}));
  }
  assert.throws(()=>lensParameters({...raised,magnification:.9}),RangeError);
}
assert.throws(()=>lensParameters({...box,magnification:1.5}),RangeError);
assert.throws(()=>lensParameters({...box,controlBevel:"selection"}),RangeError);
assert.throws(()=>lensParameters({...box,group:{},dispersion:.1}),RangeError);
assert.throws(()=>lensParameters({...box,group:{},lensOpacity:.5}),RangeError);
// Match the calibrated material.rs lens inputs independently of the JS
// resolver. The tuned profile scales blur and tint in both appearances but
// subtracts 12 tone levels in light appearance only.
const finishes = [
  // thickness, logical blur, light tint, dark tint, light tone, dark tone
  ["ultraThin",12.25, .77, .79, 180, 86],
  ["thin",    12.375, .81, .82, 193, 77],
  ["regular",12.5, .85, .85, 205, 69],
  ["thick",    13, .89, .89, 215, 60],
  ["ultraThick", 13.5, .932, .93, 223, 54],
];
// A neutral ramp plus saturated colors. The saturation multiplier
// preserves the weighted mean, so test channels together in sRGB.
const luma = ([r,g,b]) => .2126 * r + .7152 * g + .0722 * b;
const levels = [0, 1, 16, 64, 128, 192, 239, 254, 255];
const backdrops = Array.from({length: 256}, (_, n) => [n,n,n]);
for (const r of levels) for (const g of levels) for (const b of levels) {
  if (r !== g || g !== b) backdrops.push([r,g,b]);
}
for (const [index, [thickness, blur, lightTint, darkTint, lightTone, darkTone]] of finishes.entries()) {
  for (const dark of [false, true]) {
    const lens = {...box, dark, profiles: tuned, standard: {thickness}};
    const standard = lensParameters(lens);
    const scaledBlur = Math.fround(blur * Math.fround(1.2));
    assert.equal(standard[7], Math.fround(scaledBlur * box.scale));
    assert.equal(standard[8], Math.fround((dark ? darkTint : lightTint) * .5));
    assert.equal(standard[12], Math.fround((dark ? darkTone : lightTone - 12) / 255));
    // Profiles store the input saturation of 1.3 as a float32 before mapping it.
    assert.equal(standard[24], Math.fround(Math.fround(1.3) * (1.85 / 1.3)));
    assert.equal(lensParameters({...lens, standard: {thickness, blurScale: 0}})[7], 0);

    // Increased Contrast uses a solid, neutral face even with custom tuning.
    const solid = lensParameters({...lens, contrast: true});
    const face = (dark ? 0 : 210) + index * 10;
    assert.deepEqual([solid[7], solid[8], solid[12], solid[24]], [0, 1, Math.fround(face / 255), 1]);
    const guarded = {...lens, standard: {thickness, protectText: true}};
    assert.deepEqual(lensParameters({...guarded, contrast: true}), solid);
    assert.deepEqual(lensParameters({...lens, standard: {thickness, protectText: false}}), standard);
    const colors = new Map();
    const layer = materialLayer({style: {setProperty: (name, value) => colors.set(name, value)}},
      thickness, () => { throw new Error("a solid fallback cannot query live profiles"); });
    const fallback = {live: false, dark, contrast: false};
    const light = n => .05 + (n <= 10 ? n / 3294.6 : ((n / 255 + .055) / 1.055) ** 2.4);
    const color = key => Number(colors.get("--gl-material-" + key).match(/^rgb\((\d+)/)[1]);
    layer.present(fallback);
    const original = new Map(colors);
    layer.protectText = true;
    layer.present(fallback);
    for (const role of ["primary", "secondary"]) {
      const ratio = light(color(role)) / light(color("face"));
      assert(Math.max(ratio, 1 / ratio) >= 4.5);
    }
    layer.protectText = false;
    layer.present(fallback);
    assert.deepEqual(colors, original);
    layer.present({...fallback, live: true});
    for (const profiles of [pair, tuned]) {
      for (const tintScale of [0, 1, 2]) for (const saturation of [0, 1.3, 2]) for (const brightness of [-64, 0, 64]) {
        const standard = {thickness, protectText: true, tintScale, saturation, brightness};
        const p = lensParameters({...box, dark, profiles, standard});
        assert(p[8] > 0 && p[8] <= 1 && p[12] >= 0 && p[12] <= 1);
        assert.equal(p[8] < 1, tintScale < 2);
        const limit = (dark ? [99,96,92,83,75] : [104,91,79,61,45])[index] / 255;
        const weight = 1 - p[8];
        assert(weight + p[8] * (dark ? p[12] : 1 - p[12]) <= limit + 1e-6);
        assert(weight * p[24] <= limit + 1e-6);
        assert(weight * (dark ? .75 : .5) * p[24] ** 2 <= limit + 1e-6);
        for (const role of ["primary", "secondary"]) {
          const [, ink, alpha] = colors.get("--gl-material-" + role).match(/^rgb\((\d+) \d+ \d+ \/ ([\d.]+)\)$/);
          const composite = n => Math.round(n + (Number(ink) - n) * Number(alpha)) + (dark ? -2 : 2);
          for (const rgb of backdrops) {
            const gray = luma(rgb);
            const face = rgb.map(n => Math.round(Math.min(255, Math.max(0,
              p[8] * p[12] * 255 + weight * (gray + (n - gray) * p[24])))));
            const ratio = luma(face.map(n => light(composite(n)))) / luma(face.map(light));
            if (!((dark ? ratio : 1 / ratio) >= 4.5)) assert.fail([dark, thickness, role, rgb, face, ratio].join(" "));
          }
        }
      }
    }
  }
}

const extremes = new GlassProfiles();
for (const [name, {min, max}] of Object.entries(glassParameters)) {
  extremes.set(name, min, "light");
  extremes.set(name, max, "dark");
}
const samples = [pair, tuned, extremes, GlassProfiles.parse(prior),
  ...["profile", "filter/paired", "finish", "motion/edited", "diffusion/diffusion"].map(name =>
    GlassProfiles.parse(readFileSync(new URL("../../reference/fixtures/calibration/" + name + ".calibration", import.meta.url), "utf8")))];
for (const sample of samples) assert.equal(GlassProfiles.parse(sample.toString()).toString(), sample.toString());
console.log("Profile edits, atomic rejection, standard materials and saved workbench files passed.");

if (process.argv.includes("--native")) {
  const results = JSON.parse(execFileSync("cargo", ["run", "--locked", "--manifest-path",
    "ports/linux/Cargo.toml", "--example", "web_profiles"], {
    input: JSON.stringify(samples.map(sample => sample.toString())), maxBuffer: 4 * 1024 * 1024,
  }));
  assert.equal(results.length, samples.length);
  let total = 0;
  for (const [i, {saved, cases}] of results.entries()) {
    const profiles = GlassProfiles.parse(saved);
    assert.equal(profiles.toString(), samples[i].toString(), "Native round trip changed profile " + i);
    assert.equal(cases.length, 296);
    for (const row of cases) {
      const {dark, active, refracts, role, strength} = row;
      const lens = {...box, profiles, dark, active, refracts, strength, pressed: true, lift: .75,
        ...(role === "group" ? {group: {}} : {role})};
      const values = lensParameters(lens);
      const close = (actual, expected) => assert(Math.abs(actual - expected) < 0.000025,
        `profile ${i} ${role} at ${strength} · ${actual} vs ${expected}`);
      close(values[6], row.bend * box.scale);
      close(values[7], row.frost * box.scale);
      close(values[16], (row.frost || row.sheetDepth) && row.bend ? row.dispersion * box.scale : 0);
      close(values[18], -row.sheetDepth * box.scale);
      if (role === "menu") close(values[14], row.menuDiffusion * box.scale);
      else assert.equal(row.menuDiffusion, 0);
      close(values[12], row.brightness);
      assert.equal(values[10], Number(!active));
      assert.equal(values[19], row.button ? 2 : 0);
      const depths = [.25, 1, 1.25, 2].map(scale => [false, true].map(contrast =>
        prepareLayers({...lens, scale, contrast}, 1024, 768).depth));
      assert.deepEqual(depths, row.depths, `profile ${i} ${role} at ${strength} active=${active} dark=${dark}`);
      row.finish.forEach((v, k) => close(values[21 + k], v));
      assert.deepEqual([20, 25, 26, 27].map(k => Math.round(values[k] * 255)), row.edge, role);
      total++;
    }
  }
  console.log(`${total} browser lenses and ${total * 8} filter depths matched Rust across ${results.length} profiles.`);
}
