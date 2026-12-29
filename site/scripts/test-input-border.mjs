// Replay the two SwiftUI outline probes on the actual Quill controls. The
// fixture changes the measurement background and dimensions, never the radius.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const url = new URL("/showcase/quill/",process.env.SITE_URL || "http://localhost:4321");
async function sample(field) {
  const bytes = await field.screenshot();
  return field.evaluate(async (el,data)=>{
    const image = new Image();
    image.src = "data:image/png;base64,"+data;
    await image.decode();
    const canvas = document.createElement("canvas");
    canvas.width = image.width;
    canvas.height = image.height;
    const ctx = canvas.getContext("2d");
    ctx.drawImage(image,0,0);
    const red = (x,y)=>ctx.getImageData(x*image.width/240,y*image.height/100,1,1).data[0];
    return [red(16,5),red(120,50)];
  },bytes.toString("base64"));
}

export async function checkInputBorder(browser,baseline=false) {
  const rows = [];
  for (const device of ["iPhone","iPad"]) {
    const source = new URL("../../evidence/interaction/apple-27/catalog/0.3/sequence/"+device+".json",import.meta.url);
    const {plan,modes} = JSON.parse(await readFile(source,"utf8"));
    assert(plan.testInputBorder.targets.TextInputBorderShape);
    for (const colorScheme of ["light","dark"]) {
      const {tests,conditions} = modes[colorScheme];
      assert.equal(tests.testInputBorder,"Passed");
      const {width,height,scale,appearance,reduceMotion,reduceTransparency,increaseContrast} = conditions.testInputBorder;
      assert.deepEqual([appearance,reduceMotion,reduceTransparency,increaseContrast],[colorScheme,false,false,false]);
      const page = await browser.newPage({viewport:{width,height},deviceScaleFactor:scale,colorScheme,hasTouch:true});
      try {
        page.setDefaultTimeout(8000);
        await page.addInitScript(disableGlassAPIs);
        await page.goto(url.href);
        const field = page.locator("#query");
        const shape = name=>page.getByRole("button",{name,exact:true}).tap();
        await shape("Capsule");
        const radii = await field.evaluate(el=>{
          const values = [];
          for (const size of [100,200]) {
            document.documentElement.style.fontSize = size+"%";
            const {width,height} = el.getBoundingClientRect();
            values.push({size,height,radius:Math.min(width/2,height/2,parseFloat(getComputedStyle(el).borderTopLeftRadius))});
          }
          document.documentElement.style.fontSize = "";
          return values;
        });
        if (!baseline) for (const m of radii) assert.equal(m.radius,m.height/2);
        await field.fill("");
        await page.addStyleTag({content:`
          #quill .find { background:black; }
          #quill #query { flex:0 0 240px; width:240px; height:100px; background:white; border-color:white; }
        `});
        await shape("Capsule");
        const frame = ()=>field.evaluate(el=>[el.offsetWidth,el.offsetHeight,el.offsetLeft,el.offsetTop]);
        const rect = await frame();
        assert.deepEqual(rect.slice(0,2),[240,100]);
        const capsule = await sample(field);
        await shape("Round");
        const rounded = await sample(field);
        assert.deepEqual(await frame(),rect);
        if (!baseline) assert.deepEqual([capsule,rounded],[[0,255],[255,255]]);
        await field.tap();
        await page.keyboard.insertText("Hill");
        assert.equal(await field.inputValue(),"Hill");
        await shape("Square");
        assert.equal(await field.evaluate(el=>getComputedStyle(el).borderTopLeftRadius),"0px");
        assert.equal(await field.inputValue(),"Hill");
        assert.deepEqual(await page.pageErrors(),[]);
        rows.push({device,colorScheme,radii,capsule,rounded});
      } finally { await page.close(); }
    }
  }
  return rows;
}
