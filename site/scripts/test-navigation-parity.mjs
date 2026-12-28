// The Web photo scene uses the public navigation controllers. Compare the
// relative detail center with SwiftUI without imposing a desktop font or theme.
import assert from "node:assert/strict";
import {writeFile} from "node:fs/promises";
import {execFileSync} from "node:child_process";
import {chromium, webkit, firefox} from "playwright";
import {checkNavigation} from "./test-navigation.mjs";

const output = process.argv[2];
assert(output,"Pass a new path to write the comparison");
const url = new URL("/showcase/navigation/",process.env.SITE_URL || "http://127.0.0.1:4321");
const report = {host:process.platform==="darwin" ? execFileSync("sw_vers",["-buildVersion"],{encoding:"utf8"}).trim() : process.platform,engines:{}};
for (const engine of [chromium,webkit,firefox]) {
  const browser = await engine.launch();
  try {
    const run = report.engines[engine.name()] = await checkNavigation(browser,true,{webgl:true});
    for (const colorScheme of ["light","dark"]) {
      const page = await browser.newPage({viewport:{width:1024,height:860},deviceScaleFactor:2,colorScheme});
      await page.addInitScript(()=>Object.defineProperty(navigator,"gpu",{value:undefined}));
      await page.goto(url.href);
      await page.locator('[data-mode]').filter({hasText:/^WebGL 2/}).waitFor({timeout:8000});
      const pushes = run[colorScheme].stack = [];
      for (const reducedMotion of ["no-preference","reduce"]) {
        await page.emulateMedia({reducedMotion});
        for (const action of ["Open album","Back"]) {
          const button = page.getByRole("button",{name:action,exact:true});
          await button.press("Space");
          const samples = await page.evaluate(async () => {
            const result=[];
            for (let i=0;i<4;i++) {
              await new Promise(resolve=>requestAnimationFrame(resolve));
              const title = document.querySelector("[data-route]:not([hidden]) h2");
              const center = el => {const rect=el.getBoundingClientRect(); return rect.x+rect.width/2;};
              result.push([center(title)-center(document.querySelector("#stack")),title.innerText,
                document.activeElement.innerText.trim()]);
            }
            return result;
          });
          const push = action==="Open album";
          for (const [x,title,focus] of samples) {
            assert(Math.abs(x)<=.5);
            assert.equal(title,push ? "Landscapes" : "Library");
            assert.equal(focus,push ? "View photo" : "Open album");
          }
          pushes.push({reducedMotion,action,samples});
        }
      }
      await page.getByRole("tab",{name:"Folders"}).click();
      await page.getByRole("button",{name:"Favorites"}).click();
      const traces = run[colorScheme].motion = [];
      for (const reducedMotion of ["no-preference","reduce"]) {
        await page.emulateMedia({reducedMotion});
        for (const action of ["Hide sidebar","Show sidebar"]) {
          const button = page.getByRole("button",{name:action});
          await button.focus();
          await button.press("Space");
          const samples = await page.evaluate(async () => {
            const values = [];
            for (let i=0;i<4;i++) {
              await new Promise(resolve=>requestAnimationFrame(resolve));
              const root = document.querySelector("#split");
              const title = root.querySelector("[data-detail]:not([hidden]) h2");
              const center = el=>{const box=el.getBoundingClientRect(); return box.x+box.width/2;};
              const toggle = root.querySelector("[data-toggle-sidebar]");
              values.push([center(title)-center(root),toggle===document.activeElement,
                toggle.getAttribute("aria-expanded"),title.innerText]);
            }
            return values;
          });
          const open = action==="Show sidebar";
          for (const [offset,focus,expanded,title] of samples) {
            assert(Math.abs(offset-(open?88:0))<=.5);
            assert(focus && expanded===String(open) && title==="Alpine lake");
          }
          traces.push({reducedMotion,action,samples});
        }
      }
      await page.close();
    }
  } finally { await browser.close(); }
}
await writeFile(output,JSON.stringify(report,null,2)+"\n",{flag:"wx"});
