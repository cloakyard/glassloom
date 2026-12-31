// Verify the usable cross axis, including hit testing at the last fixed lane.
import assert from "node:assert/strict";
import {resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

const root = process.argv[2] || fileURLToPath(new URL("../../ports/web",import.meta.url));
const {outputFiles} = await build({entryPoints:[resolve(root,"collections.mjs")],
  bundle:true,write:false,format:"iife",globalName:"controls"});

async function probe({axis,dir}) {
  const h = axis==="horizontal", across = h?"height":"width";
  const items = Array.from({length:20},(_,i)=>({id:String(i)}));
  const cases = [["fill",1],["fill",1,true],[200,1],[96,2],[96,"auto"]];
  return Promise.all(cases.map(async ([cross,lanes,hidden])=>{
    const box = document.body.appendChild(document.createElement("main"));
    box.style.cssText = "width:200px;height:200px";
    box.dir = dir;
    if (hidden) box.style.scrollbarWidth = "none";
    const reader = controls.mountLazyCollection(box,{axis,items,lanes,gap:8,
      cellWidth:h?44:cross,cellHeight:h?cross:44,create:()=>document.createElement("div")});
    await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
    const breadth = h?box.clientHeight:box.clientWidth;
    const overlay = breadth===200 && getComputedStyle(box).scrollbarWidth!=="none";
    const edge = overlay ? (matchMedia("(pointer: coarse)").matches?8:14) : 0;
    const count = lanes==="auto" ? (edge || breadth<200 ? 1 : 2) : lanes;
    const node = reader.get(String(count-1)), cell = node.getBoundingClientRect();
    const view = box.getBoundingClientRect(), left = view.left+box.clientLeft;
    const width = cross==="fill"?breadth-edge:cross;
    const last = Math.min(breadth,count*(width+8)-8)-1;
    const x = h?cell.left+1:left+(dir==="rtl"?breadth-1-last:last);
    const hit = document.elementFromPoint(x,h?view.top+last:cell.top+1)===node;
    const actual = [reader.visibleRange.lanes,cell[across],hit];
    const expected = [count,width,true];
    reader.scrollTo("19","end");
    const end = reader.get("19").getBoundingClientRect();
    actual.push(h ? (dir==="rtl"?end.left-view.left:end.right-view.right) : end.bottom-view.bottom);
    expected.push(0);
    // Four tracks fit exactly. Reserving an inset too early would create overflow.
    reader.update(items.slice(0,lanes===1?4:8));
    await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
    actual.push(reader.visibleRange.lanes,reader.get("0")?.getBoundingClientRect()[across],h?box.scrollWidth:box.scrollHeight);
    expected.push(lanes===1?1:2,cross==="fill"?200:cross,200);
    reader.destroy();
    return {cross,lanes,hidden,breadth,edge,actual,expected};
  }));
}

for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch({ignoreDefaultArgs:["--hide-scrollbars"]});
  try {
    const profiles = engine===chromium ? ["fine","coarse","classic"] : ["fine","coarse"];
    for (const profile of profiles) {
      const page = await browser.newPage({hasTouch:profile==="coarse"});
      await page.setContent("<!doctype html><body style='display:flex'>");
      await page.addStyleTag({path:resolve(root,"layout.css")});
      if (profile==="classic") await page.addStyleTag({content:"main::-webkit-scrollbar{width:14px;height:14px}"});
      await page.addScriptTag({content:outputFiles[0].text});
      for (const axis of ["vertical","horizontal"]) for (const dir of ["ltr","rtl"]) {
        const rows = await page.evaluate(probe,{axis,dir});
        if (profile==="classic") assert.equal(rows[0].breadth,186,"Classic scrollbar missing");
        for (const row of rows) assert.deepEqual(row.actual,row.expected,
          JSON.stringify({engine:engine.name(),axis,dir,profile,...row}));
        await page.evaluate(()=>document.body.replaceChildren());
      }
      await page.close();
    }
    console.log(engine.name(),browser.version(),profiles.length*20,"lazy collection cases passed");
  } finally { await browser.close(); }
}
