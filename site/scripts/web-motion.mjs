// Capture real WebGPU pixels. Test flags and the page are owned by capture-web-glass.mjs.
import {readFile, writeFile} from "node:fs/promises";
import {join} from "node:path";

export async function captureMotion(page, dir) {
  await page.evaluate(() => {
    window.bitmap = (width, height) => {
      const image = document.createElement("canvas");
      image.width = width;
      image.height = height;
      return image.getContext("2d", {willReadFrequently: true});
    };
    window.symbols = bitmap(192, 88);
    symbols.fillStyle = "#fff";
    symbols.fillRect(36, 40, 16, 8);
    symbols.fillRect(140, 40, 16, 8);
    symbols.fillRect(144, 36, 8, 16);
    window.pair = (x, y, dark, shadow = 0) => ({
      x: x/2 - 48, y: y/2 - 22, width: 96, height: 44, scale: 2, dark,
      group: {members: 2, spacing: 32, shadow}, foreground: symbols.canvas,
    });
    window.capture = (source, lenses) => {
      if (window.failure) throw new Error(window.failure);
      glass.draw(source, lenses);
      return window.canvas;
    };
  });
  const scales = await page.evaluate(checkScales);
  await writeFile(join(dir, "scales.json"), JSON.stringify(scales, null, 2) + "\n");
  for (const theme of ["light", "dark"]) {
    for (const scene of ["coffee", "chelsea", "rocket", "page-" + theme]) {
      const bytes = await readFile(join(dir, scene + ".png"));
      await page.evaluate(async data => {
        window.art = new Image();
        art.src = "data:image/png;base64," + data;
        await art.decode();
      }, bytes.toString("base64"));
      for (const [name, draw] of scene === "coffee" ? [["photo", travel], ["coffee-layers", layers]]
        : scene.startsWith("page-") ? [["text", travel]] : [[scene + "-layers", layers]]) {
        const data = await page.evaluate(draw, theme === "dark");
        await writeFile(join(dir, theme + "-" + name + ".png"), Buffer.from(data, "base64"));
        console.log(theme, name, "captured");
      }
    }
  }
}

// Reload every intermediate result through a fresh full-size bitmap. This takes
// the slow path deliberately so a stale incremental mip or aliased uniform fails.
function checkScales() {
  const reports = [];
  for (const scale of [1, 1.25, 1.5, 2]) {
    const w = Math.floor(213 * scale) | 1, h = Math.floor(143 * scale) | 1;
    const input = bitmap(w, h), read = bitmap(w, h);
    const stack = [
      {x: -7.5, y: 16, width: 147, height: 44, group: {members: 3, shadow: 1, diffusion: .4}},
      {x: 53, y: 4.5, width: 44, height: 96, group: {vertical: true}, clip: {x: 68, y: 11, width: 25, height: 77}},
      {x: 71.25, y: 44, width: 130, height: 68, continuous: true, radius: 19, strength: .73},
      {x: 106, y: 43, width: 96, height: 44, group: {}, foreground: symbols.canvas},
    ].map(lens => ({...lens, scale}));
    const pixels = () => read.getImageData(0, 0, w, h).data;
    const frames = [];
    for (const shift of [0, 13, 0]) {
      for (let x = 0; x < w; x++) {
        input.fillStyle = ((x + shift) % 37 < 18) ? "#254080" : "#eb9742";
        input.fillRect(x, 0, 1, h);
      }
      const source = input.canvas, bare = input.getImageData(0, 0, w, h).data;
      read.drawImage(capture(source, []), 0, 0);
      if (!pixels().every((v, i) => v === bare[i])) throw new Error("Empty stack changed source");
      read.drawImage(capture(source, stack[1]), 0, 0);
      const clip = stack[1].clip;
      let changed = 0;
      pixels().forEach((v, i) => {
        if (v === bare[i]) return;
        const x = (i >> 2) % w, y = Math.floor(i/4/w);
        if (x < Math.round(clip.x*scale) || x >= Math.round((clip.x + clip.width)*scale) ||
            y < Math.round(clip.y*scale) || y >= Math.round((clip.y + clip.height)*scale)) {
          throw new Error("A clipped surface wrote outside its clip");
        }
        changed++;
      });
      if (!changed) throw new Error("Missing clipped pixels");
      read.drawImage(capture(source, stack), 0, 0);
      const live = pixels();
      frames.push(live);
      let current = source;
      for (const lens of stack) {
        read.drawImage(capture(current, lens), 0, 0);
        current = read.canvas;
      }
      const mismatch = pixels().findIndex((v, i) => live[i] !== v);
      if (mismatch !== -1) throw new Error("Full redraw mismatch at " + scale + "× byte " + mismatch);
    }
    if (!frames[0].every((v, i) => frames[2][i] === v)) throw new Error("Return path retained stale pixels");
    if (frames[0].every((v, i) => frames[1][i] === v)) throw new Error("Frozen backdrop");
    reports.push({scale, width: w, height: h, layers: stack.length, matchedFullRedraws: frames.length});
  }
  return reports;
}

// Align the crop to 16 pixels to keep all five texture levels in phase with the 640 px panel.
function travel(dark) {
  const input = bitmap(384, 192), output = bitmap(320, 128 * 129);
  for (let i = 0; i <= 128; i++) {
    const offset = Math.min(i, 128 - i);
    input.drawImage(art, -108, -40 - 2 * offset);
    output.drawImage(capture(input.canvas, pair(192, 96, dark)), 32, 32, 320, 128, 0, i * 128, 320, 128);
  }
  return output.canvas.toDataURL().split(",")[1];
}

function layers(dark) {
  const input = bitmap(480, 256), output = bitmap(1600, 6 * 168);
  output.fillStyle = "#33cc99";
  for (let i = 0; i < 6; i++) {
    const shadow = Number(i >= 3), offset = (i % 3) * 32;
    // Match the native black backing wherever a short photograph ends.
    input.fillRect(0, 0, 480, 256);
    input.drawImage(art, 2*Math.floor(160-art.width/4)-80, 2*Math.floor(232-art.height/4)-272-2*offset);
    const a = pair(168, 112, dark, shadow), b = pair(312, 144, dark, shadow);
    [a, b, [a,b], [b,a]].forEach((view, j) => {
      output.drawImage(capture(input.canvas, view), 40, 44, 400, 168, j*400, i*168, 400, 168);
      // The final opaque sibling sits above the two surfaces.
      output.fillRect(j*400 + 196, i*168 + 80, 8, 8);
    });
  }
  return output.canvas.toDataURL().split(",")[1];
}
