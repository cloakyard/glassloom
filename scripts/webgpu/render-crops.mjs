// Render the unlabelled chart for compare.py. The optically active rail
// is part of the input, so the shader sees the local fill at the rim.
import {readFile, writeFile} from "node:fs/promises";
import {chart, heldLens, withRenderer} from "./offscreen.mjs";

function rail(name, size, scale, dark, center, midpoint) {
  const [width, height] = size;
  const pixels = chart(width, height, scale, dark);
  const gray = dark ? [197,197,214] : [32,32,48];
  const wash = dark ? [255,255,255] : [0,0,0];
  for (let y = 0; y < height; ++y) {
    const v = (y + .5) / scale - midpoint;
    if (Math.abs(v) > 17) continue;
    for (let x = 0; x < width; ++x) {
      const u = (x + .5) / scale;
      const index = 4 * (y * width + x);
      function capsule(left, right, radius, color, opacity) {
        const distance = Math.hypot(Math.max(left + radius - u, 0, u - right + radius), v) - radius;
        const alpha = opacity * Math.max(0, Math.min(1, .5 - distance * scale));
        for (let i = 0; i < 3; ++i) {
          pixels[index+i] = Math.round(pixels[index+i] * (1-alpha) + color[i] * alpha);
        }
      }
      if (name === "slider") {
        capsule(34, 286, 3, [128,128,128], 1/3);
        capsule(34, center, 3, [0,143,254], 1);
      } else if (name === "switch") {
        capsule(129.5, 192.5, 14, gray, (dark ? 92 : 64)/255);
      } else {
        capsule(34, 286, 16, wash, (dark ? 22 : 13)/255);
      }
    }
  }
  return pixels;
}

const scenes = JSON.parse(await readFile("scenes.json", "utf8"));
await withRenderer(async render => {
  for (const [i, scene] of scenes.entries()) {
    const {name, scale, dark, center, midpoint} = scene;
    const size = [320 * scale, 78 * scale];
    const lens = heldLens(name, scale, dark, center, midpoint);
    const pixels = rail(name, size, scale, dark, center, midpoint);
    await writeFile(i + ".rgba", await render(lens, size, pixels));
    scene.width = lens.width;
    scene.height = lens.height;
  }
}, process.argv[2]);
await writeFile("scenes.json", JSON.stringify(scenes));
