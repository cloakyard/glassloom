// Replay the shipped tab controllers without a site or compositor service.
import assert from "node:assert/strict";
import {build} from "esbuild";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium, firefox, webkit} from "playwright";
import {tabKey} from "./tab-key.mjs";

const baseline = process.argv.includes("--baseline");
const root = process.argv[2] ?? fileURLToPath(new URL("../../ports/web",import.meta.url));
const {outputFiles} = await build({entryPoints:[join(root,"navigation.mjs")],
  bundle:true,write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
const sheets = await Promise.all(["layout.css","editor.css"].map(name => readFile(join(root,name),"utf8")));
const fixture = `<style>html{color-scheme:light dark} body{margin:20px;} #views{width:336px}</style>
  <button id="previous">Previous</button>
  <div id="views"><div role="tablist" aria-label="Photo views" data-gl-section="photos">
    <button id="library" role="tab" aria-controls="shelf" aria-selected="true"><span>Library</span></button>
    <button id="folders" role="tab" aria-controls="files"><span>Folders</span></button>
    <button id="saved" role="tab" aria-controls="items" aria-label="Saved, 3 unread"><span>Saved</span><small aria-hidden="true">3</small></button>
  </div></div>
  <div id="shelf" role="tabpanel" aria-labelledby="library">All photos</div>
  <div id="files" role="tabpanel" aria-labelledby="folders">Collections</div>
  <div id="items" role="tabpanel" aria-labelledby="saved">Favorites</div>`;

async function install(page, dock, redirect) {
  await page.setContent(fixture);
  for (const content of sheets) await page.addStyleTag({content});
  await page.addScriptTag({content:outputFiles[0].text});
  await page.evaluate(({dock,redirect})=>{
    const root=document.getElementById("views");
    window.actions=[];
    const onChange=key=>{
      actions.push(key);
      if(redirect && key==="folders") document.getElementById("saved").focus();
    };
    window.ctrl=dock ? controls.mountTabDock(root,{adaptive:{container:document.documentElement},onChange})
      : controls.mountTabs(root.firstElementChild,onChange);
    window.read=()=>({
      active:ctrl.value, focus:document.activeElement.id, panels:[...document.querySelectorAll('[role="tabpanel"]:not([hidden])')].map(el=>el.id),
      stops:[...root.querySelectorAll('[role="tab"][tabindex="0"]')].map(el=>el.id),
      changes:actions.splice(0),
    });
  },{dock,redirect});
}
async function repeat(page,dock) {
  await install(page,dock,true);
  await page.locator("#folders").focus();
  await page.keyboard.down("Enter");
  await page.keyboard.down("Enter");
  await page.keyboard.up("Enter");
  const state=await page.evaluate(()=>read());
  assert.deepEqual(state.changes,baseline ? ["folders","saved"] : ["folders"]);
  assert.equal(state.focus,"saved");
  assert.equal(state.active,baseline ? "saved" : "folders");
  await page.keyboard.press("Enter");
  const next=await page.evaluate(()=>read());
  assert.deepEqual(next.changes,baseline ? [] : ["saved"]);
  await page.evaluate(()=>ctrl.destroy());
  return {held:state, next};
}

async function suspended(page,dock) {
  await install(page,dock,false);
  if (!dock) await page.evaluate(()=>{
    const wrapper=document.createElement("span");
    wrapper.id="wrapper";
    folders.before(wrapper);
    wrapper.append(folders);
  });
  const target=page.locator("#folders");
  for (const input of ["mouse","Space"]) {
    for (const selector of ["#folders","[role=tablist]",...(dock ? [] : ["#wrapper"])]) {
      if (input==="mouse") { await target.hover(); await page.mouse.down(); }
      else { await target.focus(); await page.keyboard.down("Space"); }
      // Disable and reopen before the same release, even in a single task.
      await page.locator(selector).evaluate(el=>{
        el.setAttribute("aria-disabled","true");
        el.removeAttribute("aria-disabled");
      });
      if (input==="mouse") await page.mouse.up();
      else await page.keyboard.up("Space");
      const {focus,...state}=await page.evaluate(()=>read());
      assert.deepEqual(state,{active:"library",panels:["shelf"],stops:["library"],changes:[]},input+" "+selector);
    }
    if (input==="mouse") await target.click();
    else await target.press("Space");
    assert.deepEqual((await page.evaluate(()=>read())).changes,["folders"]);
    await page.evaluate(dock=>ctrl.update(dock ? {selection:"library"} : "library"),dock);
  }
  if (!dock) {
    await page.evaluate(()=>wrapper.setAttribute("aria-disabled","true"));
    await page.locator("#library").press("ArrowRight");
    assert.deepEqual((await page.evaluate(()=>read())).changes,["saved"]);
  }
  await page.evaluate(()=>ctrl.destroy());
}

async function exercise(page) {
  await install(page,true,false);
  const result = {};
  const group=page.getByRole("tablist",{name:"Photo views"});
  const names={library:"Library",folders:"Folders",saved:"Saved, 3 unread"};
  const panels={library:"shelf",folders:"files",saved:"items"};
  const tab=key=>group.getByRole("tab",{name:names[key],exact:true});
  const boxes=await Promise.all(Object.keys(names).map(key=>tab(key).boundingBox()));
  assert(boxes.every(b=>b.width>=44 && b.height>=44));
  const check=async (name,id,changes=[],focus=id)=>{
    const state=await page.evaluate(()=>read());
    assert.deepEqual(state,{active:id,focus,panels:[panels[id]],stops:[id],changes},name);
    assert.equal(await group.getByRole("tab",{selected:true}).count(),1);
    assert.equal(await tab(id).getAttribute("aria-selected"),"true");
    assert(await page.getByRole("tabpanel",{name:names[id],exact:true}).isVisible());
    result[name]=state;
  };
  await page.locator("#previous").focus();
  await page.keyboard.press(await tabKey(page));
  await check("entry","library");
  await page.keyboard.press("ArrowRight");
  await check("next","folders",["folders"]);
  await page.keyboard.press("Space");
  await check("reselect","folders");
  await page.evaluate(()=>{folders.setAttribute("aria-disabled","true");ctrl.update()});
  await check("fallback","library");
  assert(await tab("folders").isDisabled());
  await page.evaluate(()=>folders.click());
  await check("blocked","library");
  await page.keyboard.press("ArrowRight");
  await check("skip","saved",["saved"]);
  await page.keyboard.press("ArrowRight");
  await check("wrap","library",["library"]);
  await page.evaluate(()=>{folders.removeAttribute("aria-disabled");views.dir="rtl";ctrl.update()});
  await page.keyboard.press("ArrowLeft");
  await check("mirrored","folders",["folders"]);
  await page.keyboard.press("End");
  await check("end","saved",["saved"]);
  await page.keyboard.press("Home");
  await check("home","library",["library"]);
  await page.evaluate(()=>{views.dir="ltr";ctrl.update()});
  await tab("saved").locator("small").tap();
  await check("badge","saved",["saved"]);
  await page.waitForTimeout(600);
  const center=b=>[b.x+b.width/2,b.y+b.height/2];
  await page.mouse.move(...center(boxes[2]));
  await page.mouse.down();
  await page.mouse.move(...center(boxes[0]),{steps:8});
  await page.waitForTimeout(260);
  await check("hold","saved");
  const position=()=>page.evaluate(()=>{
    const rect=ctrl.indicator.getBoundingClientRect();
    const center=rect.x+rect.width/2;
    return ["library","folders","saved"].find(key=>{
      const b=document.getElementById(key).getBoundingClientRect();
      return b.left<center && center<b.right;
    });
  });
  const preview=await position();
  assert.equal(preview,"library");
  await page.mouse.up();
  await page.waitForTimeout(640);
  await check("release","library",["library"]);
  assert.equal(await position(),"library");
  await page.mouse.move(...center(boxes[0]));
  await page.mouse.down();
  await page.mouse.move(...center(boxes[2]),{steps:8});
  await page.keyboard.press("Escape");
  await page.mouse.up();
  await page.waitForTimeout(640);
  await check("cancel","library");
  const settled=await position();
  assert.equal(settled,"library");
  await page.evaluate(()=>ctrl.destroy());
  return {boxes,preview,settled,result};
}

const report={};
for(const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    const data=report[engine.name()]={version:browser.version()};
    for(const theme of ["light","dark"]){
      const page=await browser.newPage({viewport:{width:390,height:844},hasTouch:true,
        colorScheme:theme,deviceScaleFactor:2});
      page.setDefaultTimeout(3000);
      const row=data[theme]={};
      row.flat=await repeat(page,false);
      row.dock=await repeat(page,true);
      if(!baseline) {
        await suspended(page,false);
        await suspended(page,true);
        row.navigation=await exercise(page);
      }
      await page.close();
      console.error(engine.name(),theme,"passed");
    }
  }finally{await browser.close()}
}
console.log(JSON.stringify(report,null,2));
