// Change only the painted landscape to the SwiftUI neutral window color.
// Keep the production shader, layout, hit target, text and event handlers.
import {chromium,webkit,firefox} from "playwright";
import {mkdir,writeFile} from "node:fs/promises";
import {join} from "node:path";
import assert from "node:assert/strict";

const out=process.argv[2];
assert(out,"Pass an output directory");
const url = new URL("/showcase/navigation/",process.env.SITE_URL || "http://127.0.0.1:4321");
for (const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    for (const colorScheme of ["light","dark"]) {
      const page=await browser.newPage({viewport:{width:1024,height:860},deviceScaleFactor:2,colorScheme});
      const dir=join(out,engine.name(),colorScheme);
      await mkdir(dir,{recursive:true});
      page.setDefaultTimeout(8000);
      await page.addInitScript(()=>{
        Object.defineProperty(navigator,"gpu",{value:undefined});
        const proto=CanvasRenderingContext2D.prototype, restore=proto.restore;
        proto.restore=function() {
          restore.call(this);
          if (this.canvas.id!=="art") return;
          this.fillStyle=matchMedia("(prefers-color-scheme:dark)").matches?"#303030":"#e9e9e9";
          this.fillRect(0,0,this.canvas.width,this.canvas.height);
        };
      });
      await page.goto(url.href);
      await page.locator("[data-mode]").filter({hasText:/^WebGL 2/}).waitFor();
      const samples={};
      for (const [route,label] of [["root","Open album"],["album","View photo"],["photo","End of album"]]) {
        const button=page.getByRole("button",{name:label});
        const face=button.locator("span[data-gl-live]");
        await face.waitFor();
        await page.mouse.move(2,2);
        await page.waitForTimeout(220);
        const hit=await button.boundingBox(), box=await face.boundingBox();
        const cx=hit.x+hit.width/2, cy=hit.y+hit.height/2;
        assert(hit.height>=44 && hit.width>=44);
        const clip={x:Math.round(cx)-80,y:Math.round(cy)-24,width:160,height:48};
        const snap=key=>page.screenshot({path:join(dir,key+".png"),clip});
        const state=samples[route]={label,hit:[hit.width,hit.height],face:[box.width,box.height]};
        await snap(route);
        if (route==="root") {
          const pressure = async (held,name)=>{
            await page.waitForFunction(on=>{
              const span=document.querySelector("[data-route=root] .gl-button > span");
              const amount=Number(span.style.getPropertyValue("--gl-pressure"));
              return on ? amount>=.97 : amount===0;
            },held);
            await page.waitForTimeout(80);
            assert.deepEqual(await button.boundingBox(),hit);
            await snap(name);
          };
          await page.mouse.move(cx,cy);
          await page.mouse.down();
          await pressure(true,"held");
          await page.mouse.move(cx+120,cy,{steps:3});
          await pressure(false,"outside");
          await page.mouse.move(cx,cy,{steps:3});
          await pressure(true,"return");
          await page.mouse.move(cx+120,cy);
          await page.mouse.up();
          await pressure(false,"cancel");
          assert(await button.isVisible());
        }
        await page.mouse.click(cx,cy);
      }
      assert.deepEqual(await page.evaluate(()=>history.state.photos.stack.path),["album","photo"]);
      await writeFile(join(dir,"states.json"),JSON.stringify(samples,null,2)+"\n");
      console.log(engine.name(),colorScheme,samples.root);
      await page.close();
    }
  } finally {await browser.close();}
}
