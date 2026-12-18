import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdir,mkdtemp,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const url = new URL("/showcase/shapes/",process.env.SITE_URL || "http://localhost:4321");
const grader = fileURLToPath(new URL("../../scripts/verify-web-shapes.py",import.meta.url));

async function capture(page, mode, prefix) {
  if (mode === "opaque") await page.addInitScript(disableGlassAPIs);
  if (mode === "webgl") await page.addInitScript(() => {
    Object.defineProperty(navigator,"gpu",{value:{requestAdapter:async () => null}});
  });
  await page.goto(url.href);
  const expected = {webgpu:"WebGPU · Shared",webgl:"WebGL 2 · Shared",opaque:"Opaque · WebGPU unavailable"};
  await page.waitForFunction(text => document.querySelector("#renderer").textContent.startsWith(text),expected[mode]);
  await page.evaluate(() => document.fonts.ready);
  const swatch = page.locator("#swatch");
  // Align the reference crop to device pixels independently of header font metrics.
  await swatch.evaluate(el => {
    const {x,y} = el.getBoundingClientRect();
    el.style.left = Math.round(x)-x+"px";
    el.style.top = Math.round(y)-y+"px";
  });
  async function shot(state, full = false) {
    await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
    assert((await page.locator("#renderer").innerText()).startsWith(expected[mode]));
    await swatch.screenshot({path:(full ? join(prefix,state) : prefix+"-"+state)+".png"});
  }
  for (const [state,label] of [["wide","Wide"],["tall","Tall"],["restored","Wide"],["compact","Compact"]]) {
    const button = page.getByRole("button",{name:label});
    await button.click();
    assert.equal(await button.getAttribute("aria-pressed"),"true");
    await shot(state);
  }
  if (mode === "opaque") {
    assert(await page.locator("#circular").isDisabled());
    await page.getByRole("button",{name:"All nine"}).click();
    assert.equal(await swatch.locator(".sample:visible").count(),9);
    await page.getByRole("button",{name:"Tall"}).click();
    assert.equal(await swatch.locator(".sample:visible").count(),0);
    return;
  }
  await page.locator("#split").check();
  const slider = page.locator("#shift");
  await mkdir(prefix);
  for (const full of [false,true]) {
    if (full) await page.getByRole("button",{name:"All nine"}).click();
    for (const effect of ["shift","control"]) {
      await page.locator("#circular").setChecked(effect === "control");
      for (let step=0;step<6;step++) {
        if (!step || step === 5) await slider.press("Home");
        else for (let i=0;i<4;i++) await slider.press("ArrowRight");
        assert.equal(Number(await slider.inputValue()),[-40,-20,0,20,40,-40][step]);
        await shot(effect+"-"+step,full);
      }
    }
  }
  // Compare one parameter at a time against the same frame, across all
  // nine lenses. Reset must reproduce the original continuous image.
  await page.locator("#circular").uncheck();
  await slider.press("Home");
  for (let i=0;i<8;i++) await slider.press("ArrowRight");
  await page.locator("#tuning summary").click();
  for (const name of ["rim","highlight","halo"]) {
    const dial = page.locator("#"+name);
    for (const [key,value] of [["Home","50"],["End","150"]]) {
      await dial.press(key);
      assert.equal(await dial.inputValue(),value);
      await shot(name+"-"+value,true);
    }
    await page.locator("#restore").click();
    assert.equal(await dial.inputValue(),"100");
  }
  await shot("reset",true);
  await page.locator("#tuning summary").click();
  await slider.press("Home");
  await page.getByRole("button",{name:"Compact"}).click();
  await page.locator("#circular").uncheck();
  await shot("return");
  await page.locator("#opaque").check();
  await page.waitForFunction(() => document.querySelector("#renderer").textContent === "Opaque");
  assert(await page.locator("#swatch canvas").last().isHidden());
}

export async function checkShapes(browser, accelerated) {
  const errors = [], folder = await mkdtemp(join(tmpdir(),"glassloom-shapes-"));
  try {
    for (const mode of accelerated ? ["webgpu","webgl","opaque"] : ["opaque"]) {
      for (const colorScheme of ["light","dark"]) for (const deviceScaleFactor of [1,2]) {
        const page = await browser.newPage({viewport:{width:1060,height:1060},deviceScaleFactor,colorScheme});
        page.setDefaultTimeout(10000);
        page.on("pageerror",error => errors.push(error.message));
        try {
          await capture(page,mode,join(folder,[mode,colorScheme,deviceScaleFactor].join("-")));
        } finally { await page.close(); }
      }
      console.log(browser.browserType().name(),mode,"shape captures complete");
    }
    assert.deepEqual(errors,[]);
    const scores = JSON.parse(execFileSync(process.env.PYTHON || "python3",["-B",grader,folder]));
    assert.equal(Object.keys(scores).length,accelerated ? 12 : 4);
    return {version:browser.version(),scores};
  } finally { await rm(folder,{recursive:true,force:true}); }
}
