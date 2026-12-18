// Render the media controls through the same WGSL and grouping code as the Web port.
// Bundle in memory so the renderer only needs access to the two files it uses.
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
import { build } from "esbuild";
import { chromium } from "playwright";

const directory = process.argv[2];
if (!directory) throw Error("Pass a directory for intermediate frames");
const root = new URL("../../", import.meta.url);
const shader = await readFile(new URL("shaders/glass.wgsl", root), "utf8");
const bundle = await build({
  entryPoints: [fileURLToPath(new URL("ports/web/glass.mjs", root))],
  bundle: true, write: false, globalName: "glassloom", format: "iife",
});

async function prepare(shader) {
  const width = 1440, height = 810;
  function canvas() {
    return Object.assign(document.createElement("canvas"), {width, height});
  }
  const art = canvas(), output = canvas(), shot = canvas();
  const ctx = art.getContext("2d"), ink = shot.getContext("2d");
  const renderer = await glassloom.createGlassRenderer(output, shader);
  if (!renderer) throw Error("A WebGPU adapter is required for the film");

  // Offset nested curves put high-frequency detail across the moving joins.
  function silk(t) {
    const base = ctx.createLinearGradient(0, 0, width, height);
    ["#080924", "#242069", "#241035"].forEach((c, i) => base.addColorStop(i / 2, c));
    ctx.fillStyle = base;
    ctx.fillRect(0, 0, width, height);
    function band(y, depth, offset, colors, stripes) {
      const stops = ctx.createLinearGradient(0, y, 0, y + depth);
      colors.forEach((c, i) => stops.addColorStop(i / (colors.length - 1), c));
      ctx.save();
      ctx.translate(offset, 0);
      function curve(v) {
        ctx.beginPath();
        ctx.moveTo(-950, y + v + 330);
        ctx.bezierCurveTo(175, y + v + 410, 600 + v * .52, y + v - 30, 910 + v * .38, y + v - 135);
        ctx.bezierCurveTo(1280 + v * .12, y + v - 260, 1360, y + v + 155, 2300, y + v - 360);
      }
      curve(0);
      ctx.lineTo(2300, 1200);
      ctx.lineTo(-950, 1200);
      ctx.fillStyle = stops;
      ctx.fill();
      for (let i = 0; i < stripes; i++) {
        curve(i * 4.5 + .65 * i * i);
        ctx.lineWidth = i === 0 ? 2 : 1.1;
        ctx.strokeStyle = 'rgba(255,245,255,' + (.68 * Math.exp(-i / 7)) + ')';
        ctx.stroke();
      }
      ctx.restore();
    }
    band(143, 410, -145 + t * 120, ["#4563fa", "#6242fc", "#fb51a5", "#ffb172"], 13);
    band(294, 328, 25 - t * 260, ["#ff896a", "#ff336a", "#cd2387", "#3720a6"], 9);
    band(430, 356, 155 - t * 425, ["#a1dcff", "#3873ff", "#3521c3", "#100f46"], 16);
    band(575, 240, 195 - t * 80, ["#312797", "#0d0b36", "#09091c"], 4);
  }

  function symbol(x, y, dir, size, pause) {
    ink.save();
    ink.translate(x, y);
    ink.scale((dir || 1) * size, size);
    ink.fillStyle = ink.strokeStyle = "white";
    ink.lineJoin = "round";
    ink.lineWidth = .27;
    ink.shadowBlur = 10;
    ink.shadowColor = "#17064050";
    if (pause) {
      for (const left of [-.71, .2]) {
        ink.beginPath();
        ink.roundRect(left, -.93, .51, 1.86, .13);
        ink.fill();
      }
    } else {
      for (const dx of dir ? [-.82, 0] : [-.57]) {
        ink.beginPath();
        ink.moveTo(dx, -.91);
        ink.lineTo(dx + (dir ? 1.05 : 1.5), 0);
        ink.lineTo(dx, .91);
        ink.closePath();
        ink.stroke();
        ink.fill();
      }
    }
    ink.restore();
  }

  const ease = t => .5 - .5 * Math.cos(Math.PI * Math.min(1, Math.max(0, t)));
  window.plate = (frame) => {
    const t = frame / 120;
    silk(t);
    const gap = 52 - 48 * ease((t - .04) / .39) + 44 * ease((t - .75) / .25);
    const press = ease((t - .47) / .05) - ease((t - .52) / .07);
    const scale = 4.6 - 1.3 * ease(t * 2.4);
    const d = 78, step = d + gap, y = height / 2 + 12;
    const lensWidth = d + 2 * step;
    renderer.draw(art, {
      x: width / scale / 2 - lensWidth / 2, y: y / scale - d / 2,
      width: lensWidth, height: d, scale, strength: .13,
      group: {members: 3, spacing: 40},
    });
    ink.drawImage(output, 0, 0);
    for (const dir of [-1, 0, 1]) {
      const size = dir ? 10 : 14 * (1 - .2 * press);
      symbol(width / 2 + step * scale * dir, y, dir, size * scale, !dir && t >= .52);
    }
    return shot.toDataURL("image/jpeg", .98).split(",")[1];
  };
}

await mkdir(directory, {recursive: true});
const browser = await chromium.launch({args: [
  "--enable-unsafe-webgpu", "--use-angle=swiftshader", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
]});
try {
  const page = await browser.newPage();
  await page.route("http://localhost/", route => route.fulfill({contentType: "text/html", body: "<!doctype html>"}));
  await page.goto("http://localhost/");
  await page.addScriptTag({content: bundle.outputFiles[0].text});
  await page.evaluate(prepare, shader);
  const frames = process.argv.length > 3 ? process.argv.slice(3).map(Number) : Array.from({length: 121}, (_, i) => i);
  for (const frame of frames) {
    const jpeg = await page.evaluate(frame => window.plate(frame), frame);
    await writeFile(join(directory, frame + ".jpg"), Buffer.from(jpeg, "base64"));
  }
} finally {
  await browser.close();
}
