// Compare the public trailing inspector with SwiftUI and interrupt a live resize.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium,firefox,webkit} from "playwright";
import {withTouch} from "./inspect/contact.mjs";

const before = process.argv.includes("--before");
const path = process.argv.slice(2).find(a=>!a.startsWith("--"));
const folder = path ? resolve(path) : fileURLToPath(new URL("../../ports/web/",import.meta.url));
const css = await readFile(join(folder,"layout.css"),"utf8");
const {outputFiles} = await build({entryPoints:[join(folder,"navigation.mjs")],
  bundle:true,write:false,format:"iife",globalName:"glass"});
const native = {};
for (const theme of ["light","dark"]) {
  const rows = JSON.parse(await readFile(new URL("../../evidence/interaction/scroll-bars/standard/matched/"+theme+"/frames.json",import.meta.url)));
  const pick = step => {
    const row = rows.find(s=>s.step===step);
    assert(row.key && !row.contrast && !row.motion && !row.reduced && row.scale===2);
    return row.frames;
  };
  const {panel,viewport} = pick("inspect");
  native[theme]={os:rows[0].os,panel,viewport,dismiss:pick("dismiss").viewport};
}

// Width changes intentionally share a task with the next key or pointer.
function regression() {
  const {api,root,panel,main,opener,done,divider,field,commits,changes}=study;
  const state = () => [main.hidden,panel.getBoundingClientRect().width,
    main.getBoundingClientRect().width,api.preferred,changes.at(-1).width];
  const key = (target,key,repeat=false) => target.dispatchEvent(new KeyboardEvent("keydown",
    {key,bubbles:true,cancelable:true,repeat}));
  opener.setAttribute("aria-disabled","true");
  opener.click();
  const disabledOpen=api.shown;
  api.dismiss();
  opener.removeAttribute("aria-disabled");
  root.addEventListener("click",event=>event.preventDefault(),{once:true,capture:true});
  opener.click();
  const cancelledOpen=api.shown;
  api.open();
  const repeatedClose=key(done,"Enter",true);
  done.setAttribute("aria-disabled","true");
  done.click();
  const disabledClose=!api.shown;
  api.dismiss();
  done.removeAttribute("aria-disabled");
  const repeatedOpen=key(opener,"Enter",true);
  api.open();
  api.update(256);
  divider.focus();
  root.style.width="380px";
  key(divider,root.dir==="rtl"?"ArrowLeft":"ArrowRight");
  const earlyKey=[...state(),Number(divider.getAttribute("aria-valuenow")),field.valueAsNumber];
  root.style.boxSizing="border-box";
  root.style.border="1px solid";
  root.style.paddingInline="16px";
  root.style.width="404.5px";
  api.update(256);
  const constrained=state();
  field.focus();
  field.value="204";
  root.style.paddingInline="24px";
  field.dispatchEvent(new Event("change",{bubbles:true}));
  const resizedDraft=[...state(),field.valueAsNumber];
  root.style.paddingInline="16px";
  root.style.width="357.75px";
  api.update(256);
  const compact=[...state(),document.activeElement.id,field.disabled];
  api.dismiss();
  root.style.cssText="";
  api.update(200);
  return {disabledOpen,cancelledOpen,repeatedClose,disabledClose,repeatedOpen,earlyKey,
    constrained,resizedDraft,compact,commits:commits.splice(0)};
}

async function setup(page,dir) {
  await page.setContent('<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">'+
    '<style>'+css+' body{margin:0} #root{width:720px;height:400px} button{height:44px;min-width:44px} input{width:100px}</style>'+
    '<div id="root" dir="'+dir+'" class="gl-inspector-layout">'+
    '<main id="main"><button id="opener">Details</button><input id="title" value="Draft"></main>'+
    '<aside id="panel" class="gl-inspector" aria-label="Details"><div id="divider" aria-label="Resize inspector"></div>'+
    '<button id="done">Done</button><input id="draft" aria-label="Caption"></aside></div>'+
    '<label>Inspector width<input type="number" id="field"></label>');
  await page.addScriptTag({content:outputFiles[0].text});
  await page.evaluate(async()=>{
    const controls = Object.fromEntries([...document.querySelectorAll("[id]")].map(el=>[el.id,el]));
    const commits=[], changes=[];
    const api=glass.mountInspector(controls.root,{...controls,sizeInput:controls.field,
      replaceOnCompact:controls.main,onResize:n=>commits.push(n),onChange:state=>changes.push(state)});
    window.study={...controls,api,commits,changes};
    await document.fonts.ready;
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
  });
}

