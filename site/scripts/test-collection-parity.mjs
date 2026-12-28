// Exercise the public controllers and stylesheet directly, including a packaged build.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium, firefox, webkit} from "playwright";
import {tabKey} from "./tab-key.mjs";

const repo = fileURLToPath(new URL("../../", import.meta.url));
const dir = process.argv.slice(2).find(arg=>!arg.startsWith("--")) ?? join(repo,"ports/web");
const baseline = process.argv.includes("--baseline");
const {outputFiles} = await build({entryPoints:[join(dir,"collections.mjs")],
  bundle:true,write:false,format:"iife",globalName:"gl",loader:{".wgsl":"text"}});
const css = await readFile(join(dir,"layout.css"),"utf8");
const inputs = (await readFile(join(repo,"reference/interaction/sidebar.steps"),"utf8")).trim().split("\n");
const scrollInputs = (await readFile(join(repo,"reference/interaction/sidebar-scroll.steps"),"utf8")).trim().split("\n");
const scene = await readFile(join(repo,"site/src/components/GroupScene.astro"),"utf8");
const group = scene.slice(scene.indexOf("<details>")).replace("<details>", "<details open>");

async function shortTree(page) {
  return page.evaluate(async()=>{
    const items = Array.from({length:12},(_,i)=>({name:"Item "+i,id:String(i)}));
    const rows = items=>[{id:"notes",name:"Notes",items}];
    const changes = [];
    const root = document.querySelector("#tree");
    root.style.height = "126px";
    const api = gl.mountTree(root,{sections:rows(items),selection:"1",onChange:s=>changes.push(s.selection)});
    const sample = async()=>{
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      const active = document.activeElement, bounds = root.getBoundingClientRect();
      const box = active.getBoundingClientRect();
      return [active.dataset.key,box.top-bounds.top,box.bottom-bounds.top];
    };
    const first = root.querySelector('[data-key="1"]');
    first.focus();
    const start = await sample();
    api.update(rows(items.toReversed()));
    const moved = await sample();
    const retained = first === document.activeElement;
    api.update(rows(items),{selection:"11"});
    const last = await sample();
    // Ensure the selected last row starts on-screen even on the broken version.
    root.scrollTop = root.scrollHeight;
    api.update(rows(items.slice(0,-1)));
    const removed = await sample();
    root.scrollTop = 110;
    api.update(rows(items.slice(0,-1)));
    const manual = root.scrollTop;
    document.querySelector("#outside").focus();
    api.update(rows(items),{selection:"11"});
    const external = [document.activeElement.id,root.scrollTop];
    api.destroy();
    return {start,moved,retained,last,removed,manual,external,changes};
  });
}

async function fit(page) {
  // Cross the overflow boundary in both directions with a bordered host.
  const states=await page.evaluate(async()=>{
    const root=document.querySelector("#tree");
    root.style.border="2px solid";
    const sections=[{id:"s",name:"Notes",items:[{id:"a",name:"Day"},{id:"b",name:"Night"}]}];
    const api=gl.mountTree(root,{sections,selection:"a"});
    const samples=[];
    for(const height of [96,95,96,100,128,64]){
      root.style.height=height+"px";
      root.focus();
      for(const key of ["Home","End"]){
        document.activeElement.dispatchEvent(new KeyboardEvent("keydown",{key,bubbles:true}));
      }
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      samples.push([root.clientHeight,root.scrollHeight,root.scrollTop]);
    }
    api.destroy();
    root.style.removeProperty("border");
    return samples;
  });
  assert.deepEqual(states,[[96,96,0],[95,106,11],[96,96,0],[100,100,0],[128,128,0],[64,106,42]]);
  return states;
}

async function touch(page) {
  await page.setContent('<style>html{color-scheme:light dark} #folders{height:156px;width:248px}</style><div id="folders" aria-label="Folders"></div>');
  await page.addStyleTag({content:css});
  await page.addScriptTag({content:outputFiles[0].text});
  await page.evaluate(()=>{
    const sections=[{id:"library",name:"Library",items:[
      {id:"local",name:"Local",children:[{id:"recent",name:"Recent",badge:5},{id:"archive",name:"Archive"}]},
      {id:"saved",name:"Saved"}]}];
    window.changes=[];
    window.tree=gl.mountTree(document.querySelector("#folders"),{sections,selection:"saved",
      onChange:({selection})=>changes.push(selection)});
    window.filter=term=>tree.update(sections,{filter:term});
  });
  const root=page.getByRole("tree",{name:"Folders"});
  const local=root.getByRole("treeitem",{name:"Local"});
  await local.locator(".gl-disclosure").tap();
  assert.equal(await local.getAttribute("aria-expanded"),"true");
  const recent=root.getByRole("treeitem",{name:"Recent 5"});
  await recent.locator(".gl-badge").tap();
  assert.equal(await recent.getAttribute("aria-selected"),"true");
  const [level,size,position]=await recent.evaluate(node=>[node.ariaLevel,node.ariaSetSize,node.ariaPosInSet]);
  const {height}=await recent.boundingBox();
  const cursor=()=>page.evaluate(()=>[tree.value.selection,document.activeElement.dataset.key||document.activeElement.id]);
  const selected=await cursor();
  await page.evaluate(()=>filter("missing"));
  const empty=await cursor();
  assert.equal(await root.getByRole("treeitem").count(),0);
  await page.evaluate(()=>filter(""));
  const restored=await cursor();
  await page.evaluate(()=>document.querySelector("#folders").dir="rtl");
  await page.keyboard.press("ArrowRight");
  const parent=await cursor();
  const result=await page.evaluate(()=>({coarse:matchMedia("(any-pointer: coarse)").matches,changes}));
  return {...result,height,level,size,position,selected,empty,restored,parent};
}

