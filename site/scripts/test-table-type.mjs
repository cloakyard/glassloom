// Exercise live type changes in the public Web table, including an editor
// on the last visible track when the header grows.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";

const root = process.argv[2] || fileURLToPath(new URL("../../ports/web",import.meta.url));
const baseline = process.argv[3] === "--baseline";
const css = await readFile(resolve(root,"layout.css"),"utf8");
const {outputFiles} = await build({entryPoints:[resolve(root,"table.mjs")],
  bundle:true,write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"}});

async function exercise({dir,density}) {
  const frame = () => new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
  const root = document.documentElement, host = document.querySelector("main");
  const scale = async size=>{
    root.style.fontSize = size+"px";
    await frame();
  };
  root.dir = dir;
  await scale(16);
  const items = Array.from({length:10000},(_,i)=>({id:"r"+i,label:i ? "Map "+i : "東京 · مرفأ"}));
  let patches = 0;
  const table = controls.mountTable(host,{label:"Map list",items,density,reorderableColumns:true,
    columns:[{id:"label",label:"Map",width:280}, {id:"value",label:"Value",sortable:false,
      create:()=>document.createElement("input"),patch:(el,item)=>{ patches++; el.value=item.label; }}]});
  const grid = host.firstElementChild, body = grid.querySelector(".gl-table-body");
  const rows = ()=>[...grid.querySelectorAll(".gl-table-row")];
  const title = grid.querySelector(".gl-table-title");
  const active = ()=>document.getElementById(grid.getAttribute("aria-activedescendant"));
  const key = key=>grid.dispatchEvent(new KeyboardEvent("keydown",{key,bubbles:true,cancelable:true}));
  const visible = row=>{
    const viewport = body.getBoundingClientRect(), box = row?.getBoundingClientRect();
    return box && box.top>=viewport.top-1 && box.bottom<=viewport.bottom+1;
  };
  const metrics = ()=>{
    const row = rows()[0], label = row.querySelector(".gl-table-text");
    const style = el=>parseFloat(getComputedStyle(el).fontSize);
    const range = document.createRange();
    range.selectNodeContents(label);
    const line = range.getBoundingClientRect(), bounds = row.getBoundingClientRect();
    return {heading:style(title),text:style(label),header:title.offsetHeight,row:row.offsetHeight,
      fits:line.top>=bounds.top-1 && line.bottom<=bounds.bottom+1 &&
           title.scrollHeight<=title.clientHeight+1 && title.scrollWidth<=title.clientWidth+1,
      mounted:rows().length};
  };
  async function resizeEditor(size) {
    const draftRow = rows().filter(visible).at(-1), edit = draftRow.querySelector("input");
    edit.focus({preventScroll:true});
    edit.value = "Pending edit";
    edit.setSelectionRange(1,6);
    await scale(size);
    const editorKept = edit===document.activeElement && edit.value==="Pending edit" &&
      edit.selectionStart===1 && edit.selectionEnd===6 && visible(draftRow);
    grid.focus();
    key("Home");
    return {editorKept,...metrics()};
  }
  function contrast() {
    const row = active();
    const ink = getComputedStyle(row).color;
    const fill = getComputedStyle(row,"::before").backgroundColor;
    function luminance(color) {
      const [r,g,b] = color.match(/\d+/g).map(x=>x<=10 ? x/3294.6 : ((x/255+.055)/1.055)**2.4);
      return .2126*r+.7152*g+.0722*b;
    }
    return (luminance(ink)+.05)/(luminance(fill)+.05);
  }
  try {
    const regular = metrics();
    const large = await resizeEditor(32);
    const ratio = contrast();
    key("PageDown");
    const page = table.value.cursor;
    const pageSize = Math.max(1,Math.floor(body.clientHeight/large.row));
    key("End");
    const selected = ()=>active()?.dataset.key==="r9999" && visible(active());
    const end = selected();
    await scale(16);
    const restored = metrics();
    const returned = selected();
    key("Home");
    const extra = await resizeEditor(48);
    await scale(16);
    grid.blur();
    body.scrollTop = 5 + 100*regular.row + regular.row/2;
    body.dispatchEvent(new Event("scroll"));
    await scale(32);
    const anchor = rows()[0].dataset.key;
    const fraction = (body.scrollTop-5)/large.row-100;
    // Each scroll should patch just the row entering the viewport.
    patches = 0;
    for (let i=1;i<=48;i++) {
      body.scrollTop += i<=24 ? large.row : -large.row;
      body.dispatchEvent(new Event("scroll"));
    }
    return {regular,large,extra,restored,ratio,page,pageSize,end,returned,anchor,fraction,patches};
  } finally { table.destroy(); }
}

const results = [];
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    for (const density of ["compact","comfortable"]) {
      const touch = density==="comfortable";
      const page = await browser.newPage({hasTouch:touch,colorScheme:touch?"dark":"light"});
      await page.setContent('<!doctype html><style>main {width:480px;height:249px} input {min-width:0;width:100%}</style><main></main>');
      await page.addStyleTag({content:css});
      await page.addScriptTag({content:outputFiles[0].text});
      for (const dir of ["ltr","rtl"]) {
        const row = {engine:engine.name(),version:browser.version(),density,dir,...await page.evaluate(exercise,{dir,density})};
        const {regular,large,extra,restored,ratio,page:key,pageSize,end,returned,anchor,fraction} = row;
        results.push(row);
        if (baseline) continue;
        const reason = JSON.stringify(row);
        assert.deepEqual([regular.header,regular.row,regular.heading,regular.text],touch?[44,44,12,14]:[28,24,12,13],reason);
        assert.deepEqual([large.heading,large.text],[2*regular.heading,2*regular.text],reason);
        assert.deepEqual([extra.heading,extra.text],[3*regular.heading,3*regular.text],reason);
        assert.ok(extra.fits && extra.mounted<regular.mounted && ratio>=4.5,reason);
        assert.ok(regular.fits && large.fits && large.mounted<=regular.mounted && regular.mounted<=10,reason);
        assert.ok(large.editorKept && extra.editorKept && end && returned && key==="r"+pageSize,reason);
        assert.deepEqual([restored.row,restored.header],[regular.row,regular.header],reason);
        assert.ok(anchor==="r100" && Math.abs(fraction-.5)<.04,reason);
        assert.equal(row.patches,48,reason);
      }
      await page.close();
    }
  } finally { await browser.close(); }
}
console.log(JSON.stringify(results,null,2));
