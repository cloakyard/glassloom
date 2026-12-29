// A held tab or picker must not override a new focus owner on release.
// The optional argument is the versioned module directory from a Web ZIP.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,webkit,firefox} from "playwright";
import {withTouch} from "./inspect/contact.mjs";

const root=process.argv[2]?resolve(process.argv[2]):fileURLToPath(new URL("../../ports/web",import.meta.url));
const baseline=process.argv[3]==="--baseline";
const {outputFiles}=await build({stdin:{resolveDir:root,contents:`
  export {mountPicker} from "./picker.mjs";
  export {mountTabDock} from "./navigation.mjs";
`},bundle:true,write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
const css=await Promise.all(["layout","editor"].map(file=>readFile(join(root,file+".css"),"utf8")));

function mount({kind,shadow,dir}) {
  window.fixture?.destroy();
  const host=document.createElement("div");
  document.body.replaceChildren(host);
  const scope=shadow?host.attachShadow({mode:"open"}):document;
  const container=shadow?scope:host, tab=kind==="tabs";
  const names=["a","b","c"];
  scope.adoptedStyleSheets=[window.fixtureStyle];
  container.innerHTML='<input id="start"><input id="editor">'+
    '<nav style="width:312px" dir="'+dir+'"><div data-gl-section="places" role="'+(tab?"tablist":"radiogroup")+
    '" class="'+(kind==="segmented"?"gl-segmented":"")+'">'+names.map(id=>
      '<button role="'+(tab?"tab":"radio")+'" id="'+id+'" aria-controls="p'+id+'">'+id+'</button>').join("")+
    '</div></nav>'+names.map(id=>'<div id="p'+id+'"></div>').join("");
  const outside=document.body.appendChild(document.createElement("input"));
  outside.id="outside";
  const get=id=>scope.getElementById(id), root=container.querySelector("nav"), group=root.firstChild;
  const edits=[];
  const ctrl=tab?controls.mountTabDock(root,{adaptive:{},onChange:id=>edits.push(id)}):
    controls.mountPicker(group,i=>{edits.push(names[i]);ctrl.update(i)},kind==="picker"?{dock:{}}:{});
  if (!tab) ctrl.update(0);
  const point=id=>{
    const box=get(id).getBoundingClientRect();
    return [box.x+box.width/2,box.y+box.height/2];
  };
  const held=()=>!!(root.querySelector("[data-pressed]") || root.hasAttribute("data-gl-pressed"));
  function interrupt(mode) {
    if (!held() || edits.length) throw Error("Gesture did not hold the initial selection");
    if (mode==="choice") get("b").focus();
    if (mode==="editor" || mode==="back") get("editor").focus();
    if (mode==="back") get("start").focus();
    if (mode==="outside") outside.focus();
    return held();
  }
  function read() {
    const match=tab?"[aria-selected=true]":"[aria-checked=true]";
    const selected=group.querySelector(match)?.id;
    if (group.querySelectorAll(match).length!==1 || held()) throw Error("Unsettled selection");
    return [selected,(scope.activeElement ?? document.activeElement).id,edits.splice(0)];
  }
  function send(type,id,input) {
    const [clientX,clientY]=point(id);
    get(id).dispatchEvent(new PointerEvent("pointer"+type,{pointerType:input,pointerId:7,isPrimary:true,
      button:0,buttons:type==="up"?0:1,bubbles:true,cancelable:true,composed:true,clientX,clientY}));
  }
  get("start").focus();
  window.fixture={interrupt,read,send,destroy:()=>ctrl.destroy()};
  return names.map(point);
}

async function replay(page,config,touch) {
  const {mode,input,tap}=config;
  const [a,b,c]=await page.evaluate(mount,config);
  if (!touch) return page.evaluate(({mode,input,tap})=>{
    const {send,interrupt,read}=fixture;
    send("down",tap?"c":"a",input);
    if (!tap) send("move","c",input);
    const held=interrupt(mode);
    send("up","c",input);
    const lift=read();
    send("down","b",input);
    send("up","b",input);
    return {held,lift,retry:read()};
  },{mode,input,tap});
  await touch.start(...(tap?c:a));
  if (!tap) await touch.move(...c);
  const held=await page.evaluate(mode=>fixture.interrupt(mode),mode);
  await touch.lift();
  const lift=await page.evaluate(()=>fixture.read());
  await touch.start(...b);
  await touch.lift();
  return {held,lift,retry:await page.evaluate(()=>fixture.read())};
}

const rows=[];
for (const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({hasTouch:true,viewport:{width:390,height:844},deviceScaleFactor:2});
    const errors=[];
    page.on("pageerror",error=>errors.push(error.message));
    await page.setContent('<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">');
    await page.addScriptTag({content:outputFiles[0].text});
    // Parse the packaged styles once for both document and shadow roots.
    await page.evaluate(style=>{
      window.fixtureStyle=new CSSStyleSheet();
      fixtureStyle.replaceSync(style);
    },css.join("\n"));
    async function run(input,touch) {
      for (const dir of ["ltr","rtl"]) {
        await page.emulateMedia({colorScheme:dir==="ltr"?"light":"dark",reducedMotion:dir==="ltr"?"no-preference":"reduce"});
        for (const shadow of [false,true]) for (const kind of ["tabs","picker","segmented"]) {
          for (const tap of [true,false]) {
            const row={engine:engine.name(),version:browser.version(),kind,dir,shadow,tap,input};
            for (const mode of ["choice","editor","back","outside","keep"]) {
              const result=row[mode]=await replay(page,{kind,dir,shadow,tap,input,mode},touch);
              assert.deepEqual(result.retry,["b","b",["b"]],JSON.stringify(row));
              if (!baseline) {
                const focus={choice:"b",editor:"editor",back:"start",outside:"outside"}[mode];
                const lift=mode==="keep"?["c","c",["c"]]:["a",focus,[]];
                assert.deepEqual([result.held,result.lift],[mode==="keep",lift],JSON.stringify(row));
              }
            }
            rows.push(row);
          }
        }
      }
    }
    if (engine===chromium) await withTouch(page,pointer=>run("browserTouch",pointer));
    else await run("touch");
    await run("pen");
    assert.deepEqual(errors,[]);
  } finally { await browser.close() }
}
console.log("[\n"+rows.map(row=>"  "+JSON.stringify(row)).join(",\n")+"\n]");
