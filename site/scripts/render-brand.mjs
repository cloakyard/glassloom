// Use the lighting and masks exported from Icon Composer at their native size.
// In particular, the home-screen icon must remain square all the way to the edge.
import assert from "node:assert/strict";
import { readFile, writeFile } from "node:fs/promises";
import sharp from "sharp";
import { darkIcons, icons } from "./brand.mjs";

const exports = [
  ["circle", "glassloom-circle.webp", 512],
  ["square", "glassloom-rectangle.webp", 512],
  ...Object.entries(icons).map(([size, name]) => [size === "180" ? "tile" : "circle", name, Number(size)]),
  ...Object.entries(darkIcons).map(([size, name]) => ["circle-dark", name, Number(size)]),
];
const masters = new Map();
for (const shape of ["circle", "circle-dark", "square", "tile"]) {
  const name = `Glassloom-${shape}.png`;
  const image = sharp(await readFile(new URL(`../../artwork/${name}`, import.meta.url)));
  const { format, width, height } = await image.metadata();
  assert.deepEqual([format, width, height], ["png", 1024, 1024], name);
  assert.equal((await image.stats()).isOpaque, shape === "tile", `Unexpected mask in ${name}`);
  masters.set(shape, image);
}

for (const [shape, name, size] of exports) {
  const image = masters.get(shape).clone().resize(size, size);
  if (shape === "tile") image.removeAlpha();
  const bytes = await (name.endsWith(".webp")
    ? image.webp({ quality: 92, effort: 5 })
    : image.png({ compressionLevel: 9, adaptiveFiltering: true })).toBuffer();
  await writeFile(new URL(`../public/brand/${name}`, import.meta.url), bytes);
}
