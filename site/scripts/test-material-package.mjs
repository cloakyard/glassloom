// Run the chart's actual script against the extracted package, using Playwright's
// request interception so that the site markup, controls and styles are unchanged.
import assert from "node:assert/strict";
import {readFile, readdir, writeFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium, firefox, webkit} from "playwright";
import {stripTypeScriptTypes} from "node:module";
import {record} from "./test-material.mjs";
import {installAdapterProbe, launch, verifyAdapter} from "./inspect/adapter.mjs";

const [, , folder, out] = process.argv;
const apple = process.argv.includes("--apple-gpu");
assert(folder && out, "Pass an extracted Web package directory and a fresh capture directory");
const candidates = (await readdir(folder)).filter(name => /^glassloom-[0-9a-f]{16}$/.test(name));
assert.equal(candidates.length, 1);
const version = candidates[0];
const component = await readFile(new URL("../src/pages/showcase/materials.astro", import.meta.url), "utf8");
const code = component.split("<script>")[1].split("</script>")[0].replace(/import .*?;\s*/g, "");
const source = `import {mountTouchSlider, materialLayer, mountSurface as createSurface, thicknesses, loadShader} from "/${version}/index.mjs";
const shader = await loadShader();
const mountSurface = options => {
  let requested = false;
  const surface = createSurface({...options, increaseContrast: () => requested});
  globalThis.requestMaterialContrast = active => {
    requested = active;
    surface.invalidate();
  };
  return surface;
};
${code}`;
const module = stripTypeScriptTypes(source);
for (const engine of apple ? [chromium] : [chromium, firefox, webkit]) {
  const browser = engine === chromium ? await launch(apple ? "hardware" : "software") : await engine.launch();
  try {
    for (const [surface, scale] of engine === chromium ?
      [["WebGPU", 1], ["WebGPU", 2], ["WebGL 2", 1], ["WebGL 2", 2]] : [["Opaque", 1]]) {
      const output = join(out, [engine.name(), surface.toLowerCase().replace(" ", ""), scale].join("-"));
      let used = false;
      const setup = async page => {
        if (apple && surface === "WebGPU") await installAdapterProbe(page, "hardware");
        if (surface === "WebGL 2") await page.addInitScript(() => Object.defineProperty(navigator, "gpu", {value: undefined}));
        await page.route("**/_astro/materials.*.js", route => route.fulfill({contentType: "text/javascript", body: module}));
        await page.route(`**/${version}/*`, route => {
          const name = new URL(route.request().url()).pathname.split("/").at(-1);
          if (name === "material.mjs") used = true;
          return route.fulfill({path: join(folder, version, name)});
        });
      };
      let renderer;
      const inspect = async (page, canvas) => {
        if (surface === "WebGPU") {
          await canvas.evaluate(node => { node.id = "glass"; });
          renderer = await verifyAdapter(page, "hardware");
          assert.equal(renderer.vendor, "apple");
        } else {
          renderer = await canvas.evaluate(node => {
            const gl = node.getContext("webgl2");
            return gl.getParameter(gl.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL);
          });
          assert.match(renderer, /ANGLE Metal Renderer: Apple M\d/);
        }
      };
      await record(browser, surface !== "Opaque", scale, {output, setup, surface, inspect: apple && inspect});
      assert(used, "Material module must come from the package");
      const data = {version, browser: engine.name(), build: browser.version(), surface, scale, renderer};
      await writeFile(join(output, "host.json"), JSON.stringify(data, null, 2) + "\n");
      console.log(JSON.stringify(data));
    }
  } finally {
    await browser.close();
  }
}
