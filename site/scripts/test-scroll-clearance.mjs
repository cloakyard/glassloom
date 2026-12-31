// Exercise the shipped CSS with full-width targets. Overlay scrollbars do
// not affect clientWidth, so checking only for horizontal overflow misses them.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {build} from "esbuild";
import {chromium, firefox, webkit} from "playwright";

const folder = process.argv[2] ?? "ports/web";
const styles = await Promise.all(["layout","editor","documents","commands","presentation"]
  .map(name=>readFile(join(folder, name+".css"), "utf8")));
const {outputFiles} = await build({entryPoints:[join(folder,"search.mjs")],
  bundle:true,write:false,format:"iife",globalName:"controls"});

// Filtering must restore the full highlight without moving the popup.
async function filter(boxSizing) {
  document.documentElement.style.fontSize = "100%";
  document.body.innerHTML = '<input role="combobox" value="la"><div id="hits" role="listbox" class="gl-suggestions" hidden></div>';
  const list = document.querySelector("#hits"), gaps = [], widths = [], errors = [];
  const report = event=>errors.push(event.message);
  window.addEventListener("error",report);
  list.style.cssText = "width:240px;box-sizing:"+boxSizing;
  let count = 2;
  const search = controls.mountSearch(document.body,{
    matches:()=>Array.from({length:count},(_,id)=>({id,name:"Lake "+id})),
  });
  document.querySelector("input").focus();
  for (count of [2,8,7,1]) {
    search.refresh();
    await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
    const box = list.getBoundingClientRect(), first = list.firstElementChild.getBoundingClientRect();
    widths.push(box.width);
    gaps.push(first.left-box.left-list.clientLeft);
  }
  search.destroy();
  window.removeEventListener("error",report);
  return {errors,gaps,widths:new Set(widths).size};
}

function inspect({dir, scale}) {
  document.documentElement.dir = dir;
  document.documentElement.style.fontSize = scale+"%";
  const inset = matchMedia("(pointer: coarse)").matches ? 8 : 14;
  const failures = [];
  const ports = [
    ["gl-command-popup"], ["gl-overflow gl-popover"], ["gl-row-menu"], ["gl-suggestions"],
    ["gl-sheet"], ["gl-cover"], ["gl-tree"], ["gl-results","gl-index gl-popover"],
    ["gl-body","gl-inspector"], ["","gl-recent"], ["","gl-library"], ["","columns"],
  ];
  for (const [name,parent] of ports) {
    const host = document.createElement("section"), port = document.createElement("div");
    host.className = parent ?? "";
    host.style.cssText = "width:240px;height:220px";
    if (parent==="columns") {
      host.dataset.glColumns = "";
      port.dataset.glColumn = "";
    }
    port.className = name;
    port.style.cssText = "height:106px;max-height:106px;min-height:0";
    for (let i=0;i<9;i++) {
      const row = document.createElement(["gl-tree","gl-suggestions"].includes(name) ? "div" : "button");
      row.textContent = "Item "+i;
      row.tabIndex = 0;
      row.style.minHeight = "44px";
      if (name==="gl-tree") row.className = "gl-item";
      else if (row.localName==="button") row.style.width = "100%";
      if (name==="gl-results") row.className = "gl-result";
      if (name==="gl-suggestions") row.setAttribute("role","option");
      if (name.includes("overflow")) row.setAttribute("role","menuitem");
      port.append(row);
    }
    host.append(port);
    document.body.replaceChildren(host);
    for (const row of [port.firstElementChild,port.lastElementChild]) {
      row.focus({preventScroll:true});
      row.scrollIntoView({block:"nearest",behavior:"instant"});
      const box = row.getBoundingClientRect(), rect = port.getBoundingClientRect();
      const left = rect.left+port.clientLeft, top = rect.top+port.clientTop;
      const start = box.left-left, end = left+port.clientWidth-box.right;
      const gap = dir==="rtl" ? start : end;
      const leading = dir==="rtl" ? end : start;
      if (gap<inset-.5 || leading<(name==="gl-tree"?10:inset)-.5 || port.scrollWidth>port.clientWidth+1 || box.width<44 ||
          box.top<top-1 || box.bottom>top+port.clientHeight+1 ||
          (row===port.lastElementChild && !port.scrollTop))
        failures.push({port:name||parent,gap,top:box.top-top,bottom:top+port.clientHeight-box.bottom});
    }
  }
  return {inset,checks:ports.length*2,failures};
}

for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch({ignoreDefaultArgs:["--hide-scrollbars"]});
  try {
    for (const hasTouch of [false,true]) {
      const page = await browser.newPage({hasTouch,viewport:{width:390,height:600}});
      await page.setContent("<!doctype html><style>"+styles.join("\n")+"</style><body>");
      await page.addScriptTag({content:outputFiles[0].text});
      for (const dir of ["ltr","rtl"]) for (const scale of [100,200]) {
        const result = await page.evaluate(inspect,{dir,scale});
        console.log(JSON.stringify({engine:engine.name(),hasTouch,dir,scale,...result}));
        if (!process.argv.includes("--baseline")) assert.deepEqual(result.failures,[]);
      }
      if (!process.argv.includes("--baseline")) {
        const inset = await page.evaluate(()=>matchMedia("(pointer: coarse)").matches ? 8 : 14);
        for (const sizing of ["border-box","content-box"])
          assert.deepEqual(await page.evaluate(filter,sizing),{errors:[],gaps:[5,inset,inset,5],widths:1});
      }
      await page.close();
    }
  } finally { await browser.close(); }
}
