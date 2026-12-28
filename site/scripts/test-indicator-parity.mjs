// Replay the compact SwiftUI trip readings with the actual Web indicators.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";
import {tabKey} from "./tab-key.mjs";

const out = process.argv[2], root = process.argv[3] ?? fileURLToPath(new URL("../../ports/web/",import.meta.url));
assert(out,"Give the output directory, optionally followed by the versioned Web module folder.");
const css = await readFile(join(root,"layout.css"),"utf8");
const {outputFiles} = await build({entryPoints:[join(root,"controls.mjs")],bundle:true,write:false,
  globalName:"controls",format:"iife",loader:{".wgsl":"text"}});

async function replay(page,folder,theme,engine) {
  await mkdir(folder,{recursive:true});
  await page.setContent(`<style>
      :root {color-scheme:${theme}}
      #group {margin-block:14px; padding:8px; width:288px; background:light-dark(#f2f2f7,#1c1c1e)}
      #group > * {width:100%;margin:0}
      #group > meter {margin-top:12px}
      #plain {margin-block:14px; padding:8px;background:light-dark(white,black);width:788px}
      #plain > * {width:100%;margin:0}
    </style>
    <button id="change">Change</button>
    <div id="group">
      <progress class="gl-progress" value="1" max="4" aria-label="Distance"></progress>
      <meter class="gl-gauge" min="10" max="18" value="12" aria-label="Fuel"></meter>
    </div>
    <button id="after">Continue</button>
    <div id="plain"><progress class="gl-progress" value=".65" aria-label="Writing"></progress></div>`);
  await page.addStyleTag({content:css});
  await page.addScriptTag({content:outputFiles[0].text});
  await page.evaluate(()=>{
    const [progress,meter]=document.getElementById("group").children;
    window.setLevel = ratio=>{
      controls.setIndicator(progress,ratio*4);
      controls.setIndicator(meter,10+ratio*8);
    };
    window.edits = 0;
    for (const el of [progress,meter]) for(const name of ["input","change"])
      el.addEventListener(name,()=>window.edits++);
    document.getElementById("change").onclick=()=>window.setLevel(progress.value===1 ? .75 : .25);
  });
  const group=page.locator("#group"), change=page.locator("#change");
  const distance=group.getByRole("progressbar",{name:"Distance"});
  const fuel=group.getByRole("meter",{name:"Fuel"});
  const tab=await tabKey(page);
  const cdp=engine===chromium ? await page.context().newCDPSession(page) : null;
  const samples={};
  async function record(key,level,focus) {
    assert.equal(await distance.count(),1);
    assert.equal(await fuel.count(),1);
    const row=samples[key]=await group.evaluate(parent=>({
      focus:document.activeElement.id,
      edits:window.edits,
      values:Array.from(parent.children,el=>[el.min??0,el.value,el.max,el.tabIndex]),
    }));
    assert.deepEqual(row.values,[[0,4*level,4,-1],[10,10+8*level,18,-1]],key);
    assert.equal(row.edits,0,key);
    if(focus) assert.equal(row.focus,focus,key);
    if(cdp) {
      const {nodes}=await cdp.send("Accessibility.getFullAXTree");
      row.tree=["Distance","Fuel"].map(label=>{
        const node=nodes.find(n=>n.name?.value===label && !n.ignored);
        const prop=name=>node.properties.find(p=>p.name===name)?.value.value;
        return [node.name.value,node.role.value,prop("valuemin"),node.value.value,prop("valuemax"),!!prop("focusable")];
      });
      assert.deepEqual(row.tree,[["Distance","progressbar",0,4*level,4,false],["Fuel","meter",10,10+8*level,18,false]]);
    }
    await group.screenshot({path:join(folder,key+".png")});
  }
  await change.focus();
  await record("quarter",.25,"change");
  await page.keyboard.press(tab);
  await record("forward",.25,"after");
  await page.keyboard.press("Shift+"+tab);
  await page.keyboard.press("Space");
  await record("three-quarters",.75,"change");
  await distance.tap();
  await fuel.click();
  await record("passive",.75);
  await change.tap();
  await record("return",.25);
  await change.focus();
  for (const [key,level] of [["empty",-1],["half",.5],["full",2],["reverse",.25],["reset",0]]) {
    await page.evaluate(n=>window.setLevel(n),level);
    await record(key,Math.max(0,Math.min(1,level)),"change");
  }
  await group.evaluate(el=>el.dir="rtl");
  await page.evaluate(()=>window.setLevel(.75));
  await record("rtl",.75,"change");
  for(const width of [370,788]) {
    const plain=page.locator("#plain");
    await plain.evaluate((el,w)=>el.style.width=w+"px",width);
    await plain.screenshot({path:join(folder,"plain-"+width+".png")});
  }
  // A task with an unknown total must stop exposing the old number.
  const wait=await distance.evaluate(el=>{
    el.removeAttribute("value");
    return [el.position,el.matches(":indeterminate")];
  });
  assert.deepEqual(wait,[-1,true]);
  if(cdp) {
    const {nodes}=await cdp.send("Accessibility.getFullAXTree");
    const node=nodes.find(n=>n.name?.value==="Distance" && !n.ignored);
    assert.equal(node.role.value,"progressbar");
    assert.equal(node.value,undefined);
  }
  await page.evaluate(()=>window.setLevel(.5));
  assert.equal(await distance.evaluate(el=>el.position),.5);
  await record("resume",.5,"change");
  // Host-driven steps in two directions. Include a stale destination
  // between paints, then interrupt that step before the frame is shown.
  const changes = await group.evaluate(async parent=>{
    const [progress,meter]=parent.children;
    const next=()=>new Promise(resolve=>requestAnimationFrame(resolve));
    const rows=[];
    const read=()=>[progress.position,(meter.value-meter.min)/(meter.max-meter.min)];
    for(const ratio of [0,.25,.5,.75,1,.75,.5,.25,0]){
      await next();
      window.setLevel(1-ratio);
      window.setLevel(ratio);
      const immediate=read();
      await next();
      rows.push([ratio,immediate,read()]);
    }
    // An invalid update must leave both controls untouched.
    for (const el of parent.children) {
      for (const value of [NaN,Infinity,-Infinity]) {
        try { controls.setIndicator(el,value); throw Error("Accepted non-finite update"); }
        catch (e) { if (!(e instanceof TypeError)) throw e; }
      }
    }
    return rows;
  });
  for(const [n,now,next] of changes) assert.deepEqual([now,next],[[n,n],[n,n]]);
  await record("interrupted",0,"change");
  return {tab,samples,wait,changes};
}

const os = process.platform==="darwin" ? execFileSync("sw_vers",["-buildVersion"],{encoding:"utf8"}).trim() : process.platform;
for (const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    for(const theme of ["light","dark"]) {
      const page=await browser.newPage({colorScheme:theme,deviceScaleFactor:2,viewport:{width:820,height:1180},hasTouch:true});
      page.setDefaultTimeout(5000);
      const folder=join(out,engine.name(),theme);
      const result=await replay(page,folder,theme,engine);
      await writeFile(join(folder,"trace.json"),JSON.stringify({os,version:browser.version(),...result},null,2)+"\n");
      console.log(engine.name(),theme,Object.keys(result.samples).length,"paired readings");
      await page.close();
    }
  } finally { await browser.close(); }
}
