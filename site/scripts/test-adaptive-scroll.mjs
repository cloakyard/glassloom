// Watch the actual offline example as the photo boundaries pass behind it.
import assert from "node:assert/strict";
import {chromium, firefox, webkit} from "playwright";

const file = new URL("../../target/Adaptive Glass.html",import.meta.url);
const engines = process.argv.includes("--chromium-only") ? [chromium] : [chromium,webkit,firefox];
for (const engine of engines) {
  const browser = await engine.launch();
  try {
    const viewport = engine===webkit ? {width:390,height:844} : {width:1180,height:760};
    const page = await browser.newPage({offline:true,viewport,reducedMotion:"no-preference"});
    page.setDefaultTimeout(10000);
    const errors = [];
    page.on("pageerror",error => errors.push(error.message));
    await page.goto(file.href+"?renderer=webgl");
    await page.locator('#hud[data-gl-tone="dark"]').waitFor();
    assert.equal(await page.locator("body").getAttribute("data-renderer"),"WebGL 2");

    // Observe the ink of the HUD every frame. The lower picker can see the
    // next scene earlier, so compare different controls only at rest.
    await page.evaluate(() => {
      const hud = document.querySelector("#hud");
      const label = document.querySelector("#tone");
      const icon = hud.querySelector("svg");
      const trace = window.trace = {tones:[],errors:[]};
      function sample() {
        const tone = hud.dataset.glTone;
        if (!tone) return;
        const light = tone==="light";
        const ink = light ? "rgb(0, 0, 0)" : "rgb(255, 255, 255)";
        if (trace.tones.at(-1)!==tone) trace.tones.push(tone);
        if (label.textContent!==(light ? "Light glass" : "Dark glass") ||
            getComputedStyle(label).color!==ink || getComputedStyle(icon).stroke!==ink ||
            (getComputedStyle(icon.querySelector(".sun")).display==="none")===light) {
          trace.errors.push([tone,label.textContent,getComputedStyle(label).color,getComputedStyle(icon).stroke]);
        }
        trace.frame = requestAnimationFrame(sample);
      }
      sample();
    });
    const arrow = page.locator("#next");
    async function advance(index) {
      await arrow.click();
      await page.waitForFunction(i => {
        const tone = i%2 ? "light" : "dark";
        return Math.abs(scrollY-i*innerHeight)<2 && ["#hud","#picker","#next > span"].every(
          selector => document.querySelector(selector).dataset.glTone===tone);
      },index);
    }
    for (const index of [1,2,3]) await advance(index);
    const trace = await page.evaluate(() => {
      cancelAnimationFrame(window.trace.frame);
      return window.trace;
    });
    assert.deepEqual(trace.tones,["dark","light","dark","light"]);
    assert.deepEqual(trace.errors,[]);

    const toggle = page.getByRole("switch",{name:"Adaptive glass"});
    await toggle.click();
    await page.getByText("Fixed dark glass").waitFor();
    assert.equal(await page.locator("[data-gl-tone]").count(),0);
    await toggle.click();
    await page.getByText("Light glass").waitFor();
    await page.emulateMedia({reducedMotion:"reduce"});
    for (const name of ["Frosted","Clear","Regular"]) {
      const choice = page.getByRole("radio",{name,exact:true});
      await choice.click();
      assert(await choice.isChecked());
    }
    await advance(0);
    assert.deepEqual(errors,[]);
    console.log(engine.name(),browser.version(),"offline adaptive glass passed",trace.tones.join(" → "));
  } finally {
    await browser.close();
  }
}
