// Free-running browser input, without timestamp normalization. Preserve timing outliers.
import assert from "node:assert/strict";
import {createRequire} from "node:module";
import {openTouch} from "../../../../site/scripts/inspect/contact.mjs";
const {chromium} = createRequire(new URL("../../../../site/scripts/inspect.mjs",import.meta.url))("playwright");
const browser = await chromium.launch({args:["--enable-unsafe-webgpu","--use-angle=swiftshader",
  "--enable-features=Vulkan","--use-vulkan=swiftshader"]});
try {
  const page = await browser.newPage({viewport:{width:900,height:720},hasTouch:true,deviceScaleFactor:2});
  await page.goto(new URL("/showcase/shapes/",process.env.SITE_URL || "http://localhost:4321").href);
  const lens = page.locator("#lens");
  await page.waitForFunction(()=>document.querySelector("#renderer").innerText.startsWith("WebGPU"));
  await page.evaluate(()=>document.fonts.ready);
  for(const opaque of [false,true,true,false,false,true,true,false]) {
    await page.locator("#opaque").evaluate((el,on)=>{if(el.checked!==on)el.click();},opaque);
    await page.waitForFunction(on=>document.querySelector("#renderer").innerText.startsWith(on?"Opaque":"WebGPU"),opaque);
    await lens.evaluate(el=>el.scrollIntoView({block:"center",behavior:"instant"}));
    await page.waitForTimeout(300);
    const box = await lens.boundingBox();
    await page.evaluate(()=>{
      const trace = window.trace = [];
      function track(t) {
        trace.push([t,scrollY]);
        if(trace===window.trace) requestAnimationFrame(track);
      }
      requestAnimationFrame(track);
    });
    const touch = await openTouch(page,lens);
    try {
      await touch.start(box.x+64,box.y+32);
      for(let i=1;i<=6;i++) await touch.move(box.x+64,box.y+32-20*i);
      await touch.lift();
      await page.waitForTimeout(700);
      const trace = await page.evaluate(()=>window.trace);
      const pointer = await touch.read();
      assert(pointer.contacts[0].matched && pointer.contacts[0].touchEnd==="touchend");
      console.log(JSON.stringify({browser:browser.version(),opaque,pointer,trace}));
    } finally { await touch.close(); }
  }
} finally { await browser.close(); }