// Count extra inspector measurement reads on a continuous pointer path.
// The contact owner still checks container displacement on every move.
function dragBudget() {
  const {root,api,divider,changes,commits}=study;
  api.open();
  const hit=divider.getBoundingClientRect(),x=hit.x+hit.width/2,y=hit.y+hit.height/2;
  const point=(type,dx)=>divider.dispatchEvent(new PointerEvent(type,{pointerId:26,isPrimary:true,
    pointerType:"pen",bubbles:true,cancelable:true,buttons:1,clientX:x+dx,clientY:y}));
  const grip=getComputedStyle(divider,"::before");
  const target=[parseFloat(grip.width),parseFloat(grip.height)];
  const painted=target[0]-parseFloat(grip.borderInlineStartWidth)-parseFloat(grip.borderInlineEndWidth);
  const reaches=[-19,19].map(dx=>document.elementFromPoint(x+dx,y)===divider);
  point("pointerdown",0);
  let reads=0;
  const start=changes.length;
  const get=Object.getOwnPropertyDescriptor(Element.prototype,"clientWidth").get;
  Object.defineProperty(root,"clientWidth",{configurable:true,get() { reads++;return get.call(root); }});
  const style=window.getComputedStyle;
  window.getComputedStyle=function(el,...args) {
    if (el===root) reads++;
    return style.call(window,el,...args);
  };
  try {
    for (let i=1;i<=60;i++) point("pointermove",root.dir==="rtl"?i:-i);
  } finally {
    delete root.clientWidth;
    window.getComputedStyle=style;
  }
  const steps=changes.length-start;
  point("pointercancel",0);
  const cancelled=[api.preferred,panelWidth(),commits.length];
  function panelWidth() {return study.panel.getBoundingClientRect().width;}
  api.dismiss();
  return {reaches,target,painted,steps,reads,cancelled};
}

