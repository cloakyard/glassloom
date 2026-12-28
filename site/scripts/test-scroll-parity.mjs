// Run the full pinned scroller comparison separately from the other site demos.
import {writeFile} from "node:fs/promises";
import assert from "node:assert/strict";
import {chromium,firefox,webkit} from "playwright";
import {checkScrollBars} from "./test-scroll-bars.mjs";

async function keyboard(browser,colorScheme) {
  const page=await browser.newPage({viewport:{width:1040,height:1040},colorScheme});
  page.setDefaultTimeout(5000);
  const states=[];
  try {
    const url=new URL("/showcase/scroll-bars/",process.env.SITE_URL || "http://localhost:4321");
    await page.goto(url.href);
    const list=page.getByRole("listbox",{name:"Samples"});
    for (const axis of ["vertical","horizontal"]) {
      const vertical=axis==="vertical";
      if (!vertical) await page.locator("#horizontal").click();
      await list.focus();
      for (const key of ["Home","PageDown","End",vertical?"ArrowUp":"ArrowLeft","PageUp","Home"]) {
        await page.keyboard.press(key);
        const state=await list.evaluate(async el=>{
          await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
          const active=document.getElementById(el.getAttribute("aria-activedescendant"));
          if (!el.contains(active)) throw Error("Active descendant was unmounted");
          const item=active.getBoundingClientRect(), box=el.getBoundingClientRect();
          const orientation=el.getAttribute("aria-orientation");
          const vertical=orientation==="vertical";
          return {
            orientation,focus:el===document.activeElement,
            index:Number(active.getAttribute("aria-posinset")),
            total:Number(active.getAttribute("aria-setsize")),
            mounted:el.querySelectorAll('[role="option"]').length,
            name:active.getAttribute("aria-label"),
            start:vertical?item.y-box.y:item.x-box.x,
            end:vertical?item.bottom-box.y:item.right-box.x,
            offset:vertical?el.scrollTop:el.scrollLeft
          };
        });
        assert.equal(state.orientation,axis);
        assert.equal(state.total,48);
        assert.ok(state.mounted<state.total && state.focus);
        assert.equal(await list.getByRole("option",{selected:true}).count(),1);
        assert.equal(await list.getByRole("option",{selected:true}).getAttribute("aria-label"),state.name);
        assert.ok(state.start>=(vertical?56:96) && state.end<=(vertical?356:624),JSON.stringify(state));
        states.push({key,...state});
      }
    }
    return states;
  } finally {await page.close();}
}

const flags=["--enable-unsafe-webgpu","--use-angle=swiftshader","--enable-features=Vulkan","--use-vulkan=swiftshader"];
const result={};
for (const engine of [chromium,firefox,webkit]) {
  const accelerated=engine===chromium;
  const browser=await engine.launch(accelerated?{args:flags}:{});
  try {
    const run=result[engine.name()]=await checkScrollBars(browser,accelerated);
    for (const theme of ["light","dark"]) run[theme].keyboard=await keyboard(browser,theme);
  } finally {await browser.close();}
}
await writeFile(process.argv[2],JSON.stringify(result,null,2)+"\n");
