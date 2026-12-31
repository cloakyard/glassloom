// Verify the actual offline viewer against independent rows in the saved
// reports. Check grayscale pixels as well as labels after cropping and sorting.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const root=new URL("../../evidence/interaction/convergence/search-web/tablet/drag/presented/",import.meta.url);
const files=process.argv.slice(2);
const probe=files[0]==="--probe";
if(probe) assert.equal(files.length,4,"Use --probe VIEWER.html BRIDGE_REPORT COMPLETION_REPORT");
else assert.ok([2,3,4,5,6,7,8].includes(files.length),"Use test-search-pair.mjs LIFT.html PRESS.html [TAPS.html [RIM.html [RECOVERY.html [CAPS.html [PIPELINE.html [REPAIR.html]]]]]]");
for (const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    for (const [mode,file] of probe ? [[8,files[1]]] : files.entries()) {
      const press=mode!==0,recovery=mode===4,taps=mode===2||recovery,rim=mode===3||mode>=5,pipeline=mode>=6;
      const page=await browser.newPage({offline:true,viewport:{width:390,height:844}});
      const reference=[];
      for (const phase of ["before","after"]) {
        const before=phase==="before";
        const folders=[phase+"/","press/"+phase+"/",before?"../../clock/presented/":"../../clock/presented/after/",
          before?"glide/":"rim/",before?"../../clock/presented/ink/":"../../clock/presented/recovery/","caps/"+phase+"/",
          "pipeline/"+phase+"/","repair/"+phase+"/"];
        const folder=probe ? pathToFileURL(resolve(files[before?2:3])+"/") : new URL(folders[mode],root);
        const report=JSON.parse(await readFile(new URL("results.json",folder)));
        const sheets=[];
        for (const name of taps ? ["taps","repeat"] : ["turns","turnsDwell"]) {
          const bytes=await readFile(new URL(name+".png",folder));
          sheets.push("data:image/png;base64,"+bytes.toString("base64"));
        }
        reference.push({report,sheets});
      }
      await page.goto(pathToFileURL(resolve(file)).href);
      await page.waitForSelector("#frames canvas");
      const count=await page.evaluate(async({reference,press,taps,rim,pipeline,probe})=>{
        const $=id=>document.getElementById(id);
        if (document.documentElement.scrollWidth>innerWidth) throw Error("Horizontal overflow");
        const raw=document.createElement("canvas");
        const length=taps ? 12 : 10;
        raw.width=1180;raw.height=length*120;
        const ctx=raw.getContext("2d",{willReadFrequently:true});
        const sheets=[];
        for (const run of reference) for (const src of run.sheets) {
          const image=new Image();
          image.src=src;
          await image.decode();
          ctx.drawImage(image,0,0);
          sheets.push(ctx.getImageData(0,0,1180,raw.height).data);
        }
        let count=0;
        if ($("rim").hidden!==(!press||taps)) throw Error("Unexpected inspection mode");
        if (probe && [...$("timing").querySelectorAll("thead th")].slice(1).map(h=>h.textContent).join()!=="No probe,With probe")
          throw Error("Incorrect completion labels");
        if (rim && ($("sample").value!=="10" || $("region").hidden)) throw Error("Missing held comparison");
        if (rim) $("rim").click();
        for (const mode of (press&&!taps ? ["full","zoom","rim"] : ["full","zoom"])) {
          const detail=mode==="rim",zoom=mode==="zoom";
          if (mode!=="full") $(mode).click();
          if ($("region").hidden===detail || document.documentElement.scrollWidth>innerWidth)
            throw Error("Cannot inspect crop on a narrow screen");
          for (let take=0;take<4;take++) {
            if (reference[0].report.matched &&
                !$("take").options[take].textContent.startsWith(take<2?"Light":"Dark"))
              throw Error("Missing appearance");
            $("take").selectedIndex=take;
            $("take").dispatchEvent(new Event("change"));
            if ($("timing").hidden===pipeline) throw Error("Wrong timing mode");
            if (pipeline) for (const up of [true,false]) {
              $("edge").selectedIndex=+up;
              $("edge").dispatchEvent(new Event("change"));
              for (const [i,ref] of reference.entries()) {
                const row=ref.report[take<2?"Web":"WebDwell"].takes[take%2];
                const t=row.aligned[up?"up":"down"];
                const values=[t.receivedMs,t.firstDrawMs,t.issuedMs,t.observedMs,up?row.capGoneMs:row.firstMs];
                const actual=[...$("timing").querySelectorAll("tbody tr")].map(r=>r.cells[1+i].textContent);
                const expected=values.map((v,k)=>probe && !i && k===3 ? "—" : v.toFixed(1));
                if (expected.join()!==actual.join()) throw Error("Incorrect WebKit stage timing");
              }
            }
            for (let i=0;i<length;i++) {
              $("sample").value=i+1;
              $("sample").dispatchEvent(new Event("input"));
              const items=[...document.querySelectorAll("figure")];
              if (items.length!==4) throw Error("Missing comparison");
              for (const [j,item] of items.entries()) {
                const run=j>>1,web=j%2,slot=take>>1;
                const source=(web?"Web":"Native")+(taps ? (slot?"Repeat":"Taps") : (slot?"Dwell":""));
                const row=reference[run].report[source].takes[take%2];
                const stamp=parseFloat(item.querySelector("span").textContent);
                if (stamp!==row.previewMs[i]) throw Error("Clock changed");
                if (taps && (!item.textContent.includes("Settled "+row.settledMs+" ms")
                    || (item.querySelectorAll("small")[2]?.textContent ?? "")!==
                       (row.lateFrames ? row.lateFrames+(row.lateFrames===1?" late frame":" late frames") : "")))
                  throw Error("Late settling indication changed");
                if (!taps && press && web && !item.querySelector("small").textContent.includes("Page "+row.response.down.markerMs))
                  throw Error("Missing contact marker");
                const canvas=item.querySelector("canvas"),w=detail ? 178 : zoom ? press ? 350 : 325 : 590;
                if (canvas.width!==w || canvas.height!==60) throw Error("Incorrect crop");
                const pixels=canvas.getContext("2d").getImageData(0,0,w,60).data;
                const left=590*web+(zoom && !press ? 265 : 0);
                const top=((take%2)*length+i)*60;
                const expected=sheets[2*run+slot];
                if (detail) {
                  const jump=y=>{
                    const rows=Array.from({length:6},(_,n)=>{
                      let sum=0;
                      for (let x=65;x<85;x++) sum+=expected[4*((top+y+n)*1180+left+x)];
                      return sum;
                    });
                    return (Math.max(...rows.slice(1).map((v,k)=>Math.abs(v-rows[k])))/20).toFixed(2);
                  };
                  let edge="Top "+jump(10)+" · Bottom "+jump(44);
                  if (web && reference[run].report.matched && i===9) {
                    let sum=0;
                    for (let y=14;y<46;y++) {
                      const x=Math.round(36-Math.sqrt(400-(y-29.5)**2));
                      for (let col=x;col<x+12;col++) {
                        const idx=4*((top+y)*1180+col);
                        sum+=Math.abs(expected[idx]-expected[idx+2360]);
                      }
                    }
                    edge+=" · End "+(sum/384).toFixed(2);
                    const last=row.response.down.eventToLastMs;
                    if (!pipeline && last!=null && !item.textContent.includes("Issued "+last+" ms")) throw Error("Submission lost");
                  }
                  if (item.querySelector(".edge").textContent!==edge)
                    throw Error("Wrong edge change");
                }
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
      },{reference,press,taps,rim,pipeline,probe});
      assert.equal(count,taps ? 384 : press ? 480 : 320);
      assert.deepEqual(await page.pageErrors(),[]);
      console.log(engine.name(),["lift","press","tap and hold","rim","label recovery","matched ends","pipeline","lower layer repair","probe"][mode],count,"crops and timestamps passed");
      await page.close();
    }
  } finally {await browser.close();}
}