async function sidebar(page,height=352) {
  await page.evaluate(height=>{
    const root = document.querySelector("#tree");
    root.style.height = height+"px";
    const item = (id,name,badge,children)=>({id:String(id),name,badge,children});
    const favorites = [item(1,"Inbox",12),item(2,"Saved")];
    const sections = [{id:"favorite",name:"Favorites",items:favorites},
      {id:"library",name:"Library",items:[
        item(3,"Local",0,[item(4,"Recent",5),item(5,"Archive")]),
        item(6,"Projects",0,[item(7,"Design",0,[item(8,"Icons",3)]),item(9,"Notes")])]}];
    window.api = gl.mountTree(root,{sections,selection:"1"});
    window.reorder = key=>{
      if(key==="m") favorites.reverse();
      if(key==="i") favorites.unshift(item(10,"Shared",103));
      if(key==="d") favorites.shift();
      api.update(sections);
    };
    window.original = root.querySelector('[data-key="2"]');
  },height);
  const root = page.getByRole("tree",{name:"Folders"});
  const report = {};
  for(const line of height===352 ? inputs : scrollInputs){
    const [step,key,y] = line.split(":");
    if(y) await root.click({position:{x:+key,y:+y}});
    else if(key?.length===1) await page.evaluate(key=>reorder(key),key);
    else if(key) await page.keyboard.press("Arrow"+key[0].toUpperCase()+key.slice(1));
    if(height!==352){
      report[step]=await root.evaluate(el=>[+api.value.selection,el.scrollTop,+document.activeElement.dataset.key||0]);
      continue;
    }
    report[step] = await root.evaluate(root=>{
      const visible = selector=>[...root.querySelectorAll(selector)].filter(node=>node.getClientRects().length);
      const rows = visible(".gl-item,.gl-section-title");
      const stops = visible('[tabindex="0"]');
      const selected = visible('[aria-selected="true"]');
      const box = selected[0]?.getBoundingClientRect();
      const area = root.getBoundingClientRect();
      const relative = el=>el.getBoundingClientRect().top-area.top;
      const heading = visible(".gl-section-title");
      const rectangles = rows.every((el,i)=>relative(el)===32*i && el.getBoundingClientRect().height===32);
      const labels=visible(".gl-item").map(el=>el.getAttribute("aria-label"));
      return {order:rows.map(el=>+(el.dataset.key||0)).join(","),bound:+api.value.selection,labels,
        selected:selected.map(el=>+el.dataset.key),center:box?box.top-area.top+box.height/2:null,
        headings:heading.map(el=>el.parentElement.getAttribute("aria-label")),rectangles,
        local:root.querySelector('[data-key="3"]').ariaExpanded,
        focus:+document.activeElement.dataset.key||0,stops:stops.map(el=>+el.dataset.key),
        saved:original===root.querySelector('[data-key="2"]')};
    });
    for(const name of ["Favorites","Library"]) assert.equal(await root.getByRole("group",{name}).count(),1);
    if(step==="inserted") assert(await root.getByRole("treeitem",{name:"Shared 103"}).isVisible());
    if(step==="icons") assert(await root.getByRole("treeitem",{name:"Icons 3",selected:true}).isVisible());
  }
  if(height!==352 && !baseline){
    await root.press("End");
    await root.evaluate(el=>el.style.height="256px");
    await page.waitForFunction(()=>{
      const el=document.querySelector("#tree");
      return el.scrollHeight===el.clientHeight && !el.hasAttribute("data-gl-tree-inset");
    });
    await root.evaluate((el,h)=>el.style.height=h+"px",height);
    await root.press("End");
    await page.evaluate(()=>api.update([{id:"s",name:"Places",items:[{id:"6",name:"Projects"}]}]));
    assert(await root.evaluate(el=>el.scrollHeight===el.clientHeight && !el.hasAttribute("data-gl-tree-inset")));
  }
  await page.evaluate(()=>api.destroy());
  assert.equal(await page.locator("#tree").getAttribute("data-gl-tree-inset"),null);
  return report;
}

