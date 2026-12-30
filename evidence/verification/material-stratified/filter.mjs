// Browser-only experiment. Reuse the package planner, mip level and text policy.
import assert from "node:assert/strict";

export function filter(source, name) {
  assert.ok(["stratified", "prefiltered", "twelve", "eight"].includes(name));
  if (name !== "stratified") {
    // Reduce residual high-frequency energy on the two thinnest materials.
    const original = "let level = log2(max(material.frost, 1.0));";
    assert.ok(source.includes(original));
    // Keep the eight-tap study within the deepest level the planner reads.
    const level = name === "eight"
      ? "mix(lod, min(ceil(lod), max(lod, log2(8.0 * material.scale))), 0.99)"
      : "mix(lod, max(lod, log2(8.0 * material.scale)), 0.8)";
    source = source.replace(original, `let lod = log2(max(material.frost, 1.0));
      let level = ${level};`);
  }
  // Each quartet rotates by 90 degrees. For each tap count, the
  // taper coefficients sum to zero so a constant field stays constant.
  const points = name === "eight"
    ? [[.42, 3.05, .5], [3.89, -7.32, -.5]]
    : name === "twelve"
      ? [[.40, 2.87, .8], [2.08, -6.27, 0], [3.94, 7.05, -.8]]
      : [[.45, 2.5, 1], [1.5, -5.5, .2], [3.5, -7.5, -.8], [4.5, 6.5, -.4]];
  const groups = points.map(([x, y, weight]) => {
    const taps = [];
    for (let j = 0; j < 4; j++) {
      const tap = `tail * vec2f(${x.toFixed(3)}, ${y.toFixed(3)})`;
      const offset = `reflect_edge(${tap}, low, high)`;
      taps.push(`textureSampleLevel(backdrop, filtering, uv + ${offset} / uv_scale, level).rgb`);
      [x, y] = [-y, x];
    }
    return `(${taps.join(" + ")}) * (1.0 + taper * ${weight.toFixed(1)})`;
  });
  const kernel = /let outer = material_row[\s\S]+?let blurred = \(outer \+ 3.0 \* inner\) \* 0.125;/;
  assert.match(source, kernel);
  return source.replace("@fragment fn fragment", `fn reflect_edge(delta:vec2f, low:vec2f, high:vec2f) -> vec2f {
    return clamp(2.0 * clamp(delta,-low,high) - delta, -low,high);
}
@fragment fn fragment`).replace(kernel, `
      let u = material.frost / material.scale;
      let tail = vec2f(material.scale * min(1.7*u,10.10 + 0.420 * (u-8.0)));
      let high = max(vec2f(0.0),material.half_size - screen + 0.75 * material.frost);
      let low = max(vec2f(0.0),material.half_size + screen + 0.75 * material.frost);
      let taper = clamp(0.350 + 0.080 * (8.0-u), -0.45, 0.9);
      let blurred = (${groups.join(" + ")}) * (1.0/${4 * points.length}.0);`);
}

export function finish(source, name) {
  const dark = name === "eight" ? "[.70,.72,.78,.81,.87]" : "[.70,.72,.75,.78,.85]";
  // Fit the new transmitted light with the five existing thicknesses.
  for (const [from, to] of [
    ["(dark ? darkRows : lightRows)[index][3] * tintScale",
     `(dark ? ${dark} : [.67,.72,.76,.80,.90])[index] * tintScale`],
    ["[86, 77, 69, 60, 54]", name !== "stratified" ? "[74,64,58,48,43]" : "[78,68,58,48,43]"],
    ["[180, 193, 205, 215, 222]", "[185,199,212,224,228]"]
  ]) {
    assert.ok(source.includes(from), from);
    source = source.replace(from, to);
  }
  return source;
}
