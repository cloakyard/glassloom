// Offscreen optical regression test. Use the shipping WGSL and uniform
// resolver without a DOM, compositor, screenshot crop or browser flags.
import assert from "node:assert/strict";
import {chart, heldLens, withRenderer} from "./offscreen.mjs";

// See "Held touch controls" in docs/research.md. Preserve the native
// chart's stripe phase when cropping around each control. The tolerance
// is the measured simulator range rounded outwards to a tenth of a point.
// Lip ranges are light and dark differences in mean RGB, rounded out
// to whole levels. The test chart omits rail fills, text and shadows.
const controls = [
  {name:"slider", center:66.25, left:50, right:80, row:9, range:[29.9, 30.3], lip:[[23,26],[8,10]]},
  {name:"switch", center:70, left:60, right:80, row:4, range:[18.1, 18.6], lip:[[13,20],[17,18]]},
  {name:"picker", center:56, left:40, right:80, row:9, range:[38.3, 38.9], lip:[[14,15],[3,5]]},
];
const midpoint = 26;

// Centroid of the signed edge gradient, so a one-pixel change to the
// interpolation weights is measurable. Reject missing or reversed edges.
function edge(data, width, scale, dark, x, y, half) {
  const direction = (x % 20 ? 1 : -1) * (dark ? -1 : 1);
  const line = 4 * width * Math.floor(y * scale) + (dark ? 2 : 0);
  let weight = 0, moment = 0;
  for (let i = (x - half) * scale + 1; i < (x + half) * scale; ++i) {
    const p = line + i * 4;
    const slope = Math.max(0, direction * (data[p] - data[p - 4]));
    weight += slope;
    moment += slope * i;
  }
  assert.ok(weight > 10, `Missing stripe edge at (${x}, ${y})`);
  return moment / weight / scale;
}

// Compare matching columns 1–3 pt inside the straight top and bottom
// edges. The repeating chart cancels in the difference. Exclude the
// reflection at the boundary and the curved ends of the lens.
function lipContrast(data, width, scale, lens) {
  const {x,y,width:w,height:h} = lens;
  let sum = 0, samples = 0;
  for (let row = Math.ceil((y+1)*scale-.5); row+.5 < (y+3)*scale; row++) {
    const opposite = Math.round((2*y+h)*scale)-1-row;
    for (let col = Math.ceil((x+h/2)*scale-.5); col+.5 < (x+w-h/2)*scale; col++) {
      const top = 4*(row*width+col), bottom = 4*(opposite*width+col);
      for (let i=0; i<3; i++) sum += data[bottom+i] - data[top+i];
      samples += 3;
    }
  }
  return sum/samples;
}

async function check(render, scale, dark) {
  const size = [128 * scale, 2 * midpoint * scale];
  const pixels = chart(...size, scale, dark);
  const draw = lens => render(lens, size, pixels);
  for (const control of controls) {
    const {name, row, left, right, range:[min, max]} = control;
    const lens = heldLens(name, scale, dark, control.center, midpoint);
    const held = await draw(lens);
    const label = `${name} ${dark ? "dark" : "light"} ${scale}×`;
    const contrast = lipContrast(held, size[0], scale, lens);
    const [low,high] = control.lip[Number(dark)];
    // Allow five RGB levels for the bare chart. A missing shadow or
    // reversed highlight can otherwise pass every stripe-spacing test.
    console.log(label, "lower minus upper lip", contrast.toFixed(2));
    assert.ok(contrast>0 && contrast>=low-5 && contrast<=high+5,
      `${label} expected lower lip ${low}–${high} levels brighter (±5), got ${contrast.toFixed(2)}`);
    // The slider's spacing is near unity. A missing lens would pass
    // that check, so require a visible effect and a clean fade too.
    assert.ok(pixels.some((v, i) => Math.abs(v - held[i]) > 15), `${label} did not lift`);
    for (const y of [midpoint - row, midpoint + row]) {
      const position = x => edge(held, size[0], scale, dark, x, y, name === "slider" ? 3 : 5);
      const measured = position(right) - position(left);
      console.log(`${label} y=${y}  ${measured.toFixed(2)} pt`);
      assert.ok(measured >= min && measured <= max,
        `${label} expected ${min}–${max} pt at y=${y}, got ${measured.toFixed(2)}`);
    }
    const fading = await draw({...lens, lensOpacity:.5});
    assert.ok(pixels.every((v, i) => Math.abs(fading[i] - (v + held[i]) / 2) <= 1),
      `${label} did not fade evenly across the face and rim`);
    const released = await draw({...lens, lensOpacity:0});
    assert.ok(pixels.every((value, i) => released[i] === value), `${label} left a visible lens after release`);
  }
}

// A neutral ramp brightens inward along the whole switch outline.
// Tangential dispersion produces no separation at the four extrema.
async function checkDispersion(render, scale) {
  const center = 70;
  const lens = heldLens("switch", scale, true, center, midpoint);
  const size = [128 * scale, 2 * midpoint * scale];
  const pixels = new Uint8Array(4 * size[0] * size[1]);
  for (let y = 0; y < size[1]; ++y) {
    for (let x = 0; x < size[0]; ++x) {
      const dx = Math.abs((x+.5)/scale - center) - (lens.width/2 - lens.radius);
      const inset = lens.radius - Math.hypot(Math.max(0, dx), (y+.5)/scale - midpoint);
      const gray = Math.round(80 + 12 * Math.min(10, Math.max(0, inset)));
      pixels.set([gray, gray, gray, 255], 4 * (y * size[0] + x));
    }
  }
  const draw = dispersion => render({...lens, dispersion}, size, pixels);
  const neutral = await draw(0), half = await draw(.5), full = await draw(1);
  const at = (x, y) => 4 * (y * size[0] + x);
  const middle = at(center*scale, midpoint*scale);
  for (let i = 0; i < pixels.length; i += 4) {
    assert.equal(neutral[i], neutral[i+2], "Dispersion off left a color cast");
    assert.equal(full[i+1], neutral[i+1], "Dispersion changed the green reference");
  }
  assert.deepEqual(full.slice(middle, middle+4), neutral.slice(middle, middle+4));
  for (const i of [at(center*scale, lens.y*scale), at(center*scale, (lens.y+lens.height)*scale-1),
                   at(lens.x*scale, midpoint*scale), at((lens.x+lens.width)*scale-1, midpoint*scale)]) {
    const delta = data => data[i] - data[i+2];
    assert.ok(delta(half) >= 2 && delta(full) > delta(half) && delta(full) <= 13,
      `Expected an inward red shift bounded by one point at ${scale}×, got ${delta(half)}, ${delta(full)}`);
  }
}

await withRenderer(async render => {
  for (const scale of [2, 3]) {
    for (const dark of [false, true]) await check(render, scale, dark);
    await checkDispersion(render, scale);
  }
});