async function fields(page) {
  const result = await page.evaluate(()=>{
    const host = document.querySelector("#drafts");
    const list = gl.mountForEach(host,({id})=>{
      const input=document.createElement("input");
      input.setAttribute("aria-label",id);
      return input;
    });
    const inbox={id:"Inbox"}, saved={id:"Saved"}, shared={id:"Shared"};
    list.update([inbox,saved]);
    const field=list.get("Saved");
    field.value="Cliff walk";
    field.focus();
    field.setSelectionRange(1,6,"backward");
    const reports=[];
    const order=()=>[...host.children].map(node=>node.getAttribute("aria-label"));
    for(const rows of [[saved,inbox],[shared,saved,inbox],[saved,inbox],[inbox,saved]]){
      list.update(rows);
      reports.push([order(),list.get("Saved")===field,document.activeElement===field,field.value,
        field.selectionStart,field.selectionEnd,field.selectionDirection]);
    }
    let rejected=false;
    try{list.update([shared,shared])}catch(e){rejected=e instanceof TypeError}
    const unchanged = JSON.stringify(order())===JSON.stringify(["Inbox","Saved"]);
    list.destroy();
    return {reports,rejected,unchanged,empty:!host.childElementCount};
  });
  return result;
}

async function groups(page) {
  await page.setContent(group);
  await page.addStyleTag({content:css});
  const row = page.locator(".gl-row.grouped");
  assert.equal(await row.getByRole("group").count(),0);
  const result = {};
  for(const key of ["wide","compact","mirrored","restored"]){
    result[key]=await row.evaluate((el,key)=>{
      const markers=el.closest("#markers");
      markers.dir=key==="mirrored"?"rtl":"ltr";
      markers.toggleAttribute("data-compact",key==="compact");
      const origin=markers.getBoundingClientRect();
      return Object.fromEntries([...el.querySelectorAll("button")].map(button=>{
        const b=button.getBoundingClientRect();
        return [button.getAttribute("aria-label"),[b.left-origin.left,b.top-origin.top,b.right-origin.left,b.bottom-origin.top]];
      }));
    },key);
  }
  const tab=await tabKey(page);
  const focus=[];
  await row.getByRole("button",{name:"group-a"}).focus();
  const inspect=()=>page.evaluate(()=>document.activeElement.getAttribute("aria-label"));
  focus.push(await inspect());
  for(const key of [tab,tab,"Shift+"+tab]){
    await page.keyboard.press(key);
    focus.push(await inspect());
  }
  await row.locator(".gl-group").evaluate(el=>el.hidden=true);
  assert.equal(await row.getByRole("button").count(),1);
  await row.locator(".gl-group").evaluate(el=>el.hidden=false);
  assert.equal(await row.getByRole("button").count(),3);
  return {result,focus};
}

const report={};
for(const engine of [chromium,firefox,webkit]){
  const browser=await engine.launch();
  try{
    const row=report[engine.name()]={version:browser.version()};
    for(const colorScheme of ["light","dark"]){
      const page=await browser.newPage({colorScheme,viewport:{width:720,height:720},deviceScaleFactor:2});
      page.setDefaultTimeout(3000);
      const errors=[];
      page.on("pageerror",e=>errors.push(e.message));
      await page.setContent('<style>html{color-scheme:light dark} #tree{width:248px}</style><button id="outside">Start</button><div id="tree" aria-label="Folders"></div><div id="drafts"></div>');
      await page.addStyleTag({content:css});
      await page.addScriptTag({content:outputFiles[0].text});
      const test=row[colorScheme]={short:await shortTree(page)};
      if(colorScheme==="light"){
        test.scroll={};
        for(const height of [192,215]) test.scroll[height]=await sidebar(page,height);
      }
      if(!baseline){
        test.fit=await fit(page);
        test.sidebar=await sidebar(page);
        test.fields=await fields(page);
        test.groups=await groups(page);
        const mobile=await browser.newPage({colorScheme,hasTouch:true,viewport:{width:390,height:844},deviceScaleFactor:2});
        mobile.setDefaultTimeout(3000);
        mobile.on("pageerror",e=>errors.push(e.message));
        test.touch=await touch(mobile);
        await mobile.close();
      }
      assert.deepEqual(errors,[]);
      await page.close();
      console.error(engine.name(),colorScheme,"finished");
    }
  }finally{await browser.close()}
}
console.log(JSON.stringify(report,null,2));
