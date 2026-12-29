// Test the actual palette with the Web preview served on loopback.
import {chromium,firefox,webkit} from "playwright";
import assert from "node:assert/strict";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const origin = new URL(process.env.SITE_URL || "http://127.0.0.1:4321");
assert(["127.0.0.1","localhost"].includes(origin.hostname));
const results=[];
for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({viewport:{width:1040,height:980},hasTouch:true,deviceScaleFactor:2});
    page.setDefaultTimeout(6000);
    const faults=[],cases=[];
    page.on("pageerror",error=>faults.push(error.message));
    await page.addInitScript(disableGlassAPIs);
    await page.goto(new URL("/showcase/scroll-bars/",origin).href);
    await page.locator("#details").tap();
    await page.locator("#panel").waitFor();
    for (const rtl of [false,true]) {
      await page.locator("#rtl").setChecked(rtl);
      for (const rootSize of [16,32]) for (const key of ["Home","End"]) {
        await page.evaluate(size=>document.documentElement.style.fontSize=size+"px",rootSize);
        await page.locator("#divider").press(key);
        const state=await page.evaluate(async()=>{
          await document.fonts.ready;
          const slider=document.querySelector("#strength");
          const grip=document.querySelector("#divider");
          slider.scrollIntoView({block:"center"});
          await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
          const r=slider.getBoundingClientRect(), d=grip.getBoundingClientRect();
          const x=d.x+d.width/2, y=d.y+d.height/2;
          const rtl=grip.matches(":dir(rtl)");
          const hits=(a,b,el)=>document.elementFromPoint(a,b)===el;
          return {rtl,width:Number(grip.getAttribute("aria-valuenow")),
            text:parseFloat(getComputedStyle(document.querySelector("#study")).fontSize),
            clearance:Math.round(rtl ? x-r.right : r.left-x),
            grip:[-19,19].every(dx=>hits(x+dx,y,grip)),
            track:[r.left+2,r.right-2].every(cx=>[-18,0,18].every(dy=>hits(cx,r.y+r.height/2+dy,slider)))};
        });
        assert.equal(state.rtl,rtl);
        assert.equal(state.width,key==="Home"?164:280);
        assert(state.clearance>=22 && state.grip && state.track,JSON.stringify(state));
        cases.push({rootSize,...state});
      }
    }
    for (let i=0;i<cases.length;i++) {
      if (cases[i].rootSize===32) assert.equal(cases[i].text,2*cases[i-2].text);
    }
    assert.deepEqual(faults,[]);
    results.push({engine:engine.name(),version:browser.version(),cases});
  } finally {await browser.close();}
}
console.log(JSON.stringify(results,null,2));
