// Run node site/scripts/test-search-disabled-exit.mjs from the repository root.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

async function run(engine,folder) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width:820,height:1180},hasTouch:true,
      isMobile:engine!==firefox,deviceScaleFactor:2});
    page.setDefaultTimeout(5000);
    await page.addInitScript(disableGlassAPIs);
    await page.route("http://localhost/**",route=>
      route.fulfill({path:join(folder,new URL(route.request().url()).pathname)}));
    await page.goto("http://localhost/explore.html");
    const search = page.locator("[aria-label=Search]");
    const input = page.locator("#coast-query");
    const stage = ()=>page.locator(".bar").getAttribute("data-gl-tab-search");
    await page.waitForSelector(".bar[data-gl-search-wide]:not([inert])");
    // WebKit can skip buttons in the tab order. Give all three engines
    // the same external text destination without changing the app layout.
    await page.evaluate(()=>{
      const next = document.createElement("input");
      next.id = "outside";
      next.style.position = "fixed";
      document.body.append(next);
    });
    for (const reducedMotion of ["reduce","no-preference"]) {
      await page.emulateMedia({reducedMotion});
      for (const mode of ["touch","keyboard"]) {
        await search.tap();
        await input.tap();
        await input.fill("Lake");
        await page.waitForFunction(()=>document.querySelector(".bar").style.getPropertyValue("--gl-search-edit")==="1");
        await input.evaluate(el=>el.setAttribute("aria-disabled","true"));
        if (mode==="touch") await page.touchscreen.tap(400,1050);
        else await page.keyboard.press("Tab");
        assert.equal(await stage(),"selected",engine.name()+" "+mode+" exit");
        await page.waitForFunction(()=>document.querySelector(".bar").style.getPropertyValue("--gl-search-edit")==="0");
        const result = await page.evaluate(()=>({
          stage:document.querySelector(".bar").dataset.glTabSearch,
          inert:document.querySelector(".tabs").inert,focus:document.activeElement.id,
        }));
        assert.equal(result.inert,false);
        if (mode==="keyboard") assert.equal(result.focus,"outside");
        assert.equal(await input.inputValue(),"Lake");
        await input.focus();
        assert.equal(await stage(),"selected");
        await page.locator("#route").tap();
        assert.equal(await stage(),"tabs");
        assert.equal(await page.locator("#route").getAttribute("aria-selected"),"true");
        await input.evaluate(el=>el.removeAttribute("aria-disabled"));
        await page.locator("#guide").tap();
        console.log(JSON.stringify({engine:engine.name(),version:browser.version(),reducedMotion,mode,...result}));
      }
    }
    assert.deepEqual(await page.pageErrors(),[]);
  } finally { await browser.close(); }
}

const supplied = process.env.GLASSLOOM_WEB_PACKAGE;
const scratch = supplied ? null : await mkdtemp(join(tmpdir(),"glassloom-search-disabled-"));
try {
  const folder = supplied ? resolve(supplied) : join(scratch,"web");
  if (!supplied) execFileSync(process.execPath,[fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url)),folder]);
  for (const engine of [chromium,firefox,webkit]) await run(engine,folder);
} finally {
  if (scratch) await rm(scratch,{recursive:true,force:true});
}
