// Replay an extracted Web module directory or use the current checkout.
// Append --baseline after a directory to record the older release behavior.
import assert from "node:assert/strict";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,webkit,firefox} from "playwright";
import {withTouch} from "./inspect/contact.mjs";

const root=process.argv[2]?resolve(process.argv[2]):fileURLToPath(new URL("../../ports/web",import.meta.url));
const baseline=process.argv[3]==="--baseline";
const {outputFiles}=await build({entryPoints:[join(root,"refresh.mjs")],
  bundle:true,write:false,format:"iife",globalName:"controls"});

function mount({mode,when}) {
  window.pull?.destroy();
  document.body.innerHTML='<main aria-disabled="false"><article><div></div></article><aside></aside></main>';
  const host=document.querySelector("main"), pane=host.firstChild, content=pane.firstChild;
  let live=true, ended=false, invoked=false, destroyed=false;
  const events=[];
  for (const type of ["pointerup","touchend"]) host.addEventListener(type,()=>{ended=true},true);
  function interrupt() {
    invoked=true;
    switch (mode) {
      case "cancel": pull.cancel(); break;
      case "destroy": pull.destroy(); destroyed=true; break;
      case "disable": live=false; break;
      case "scroll": pane.scrollTop=24; break;
      case "remount": content.remove(); pane.append(content); break;
      case "reopen": host.ariaDisabled="true"; host.ariaDisabled="false"; break;
      case "freeze": document.dispatchEvent(new Event("freeze")); break;
      case "exclude": pane.dataset.noPull=""; break;
      case "same": host.ariaDisabled="false"; break;
      case "sibling": host.lastChild.replaceChildren("Updated"); break;
    }
  }
  function install() {
    window.pull=controls.mountRefreshable(host,{
      enabled() {
        if (when==="enabled" && ended && !invoked) interrupt();
        return live;
      },
      progress(value) {
        events.push(value);
        if (ended && !invoked && when===(value===0?"clear":"final")) interrupt();
      },
      refresh(){ events.push("refresh"); },
    });
  }
  install();
  if (mode==="blocked") host.ariaDisabled="true";
  let pointerCancelled=false, touchClaimed=false;
  host.addEventListener("pointercancel",()=>{pointerCancelled=true});
  host.addEventListener("touchmove",e=>{touchClaimed||=e.defaultPrevented},{passive:true});
  window.inspect=()=>({events,pointerCancelled,touchClaimed,scrolled:pane.scrollTop>0,
    touchProperty:"ontouchstart" in window,maxTouches:navigator.maxTouchPoints});
  window.scrollBack=async()=>{
    // Scroll the original pane and return before another contact sample.
    const scrolled=new Promise(resolve=>pane.addEventListener("scroll",resolve,{once:true}));
    pane.scrollTop=24;
    await scrolled;
    pane.scrollTop=0;
  };
  window.prepare=()=>{
    if (!invoked) throw Error("Missing release callback "+when+" "+mode+" "+JSON.stringify(inspect()));
    live=true;
    ended=false;
    pane.scrollTop=0;
    delete pane.dataset.noPull;
    if (destroyed) install();
    return events.splice(0);
  };
  window.read=()=>events.splice(0);
}

const rows=[];
for (const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({hasTouch:true,viewport:{width:390,height:844},deviceScaleFactor:2});
    const errors=[];
    page.on("pageerror",error=>errors.push(error.message));
    await page.setContent(`<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
      <style>body{margin:0;user-select:none}main{height:450px;overflow:auto}
      article{height:320px;overflow:auto}article div{height:1000px}</style>`);
    await page.addScriptTag({content:outputFiles[0].text});
    async function run(input,{start,move,lift}) {
      async function drag(mode) {
        await start(100,70);
        await move(mode==="side"?190:100,mode==="short"?110:mode==="side"?75:160);
        if (mode==="scrollBack") await page.evaluate(()=>scrollBack());
        // Hold at the sideways exit so a native fling cannot consume
        // the next independent touch as a request to stop scrolling.
        if (mode==="side" && input==="touch") await page.waitForTimeout(180);
        await lift();
      }
      const route={engine:engine.name(),version:browser.version(),input};
      let reachesLift=false;
      const samples={normal:[1,1,0,"refresh"],blocked:[],scrollBack:[1,0],short:[.625,.625,0],side:[0]};
      for (const [mode,expected] of Object.entries(samples)) {
        await page.evaluate(mount,{mode});
        await drag(mode);
        const state=await page.evaluate(()=>inspect());
        rows.push({...route,mode,...state});
        if (mode==="normal") reachesLift=state.events.includes("refresh");
        if (!baseline) {
          assert.deepEqual(state.events,expected,JSON.stringify({route,mode,state}));
          assert.equal(state.touchClaimed,input==="touch" && mode!=="blocked" && mode!=="side");
        }
      }
      assert.deepEqual(errors,[]);
      // The old Chromium pointer path could not reach the terminal touch
      // callback. Record the missed pull separately from callback tests.
      const phases=baseline && !reachesLift?[]:["final","clear","enabled"];
      for (const when of phases) {
        const modes=when==="enabled"?["cancel","destroy"]:
          ["cancel","destroy","disable","scroll","remount","reopen","freeze","exclude","same","sibling"];
        for (const mode of modes) {
          await page.evaluate(mount,{when,mode});
          await drag();
          const first=await page.evaluate(()=>prepare());
          const fault=errors.splice(0);
          await drag();
          const retry=await page.evaluate(()=>read());
          const row={...route,when,mode,first,fault,retry};
          rows.push(row);
          assert.deepEqual(errors,[],JSON.stringify(row));
          assert.deepEqual(retry,[1,1,0,"refresh"],JSON.stringify(row));
          if (!baseline) {
            const expected=when==="enabled"?[1,0]:[1,1,0];
            if (mode==="same" || mode==="sibling") expected.push("refresh");
            assert.deepEqual([first,fault],[expected,[]],JSON.stringify(row));
          }
        }
      }
      if (input==="touch") {
        await page.evaluate(mount,{mode:"pan"});
        await start(100,200);
        await move(100,105);
        await lift();
        await page.waitForFunction(()=>inspect().scrolled);
        const state=await page.evaluate(()=>inspect());
        rows.push({...route,mode:"pan",...state});
        assert(!state.touchClaimed && !state.events.includes("refresh"));
      }
      assert.deepEqual(errors,[]);
    }
    await run("mouse",{async start(x,y){await page.mouse.move(x,y);await page.mouse.down()},
      move:(x,y)=>page.mouse.move(x,y),lift:()=>page.mouse.up()});
    if (engine===chromium) await withTouch(page,pointer=>run("touch",pointer));
  } finally {await browser.close()}
}
console.log("[\n"+rows.map(row=>"  "+JSON.stringify(row)).join(",\n")+"\n]");
