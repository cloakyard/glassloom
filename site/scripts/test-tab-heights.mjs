// Run on the standalone --height-output file produced by review-tab-turns.py.
import assert from "node:assert/strict";
import {pathToFileURL} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const path = process.argv[2];
assert(path,"Pass the height review HTML file");
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage();
    await page.goto(pathToFileURL(path).href);
    for (const width of [320,390,1120]) {
      await page.setViewportSize({width,height:820});
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),width);
    }
    const inspect = () => page.evaluate(async()=>{
      const el=id=>document.getElementById(id);
      const buttons=id=>[...el(id).querySelectorAll("button")];
      const seen=new Set();
      let independent=0;
      for (const d of buttons("devices")) {
        d.click();
        for (const b of buttons("groups")) {
          b.click();
          const expected=marks.filter(m=>m.file.startsWith(d.textContent+"/") && m.sweep.startsWith(b.dataset.group+"-"));
          const score=["before","after"].map(k=>(expected.reduce((n,m)=>
            n+Math.abs(m[k][3]-m.height),0)/expected.length).toFixed(2));
          if (b.lastChild.textContent!==score.join(" → ")) throw Error("Incorrect mean height error");
          const samples=buttons("rows");
          if (samples.length!==expected.length) throw Error("Wrong number of marks");
          for (const row of samples) {
            row.click();
            const image=el("recording");
            const s=expected.find(m=>m.file===image.dataset.file);
            if (!s || seen.has(s.file)) throw Error("Missing or repeated frame");
            seen.add(s.file);
            const check=new Image();
            check.src=image.getAttribute("href");
            await check.decode();
            if (check.naturalHeight!==s.cropHeight*s.scale || check.naturalWidth!==s.width*s.scale ||
                !check.src.endsWith(s.image) || !el("time").textContent.includes(s.frame)) throw Error("Incorrect crop");
            if ((el("status").textContent==="Height only")!==!(s.horizontal || s.traced)) throw Error("Missing fit misreported");
            if (!s.horizontal) independent++;
            for (const [i,key] of ["native","before","after"].entries()) {
              buttons("guides")[i].click();
              const bounds=el("edges").getBBox();
              const top=i===0?s.top/s.scale:s[key][1];
              const bottom=i===0?s.bottom/s.scale:s[key][1]+s[key][3];
              const x=i===0?s.x/s.scale:s[key][0]+s[key][2]/2;
              if (Math.abs(bounds.y-top)>.001 || Math.abs(bounds.y+bounds.height-bottom)>.001 ||
                  Math.abs(bounds.x+bounds.width/2-x)>.001) throw Error("Misplaced guide at "+s.file);
            }
            buttons("guides")[3].click();
            if (getComputedStyle(el("edges")).display!=="none") throw Error("Guides still visible");
          }
          const sameFile=el("recording").dataset.file;
          buttons("axes")[1].click();
          if (el("recording").dataset.file!==sameFile) throw Error("Changed frame on width switch");
          for (const traced of el("sources").hidden ? [false] : [false,true]) {
            if (traced) buttons("sources")[1].click();
            if (el("recording").dataset.file!==sameFile) throw Error("Changed frame on source switch");
            const rim=s=>traced?s.traced?.rim:s.rim;
            const fits=expected.filter(rim);
            const widths=["before","after"].map(k=>fits.length
              ? (fits.reduce((n,m)=>n+Math.abs(m[k][2]-rim(m)[1]),0)/fits.length).toFixed(2) : "—");
            if (el("groups").querySelector('[aria-pressed="true"] b').textContent!==widths.join(" → "))
              throw Error("Incorrect mean width error");
            for (const row of buttons("rows")) {
              row.click();
              const s=expected.find(m=>m.file===el("recording").dataset.file);
              for (const [i,key] of ["native","before","after"].entries()) {
                buttons("guides")[i].click();
                const hidden=getComputedStyle(el("edges")).display==="none";
                if (!i && !rim(s)) {
                  if (!hidden || row.children[1].textContent!=="—" || !el("delta").textContent.includes("No SwiftUI"))
                    throw Error("Reported an unavailable width");
                  continue;
                }
                const x=i===0?rim(s)[0]:s[key][0]+s[key][2]/2;
                const w=i===0?rim(s)[1]:s[key][2];
                const bounds=el("edges").getBBox();
                if (!i && traced && (Math.abs(bounds.y+9-s.traced.y)>.001 || el("note").textContent!==s.traced.note))
                  throw Error("Wrong trace row or note at "+s.file);
                if (hidden || Math.abs(bounds.x+w/2-x)>.001 || Math.abs(bounds.width-w)>.001 ||
                    row.children[i+1].textContent!==w.toFixed(1)) throw Error("Wrong width at "+s.file);
              }
            }
          }
          if (!el("sources").hidden) buttons("sources")[0].click();
          buttons("axes")[0].click();
          el("next").click();
          if (buttons("rows")[0].getAttribute("aria-pressed")!=="true") throw Error("Lost position at end of group");
        }
      }
      if (seen.size!==marks.length) throw Error("Missed frames");
      return {checked:seen.size,independent};
    });
    const result = await inspect();
    if (await page.locator("#models").isVisible()) {
      await page.locator("#next").click();
      await page.locator("#guides button").nth(2).click();
      const file=await page.locator("#recording").getAttribute("data-file");
      const toggle=async name=>{
        await page.getByRole("button",{name,exact:true}).click();
        assert.equal(await page.locator("#recording").getAttribute("data-file"),file);
        assert.equal(await page.locator("#guides button").nth(2).getAttribute("aria-pressed"),"true");
        const height=await page.evaluate(rust=>{
          const s=originals.find(m=>m.file===document.getElementById("recording").dataset.file);
          return (rust?s.gpui:s).after[3].toFixed(1);
        },name==="Rust");
        assert.equal(await page.locator("#guides b").last().textContent(),height);
      };
      await toggle("Rust");
      await toggle("Web");
      await toggle("Rust");
      assert.deepEqual(await inspect(),result);
      result.rust=result.checked;
    }
    await page.keyboard.press("ArrowLeft");
    assert.equal(await page.locator("#rows button").last().getAttribute("aria-pressed"),"true");
    await page.keyboard.press("ArrowRight");
    assert.equal(await page.locator("#rows button").first().getAttribute("aria-pressed"),"true");
    if (result.rust && await page.locator("#sources button").count()) {
      await page.goto(pathToFileURL(path).href+"#rust-width");
      await page.reload();
      for (const [id,name] of [["models","Rust"],["axes","Width"],["sources","Traced"]]) {
        assert.equal(await page.locator("#"+id+" [aria-pressed=true]").textContent(),name);
      }
      if (await page.locator('[data-group="sweep"]').count())
        assert.equal(await page.locator('[data-group="sweep"]').getAttribute("aria-pressed"),"true");
      await page.setViewportSize({width:320,height:820});
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),320);
    }
    assert.deepEqual(await page.pageErrors(),[]);
    console.log(engine.name(),result);
  } finally {
    await browser.close();
  }
}
