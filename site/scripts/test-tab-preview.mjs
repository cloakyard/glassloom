import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";
import {chromium,firefox,webkit} from "playwright";

assert.equal(process.argv.length,3,"Use test-tab-preview.mjs VIEWER.html");
const url=pathToFileURL(process.argv[2]).href;
for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage();
    const requests=[];
    page.on("request",request=>{if (request.url()!==url) requests.push(request.url());});
    await page.goto(url);
    const labels={selected:"Search",press:"Guide",drag:"Saved",cancel:"Search",mouse:"Route",outside:"Search"};
    for (const width of [320,1120]) {
      await page.setViewportSize({width,height:900});
      for (const api of ["WebGL 2","solid","WebGPU"]) for (const theme of ["light","dark"]) {
        await page.selectOption("#api",api);
        await page.selectOption("#theme",theme);
        for (const [step,expected] of Object.entries(labels)) {
          await page.selectOption("#step",step);
          const result=await page.evaluate(async()=>{
            const images=[...document.querySelectorAll("figure img")];
            await Promise.all(images.map(image=>image.decode()));
            return {labels:[...document.querySelectorAll("figcaption b")].map(node=>node.textContent),
              valid:images.every(image=>image.naturalWidth===850 && image.naturalHeight===210),
              fits:document.documentElement.scrollWidth<=innerWidth};
          });
          assert.deepEqual(result,{labels:["Search",expected],valid:true,fits:true},[width,api,theme,step].join("/"));
        }
      }
    }
    // Native selects size themselves from the longest option, including
    // unselected ones. Exercise wider metrics even on compact system fonts.
    await page.setViewportSize({width:320,height:900});
    await page.selectOption("#step","selected");
    const bounds=await page.evaluate(()=>{
      const nav=document.querySelector("nav"),step=document.querySelector("#step");
      function measure() {
        return {available:nav.clientWidth,needed:nav.scrollWidth,page:document.documentElement.scrollWidth};
      }
      const normal=measure();
      step.style.font="24px monospace";
      return [normal,measure()];
    });
    for (const sizes of bounds) {
      assert(sizes.needed<=sizes.available && sizes.page<=320,engine.name()+" gesture picker "+JSON.stringify(sizes));
    }
    assert.deepEqual(await page.pageErrors(),[]);
    assert.deepEqual(requests,[]);
    console.log(engine.name(),browser.version(),"verified 36 comparisons at 320 and 1120 px offline");
  } finally {await browser.close();}
}
