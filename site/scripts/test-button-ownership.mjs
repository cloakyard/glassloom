// Browser actions must agree with the glass face, even across a host update.
// Optional positional argument: an extracted, versioned Web module directory.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";
import {withTouch} from "./inspect/contact.mjs";

const baseline=process.argv.includes("--baseline");
const path=process.argv.slice(2).find(arg=>!arg.startsWith("--"));
const root=path?resolve(path):fileURLToPath(new URL("../../ports/web/",import.meta.url));
const {outputFiles}=await build({entryPoints:[join(root,"button.mjs")],
  bundle:true,write:false,format:"iife",globalName:"glass",loader:{".wgsl":"text"}});
const css=await readFile(join(root,"layout.css"),"utf8");

async function install(page,navigation) {
  await page.setContent(`<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
    <style>${css} body {margin:36px} button span {width:132px;height:44px}</style>
    <form><section><button type="submit"><span>Save</span></button></section></form>`);
  await page.addScriptTag({content:outputFiles[0].text});
  return page.evaluate(navigation=>{
    const button=document.querySelector("button"), panel=button.parentElement, face=button.firstElementChild;
    const events=[];
    button.addEventListener("click",event=>events.push(event.isTrusted?"native":"explicit"));
    button.form.onsubmit=event=>{event.preventDefault();events.push("submit")};
    const controller=glass.mountGlassButton(button,{navigation});
    const box=button.getBoundingClientRect();
    const pressure=()=>Number(face.style.getPropertyValue("--gl-pressure"));
    window.fixture={button,panel,controller,events,pressure};
    return [box.left+box.width/2,box.top+box.height/2];
  },navigation);
}

const trials=["plain","same","disabled","inert","hidden","aria","escape","pagehide","cancel","fresh"];
async function run(page,kind,center) {
  const [x,y]=center;
  const results={};
  for(const mode of trials) {
    async function press({start,lift}) {
      await start(x,y);
      await page.evaluate(()=>new Promise(requestAnimationFrame));
      const down=await page.evaluate(()=>fixture.pressure());
      if(mode==="escape") await page.keyboard.press("Escape");
      else await page.evaluate(mode=>{
        const {button,panel,controller}=fixture;
        switch(mode) {
          case "same": panel.setAttribute("aria-disabled","false");panel.setAttribute("aria-disabled","false");break;
          case "disabled": button.disabled=true;button.disabled=false;break;
          case "inert": panel.inert=true;panel.inert=false;break;
          case "hidden": panel.hidden=true;panel.hidden=false;break;
          case "aria": panel.setAttribute("aria-disabled","true");panel.removeAttribute("aria-disabled");break;
          case "pagehide": dispatchEvent(new Event("pagehide"));break;
          case "cancel": controller.cancel();break;
        }
      },mode);
      await page.evaluate(()=>new Promise(requestAnimationFrame));
      const held=await page.evaluate(()=>fixture.pressure());
      await lift();
      await page.evaluate(()=>new Promise(requestAnimationFrame));
      results[mode]=await page.evaluate(({down,held})=>({
        pressure:[down,held,fixture.pressure()],actions:fixture.events.splice(0)
      }),{down,held});
    }
    if(kind==="touch") await withTouch(page,press);
    else if(kind==="mouse") await press({
      start:async(x,y)=>{await page.mouse.move(x,y);await page.mouse.down()},lift:()=>page.mouse.up()
    });
    else await press({
      start:async()=>{await page.locator("button").focus();await page.keyboard.down("Space")},
      lift:()=>page.keyboard.up("Space")
    });
  }
  return results;
}

// The native action still owns valid re-entry, focus and explicit clicks.
// One physical key or pointer must not donate a second release to the other.
async function handoff(page,[x,y]) {
  const sample={};
  async function read(name) {
    await page.evaluate(()=>new Promise(requestAnimationFrame));
    sample[name]=await page.evaluate(()=>fixture.events.splice(0));
  }
  await page.mouse.move(x,y);
  await page.mouse.down();
  await page.mouse.move(x+145,y);
  await page.mouse.move(x,y);
  await page.mouse.up();
  await read("reentry");
  await page.mouse.down();
  await page.mouse.move(x+145,y);
  await page.mouse.up();
  await read("outside");
  await page.locator("button").focus();
  await page.keyboard.down("Enter");
  await page.keyboard.down("Enter");
  await page.keyboard.down("Enter");
  await page.keyboard.up("Enter");
  await read("return");
  await page.keyboard.press("Enter");
  await read("retry");
  await page.keyboard.down("Space");
  await page.mouse.click(x,y);
  await page.keyboard.up("Space");
  await read("pointerTakesOver");
  await page.mouse.down();
  await page.locator("button").focus();
  await page.keyboard.press("Space");
  await page.mouse.up();
  await read("spaceTakesOver");
  await page.mouse.down();
  await page.evaluate(()=>{fixture.controller.cancel();fixture.button.click()});
  await page.mouse.up();
  await read("explicit");
  await page.mouse.click(x,y);
  await read("fresh");
  if(!baseline) for(const [name,actions] of Object.entries(sample))
    assert.deepEqual(actions,name==="outside"?[]:[name==="explicit"?"explicit":"native","submit"],
      name+" "+JSON.stringify(actions));
  return sample;
}

const report={};
for(const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    const record=report[engine.name()]={version:browser.version()};
    for(const navigation of [false,true]) {
      const variant=record[navigation?"navigation":"standalone"]={};
      const page=await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:2,hasTouch:true,
        reducedMotion:"reduce",colorScheme:navigation?"dark":"light"});
      const center=await install(page,navigation);
      for(const kind of engine===chromium?["mouse","space","touch"]:["mouse","space"]) {
        const rows=variant[kind]=await run(page,kind,center);
        if(!baseline) for(const [mode,row] of Object.entries(rows)) {
          const valid=["plain","same","fresh"].includes(mode);
          assert.deepEqual(row,{pressure:[1,Number(valid),0],actions:valid?["native","submit"]:[]},
            engine.name()+" "+kind+" "+mode+" "+JSON.stringify(row));
        }
      }
      variant.handoff=await handoff(page,center);
      await page.close();
    }
  } finally {await browser.close()}
}
console.log(JSON.stringify(report,null,2));
