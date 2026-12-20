// Use one uninterrupted map for both silhouettes. The glass bevel is entirely
// inside the mask so the outside edge never cuts through a reflection.
import { readFile, writeFile } from "node:fs/promises";
import { chromium } from "playwright";

const artwork = new URL("../../artwork/", import.meta.url);
const brand = new URL("../public/brand/", import.meta.url);
const file = await readFile(new URL("contour-map.png", artwork), "base64");
const exports = [
  [artwork, "contour-circle.png", 512, "circle"],
  [artwork, "contour.png", 512, "rectangle"],
  [brand, "glassloom-circle.webp", 512, "circle"],
  [brand, "glassloom-rectangle.webp", 512, "rectangle"],
  // The OS supplies the home-screen mask.
  [brand, "apple-touch-icon.png", 180, "square"],
  [brand, "glassloom.png", 64, "circle"],
  ...[16, 32, 36, 72, 108].map(size => [brand, `glassloom-${size}.png`, size, "circle"]),
];
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  const images = await page.evaluate(async ({ file, outputs }) => {
    const map = new Image();
    map.src = "data:image/png;base64," + file;
    await map.decode();
    // The gold trail is less than half a pixel wide in a tab. Trace the
    // three visible segments, preserving the refraction at the glass edges.
    const trail = new Path2D([
      "M -4 971 C 138 857 147 851 232 817",
      "M 273 793 Q 342 753 379 723 C 409 699 450 703 499 661",
      "C 553 617 584 661 648 599 S 736 519 811 502 C 888 484 901 442 967 402",
      "M 1006 395 C 1098 337 1102 288 1176 241 L 1260 184",
    ].join(" "));
    return outputs.map(([name, size, shape]) => {
      const tile = document.createElement("canvas");
      tile.width = tile.height = Math.min(1024, size * 8);
      const ctx = tile.getContext("2d");
      // The tile is centred at (619, 624) in the original 1254 px artwork.
      // Centre on the glass so both rims land on the same subpixel grid.
      const w = 1238;
      ctx.scale(tile.width / w, tile.height / w);
      if (shape !== "square") {
        if (shape === "circle") ctx.arc(w / 2, w / 2, w / 2, 0, Math.PI * 2);
        else ctx.roundRect(0, 0, w, w, w * .225);
        ctx.clip();
      }
      ctx.translate(0, -5);
      ctx.drawImage(map, 0, 0);
      if (size <= 108) {
        // Allow for the trail straddling two pixel rows at normal zoom.
        ctx.lineWidth = w * Math.max(1.3 / size, .027);
        ctx.strokeStyle = "#ffbf05";
        ctx.stroke(trail);
      }
      const output = document.createElement("canvas");
      output.width = output.height = size;
      const target = output.getContext("2d");
      target.imageSmoothingQuality = "high";
      target.drawImage(tile, 0, 0, size, size);
      return output.toDataURL(name.endsWith(".webp") ? "image/webp" : "image/png", .95).split(",")[1];
    });
  }, { file, outputs: exports.map(([, ...spec]) => spec) });
  for (const [i, [folder, name]] of exports.entries()) {
    await writeFile(new URL(name, folder), images[i], "base64");
  }
} finally {
  await browser.close();
}
