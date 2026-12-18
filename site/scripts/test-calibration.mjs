// Use the rendered release site. Exercise both shader paths on the same
// software GPU and verify a user can take the edits back out of the browser.
import assert from "node:assert/strict";
import {readFile,writeFile} from "node:fs/promises";
import {chromium} from "playwright";
import {GlassProfiles} from "../../ports/web/profiles.mjs";

const pageURL = new URL("/showcase/calibration/",process.env.SITE_URL || "http://127.0.0.1:4321");
const evidence = new URL("../../evidence/web/calibration.json",import.meta.url);

async function replay(backend) {
  const gpu = backend === "WebGPU";
  const args = gpu ? ["--enable-unsafe-webgpu","--use-angle=swiftshader","--enable-features=Vulkan","--use-vulkan=swiftshader"]
    : ["--use-angle=swiftshader","--enable-unsafe-swiftshader"];
  const browser = await chromium.launch({args});
  try {
    const page = await browser.newPage({viewport:{width:375,height:820},deviceScaleFactor:1.25,hasTouch:true});
    const errors = [];
    page.on("pageerror",error => errors.push(error.message));
    if (!gpu) await page.addInitScript(() => Object.defineProperty(navigator,"gpu",{value:{requestAdapter:async () => null}}));
    await page.goto(pageURL.href);
    const ready = () => page.waitForFunction(name => document.querySelector("#renderer").textContent === name,backend);
    await ready();
    const adapter = await page.evaluate(async gpu => {
      if (gpu) return (await navigator.gpu.requestAdapter()).info.architecture;
      const ctx = document.querySelector("#lens").getContext("webgl2");
      return ctx.getParameter(ctx.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL);
    },gpu);
    assert.match(adapter,/swiftshader/i);
    const select = (id,value) => page.locator("#"+id).selectOption(value);
    const frames = {};
    for (const theme of ["light","dark"]) {
      await select("appearance",theme);
      for (const state of ["active","inactive"]) {
        await select("activity",state);
        for (const scene of state === "active" ? ["chart","steps"] : ["steps"]) {
          if (state === "active") await select("scene",scene);
          for (const preset of ["clear","regular","frosted"]) {
            await select("preset",preset);
            await ready();
            const name = [theme,state,scene,preset].join("-");
            const [interior,rim] = await page.evaluate(() => ["interior","rim-error"].map(id => Number(document.getElementById(id).textContent)));
            assert(interior > 0 && interior < 64 && rim > 0 && rim < 64,name);
            frames[name] = {interior,rim};
          }
        }
      }
    }
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await select("activity","active");
    await select("scene","chart");
    await select("preset","regular");
    await ready();
    const score = () => page.locator("#interior").innerText();
    const before = await score();
    assert.equal(+before,frames["dark-active-chart-regular"].interior);
    await page.locator("#difference").check();
    await page.waitForFunction(() => document.querySelector("#label").hidden);
    assert.equal(await score(),before);
    // Difference pixels are clamped at 255. Neither the text nor the
    // surrounding backdrop belongs to the optical comparison.
    assert.deepEqual(await page.evaluate(() => {
      const ctx = document.querySelector("#live").getContext("2d");
      return [[272,96],[0,0],[100,96]].map(([x,y]) => ctx.getImageData(x,y,1,1).data[3]);
    }),[0,0,255]);
    await page.locator("#difference").uncheck();
    await page.locator("#brightness").fill("-32");
    await page.waitForFunction(n => Number(document.querySelector("#interior").textContent) > n+5,+before);
    await select("appearance","light");
    await ready();
    assert.equal(await page.locator("#brightness").inputValue(),"0");
    assert.equal(+await score(),frames["light-active-chart-regular"].interior);
    const download = page.waitForEvent("download");
    await page.locator("#save").click();
    const file = await download;
    assert.equal(file.suggestedFilename(),"glassloom.calibration");
    const bytes = await readFile(await file.path());
    const saved = GlassProfiles.parse(bytes.toString());
    assert.equal(saved.forAppearance(true).brightness,-32);
    assert.equal(saved.forAppearance(false).brightness,0);
    await select("appearance","dark");
    await page.locator("#reset").tap();
    await page.waitForFunction(value => document.querySelector("#interior").textContent === value,before);
    const load = buffer => page.locator("#file").setInputFiles({name:"edits.calibration",mimeType:"text/plain",buffer});
    await load(bytes);
    await page.getByText("Loaded both profiles",{exact:false}).waitFor();
    assert.equal(await page.locator("#brightness").inputValue(),"-32");
    await load(Buffer.from("glassloom-calibration-v2\ndark.brightness=4\nlight.frost.scale=8\n"));
    await page.getByText("Profiles unchanged.",{exact:false}).waitFor();
    assert.equal(await page.locator("#brightness").inputValue(),"-32");
    for (const media of [{contrast:"more"},{contrast:"no-preference",forcedColors:"active"}]) {
      await page.emulateMedia(media);
      await page.waitForFunction(() => document.querySelector("#interior").textContent === "—");
      assert(await page.locator("#difference").isDisabled());
    }
    await page.waitForFunction(() => document.querySelector("#renderer").textContent === "Opaque");
    assert.deepEqual(errors,[]);
    console.log(backend, browser.version(), Object.keys(frames).length, "capsules, difference mask, profile edits and display overrides passed");
    return {chromium:browser.version(),adapter,frames};
  } finally { await browser.close(); }
}

const report = {WebGPU:await replay("WebGPU"),WebGL2:await replay("WebGL 2")};
for (const [name,frame] of Object.entries(report.WebGPU.frames)) {
  for (const region of ["interior","rim"]) {
    assert(Math.abs(frame[region]-report.WebGL2.frames[name][region]) < 1,name+" "+region);
  }
}
if (process.argv.includes("--write")) await writeFile(evidence,JSON.stringify(report,null,2)+"\n");
else {
  const baseline = JSON.parse(await readFile(evidence));
  for (const [backend,{frames}] of Object.entries(report)) {
    for (const [name,frame] of Object.entries(frames)) {
      for (const region of ["interior","rim"]) {
        assert(frame[region] <= baseline[backend].frames[name][region]+1,[backend,name,region].join(" "));
      }
    }
  }
}
