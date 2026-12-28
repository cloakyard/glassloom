import assert from "node:assert/strict";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,webkit,firefox} from "playwright";

export async function checkCollectionScroll(page,src,baseline=false) {
  const report = await measureCollectionScroll(page,src);
  if (!baseline) assert.deepEqual(report, {
    editors:{created:160,patched:160,draft:["unfinished",3,6,true]},
    picker:{created:160,patched:160},
    resizePatches:[0,20],
    updatePatches:100,
    padded:{initial:[0,0,0],partial:[0,1,1],restored:[0,0,0]},
  });
  return report;
}

// Run against either installed package for a direct before/after comparison.
// Count application work, not elapsed time under browser automation.
async function measureCollectionScroll(page,src) {
  return page.evaluate(async src => {
    const {mountLazyCollection,mountLazyPicker} = await import(src);
    const items = Array.from({length:10000}, (_,i) => ({id:String(i)}));
    const report = {};
    for (const picker of [false,true]) {
      const root = document.body.appendChild(document.createElement("div"));
      root.style.cssText = "position:fixed;inset:0 auto auto 0;width:480px;height:480px;scrollbar-width:none";
      if (picker) root.dir = "rtl";
      let created = 0, patched = 0;
      const control = (picker ? mountLazyPicker : mountLazyCollection)(root,{
        items,cellWidth:48,cellHeight:48,gap:0,lanes:10,axis:picker?"horizontal":"vertical",
        create() {
          created++;
          return document.createElement(picker ? "div" : "input");
        },
        patch(node,item) {
          patched++;
          if (picker) node.textContent = item.label ?? item.id;
          else node.value = item.id;
        },
      });
      const reader = picker ? control.reader : control;
      try {
        const editor = reader.get("85");
        if (!picker) {
          editor.focus({preventScroll:true});
          editor.value = "unfinished";
          editor.setSelectionRange(3,6);
        }
        created = patched = 0;
        for (let step=1; step<=16; step++) {
          const track = Math.min(step,16-step);
          await new Promise((resolve,reject) => {
            const timeout = setTimeout(() => reject(Error("Missing native scroll")), 3000);
            root.addEventListener("scroll",() => {clearTimeout(timeout); resolve();},{once:true});
            if (picker) root.scrollLeft = -track*48;
            else root.scrollTop = track*48;
          });
          const cells = root.firstElementChild.children;
          if (cells.length !== 100 || reader.get("85") !== editor) throw Error("Lost retained cells");
          for (let i=0; i<cells.length; i++) {
            const index = track*10+i, node = cells[i];
            if (reader.get(String(index)) !== node || Number(node.dataset.glIndex) !== index)
              throw Error("Wrong visible order at "+index);
            if (picker && (node.ariaPosInSet !== String(index+1) || node.ariaSetSize !== "10000" ||
                node.ariaSelected !== String(index===0))) throw Error("Stale option at "+index);
          }
          if (picker && root.getAttribute("aria-activedescendant") !== (reader.get("0")?.id ?? null))
            throw Error("Wrong active descendant");
        }
        if (picker) {
          report.picker = {created,patched};
          patched = 0;
          control.update(items.slice(0,200).map(item => ({...item,label:"updated"})));
          if (editor.ariaSetSize !== "200" || editor.textContent !== "updated") throw Error("Stale picker data");
          report.updatePatches = patched;
        } else {
          report.editors = {created,patched,draft:[editor.value,editor.selectionStart,editor.selectionEnd,
            document.activeElement===editor]};
          // Change both ends in a single render, then restore the outer tracks.
          function resize(height,top) {
            patched = 0;
            root.style.height = height+"px";
            root.scrollTop = top;
            reader.refresh();
            const {start,end} = reader.visibleRange;
            if (start !== top/48*10 || end-start !== height/48*10 || editor !== reader.get("85"))
              throw Error("Incorrect retained range after resize");
            return patched;
          }
          report.resizePatches = [resize(384,48),resize(480,0)];
        }
      } finally {
        control.destroy();
        root.remove();
      }
    }
    // If the entire viewport falls before the first cell, a negative end
    // passed to Array.slice counts *backwards* from the end of the data.
    const root = document.body.appendChild(document.createElement("div"));
    root.style.cssText = "position:fixed;inset:0 auto auto 0;width:240px;height:96px;scrollbar-width:none";
    const list = mountLazyCollection(root,{items:items.slice(0,512),paddingStart:144,
      cellWidth:"fill",cellHeight:48,gap:0,create:() => document.createElement("div")});
    try {
      function sample(top) {
        root.scrollTop = top;
        list.refresh();
        const {start,end} = list.visibleRange;
        return [start,end,root.firstElementChild.childElementCount];
      }
      report.padded = {initial:sample(0),partial:sample(49),restored:sample(0)};
    } finally {
      list.destroy();
      root.remove();
    }
    return report;
  },src);
}

// Exercise just this replay from source or a versioned Web module directory.
// The installed consumer suite runs it again through the package entry point.
if (import.meta.main) {
  const dir = process.argv[2] ? resolve(process.argv[2]) : fileURLToPath(new URL("../../ports/web/",import.meta.url));
  const {outputFiles} = await build({entryPoints:[join(dir,"collections.mjs")],bundle:true,write:false,format:"esm"});
  const src = "data:text/javascript;base64," + Buffer.from(outputFiles[0].contents).toString("base64");
  const results = {};
  for (const engine of [chromium,webkit,firefox]) {
    const browser = await engine.launch();
    try {
      const page = await browser.newPage();
      await page.addStyleTag({path:join(dir,"layout.css")});
      const report = await checkCollectionScroll(page,src,process.argv[3]==="--baseline");
      assert.deepEqual((await page.pageErrors()).map(error => error.message),[]);
      results[engine.name()] = {version:browser.version(),...report};
    } finally { await browser.close(); }
  }
  console.log(JSON.stringify(results,null,2));
}
