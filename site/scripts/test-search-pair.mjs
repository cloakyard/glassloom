// Verify the actual offline viewer against independent rows in the saved
// reports. Check grayscale pixels as well as labels after cropping and sorting.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const root=new URL("../../evidence/interaction/convergence/search-web/tablet/drag/presented/",import.meta.url);
const files=process.argv.slice(2);
assert.equal(files.length,2,"Use test-search-pair.mjs LIFT.html PRESS.html");
for (const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    for (const [press,file] of files.entries()) {
      const page=await browser.newPage({offline:true,viewport:{width:390,height:844}});
      const reference=[];
      for (const phase of ["before","after"]) {
        const folder=new URL((press?"press/":"")+phase+"/",root);
        const report=JSON.parse(await readFile(new URL("results.json",folder)));
        const sheets=[];
        for (const suffix of ["","Dwell"]) {
          const bytes=await readFile(new URL("turns"+suffix+".png",folder));
          sheets.push("data:image/png;base64,"+bytes.toString("base64"));
        }
        reference.push({report,sheets});
      }
      await page.goto(pathToFileURL(resolve(file)).href);
      await page.waitForSelector("#frames canvas");
      const count=await page.evaluate(async({reference,press})=>{
        const $=id=>document.getElementById(id);
        if (document.documentElement.scrollWidth>innerWidth) throw Error("Horizontal overflow");
        const raw=document.createElement("canvas");
        raw.width=1180;raw.height=1200;
        const ctx=raw.getContext("2d",{willReadFrequently:true});
        const sheets=[];
        for (const run of reference) for (const src of run.sheets) {
          const image=new Image();
          image.src=src;
          await image.decode();
          ctx.drawImage(image,0,0);
          sheets.push(ctx.getImageData(0,0,1180,1200).data);
        }
        let count=0;
        for (const zoom of [false,true]) {
          if (zoom) $("zoom").click();
          for (let take=0;take<4;take++) {
            $("take").selectedIndex=take;
            $("take").dispatchEvent(new Event("change"));
            for (let i=0;i<10;i++) {
              $("sample").value=i+1;
              $("sample").dispatchEvent(new Event("input"));
              const items=[...document.querySelectorAll("figure")];
              if (items.length!==4) throw Error("Missing comparison");
              for (const [j,item] of items.entries()) {
                const run=j>>1,web=j%2,slot=take>>1;
                const source=(web?"Web":"Native")+(slot?"Dwell":"");
                const row=reference[run].report[source].takes[take%2];
                const stamp=parseFloat(item.querySelector("span").textContent);
                if (stamp!==row.previewMs[i]) throw Error("Clock changed");
                if (press && web && !item.querySelector("small").textContent.includes("Page "+row.response.down.markerMs))
                  throw Error("Missing contact marker");
                const canvas=item.querySelector("canvas"),w=zoom ? press ? 350 : 325 : 590;
                if (canvas.width!==w || canvas.height!==60) throw Error("Incorrect crop");
                const pixels=canvas.getContext("2d").getImageData(0,0,w,60).data;
                const left=590*web+(zoom && !press ? 265 : 0);
                const top=((take%2)*10+i)*60;
                const expected=sheets[2*run+slot];
                for (let y=0;y<60;y++) for (let x=0;x<w;x++)
                  if (pixels[4*(y*w+x)]!==expected[4*((top+y)*1180+left+x)]) throw Error("Wrong image");
                count++;
              }
            }
          }
        }
        $("source").value="Web";
        $("source").dispatchEvent(new Event("change"));
        $("sort").click();
        const times=Array.from(document.querySelectorAll("figure span"),s=>parseFloat(s.textContent));
        if (times.length!==2 || times[0]>times[1] || $("frames").textContent.includes("SwiftUI"))
          throw Error("Incorrect order or filter");
        return count;
      },{reference,press});
      assert.equal(count,320);
      assert.deepEqual(await page.pageErrors(),[]);
      console.log(engine.name(),press?"press":"lift",count,"crops and timestamps passed");
      await page.close();
    }
  } finally {await browser.close();}
}
