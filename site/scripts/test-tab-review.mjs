// Run against either self-contained simulator player from review-tab-turns.py.
import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const players = process.argv.slice(2);
assert(players.length,"Pass a generated turns.html or landings.html");
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    for (const path of players) {
      const page = await browser.newPage();
      try {
        await page.goto(pathToFileURL(path).href);
        await page.waitForFunction(()=>document.getElementById("native")?.naturalWidth>0);
        for (const width of [320,390,1120]) {
          await page.setViewportSize({width,height:870});
          assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
          const widths = await page.locator("#routes button,#aggregate").evaluateAll(items=>
            items.map(b=>Math.round(b.getBoundingClientRect().width)));
          assert.equal(new Set(widths).size,1);
        }
        const checks = await page.evaluate(()=>{
          const el=id=>document.getElementById(id);
          const buttons=id=>[...el(id).querySelectorAll("button")];
          let gestures=0, totals=0;
          for (const platform of buttons("platform")) for (const appearance of buttons("appearance")) {
            platform.click();
            appearance.click();
            const record=devices[platform.textContent];
            for (const delivery of el("delivery").hidden ? [null] : buttons("delivery")) {
              delivery?.click();
              for (const button of buttons("metric")) {
                const frame=el("source").textContent;
                button.click();
                if (el("source").textContent!==frame) throw Error("Changing metric lost the movie frame");
                const measure=({Center:([x])=>x,Width:([,w])=>w,
                  Left:([x,w])=>x-.5*w,Right:([x,w])=>x+.5*w})[button.textContent];
                const rows=record.clocks.filter(r=>r.native && !r.guardOmit && r.phase==="release" &&
                  r.theme===appearance.textContent.toLowerCase() && (!delayed || r.queued));
                const errors=["before","after"].map(k=>{
                  const sum=rows.reduce((v,r)=>v+Math.abs(measure(r.native)-measure((delayed ? r.queued : r)[k])),0);
                  return (sum/rows.length).toFixed(2);
                });
                const cells=el("aggregate").children;
                if (+cells[2].textContent!==rows.length || cells[3].textContent!==errors.join(" → "))
                  throw Error("Wrong release total for "+platform.textContent+" "+appearance.textContent);
                totals++;
              }
              for (const [i,option] of [...el("path").options].entries()) {
                const row=buttons("routes")[i];
                if (row.disabled) continue;
                row.click();
                if (el("path").value!==option.value || !el("ms").textContent.startsWith("Lift") ||
                    el("values").textContent.includes("NaN") || el("trace").innerHTML.includes("undefined"))
                  throw Error("Missing release for "+option.value);
                const strip=el("native").getBoundingClientRect();
                const [origin,,width]=record.crop;
                for (const key of ["native","before","after",""]) {
                  el("guides").value=key;
                  el("guides").dispatchEvent(new Event("change"));
                  if (el("rims").hidden!==!key) throw Error("Rim guide visibility");
                  if (!key) continue;
                  const [x,w]=samples[index][key];
                  const bounds=el("rims").getBoundingClientRect();
                  const scale=strip.width/width;
                  if (Math.abs(bounds.left-strip.left-(x-w/2-origin)*scale)>.1 ||
                      Math.abs(bounds.right-strip.left-(x+w/2-origin)*scale)>.1)
                    throw Error("Misaligned "+key+" guides for "+option.value);
                }
                gestures++;
              }
            }
          }
          const seen = new Set();
          for (const entry of heights) {
            el("heights").click();
            const s = samples[index];
            if (el("heightNote").hidden || !el("heightNote").textContent.includes(s.vertical.note))
              throw Error("Lost the height observation");
            seen.add([device,mode,s.frame].join("/"));
            for (const key of ["native","after","before"]) {
              el("guides").value=key;
              el("guides").dispatchEvent(new Event("change"));
              const bounds=el("rims").getBoundingClientRect(), strip=el("native").getBoundingClientRect();
              const [top,bottom]=entry.vertical[key];
              const scale=strip.height/devices[device].crop[3];
              if (bounds.height<=0 || Math.abs(bounds.top-strip.top-scale*top)>.1 ||
                  Math.abs(bounds.bottom-strip.top-scale*bottom)>.1)
                throw Error("Misaligned height observation for "+key);
            }
          }
          if (seen.size!==heights.length) throw Error("Repeated height observation");
          if (!el("screen").hidden) {
            el("inspect").click();
            if (el("rims").hidden || el("guides").value!=="native") throw Error("Missing SwiftUI fit guides");
            const frame=el("source").textContent;
            const count=+el("aggregate").children[2].textContent;
            el("include").click();
            if (el("warning").hidden || +el("aggregate").children[2].textContent<=count ||
                el("source").textContent!==frame) throw Error("Changing the fit set lost the flagged frame");
            el("include").click();
            if (+el("aggregate").children[2].textContent!==count) throw Error("Fit count did not reset");
          }
          return {gestures,totals,heights:seen.size};
        });
        assert(checks.gestures>0);
        assert.deepEqual(await page.pageErrors(),[]);
        console.log(engine.name(),path,checks);
      } finally { await page.close(); }
    }
  } finally { await browser.close(); }
}
