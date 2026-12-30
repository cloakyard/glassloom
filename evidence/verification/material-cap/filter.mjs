// Experiment only. Keep the existing eight taps and shipping finish.
// Stop both stages at the highest mip needed for a 16 pt footprint.
import assert from "node:assert/strict";
import * as deep from "../material-deep/filter.mjs";

export function filter(source,name) {
  assert(["cap","center"].includes(name));
  const shader=deep.filter(source,"deep");
  const marker="let level = mix(lod, ceil(lod), 0.99)";
  assert(shader.includes(marker));
  const capped=shader.replace(marker,"let prefilter_level = mix(lod, ceil(lod), 0.99)")
    .replace("let u = material.frost / material.scale;",`let level = min(prefilter_level, min(5.0, log2(16.0 * material.scale)));
      let u = material.frost / material.scale;`);
  assert(capped.includes("let level = min(prefilter_level"));
  if(name==="cap") return capped;
  // Restore a portion of the local image while keeping the same read budget.
  const pattern=/let face = mix\(glass_saturation\(blurred\),/;
  assert.match(capped,pattern);
  return capped.replace(pattern,`let local = textureSampleLevel(backdrop, filtering, uv, min(lod, log2(4.0 * material.scale))).rgb;
      let face = mix(glass_saturation(mix(blurred, local, 0.25)),`);

}

export function planner(source) {
  assert(source.includes("const limit = Math.min(4,"));
  assert(source.includes("return span <= 1 ?"));
  return source.replace("return span <= 1 ?",`if (!p[15] && span > 6.5 * p[5]) {
    return Math.min(5, Math.ceil(Math.log2(16 * p[5])), 1 + Math.ceil(Math.log2(Math.max(span, 1))));
  }
  return span <= 1 ?`).replace("const limit = Math.min(4,", "const limit = Math.min(5,");
}
