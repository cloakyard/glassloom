// Compare two packaged controls in one document. Record DOM changes in
// separate passes so observer overhead cannot amplify the timing difference.
import assert from "node:assert/strict";
import {readdir,readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const paths = process.argv.slice(2);
const table = paths.at(-1)==="--table";
if (table) paths.pop();
assert.equal(paths.length,2,"Expected two output directories from ports/web/build.mjs");
const assets = new Map();
const versions = [];
for (const path of paths) {
  const versionsHere = (await readdir(path)).filter(file=>/^glassloom-[a-f0-9]{16}$/.test(file));
  assert.equal(versionsHere.length,1);
  const [version] = versionsHere;
  versions.push(version);
  for (const name of await readdir(join(path,version))) {
    if (name.endsWith(".mjs") || name==="layout.css") {
      assets.set("/"+version+"/"+name,await readFile(join(path,version,name)));
    }
  }
}
assert.notEqual(...versions);
const [before,after] = versions;
assert.deepEqual(assets.get("/"+before+"/layout.css"),assets.get("/"+after+"/layout.css"));

async function setup(versions) {
  const packages = await Promise.all(versions.map(async v=>({
    ...await import("/"+v+"/index.mjs"),
    ...await import("/"+v+"/library.mjs"),
  })));
  const rows = Array.from({length:512},(_,i)=>({id:"r"+i,name:(i%3?"North ":"Lake ")+i}));
  const folders = Array.from({length:16},(_,i)=>({...rows[32*i],children:rows.slice(32*i+1,32*i+32)}));
  const keys = [...Array(12).fill("ArrowDown"),"End",...Array(6).fill("ArrowUp"),"Home"];
  const queries = ["n","no","north","north 1","north 11","north","n",""];
  window.measure = ({version,work,observe}) => {
    const {mountTree,mountLibrary} = packages[version];
    const host = document.body.appendChild(document.createElement("section"));
    const changes = [], states = [];
    let list, control, field;
    if (work==="tree") {
      list = host.appendChild(document.createElement("div"));
      control = mountTree(list,{sections:[{id:"s",name:"Places",items:folders}],expanded:folders.map(row=>row.id),
        branchLabel:({name,count,expanded})=>name+" "+count+(expanded?" open":" closed"),
        onChange:state=>changes.push(state.selection)});
    } else {
      host.innerHTML = '<input type=search><div role=listbox tabindex=0></div><span data-count></span>'+
        '<span data-empty></span><span data-title></span><span data-description></span><span data-totals></span>'+
        '<button data-previous></button><button data-next></button><button data-actions></button>'+
        '<div role=menu hidden><button data-review></button><button data-remove></button></div>';
      list = host.querySelector("[role=listbox]");
      field = host.querySelector("input");
      for (const {id,name} of rows) {
        const row = list.appendChild(document.createElement("div"));
        row.setAttribute("role","option");
        row.id = id;
        row.textContent = name;
        row.setAttribute("aria-label",name);
        row.dataset.preview = name;
      }
      list.firstElementChild.setAttribute("aria-selected","true");
      control = mountLibrary(host,row=>changes.push(row?.id ?? null));
    }
    const filtering = work==="filter";
    const events = filtering ? queries : keys;
    const observer = new MutationObserver(()=>{});
    try {
      list.style.cssText = "width:320px;height:260px;overflow:auto";
      (filtering ? field : list).focus();
      list.getBoundingClientRect();
      changes.length = 0;
      if (observe) observer.observe(list,{attributes:true,subtree:true,childList:true,characterData:true});
      const start = performance.now();
      for (const event of events) {
        if (filtering) {
          field.value = event;
          field.dispatchEvent(new InputEvent("input",{bubbles:true}));
        } else {
          document.activeElement.dispatchEvent(new KeyboardEvent("keydown",{key:event,bubbles:true,cancelable:true}));
        }
        list.getBoundingClientRect();
        if (observe) {
          const active = document.activeElement;
          const ids = selector => [...list.querySelectorAll(selector)].map(node=>node.dataset.key ?? node.id);
          states.push([list.scrollTop,active===field,active===list,active.dataset.key,ids('[aria-selected="true"]'),
            ids('[tabindex="0"]'),ids('[hidden][role="option"]'),list.getAttribute("aria-activedescendant"),
            host.querySelector("[data-title]")?.textContent,host.querySelector("[data-count]")?.textContent]);
        }
      }
      const ms = performance.now()-start;
      const writes = observer.takeRecords().filter(record=>record.target!==list).length;
      const selected = list.querySelectorAll('[aria-selected="true"]');
      if (selected.length!==1 || (selected[0].dataset.key ?? selected[0].id)!=="r0" ||
          document.activeElement!==(filtering ? field : work==="tree" ? selected[0] : list) ||
          list.querySelectorAll('[role="option"]:not([hidden]), [role="treeitem"]:not([hidden])').length!==rows.length)
        throw Error("Selection, focus or visibility changed");
      return {ms,writes,changes,states};
    } finally {
      observer.disconnect();
      control.destroy();
      host.remove();
    }
  };
}

async function setupTable(versions) {
  const packages = await Promise.all(versions.map(v=>import("/"+v+"/index.mjs")));
  const items = Array.from({length:10000},(_,i)=>({id:"r"+i,label:"Row "+i,value:i}));
  const offsets = [...Array.from({length:24},(_,i)=>i+1),...Array.from({length:24},(_,i)=>23-i)];
  window.measure = ({version,observe}) => {
    const host = document.body.appendChild(document.createElement("section"));
    host.style.cssText = "width:720px;height:508px";
    const states = [], changes = [];
    let patches = 0;
    const table = packages[version].mountTable(host,{label:"Inventory",items,density:"compact",selection:["r8"],
      columns:[{id:"label"},{id:"id"},{id:"value"},{id:"edit",create:()=>document.createElement("input"),
        patch(el,item) { patches++; el.setAttribute("aria-label",item.label); }}],
      onChange:state=>changes.push(state.cursor)});
    const grid = host.firstElementChild, body = grid.querySelector('[role="rowgroup"]');
    const observer = new MutationObserver(()=>{});
    function scroll(index) {
      body.scrollTop = 5+index*24;
      body.dispatchEvent(new Event("scroll"));
      body.getBoundingClientRect();
    }
    try {
      grid.focus();
      scroll(0);
      patches = 0;
      if (observe) observer.observe(body,{attributes:true,subtree:true,childList:true,characterData:true});
      const start = performance.now();
      for (const index of offsets) {
        scroll(index);
        if (observe) {
          const active = grid.getAttribute("aria-activedescendant");
          const mounted = [...body.querySelectorAll('[role="row"]')];
          if (document.activeElement!==grid || mounted.length!==20 || mounted[0].dataset.key!=="r"+index ||
              active!==(index<=8 ? mounted[8-index].id : null)) throw Error("Focus or active row changed");
          states.push([body.scrollTop,...mounted.map(node=>[node.dataset.key,node.dataset.glIndex,node.offsetTop,node.offsetHeight,
            ...["selected","rowindex","posinset","setsize","level","label"].map(key=>node.getAttribute("aria-"+key)),
            node.textContent,node.querySelector("input").getAttribute("aria-label")])]);
        }
      }
      const ms = performance.now()-start;
      return {ms,writes:observer.takeRecords().length,patches,changes,states};
    } finally {
      observer.disconnect();
      table.destroy();
      host.remove();
    }
  };
}

function median(values) {
  const sorted = [...values].sort((a,b)=>a-b);
  const middle = sorted.length/2;
  return (sorted[middle-1]+sorted[middle])/2;
}
const results = [];
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width:820,height:720}});
    await page.route("**/*",route=>{
      const path = new URL(route.request().url()).pathname;
      if (path==="/") return route.fulfill({contentType:"text/html",body:'<!doctype html><link rel="stylesheet" href="/'+
        after+'/layout.css"><style>[role=option] {height:32px} [role=option][aria-selected=true] {font-weight:bold}</style><body>'});
      return assets.has(path) ? route.fulfill({body:assets.get(path),contentType:path.endsWith(".css")?"text/css":"text/javascript"}) : route.abort();
    });
    await page.goto("http://127.0.0.1/");
    await page.evaluate(table ? setupTable : setup,versions);
    const result = {browser:engine.name(),version:browser.version()};
    for (const work of table ? ["table"] : ["tree","library","filter"]) {
      const samples = [[],[]], writes = [], states = [], patches = [];
      const changes = table ? [] : work==="filter" ? [...Array(7).fill(null),"r0"]
        : [...Array.from({length:12},(_,i)=>"r"+(i+1)),...Array.from({length:7},(_,i)=>"r"+(511-i)),"r0"];
      // One observed pass, then one untimed warmup pair, then eight
      // measured pairs alternating the order within each pair.
      for (let i=-2;i<8;i++) for (const version of i%2 ? [1,0] : [0,1]) {
        const sample = await page.evaluate(options=>window.measure(options),{version,work,observe:i===-2});
        assert.deepEqual(sample.changes,changes);
        if (i===-2) {
          writes.push(sample.writes);
          if (table) patches.push(sample.patches);
          states.push(sample.states);
        }
        if (i>=0) samples[version].push(Number(sample.ms.toFixed(3)));
      }
      assert.deepEqual(states[0],states[1]);
      if (table) assert.deepEqual(patches,[48*20,48]);
      else if (work!=="filter") assert.equal(writes[1],work==="tree"?80:40);
      assert(writes[0]>writes[1]);
      result[work] = {steps:table ? states[0].length : changes.length, writes, medianMs:samples.map(median),samplesMs:samples};
      if (table) result[work].patches = patches;
    }
    assert.deepEqual(await page.pageErrors(),[]);
    results.push(result);
  } finally { await browser.close(); }
}
console.log(JSON.stringify({before,after,results},null,2));
