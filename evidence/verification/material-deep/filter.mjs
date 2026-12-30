// Browser-only follow-up to the eight-tap trial. Keep its kernel and vary
// prefiltering by the logical blur radius, independent of the control.
import assert from "node:assert/strict";
import * as eight from "../material-stratified/filter.mjs";

export function filter(source, name) {
  assert.equal(name, "deep");
  const shader = eight.filter(source, "eight");
  const level = /let level = mix\(lod,.*?;/;
  assert.match(shader, level);
  return shader.replace(level, `let radius = material.frost / material.scale;
      let level = mix(lod, ceil(lod), 0.99)
        + 0.35 * smoothstep(6.5, 7.0, radius)
        + 0.65 * smoothstep(11.0, 14.5, radius);`);
}

export function finish(source, name) {
  assert.equal(name, "deep");
  const material = eight.finish(source, "eight");
  assert.ok(material.includes("[.70,.72,.78,.81,.87]"));
  return material.replace("[.70,.72,.78,.81,.87]", "[.715,.72,.78,.81,.89]");
}

export function planner(source) {
  // One additional trilinear neighbour starting above 6.5 pt. The largest
  // default blur is 27 texels at 2x, so this experiment needs up to mip 6.
  assert.ok(source.includes("return span <= 1 ?"));
  assert.ok(source.includes("const limit = Math.min(4,"));
  return source.replace("return span <= 1 ?", `if (!p[15] && span > 6.5 * p[5]) {
    return Math.min(6, 1 + Math.ceil(Math.log2(Math.max(span, 1))));
  }
  return span <= 1 ?`).replace("const limit = Math.min(4,", "const limit = Math.min(6,");
}
