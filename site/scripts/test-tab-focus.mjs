// Reproduce host focus changes during tabs' own focus calls. The optional
// directory is the versioned module folder in an extracted Web package.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {isDeepStrictEqual} from "node:util";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";
import {tabKey} from "./tab-key.mjs";

const root=process.argv[2] ?? fileURLToPath(new URL("../../ports/web/",import.meta.url));
const {outputFiles}=await build({entryPoints:[join(root,"navigation.mjs")],bundle:true,write:false,
  format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
const css=await Promise.all(["layout","editor"].map(file=>readFile(join(root,file+".css"),"utf8")));

function mount({scenario,flat,shadow,dir,style}) {
  const host=document.createElement("div");
  document.body.replaceChildren(host);
  const scope=shadow ? host.attachShadow({mode:"open"}) : document;
  const container=shadow ? scope : host;
  container.innerHTML='<style>'+style+'</style><nav dir="'+dir+'" id="dock">'+
    '<div role="tablist" data-gl-section="places" aria-label="Places">'+
    '<button role="tab" id="a" aria-controls="pa">Home</button>'+
    '<button role="tab" id="b" aria-controls="pb">Saved</button>'+
    '<button role="tab" id="c" aria-controls="pc">Trips</button></div></nav>'+
    ["a","b","c"].map(id=>'<div role="tabpanel" id="p'+id+'" aria-labelledby="'+id+'">'+
      '<input aria-label="Title" id="field-'+id+'"></div>').join("");
  const opener=document.body.appendChild(document.createElement("button"));
  const outside=document.body.appendChild(document.createElement("input"));
  outside.id="outside";
  const get=id=>scope.getElementById(id), dock=get("dock"), a=get("a"), b=get("b");
  const changes=[];
  const onChange=id=>{
    changes.push(id);
    if (scenario==="external-click") outside.focus();
  };
  const tabs=flat ? controls.mountTabs(dock.firstElementChild,onChange) :
    controls.mountTabDock(dock,{adaptive:{},onChange});
  const select=id=>flat ? tabs.update(id) : tabs.update({selection:id});
  // Both the opener and the field are outside the shadow root. The
  // root's own activeElement stays null during this handoff.
  if (scenario==="external-click") opener.focus();
  else a.focus();
  let redirected=false;
  const redirect=()=>get("field-b").focus();
  const whenFocused=handler=>b.addEventListener("focus",handler,{once:true});
  if (scenario==="compact-stop" || scenario==="visibility-stop") {
    select("b");
    get("field-b").focus();
    a.disabled=true;
  }
  if (scenario==="compact-stop") {
    window.compact=async()=>{
      const sample=async display=>{
        b.style.display=display;
        await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
        return [...dock.querySelectorAll('[tabindex="0"]')].map(tab=>tab.id);
      };
      const compact=await sample("none");
      const expanded=await sample("");
      return [compact,expanded];
    };
  } else if (scenario==="visibility-stop") {
    dock.style.width="340px";
    container.querySelector("style").textContent+=
      "@media (min-width:400px){#dock #b{visibility:hidden}} #dock.compact #b{visibility:hidden}";
    window.entry=()=>[scope.activeElement?.id,...[a,b,get("c")].filter(tab=>tab.tabIndex===0).map(tab=>tab.id)];
  } else if (scenario==="compact-arrow") b.style.display="none";
  else if (scenario.startsWith("replace")) whenFocused(()=>select("c"));
  else if (scenario.startsWith("destroy")) whenFocused(()=>tabs.destroy());
  else if (scenario==="blur") a.addEventListener("blur",()=>outside.focus(),{once:true});
  else if (scenario==="reorder") {
    select("b");
    b.addEventListener("blur",()=>{
      outside.focus();
      redirected=document.activeElement===outside;
    },{once:true});
  } else if (scenario!=="ordinary" && scenario!=="external-click") whenFocused(redirect);
  window.exercise=()=>{
    if (scenario.endsWith("click")) b.click();
    else if (scenario==="reorder") tabs.update({order:["b","a","c"]});
    else if (scenario==="disable") {
      a.setAttribute("aria-disabled","true");
      tabs.update();
    } else if (scenario==="drag") {
      const pointer=(type,node)=>{
        const rect=node.getBoundingClientRect();
        node.dispatchEvent(new PointerEvent(type,{bubbles:true,cancelable:true,composed:true,
          pointerId:8,pointerType:"touch",isPrimary:true,button:0,buttons:type==="pointerup"?0:1,
          clientX:rect.x+rect.width/2,clientY:rect.y+rect.height/2}));
      };
      pointer("pointerdown",a);
      pointer("pointermove",get("c"));
      assertGrip(true);
      select("b");
      assertGrip(false);
      pointer("pointerup",get("c"));
    } else select("b");
  };
  function assertGrip(held) {
    if (dock.hasAttribute("data-gl-pressed")!==held) throw Error("Unexpected grip state");
  }
  window.read=()=>{
    const selected=[...dock.querySelectorAll('[aria-selected="true"]')];
    const stop=[...dock.querySelectorAll('[tabindex="0"]')];
    const panels=[...container.querySelectorAll('[role="tabpanel"]:not([hidden])')];
    if (selected.length!==1 || stop.length!==1 || panels.length!==1 ||
        stop[0]!==selected[0] || selected[0].id!==tabs.value || panels[0].id!=="p"+tabs.value)
      throw Error("Selection, tab stop and visible panel disagree");
    const focus=scope.activeElement ?? document.activeElement;
    const result=[tabs.value,flat ? null : tabs.selection,focus.id,focus.value,changes];
    // Some engines detach the moved button without sending blur.
    if (scenario==="reorder") result.push(redirected);
    tabs.destroy();
    return result;
  };
}

const checks=[], failures=[];
for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:2});
    const forward=await tabKey(page), back=forward.replace("Tab","Shift+Tab");
    const errors=[];
    page.on("pageerror",error=>errors.push(error.message));
    await page.addScriptTag({content:outputFiles[0].text});
    for (const dir of ["ltr","rtl"]) {
      await page.emulateMedia({colorScheme:dir==="ltr"?"light":"dark",reducedMotion:dir==="ltr"?"no-preference":"reduce"});
      for (const shadow of [false,true]) for (const flat of [true,false]) {
        const states={};
        for (const scenario of ["ordinary","host","click","arrow","compact-arrow","compact-stop","visibility-stop","external-click","replace-click","replace-arrow",
          "destroy-click","destroy-arrow",...(flat ? [] : ["disable","blur","drag","reorder"])]) {
          await page.evaluate(mount,{scenario,flat,shadow,dir,style:css.join("\n")});
          if (scenario.endsWith("arrow")) await page.keyboard.press(dir==="ltr"?"ArrowRight":"ArrowLeft");
          else if (scenario==="compact-stop") {
            const stops=await page.evaluate(()=>compact());
            if (!isDeepStrictEqual(stops,[["c"],["b"]]))
              failures.push({engine:engine.name(),dir,shadow,flat,scenario,stops});
          } else if (scenario==="visibility-stop") {
            // Wait for the initial size notification. Every change below
            // leaves the three buttons and the dock the same size.
            await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
            const enter=async id=>{
              await page.keyboard.press(back);
              assert.deepEqual(await page.evaluate(()=>entry()),[id,id]);
              await page.keyboard.press(forward);
              assert.deepEqual(await page.evaluate(()=>entry()),["field-b",id]);
            };
            for (const width of [402,390]) {
              await page.setViewportSize({width,height:844});
              await enter(width===402?"c":"b");
            }
            for (const compact of [true,false]) {
              await page.locator("#dock").evaluate((el,value)=>el.classList.toggle("compact",value),compact);
              await enter(compact?"c":"b");
            }
            // Temporarily unavailable tabs retain the active panel.
            if (flat) for (const unavailable of [true,false]) {
              await page.locator("#b").evaluate((el,value)=>el.disabled=value,unavailable);
              await enter(unavailable?"c":"b");
            }
          } else await page.evaluate(()=>exercise());
          await page.keyboard.press("x");
          const observed=states[scenario]=await page.evaluate(()=>read());
          const value=scenario.startsWith("replace") || scenario==="compact-arrow"?"c":"b";
          const remembered=flat ? null : scenario==="disable" || scenario.startsWith("destroy")?"a":value;
          const handoff=["blur","external-click"].includes(scenario) || (scenario==="reorder" && observed[5]);
          const focus=handoff ? "outside" : ["host","click","arrow","disable","drag","compact-stop","visibility-stop"].includes(scenario) ? "field-b" : value;
          const edits=["click","arrow","compact-arrow","external-click"].includes(scenario)?[value]:[];
          const want=[value,remembered,focus,focus!==value?"x":"",edits];
          if (scenario==="reorder") want.push(observed[5]);
          if (!isDeepStrictEqual(observed,want))
            failures.push({engine:engine.name(),dir,shadow,flat,scenario,want,observed});
        }
        checks.push({engine:engine.name(),version:browser.version(),dir,shadow,flat,states});
      }
    }
    assert.deepEqual(errors,[]);
  } finally {await browser.close()}
}
console.log(JSON.stringify(checks));
assert.equal(failures.length,0,JSON.stringify(failures.slice(0,4)));
