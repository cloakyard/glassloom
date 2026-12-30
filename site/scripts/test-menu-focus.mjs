// Test command ownership when restoring the editor synchronously runs host code.
import assert from "node:assert/strict";
import {build} from "esbuild";
import {readFile,readdir} from "node:fs/promises";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const folder=process.argv[2] ?? process.env.GLASSLOOM_WEB_PACKAGE ?? fileURLToPath(new URL("../../ports/web/",import.meta.url));
const versions=(await readdir(folder)).filter(n=>/^glassloom-[a-f0-9]{16}$/.test(n));
assert(versions.length<=1);
const dir=versions.length ? join(folder,versions[0]) : folder;
const {outputFiles}=await build({entryPoints:[join(dir,"commands.mjs")],
  bundle:true,write:false,format:"iife",globalName:"controls"});
const style=await readFile(join(dir,"commands.css"),"utf8");

function mount({shadow,mode,style,touch}) {
  const host=document.createElement("div");
  document.body.replaceChildren(host);
  const scope=shadow ? host.attachShadow({mode:"closed"}) : document;
  const root=document.createElement("section");
  (shadow ? scope : host).append(root);
  root.innerHTML='<style>'+style+'</style><input id="editor"><nav></nav>';
  const editor=root.querySelector("input"),bar=root.querySelector("nav");
  const replacement=document.body.appendChild(document.createElement("input"));
  replacement.id="replacement";
  const actions=[];
  let name="Lake",allowed=true;
  const menu=controls.mountCommands(root,{bar,context:()=>({element:editor,name}),
    menus:["Edit","View"].map(label=>({label,groups:[{id:label,items:[{
      id:label,label,enabled:()=>allowed,run:target=>actions.push(label+"/"+target.name),
    }]}]}))});
  const [button,other]=menu.triggers;
  button.id="trigger";
  const panel=root.querySelector('[role=menu]');
  editor.focus();
  window.visible=()=>panel.matches(":popover-open");
  window.center=opener=>{
    const box=(opener?button:panel.querySelector("button")).getBoundingClientRect();
    return [box.x+box.width/2,box.y+box.height/2];
  };
  if (!touch) {
    button.click();
    panel.querySelector("button").focus();
  }
  editor.addEventListener("focus",()=>{
    if (mode==="redirect") replacement.focus();
    if (mode==="disable") allowed=false;
    if (mode==="reconnect" || mode==="replace") {
      allowed=false;
      menu.close(mode==="reconnect");
      if (mode==="replace") name="River";
      allowed=true;
    }
    if (mode==="destroy") menu.destroy();
    if (mode==="reopen" || mode==="roundtrip" || mode==="switch") {
      name="River";
      other.click();
      if (mode!=="reopen") menu.close();
    }
  },{once:true});
  window.focusTrigger=()=>button.focus();
  window.finish=(keep=false)=>{
    const focused=scope.activeElement ?? document.activeElement;
    const focus=focused===panel?"panel":focused.id;
    const state={focus,value:focused.value ?? "",actions:actions.slice(),
      open:panel.matches(":popover-open")?panel.getAttribute("aria-label"):null};
    if (!keep) menu.destroy();
    return state;
  };
}

const failures=[];
for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:2,hasTouch:true});
    await page.addScriptTag({content:outputFiles[0].text});
    for (const shadow of [false,true]) for (const touch of [false,true]) {
      await page.emulateMedia({colorScheme:touch?"dark":"light",reducedMotion:touch?"reduce":"no-preference"});
      const states={};
      for (const mode of ["ordinary","redirect","disable","reconnect","replace","destroy","reopen","roundtrip","switch"]) {
        await page.evaluate(mount,{mode,shadow,style,touch});
        if (touch) {
          await page.touchscreen.tap(...await page.evaluate(()=>center(true)));
          await page.waitForFunction(()=>visible(),null,{timeout:2500});
        }
        if (mode==="redirect") await page.keyboard.press("Escape");
        else if (mode==="switch") await page.keyboard.press("ArrowRight");
        else if (touch) await page.touchscreen.tap(...await page.evaluate(()=>center(false)));
        else await page.keyboard.press("Enter");
        if (mode==="redirect") await page.keyboard.press("x");
        const retry=mode==="replace" || mode==="reconnect";
        const got=states[mode]=await page.evaluate(keep=>finish(keep),retry);
        const expected={focus:mode==="redirect"?"replacement":mode==="reopen"?"panel":"editor",
          value:mode==="redirect"?"x":"",actions:mode==="ordinary"?["Edit/Lake"]:[],
          open:mode==="reopen"?"View":null};
        try { assert.deepEqual(got,expected); }
        catch { failures.push({engine:engine.name(),shadow,touch,mode,got,expected}); }
        if (retry) {
          if (touch) {
            await page.touchscreen.tap(...await page.evaluate(()=>center(true)));
            await page.waitForFunction(()=>visible(),null,{timeout:2500});
            await page.touchscreen.tap(...await page.evaluate(()=>center(false)));
          } else {
            await page.evaluate(()=>focusTrigger());
            await page.keyboard.press("ArrowDown");
            await page.keyboard.press("Enter");
          }
          const fresh=states[mode+"Retry"]=await page.evaluate(()=>finish());
          const action=mode==="replace"?"Edit/River":"Edit/Lake";
          assert.deepEqual(fresh,{...expected,actions:[...got.actions,action]});
        }
      }
      console.log(JSON.stringify({engine:engine.name(),version:browser.version(),shadow,touch,states}));
    }
    assert.deepEqual(await page.pageErrors(),[]);
  } finally { await browser.close(); }
}
assert.equal(failures.length,0,JSON.stringify(failures.slice(0,3)));
