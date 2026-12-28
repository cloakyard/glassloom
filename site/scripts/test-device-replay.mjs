import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {pathToFileURL} from "node:url";
import {chromium,firefox,webkit} from "playwright";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const [file,mode] = process.argv.slice(2);
assert(file && (!mode || mode==="--headed"),"Pass the offline replay HTML and optionally --headed");
const html = await readFile(file,"utf8");
assert.doesNotMatch(html,/<(?:script|link)\b[^>]*(?:src|href)=/i);
const engines = mode ? [chromium,webkit,firefox] : [chromium];
for (const engine of engines) {
  const browser = await engine.launch(mode ? {headless:false} : {args:[
    "--enable-unsafe-webgpu","--use-angle=swiftshader","--enable-features=Vulkan","--use-vulkan=swiftshader"]});
  try {
    for (const solid of [false,true]) {
      const page = await browser.newPage({viewport:{width:solid?320:390,height:700},deviceScaleFactor:2.625,
        colorScheme:solid?"dark":"light"});
      if (solid) await page.addInitScript(disableGlassAPIs);
      const requests = [];
      page.on("request",req=>{if (/^https?:/.test(req.url())) requests.push(req.url());});
      await page.goto(pathToFileURL(file).href);
      for (let i=0;i<2;i++) {
        await page.locator("#run").click();
        const input = page.getByRole("slider",{name:"Opaque control"});
        await page.waitForFunction(()=>!document.querySelector("#run").disabled &&
          !document.querySelector("input").disabled,null,{timeout:45000});
        await input.press("ArrowRight");
        const result = JSON.parse(await page.locator("textarea").inputValue());
        assert.deepEqual(result.opaque,{inputChanged:true,canvasHidden:true});
        assert.equal(await input.inputValue(),"51");
        assert.match(result.version,/^glassloom-[0-9a-f]{16}$/);
        for (const api of ["WebGPU","WebGL 2"]) {
          const data = result[api];
          if (solid) { assert(data.error); continue; }
          assert(!data.error,api+" "+data.error);
          assert.deepEqual(data.cases.map(c=>c.ratio),["auto",1,1.25,1.5,2,"auto"]);
          assert.equal(data.readbackMs.length,30);
          assert(data.readbackMs.every(t=>t>=0 && Number.isFinite(t)));
          assert.equal(data.resume,true);
          assert.equal(data.loss,"Restored");
          assert.equal(data.idleDraws,0);
        }
      }
      assert.deepEqual(requests,[]);
      assert.deepEqual((await page.pageErrors()).map(error=>error.message),[]);
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      console.log(engine.name(),browser.version(),solid ? "unavailable" : "both renderers","passed twice");
      await page.close();
    }
  } finally { await browser.close(); }
}
