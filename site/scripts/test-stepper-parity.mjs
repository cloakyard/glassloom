// Exercise the documented linked field and both halves of the shipped stepper.
import {chromium,firefox,webkit} from "playwright";
import {build} from "esbuild";
import {fileURLToPath} from "node:url";
import {join} from "node:path";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import assert from "node:assert/strict";
import {tabKey} from "./tab-key.mjs";

const out = process.argv[2], root = process.argv[3] ?? fileURLToPath(new URL("../../ports/web/",import.meta.url));
assert(out, "Pass an output directory and optionally the versioned Web module folder.");
const {outputFiles} = await build({entryPoints:[join(root,"stepper.mjs")],bundle:true,
  write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
const css = await readFile(join(root,"layout.css"),"utf8");

async function check(page,dir) {
  await mkdir(dir,{recursive:true});
  await page.setContent(`<style>
    :root {color-scheme:light dark;background:light-dark(white,black);color:light-dark(black,white)}
    #step {position:absolute;left:100px;top:120px}
    </style><label>Quantity <input type="number" id="level" min="0" max="20" step="2" value="10"></label>
    <span id="step" role="group" aria-label="Adjust quantity">
      <button type="button" id="minus" aria-label="Decrease quantity">−</button>
      <button type="button" id="plus" aria-label="Increase quantity">+</button>
    </span>`);
  await page.addStyleTag({content:css});
  await page.addScriptTag({content:outputFiles[0].text});
  await page.evaluate(()=>{
    const find=id=>document.getElementById(id);
    const [field,decrement,increment]=["level","minus","plus"].map(find);
    const events=[];
    for (const type of ["input","change"]) field.addEventListener(type,()=>events.push([type,field.valueAsNumber]));
    window.stepper=controls.mountStepper(field,{decrement,increment,touchRepeat:true});
    window.readStepper=()=>({value:field.valueAsNumber,focus:document.activeElement.id,
      disabled:[decrement,increment].map(b=>b.getAttribute("aria-disabled")==="true"),
      held:document.querySelector("[data-gl-stepping]")?.id??"",events:events.splice(0)});
  });
  const tab=await tabKey(page);
  const field=page.getByRole("spinbutton",{name:"Quantity"});
  const group=page.getByRole("group",{name:"Adjust quantity"});
  const minus=group.getByRole("button",{name:"Decrease quantity"});
  const plus=group.getByRole("button",{name:"Increase quantity"});
  const boxes=await Promise.all([minus.boundingBox(),plus.boundingBox()]);
  for (const box of boxes) assert(box.width>=44 && box.height>=44);
  const {x,y,width,height}=boxes[1];
  const states={};
  const checkState=async (name,value,focus,changes=[],held="")=>{
    const state=states[name]=await page.evaluate(()=>window.readStepper());
    assert.equal(state.value,value,name);
    if(focus) assert.equal(state.focus,focus,name);
    assert.equal(state.held,held,name);
    assert.deepEqual(state.events,changes.flatMap(n=>[["input",n],["change",n]]),name);
    const disabled=[value===0,value===20].map(x=>x||name==="disabled");
    assert.deepEqual(state.disabled,disabled,name);
    assert.deepEqual([await minus.isDisabled(),await plus.isDisabled()],disabled,name);
  };
  const snap=name=>page.screenshot({path:join(dir,name+".png"),clip:{x:84,y:110,width:126,height:64}});
  await checkState("rest",10);
  await snap("rest");
  await plus.tap();
  await checkState("increment",12,null,[12]);
  await minus.tap();
  await checkState("decrement",10,null,[10]);
  await field.focus();
  await page.keyboard.press(tab);
  await checkState("focus",10,"minus");
  await snap("focus");
  await page.keyboard.press("Space");
  await checkState("space",8,"minus",[8]);
  await page.keyboard.press(tab);
  await page.keyboard.press("Enter");
  await checkState("enter",10,"plus",[10]);
  await page.mouse.move(x+width/2,y+height/2);
  await page.mouse.down();
  await checkState("down",12,"plus",[12],"plus");
  assert.equal(await plus.evaluate(el=>getComputedStyle(el).outlineStyle),"none");
  await snap("down");
  await page.waitForFunction(()=>document.querySelector("#level").value==="20",null,{timeout:3000});
  await checkState("limit",20,"plus",[14,16,18,20]);
  await page.mouse.up();
  await checkState("release",20,"plus");
  await page.keyboard.press("Enter");
  await checkState("blocked-high",20,"plus");
  assert.equal(await plus.evaluate(el=>getComputedStyle(el).outlineStyle),"solid");
  assert.equal(await plus.evaluate(el=>getComputedStyle(el).opacity),"1");
  await snap("limit");
  await minus.tap();
  await checkState("touch",18,null,[18]);
  const set=(value,disabled)=>page.evaluate(([value,disabled])=>{
    const field=document.querySelector("#level");
    field.value=value;
    field.disabled=disabled;
    window.stepper.refresh();
  },[value,disabled]);
  await set(0,false);
  await minus.focus();
  await page.keyboard.press("Space");
  await checkState("blocked-low",0,"minus");
  await set(10,false);
  await page.mouse.down();
  await checkState("before-disable",12,"plus",[12],"plus");
  await set(12,true);
  await page.waitForTimeout(560);
  await page.mouse.up();
  await checkState("disabled",12);
  await set(10,false);
  await plus.tap();
  await checkState("recovery",12,null,[12]);
  // Live host edits must not leave a replacement label hidden behind a glyph.
  const markers=()=>group.evaluate(el=>Array.from(el.children,b=>b.dataset.glStepSymbol??""));
  assert.deepEqual(await markers(),["minus","plus"]);
  await minus.evaluate(el=>{el.firstChild.data="Fewer"});
  await plus.evaluate(el=>{el.innerHTML="<span>+</span>"});
  assert.deepEqual(await markers(),["",""]);
  assert(await minus.getByText("Fewer").isVisible());
  assert(await plus.locator("span").isVisible());
  await minus.evaluate(el=>{el.textContent="-"});
  await plus.evaluate(el=>{el.textContent="+"});
  assert.deepEqual(await markers(),["minus","plus"]);
  if (page.context().browser().browserType()===chromium) {
    await page.emulateMedia({forcedColors:"active"});
    assert(await page.evaluate(()=>matchMedia("(forced-colors: active)").matches));
    for(const button of [minus,plus]){
      const style=await button.evaluate(el=>[parseFloat(getComputedStyle(el).fontSize),
        getComputedStyle(el,"::after").content]);
      assert(style[0]>0 && style[1]==="none");
    }
  }
  await page.evaluate(()=>window.stepper.destroy());
  assert.deepEqual(await markers(),["",""]);
  assert.equal(await group.locator("[aria-disabled],[data-gl-focus]").count(),0);
  return {tab,boxes,states};
}
for (const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    for(const theme of ["light","dark"]) {
      const page=await browser.newPage({colorScheme:theme,hasTouch:true,deviceScaleFactor:2,viewport:{width:390,height:844}});
      page.setDefaultTimeout(5000);
      const dir=join(out,engine.name(),theme);
      const result=await check(page,dir);
      await writeFile(join(dir,"trace.json"),JSON.stringify({version:browser.version(),...result},null,2)+"\n");
      console.log(engine.name(),theme,Object.keys(result.states).length,"states");
      await page.close();
    }
  }finally{await browser.close()}
}
