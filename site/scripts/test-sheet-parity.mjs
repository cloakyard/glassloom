// Compare the SwiftUI catalog's two sheet positions at each device scale.
// The second optional module directory supplies the earlier CSS and controller.
import assert from "node:assert/strict";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";
import {waitForPresentation} from "./presentation-ready.mjs";

const output=resolve(process.argv[2] || "target/sheet-parity");
const root=process.argv[3]?resolve(process.argv[3]):fileURLToPath(new URL("../../ports/web/",import.meta.url));
const previous=process.argv[4] && resolve(process.argv[4]);
const devices=[
  {device:"iPhone",width:402,height:874,scale:3,stops:[302,812]},
  {device:"iPad",width:820,height:1180,scale:2,stops:[280,1128]},
];

async function sources(folder) {
  const {outputFiles}=await build({entryPoints:[join(folder,"presentation.mjs")],
    bundle:true,write:false,format:"iife",globalName:"controls"});
  return {script:outputFiles[0].text,css:await readFile(join(folder,"presentation.css"),"utf8")};
}

async function run(page,dir,{device,stops,height},module,before) {
  await page.setContent(`<!doctype html><meta charset="utf-8"><style>${module.css}
    :root { color-scheme:light dark }
    #body {position:absolute;top:50%;left:50%;translate:-50% -50%;text-align:center}
    button {font:inherit;min-height:44px}
    </style>
    <button id="show">Show sheet</button>
    <dialog class="gl-sheet gl-translucent" aria-label="Details">
      <div id="grip" aria-label="Sheet height"></div>
      <div id="body"><p>Details</p><button id="close">Close sheet</button></div>
    </dialog>`);
  await page.addScriptTag({content:module.script});
  await page.evaluate(detents=>{
    const source=document.querySelector("#show"),grip=document.querySelector("#grip");
    const changes=window.changes=[];
    window.dismissals=0;
    const sheet=controls.mountPresentation(document.querySelector("dialog"),{
      initial:grip,grip,closeButton:document.querySelector("#close"),detents,expandToEdges:true,
      onChange:v=>changes.push(v),onDismiss:()=>window.dismissals++});
    source.onclick=()=>sheet.open(source);
  },stops);
  const modal=page.getByRole("dialog",{name:"Details"}),grip=page.getByRole("slider",{name:"Sheet height"});
  const source=page.getByRole("button",{name:"Show sheet"});
  const button=modal.getByRole("button",{name:"Close sheet"});
  const focus=()=>page.evaluate(()=>document.activeElement.id);
  const capture=async (stage,index)=>{
    await waitForPresentation(modal);
    assert.equal(await focus(),"grip");
    const state=await grip.evaluate(node=>({
      value:+node.getAttribute("aria-valuenow"),min:+node.getAttribute("aria-valuemin"),
      max:+node.getAttribute("aria-valuemax"),orientation:node.getAttribute("aria-orientation"),
      changes:window.changes.slice()
    }));
    assert.deepEqual(state,{value:stops[index],min:stops[0],max:stops[1],orientation:"vertical",
      changes:index ? [stops[1]] : []});
    const box=await modal.boundingBox();
    assert.equal(box.height,stops[index]);
    const target=await grip.boundingBox();
    assert.ok(target.height>=44 && target.width>=44);
    if (!before) {
      assert.equal(box.y+box.height,height-(device==="iPad"?20:index?0:8));
      assert.equal(box.width,device==="iPad"?580:index?402:386);
    }
    await page.screenshot({path:join(dir,stage+".png")});
    return {box,target,...state};
  };
  await source.tap();
  await waitForPresentation(modal);
  await source.evaluate(node=>node.focus());
  assert.equal(await focus(),"grip","background captured modal focus");
  const initial=await modal.boundingBox();
  const touch=page.context().browser().browserType()===chromium
    ? await page.context().newCDPSession(page) : null;
  async function drag(delta) {
    const box=await grip.boundingBox();
    const x=box.x+box.width/2, y=box.y+box.height/2;
    if (touch) {
      const send=(type,dy=0)=>touch.send("Input.dispatchTouchEvent",
        {type,touchPoints:type==="touchEnd"?[]:[{x,y:y+dy}]});
      await send("touchStart");
      await send("touchMove",delta/2);
      await send("touchMove",delta);
      await send("touchEnd");
    } else {
      await page.mouse.move(x,y);
      await page.mouse.down();
      await page.mouse.move(x,y+delta,{steps:4});
      await page.mouse.up();
    }
  }
  await drag(42);
  const small=await capture("small",0);
  assert.deepEqual(small.box,initial);
  await drag(-.55*height);
  const large=await capture("large",1);
  if (touch) await touch.detach();
  await page.keyboard.press("Tab");
  assert.equal(await focus(),"close");
  await page.keyboard.press("Tab");
  assert.equal(await focus(),"grip");
  await page.keyboard.press("Shift+Tab");
  assert.equal(await focus(),"close");
  await page.keyboard.press("Space");
  assert.equal(await focus(),"show");
  await source.tap();
  await waitForPresentation(modal);
  await page.keyboard.press("End");
  await page.keyboard.press("Home");
  await page.keyboard.press("Escape");
  assert.equal(await focus(),"show");
  await source.tap();
  await waitForPresentation(modal);
  await button.tap();
  assert.equal(await focus(),"show");
  const final=await page.evaluate(()=>({changes:window.changes,dismissals:window.dismissals}));
  assert.deepEqual(final,{changes:[stops[1],stops[0],stops[1],stops[0]],dismissals:3});
  return {small,large,input:touch?"touch":"mouse",final};
}

for (const [name,folder] of [["after",root],["before",previous]]) {
  if (!folder) continue;
  const module=await sources(folder);
  const records=[];
  for (const engine of [chromium,firefox,webkit]) {
    const browser=await engine.launch();
    try {
      for (const spec of devices) for (const colorScheme of ["light","dark"]) {
        const {device,width,height,scale}=spec;
        const page=await browser.newPage({viewport:{width,height},deviceScaleFactor:scale,hasTouch:true,colorScheme});
        const dir=join(output,name,engine.name(),device,colorScheme);
        await mkdir(dir,{recursive:true});
        const report=await run(page,dir,spec,module,name==="before");
        records.push({engine:engine.name(),version:browser.version(),device,colorScheme,...report});
        await page.close();
      }
    } finally {await browser.close()}
    console.log(name,engine.name(),"passed both devices and appearances");
  }
  await writeFile(join(output,name,"trace.json"),JSON.stringify(records,null,2)+"\n");
}
