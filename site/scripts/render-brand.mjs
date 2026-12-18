// Export both contour marks at the existing 512px master size. Their rims
// were composed separately so that the circular mark retains the bevel.
import { readFile, writeFile } from "node:fs/promises";
import { chromium } from "playwright";

const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  for (const [source, exports] of [
    ["contour-circle.png", [["glassloom-circle.webp", 512], ["glassloom.png", 64]]],
    ["contour.png", [["glassloom-rectangle.webp", 512], ["apple-touch-icon.png", 180]]],
  ]) {
    const file = await readFile(new URL("../../artwork/" + source, import.meta.url));
    const data = await page.evaluate(async ({url, exports}) => {
      const tile = new Image();
      tile.src = url;
      await tile.decode();
      const canvas = document.createElement("canvas");
      const context = canvas.getContext("2d");
      return exports.map(([name, size]) => {
        canvas.width = canvas.height = size;
        if (name === "apple-touch-icon.png") {
          context.fillStyle = "#133f49";
          context.fillRect(0, 0, size, size);
        }
        context.imageSmoothingQuality = "high";
        context.drawImage(tile, 0, 0, size, size);
        const type = name.endsWith(".webp") ? "image/webp" : "image/png";
        return canvas.toDataURL(type, 0.95).split(",")[1];
      });
    }, {url: "data:image/png;base64," + file.toString("base64"), exports});
    for (const [i, [name]] of exports.entries()) {
      await writeFile(new URL("../public/brand/" + name, import.meta.url), data[i], "base64");
    }
  }
} finally {
  await browser.close();
}
