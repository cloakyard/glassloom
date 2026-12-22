// The same self-contained diagnostic is served over HTTPS and copied to
// Downloads. Keep the shaders and packed uniforms tied to the actual build.
import {createHash} from "node:crypto";
import {downsample, lensParameters} from "./glass.mjs";
import {glassFragment, sourceHash} from "./glass-glsl.mjs";
import {vertex} from "./webgl.mjs";

export function buildGPUCheck(template, shader, license) {
  if (createHash("sha256").update(shader).digest("hex") !== sourceHash) {
    throw new Error("WebGL shader is stale. Run python3 scripts/webgl-shader.py");
  }
  const materials = [0, .5].map(strength =>
    [...lensParameters({x:8, y:4, width:48, height:24, radius:12, strength})]);
  const pack = value => JSON.stringify(value).replaceAll("<", "\\u003c");
  return template.replace("null /* GLASS_SHADER */", () => pack(shader))
    .replace("null /* GLASS_PROBE */", () => pack({vertex, fragment:glassFragment(), downsample, materials}))
    .replace("<!-- LICENSE -->", () => "<!--\n" + license + "\n-->");
}
