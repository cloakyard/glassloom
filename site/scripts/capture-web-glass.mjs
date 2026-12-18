// Driven by scripts/verify-web-glass.py with the native fixture geometry.
import { chromium } from "playwright";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";

const dir = process.argv[2];
const motion = process.argv.includes("--motion");
const webgl = process.argv.includes("--webgl");
const profile = process.argv.indexOf("--calibration");
const calibration = profile < 0 ? null : await readFile(process.argv[profile + 1], "utf8");
const inputs = motion ? [] : JSON.parse(await readFile(join(dir, "inputs.json")));
const browser = await chromium.launch({args: webgl ? ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] : [
  "--enable-unsafe-webgpu", "--use-angle=swiftshader", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
]});
try {
  const page = await browser.newPage();
  page.on("console", msg => console.warn(msg.text().slice(0, 450)));
  const modules = new Map();
  for (const name of ["glass", "profiles", "parameters", "material", "webgl", "glass-glsl"]) {
    modules.set("/" + name + ".mjs", await readFile(new URL("../../ports/web/" + name + ".mjs", import.meta.url)));
  }
  const shader = await readFile(new URL("../../shaders/glass.wgsl", import.meta.url), "utf8");
  await page.route("http://localhost/**", route => {
    const body = modules.get(new URL(route.request().url()).pathname);
    return route.fulfill(body ? {contentType: "text/javascript", body}
      : {contentType: "text/html", body: "<canvas></canvas>"});
  });
  await page.goto("http://localhost/");
  const adapter = await page.evaluate(async ({code, webgl, calibration}) => {
    if (calibration !== null) {
      const {GlassProfiles} = await import("/profiles.mjs");
      window.profiles = GlassProfiles.parse(calibration);
    }
    window.canvas = document.querySelector("canvas");
    if (webgl) {
      const {openWebGLRenderer} = await import("/webgl.mjs");
      const result = await openWebGLRenderer(canvas, code);
      if (!result.renderer) throw result.error ?? new Error(result.reason);
      window.glass = result.renderer;
      const gl = canvas.getContext("webgl2");
      const info = gl.getExtension("WEBGL_debug_renderer_info");
      return {api: "WebGL 2", renderer: gl.getParameter(info?.UNMASKED_RENDERER_WEBGL ?? gl.RENDERER)};
    }
    const {createGlassRenderer} = await import("/glass.mjs");
    window.glass = await createGlassRenderer(canvas, code, e => window.failure = e.message);
    if (!glass) throw new Error("No WebGPU adapter for the optical comparison");
    const {vendor, architecture, isFallbackAdapter} = glass.adapter;
    return {vendor, architecture, isFallbackAdapter};
  }, {code: shader, webgl, calibration});
  console.log(browser.version(), adapter);
  await writeFile(join(dir, "browser.json"), JSON.stringify({chromium: browser.version(), adapter}, null, 2) + "\n");
  for (const {id, lens, crop} of inputs) {
    const image = (await readFile(join(dir, id + "-source.png"))).toString("base64");
    const result = await page.evaluate(async ({image, lens, crop}) => {
      const source = new Image();
      source.src = "data:image/png;base64," + image;
      await source.decode();
      if (window.failure) throw new Error(window.failure);
      glass.draw(source, {...lens, profiles: window.profiles});
      // Read the drawing buffer before the next presentation.
      const tile = document.createElement("canvas");
      [tile.width, tile.height] = crop.slice(2);
      tile.getContext("2d").drawImage(canvas, ...crop, 0, 0, tile.width, tile.height);
      const data = tile.toDataURL().split(",")[1];
      if (window.failure) throw new Error(window.failure);
      return data;
    }, {image, lens, crop});
    await writeFile(join(dir, id + ".png"), Buffer.from(result, "base64"));
  }
  if (motion) {
    const {captureMotion} = await import("./web-motion.mjs");
    await captureMotion(page, dir);
  }
  await page.evaluate(async () => {
    await new Promise(requestAnimationFrame);
    if (window.failure) throw new Error(window.failure);
    glass.destroy();
  });
} finally {
  await browser.close();
}
