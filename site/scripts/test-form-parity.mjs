// Check the real Web preferences and the matching SwiftUI column fixture.
import {chromium, firefox, webkit} from "playwright";
import {readFile} from "node:fs/promises";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {forms} from "./test-folders.mjs";
import {tabKey} from "./tab-key.mjs";

const [native] = JSON.parse(await readFile(new URL("../../evidence/verification/forms/swiftui.json",import.meta.url))).states;
const origin = process.env.SITE_URL || "http://127.0.0.1:4321";
const report = {os:process.platform === "darwin" ? execFileSync("sw_vers",["-buildVersion"],{encoding:"utf8"}).trim() : process.platform, engines:{}};
for (const engine of [chromium, webkit, firefox]) {
  const browser = await engine.launch();
  try {
    const run = report.engines[engine.name()] = {version:browser.version()};
    for (const colorScheme of ["light","dark"]) {
      const page = await browser.newPage({viewport:{width:1210,height:940},deviceScaleFactor:2,colorScheme});
      page.setDefaultTimeout(8000);
      const errors = [];
      page.on("pageerror", e=>errors.push(e.message));
      await page.addInitScript(()=>Object.defineProperty(navigator,"gpu",{value:undefined}));
      await page.goto(new URL("/showcase/folders/",origin).href);
      const columns = await forms(page,colorScheme);
      await page.goto(new URL("/showcase/web/",origin).href);
      const form = page.getByRole("form",{name:"Preferences"});
      await form.waitFor();
      await page.waitForFunction(()=>document.querySelector("#render-status").textContent.includes("WebGL 2"));
      const controls = native.names.map((name,i)=>form.getByRole(
        ["switch","spinbutton","radiogroup","radio","radio","radio","slider"][i],{name,exact:true}));
      for (const control of controls) await control.waitFor();
      const tab = await tabKey(page);
      await controls[0].focus();
      const snapshots = [];
      for (const [step,key] of Object.entries({wide:null,off:"Space",repeat:tab,twice:"ArrowUp",
        sound:tab,next:"ArrowRight",drop:"Space",volume:tab,louder:"ArrowRight",compact:390,restored:1210,
        reverse:"Shift+"+tab,previous:"Shift+"+tab,return:"Shift+"+tab})) {
        if (typeof key==="number") {
          await page.setViewportSize({width:key,height:940});
          await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
          assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
        } else if(key) await page.keyboard.press(key);
        const focused = await Promise.all(controls.map(c=>c.evaluate(el=>el===document.activeElement)));
        const values = await form.evaluate(el=>[+el.elements.previews.checked,+el.elements.repeats.value,
          ...Array.from(el.querySelectorAll('[role=radio]'),b=>Number(b.getAttribute("aria-checked")==="true")),
          +el.elements.volume.value]);
        snapshots.push({step,focus:native.names[focused.indexOf(true)],values});
      }
      assert.deepEqual(errors,[]);
      run[colorScheme]={columns,tab,snapshots};
      await page.close();
    }
  } finally { await browser.close(); }
}
console.log(JSON.stringify(report,null,2));