async function replay(page,theme,dir,cdp) {
  const opener=page.locator("#opener"),done=page.locator("#done");
  const divider=page.getByRole("separator",{name:"Resize inspector"});
  const sign=dir==="rtl"?1:-1;
  const accessibility=[];
  async function checkTree(focus,value) {
    if (!cdp) return;
    const client=await page.context().newCDPSession(page);
    try {
      const {nodes}=await client.send("Accessibility.getFullAXTree");
      const named=nodes.filter(n=>!n.ignored && n.name?.value==="Resize inspector");
      const info=node=>Object.fromEntries(node.properties.map(p=>[p.name,p.value.value]));
      const active=nodes.find(n=>!n.ignored && n.role.value!=="RootWebArea" && info(n).focused);
      assert.equal(active?.name?.value,focus);
      if (value==null) assert.equal(named.length,0);
      else {
        assert.equal(named.length,1);
        const [separator]=named;
        const properties=info(separator);
        assert.deepEqual([separator.role.value,properties.valuemin,separator.value.value,properties.valuemax],
          ["separator",164,value,280]);
      }
      accessibility.push([focus,value??null]);
    } finally {await client.detach();}
  }
  const active=()=>page.evaluate(()=>document.activeElement.id);
  const setWidth=width=>page.evaluate(w=>study.root.style.width=w+"px",width);
  const width=()=>page.evaluate(()=>study.panel.getBoundingClientRect().width);
  const inspect=()=>page.evaluate(()=>{
    const {panel,main,root}=study;
    const box=el=>{
      const {x,y,width,height}=el.getBoundingClientRect();
      return [root.dir==="rtl"?720-x-width:x,y,width,height];
    };
    return {panel:panel.hidden?null:box(panel),viewport:box(main)};
  });
  const {os,panel,viewport,dismiss}=native[theme];
  await opener.tap();
  await divider.waitFor();
  assert.deepEqual(await inspect(),{panel,viewport},os);
  assert.equal(await active(),"done");
  assert.equal(await opener.getAttribute("aria-expanded"),"true");
  assert.equal(await divider.getAttribute("aria-controls"),"panel");
  const axes=await divider.evaluate(el=>["min","now","max"].map(key=>Number(el.getAttribute("aria-value"+key))));
  assert.deepEqual(axes,[164,200,280]);
  await divider.focus();
  await checkTree("Resize inspector",200);
  const widths=[];
  for (const key of [sign<0?"ArrowLeft":"ArrowRight","Home","End"]) {
    await page.keyboard.press(key);
    widths.push(await width());
  }
  assert.deepEqual(widths,[208,164,280]);
  await page.keyboard.press("Enter");
  assert.equal(await active(),"field");
  await page.locator("#field").fill("222.5");
  await page.keyboard.press("Enter");
  assert.equal(await active(),"divider");
  assert.equal(await width(),222.5);
  await checkTree("Resize inspector",222.5);
  await page.keyboard.press("Escape");
  assert.deepEqual(await inspect(),{panel:null,viewport:dismiss});
  assert.equal(await active(),"opener");
  await page.keyboard.press("Enter");
  assert.equal(await width(),222.5);
  await page.evaluate(()=>study.api.update(200));
  const point=async()=>{
    const hit=await divider.boundingBox();
    return [hit.x+hit.width/2,hit.y+hit.height/2];
  };
  // Reverse at the upper limit, then shrink the host during a preview.
  const [x,y]=await point();
  await page.mouse.move(x,y);
  await page.mouse.down();
  await page.mouse.move(x+sign*120,y);
  assert.equal(await width(),280);
  await page.mouse.move(x+sign*36,y);
  assert.equal(await width(),236);
  await setWidth(320);
  await page.locator("#root[data-gl-inspector-only]").waitFor();
  assert.equal(await active(),"done");
  assert.equal(await width(),320);
  await page.mouse.up();
  await checkTree("Done");
  const draft=page.locator("#draft");
  await draft.fill("Whitewater");
  await draft.evaluate(el=>el.setSelectionRange(1,6));
  await setWidth(720);
  await divider.waitFor();
  assert.equal(await width(),200);
  assert.deepEqual(await draft.evaluate(el=>[document.activeElement===el,el.value,el.selectionStart,el.selectionEnd]),
    [true,"Whitewater",1,6]);
  const actions=await page.evaluate(()=>study.commits.splice(0));
  assert.deepEqual(actions,[208,164,280,222.5]);
  const touch=[];
  if (cdp) {
    // Start inside the widened center grip, outside the original 24 px strip.
    await withTouch(page,async hand=>{
      const [cx,cy]=await point();
      const start=cx+sign*18;
      await hand.start(start,cy);
      assert.equal(await active(),"divider");
      for (const dx of [40,110,-50,28]) {
        await hand.move(start+sign*dx,cy);
        await page.waitForFunction(expected=>Number(study.divider.getAttribute("aria-valuenow"))===expected,
          Math.min(280,Math.max(164,200+dx)));
        touch.push(await width());
      }
      await hand.lift();
      const [next,ny]=await point();
      await hand.start(next,ny);
      await hand.move(next+sign*30,ny);
      await page.waitForFunction(()=>study.divider.hasAttribute("data-dragging"));
      await hand.start(next+sign*32,ny+45,2);
      await hand.lift(1);
      await hand.lift(2);
      assert.equal(await width(),228);
    });
    assert.deepEqual(touch,[240,280,164,228]);
    assert.deepEqual(await page.evaluate(()=>study.commits),[228]);
  }
  await page.locator("#title").focus();
  await setWidth(320);
  await page.locator("#root[data-gl-inspector-only]").waitFor();
  assert.equal(await active(),"done");
  await done.tap();
  await page.locator("#panel").waitFor({state:"hidden"});
  assert.equal(await active(),"opener");
  assert.equal(await opener.getAttribute("aria-expanded"),"false");
  assert.equal(await page.locator("#title").inputValue(),"Draft");
  await checkTree("Details");
  return {axes,actions,touch,accessibility,compactFocus:["done","draft","done","opener"],draft:"Whitewater"};
}

const results=[];
for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    const cases=[];
    for (const theme of ["light","dark"]) for (const dir of ["ltr","rtl"]) {
      const page=await browser.newPage({viewport:{width:720,height:452},deviceScaleFactor:2,
        hasTouch:true,colorScheme:theme,reducedMotion:dir==="rtl"?"reduce":"no-preference"});
      page.setDefaultTimeout(4500);
      const faults=[];
      page.on("pageerror",error=>faults.push(error.message));
      await setup(page,dir);
      const record=await page.evaluate(regression);
      if (!before) assert.deepEqual(record,{disabledOpen:false,cancelledOpen:false,repeatedClose:false,
        disabledClose:false,repeatedOpen:false,earlyKey:[false,212,168,212,212,212,212],
        constrained:[false,210.5,160,256,210.5],resizedDraft:[false,194.5,160,256,194.5,194.5],
        compact:[true,323.75,0,256,323.75,"done",true],commits:[212]});
      const budget=await page.evaluate(dragBudget);
      if (!before) assert.deepEqual(budget,{reaches:[true,true],target:[44,44],painted:4,
        steps:60,reads:0,cancelled:[200,200,0]});
      const checks=before?{}:await replay(page,theme,dir,engine===chromium);
      assert.deepEqual(faults,[]);
      cases.push({theme,dir,record,budget,...checks});
      await page.close();
    }
    results.push({engine:engine.name(),version:browser.version(),cases});
  } finally { await browser.close(); }
}
console.log(JSON.stringify({native,results},null,2));
