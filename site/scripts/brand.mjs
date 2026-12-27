import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";

export const icons = {
  16: "glassloom-16.png",
  32: "glassloom-32.png",
  36: "glassloom-36.png",
  64: "glassloom.png",
  72: "glassloom-72.png",
  108: "glassloom-108.png",
  180: "apple-touch-icon.png",
};
export const darkIcons = Object.fromEntries([16, 32, 36, 64, 72, 108].map(size =>
  [size, `glassloom-dark-${size}.png`]));

// Retain stable download paths while letting browsers refresh cached favicons.
export function iconUrls(files) {
  return Object.fromEntries(Object.entries(files).map(([size, name]) => {
    const bytes = readFileSync(new URL(`../public/brand/${name}`, import.meta.url));
    const revision = createHash("sha256").update(bytes).digest("hex").slice(0, 12);
    return [size, `/brand/${name}?v=${revision}`];
  }));
}
