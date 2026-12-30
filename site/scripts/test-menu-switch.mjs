// A command bar can change while the outgoing menu returns focus to the editor.
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const path=process.argv[2] ?? process.env.GLASSLOOM_WEB_PACKAGE;
let folder=path ? resolve(path) : fileURLToPath(new URL("../../ports/web/",import.meta.url));
const versions=(await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert(versions.length<=1);
if (versions.length) folder=join(folder,versions[0]);
const style=await readFile(join(folder,"commands.css"),"utf8");

async function mount({style,shadow,mode,when,touch}) {
  const {mountCommands}=await import("/commands.mjs");
  const host=document.createElement("article");
  document.body.replaceChildren(host);
  const scope=shadow ? host.attachShadow({mode:"closed"}) : host;
  scope.innerHTML='<style>'+style+'</style><section><input id="editor"><nav></nav></section>';
  const root=scope.querySelector("section"),editor=root.querySelector("input"),bar=root.querySelector("nav");
  root.dir=shadow?"rtl":"ltr";
  bar.style.cssText="display:flex;justify-content:space-between;margin-top:40px";
  const actions=[];
  let active=true,name="Lake",restores=0;
  const labels=when==="skip"?["Edit","View","Help"]:["Edit","View"];
  const menu=mountCommands(root,{bar,context:()=>({element:editor,name}),
    menus:labels.map(label=>({label,active:()=>label!=="View" || active,
      groups:[{id:label,items:[{id:label,label,run:target=>actions.push(label+"/"+target.name)}]}]}))});
  const [edit,view]=menu.triggers,panel=root.querySelector('[role="menu"]');
  for (const button of menu.triggers) button.style.cssText="height:48px;width:96px";
  // Changing the destination's ancestor must leave the Edit opener usable.
  const group=bar.appendChild(document.createElement("div"));
  group.append(view);
  const mutate=()=>{
    switch (mode) {
      case "disabled": view.disabled=true; break;
      case "aria": view.setAttribute("aria-disabled","true"); break;
      case "inert": group.inert=true; break;
      case "hidden": view.hidden=true; break;
      case "display": group.style.display="none"; break;
      case "visibility": group.style.visibility="hidden"; break;
      case "removed": view.remove(); break;
      case "moved": root.append(view); break;
      case "inactive": active=false; break;
      case "rebind": break;
      default: throw Error(mode);
    }
  };
  window.test={
    center(index) {
      const b=menu.triggers[index].getBoundingClientRect();
      return [b.x+b.width/2,b.y+b.height/2];
    },
    arm() {
      if (!panel.matches(":popover-open") || edit.ariaExpanded!=="true" ||
          panel.hasAttribute("data-touch")!==touch) throw Error("Edit did not open as expected");
      if (when!=="restore") mutate();
      editor.addEventListener("focus",()=>{
        restores++;
        name="River";
        if (when==="restore") mutate();
      },{once:true});
    },
    state() {
      const focused=root.getRootNode().activeElement;
      const focus=focused===panel?"panel":focused===editor?"editor":focused?.textContent;
      const expanded=menu.triggers.filter(button=>button.ariaExpanded==="true").map(button=>button.textContent);
      return {open:panel.matches(":popover-open") ? panel.ariaLabel : null,expanded,focus,restores};
    },
    finish() {
      const done=editor.getRootNode().activeElement===editor && !panel.matches(":popover-open");
      menu.destroy();
      return {done,actions};
    },
  };
  editor.focus();
  if (!touch) edit.focus();
}

const modes=["disabled","aria","inert","hidden","display","visibility","removed","moved","inactive"];
const failures=[];
for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({viewport:{width:430,height:844},hasTouch:true,deviceScaleFactor:2});
    await page.route("http://localhost/**",route=>{
      const path=new URL(route.request().url()).pathname;
      if (path==="/") return route.fulfill({contentType:"text/html",body:"<!doctype html><body>"});
      return route.fulfill({path:join(folder,path)});
    });
    await page.goto("http://localhost/");
    const key=key=>page.keyboard.press(key);
    // Up enters at the last enabled row. A horizontal arrow cannot
    // toggle the only opener or discard the keyboard selection.
    await page.evaluate(async()=>{
      const {mountCommands}=await import("/commands.mjs");
      const bar=document.body.appendChild(document.createElement("nav"));
      const items=["First","Last","Disabled"].map(label=>({id:label,label,enabled:()=>label!=="Disabled",
        run:()=>window.chosen=label}));
      window.single=mountCommands(document.body,{bar,menus:[{label:"Edit",groups:[{id:"edit",items}]}]});
      single.triggers[0].focus();
    });
    await key("ArrowUp");
    await key("ArrowLeft");
    await key("ArrowRight");
    await key("Enter");
    const one=await page.evaluate(()=>{
      const restored=document.activeElement===single.triggers[0];
      single.destroy();
      return {chosen:window.chosen,restored};
    });
    if (one.chosen!=="Last" || !one.restored) failures.push({engine:engine.name(),one});
    const tap=async index=>page.touchscreen.tap(...await page.evaluate(i=>test.center(i),index));
    for (const shadow of [false,true]) for (const input of ["keyboard","touch"]) {
      const touch=input==="touch";
      await page.emulateMedia({reducedMotion:touch?"reduce":"no-preference",colorScheme:touch?"dark":"light"});
      // A target that is already hidden can only be addressed by keyboard.
      for (const when of touch ? ["restore"] : ["before","restore","skip"]) {
        const states={};
        for (const mode of when==="restore" ? [...modes,"rebind"] : modes) {
          await page.evaluate(mount,{style,shadow,mode,when,touch});
          if (touch) await tap(0);
          else await key("ArrowDown");
          await page.evaluate(()=>test.arm());
          if (touch) await tap(1);
          else await key(shadow?"ArrowLeft":"ArrowRight");
          const state=await page.evaluate(()=>test.state());
          if (when==="skip" && state.open==="Help") {
            await key(shadow?"ArrowRight":"ArrowLeft");
            assert.equal(await page.evaluate(()=>test.state().open),"Edit");
            await key(shadow?"ArrowLeft":"ArrowRight");
          }
          // Probe whether a stale View menu can actually run a command.
          await key("ArrowDown");
          await key("Enter");
          const got=states[mode]={...state,...await page.evaluate(()=>test.finish())};
          const open=when==="before"?"Edit":when==="skip"?"Help":mode==="rebind"?"View":null;
          const expected={open,expanded:open?[open]:[],focus:open==="Edit"?"Edit":open?"panel":"editor",
            restores:when==="before"?0:1,done:true,actions:open?[open+(when==="before"?"/Lake":"/River")]:[]};
          try { assert.deepEqual(got,expected); }
          catch { failures.push({engine:engine.name(),shadow,input,when,mode,got,expected}); }
        }
        console.log(JSON.stringify({engine:engine.name(),version:browser.version(),shadow,input,when,states}));
      }
    }
    assert.deepEqual(await page.pageErrors(),[]);
  } finally { await browser.close(); }
}
assert.equal(failures.length,0,JSON.stringify(failures.slice(0,3)));
