// Replay Field Notes command groups and verify nested application ownership.
// Accept source modules or a single unpacked Glassloom Web preview.
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const before=process.argv.includes("--before");
const path=process.argv.slice(2).find(a=>!a.startsWith("--")) ?? process.env.GLASSLOOM_WEB_PACKAGE;
let folder=path ? resolve(path) : fileURLToPath(new URL("../../ports/web/",import.meta.url));
if (!(await readdir(folder)).includes("commands.mjs")) {
  const versions=(await readdir(folder)).filter(n=>/^glassloom-[a-f0-9]{16}$/.test(n));
  assert.equal(versions.length,1);
  folder=join(folder,versions[0]);
}
const reference=JSON.parse(await readFile(new URL("../../evidence/interaction/notebook/swiftui/frames.json",import.meta.url)));
const native=Object.fromEntries(reference.map(r=>[r.step,r]));
const titles=["Undo","Redo","Cut","Copy","Paste","Select All","Hide Sidebar","Hide Toolbar","Show Inspector",
  "Save Snapshot","Pin Note","Archive Copy"];
const shortcuts=Object.fromEntries(Object.values(native.start.menus).flat().filter(r=>titles.includes(r.title))
  .map(r=>[r.title,[r.control&&"Control",r.command&&"Meta",r.option&&"Alt",r.shift&&"Shift",r.key.toUpperCase()].filter(Boolean).join("+")]));
assert.equal(Object.keys(shortcuts).length,12);
const fileOrder=native.start.menus.File.map(r=>r.title).filter(t=>["Mark Draft","Save Snapshot","Print…"].includes(t));

async function setup({mode,rtl}) {
  const {mountCommands,placeCommandGroup,textEditingCommands}=await import("/commands.mjs");
  const root=document.querySelector("main");
  const outerBar=root.appendChild(document.createElement("nav"));
  const host=root.appendChild(document.createElement("article"));
  const target=mode==="light"?host:host.attachShadow({mode});
  target.innerHTML='<link rel="stylesheet" href="/commands.css"><input id="sibling"><section><nav></nav>'+
    '<aside><button>North</button></aside><input id="editor"></section>';
  const style=target.querySelector("link");
  if (!style.sheet) await new Promise((resolve,reject)=>{style.onload=resolve;style.onerror=reject;});
  root.dir=rtl?"rtl":"ltr";
  const scope=target.querySelector("section"),bar=scope.querySelector("nav"),shelf=scope.querySelector("aside");
  const editor=scope.querySelector("input"),row=shelf.firstElementChild;
  const actions=[];
  let active=true,enabled=true,owner=editor,pinned=false,archive=0,titleReads=0,translate=false;
  const pin={id:"pin",get label(){titleReads++; return pinned?"Unpin Note":"Pin Note";},
    shortcut:"Ctrl+Shift+P",enabled:()=>enabled,run(){actions.push("inner");pinned=!pinned;}};
  mountCommands(root,{bar:outerBar,apple:true,menus:[{label:"Other",groups:[{id:"other",items:[
    {id:"pin",label:"Pin other",shortcut:"Ctrl+Shift+P",run:()=>actions.push("outer")},
    {id:"help",label:"Help",shortcut:"Ctrl+Shift+H",run:()=>actions.push("help")},
  ]}]}]});
  const initial=[{id:"new",items:[]},{id:"print",items:[{id:"print",label:"Print…",run(){}}]}];
  const file=placeCommandGroup(placeCommandGroup(initial,"new","after",
    {id:"insert",items:[{id:"draft",label:"Mark Draft",run(){archive+=10;}}]}),
    "print","replace",{id:"snapshot",items:[{id:"save",label:"Save Snapshot",shortcut:"Ctrl+P",run(){archive+=100;}}]});
  const sidebar={id:"sidebar",get label(){
    if (translate) return rtl?"إخفاء الشريط الجانبي للملاحظات":"Seitenleiste für Notizen ausblenden";
    return shelf.hidden?"Show Sidebar":"Hide Sidebar";},
    apple:"Ctrl+Meta+S",run(){
      if (shelf.contains(scope.getRootNode().activeElement)) editor.focus();
      shelf.hidden=!shelf.hidden;
    }};
  const view=placeCommandGroup([{id:"inspect",items:[
    {id:"inspect",label:"Show Inspector",apple:"Ctrl+Meta+I",run(){}},
    {id:"tools",label:"Hide Toolbar",apple:"Meta+Alt+T",run(){}},
  ]}],"inspect","before",{id:"sidebar",items:[sidebar]});
  const inner=mountCommands(scope,{bar,apple:true,context:()=>({element:owner}),menus:[
    {label:"Notebook",active:()=>active,groups:[{id:"notes",items:[pin,
      {id:"archive",label:"Archive Copy",shortcut:"Ctrl+Shift+K",enabled:()=>pinned,run(){archive++;}},
    ]}]},
    {label:"File",groups:file},{label:"Edit",groups:textEditingCommands()},{label:"View",groups:view},
  ]});
  const [notes,,,controls]=inner.triggers,panel=scope.querySelector('[role="menu"]');
  for (const button of inner.triggers) button.style.cssText="min-height:44px;min-width:44px";
  const focus=()=>scope.getRootNode().activeElement;
  const center=node=>{const b=node.getBoundingClientRect();return [b.x+b.width/2,b.y+b.height/2];};
  const rows=()=>Array.from(panel.querySelectorAll('[role="menuitem"]'),n=>{
    if (n.firstChild.textContent!==n.ariaLabel) throw Error("Visible and accessible labels differ");
    return {title:n.ariaLabel,enabled:!n.disabled,key:n.getAttribute("aria-keyshortcuts")};
  });
  const open=i=>{inner.triggers[i].click();return rows();};
  window.trial={
    async ready(){await document.fonts.ready;editor.focus();},
    focus(id) {
      if (id==="sibling") target.querySelector("#sibling").focus();
      else (owner=id==="row"?row:editor).focus();
    },
    available:()=>inner.enabled("pin"),
    invoke:()=>inner.invoke("pin"),
    lock(mode) {
      if (mode==="inactive") active=false;
      if (mode==="aria") scope.setAttribute("aria-disabled","true");
      if (mode==="revoked") editor.addEventListener("focus",()=>{active=false;},{once:true});
      if (mode==="removed") editor.addEventListener("focus",()=>notes.remove(),{once:true});
      if (mode==="disabled") enabled=false;
      if (mode==="fresh") {active=true;enabled=true;scope.removeAttribute("aria-disabled");}
    },
    open,close:()=>inner.close(),rows,
    translate(){
      translate=true;
      document.documentElement.style.fontSize="200%";
      scope.lang=rtl?"ar":"de";
    },
    inspect() {
      const start=titleReads,menus=[];
      for (let i=0;i<4;i++) {
        const entries=open(i);
        menus.push({entries,separators:panel.querySelectorAll('[role="separator"]').length});
        inner.close();
      }
      return {menus,reads:titleReads-start,host:initial.map(g=>g.id)};
    },
    point:node=>center(node==="view"?controls:node==="notes"?notes:panel.querySelector("button")),
    async settle(){
      await Promise.all(panel.getAnimations().map(a=>a.finished));
      const button=panel.querySelector("button"),b=button.getBoundingClientRect();
      return {height:b.height,visible:b.left>=0 && b.top>=0 && b.right<=innerWidth && b.bottom<=innerHeight,
        overflow:button.scrollWidth>button.clientWidth,dir:getComputedStyle(button).direction};
    },
    state:()=>({focus:focus()===editor?"editor":focus()===row?"row":focus()?.id,
      actions:[...actions],archive,pinned,sidebar:!shelf.hidden,open:panel.matches(":popover-open")}),
    reset(){inner.close();owner=editor;editor.focus();this.lock("fresh");actions.length=0;},
    destroy(){inner.destroy();editor.focus();},
  };
}

async function run(page,profile) {
  const state=()=>page.evaluate(()=>trial.state());
  const press=key=>page.keyboard.press(key);
  const pin=()=>press("Meta+Shift+p");
  const lock=mode=>page.evaluate(m=>trial.lock(m),mode);
  const reset=()=>page.evaluate(()=>trial.reset());
  const open=i=>page.evaluate(i=>trial.open(i),i);
  const close=()=>page.evaluate(()=>trial.close());
  await page.goto("http://localhost/");
  await page.evaluate(setup,profile);
  await page.evaluate(()=>trial.ready());
  const ownership={};
  for (const mode of ["fresh","inactive","aria","disabled"]) {
    await reset();
    await lock(mode);
    const available=await page.evaluate(()=>trial.available());
    await pin();
    const shortcut=(await state()).actions;
    const invoked=await page.evaluate(()=>trial.invoke());
    ownership[mode]={available,shortcut,invoked,actions:(await state()).actions};
  }
  await reset();
  await press("Meta+Shift+h");
  ownership.global=(await state()).actions;
  await reset();
  await page.evaluate(()=>trial.focus("sibling"));
  await pin();
  ownership.sibling=(await state()).actions;
  for (const mode of ["revoked","removed"]) {
    await reset();
    await open(0);
    await lock(mode);
    await press("Home");
    await press("Enter");
    ownership[mode]=(await state()).actions;
  }
  await page.evaluate(()=>trial.destroy());
  await pin();
  ownership.released=(await state()).actions.slice(ownership.removed.length);

  await page.goto("http://localhost/");
  await page.evaluate(setup,profile);
  await page.evaluate(()=>trial.ready());
  const {menus,reads,host}=await page.evaluate(()=>trial.inspect());
  const ax=[];
  const session=page.context().browser().browserType()===chromium?await page.context().newCDPSession(page):null;
  async function checkAccessibility() {
    if (!session) return;
    const tree=await session.send("Accessibility.getFullAXTree");
    const items=tree.nodes.filter(node=>!node.ignored && node.role.value==="menuitem");
    const get=(node,key)=>node.properties.find(p=>p.name===key)?.value.value;
    const entries=items.map(n=>({name:n.name.value,disabled:!!get(n,"disabled"),key:get(n,"keyshortcuts")}));
    const rows=await page.evaluate(()=>trial.rows());
    assert.deepEqual(entries,rows.map(r=>({name:r.title,disabled:!r.enabled,key:r.key})));
    ax.push(entries);
  }
  const keys=Object.fromEntries(menus.flatMap(m=>m.entries.filter(r=>r.key).map(r=>[r.title,r.key])));
  assert.deepEqual(keys,shortcuts);
  assert.deepEqual(host,["new","print"]);
  assert.deepEqual(menus[1].entries.map(r=>r.title),fileOrder);
  assert.equal(menus[1].separators,1);
  assert.equal(menus[3].entries[0].title,"Hide Sidebar");
  assert.equal(menus[3].separators,1);
  const phases=[];
  for (const [name,menu,key] of [["start"],["pinned",0,"Home"],["sent",0,"End"],["insert",1,"Home"],["replace",1,"End"]]) {
    if (key) {
      await open(menu);
      await press(key);
      await press("Enter");
    }
    const {archive,pinned,focus}=await state();
    const items=await open(0);
    if (name==="start" || name==="pinned") await checkAccessibility();
    await close();
    assert.deepEqual({archive,pinned,focus},{archive:native[name].count,pinned:native[name].pinned,focus:"editor"});
    assert.deepEqual(items.map(r=>[r.title,r.enabled]),native[name].menus.Notebook.map(r=>[r.title,r.enabled]));
    phases.push({name,archive,pinned,focus});
  }
  await page.evaluate(()=>trial.focus("row"));
  const tap=async node=>page.touchscreen.tap(...await page.evaluate(n=>trial.point(n),node));
  await tap("view");
  const geometry=await page.evaluate(()=>trial.settle());
  assert.ok(geometry.visible && geometry.height>=44 && !geometry.overflow,JSON.stringify(geometry));
  assert.equal(geometry.dir,profile.rtl?"rtl":"ltr");
  await tap("item");
  const hide=await state();
  assert.equal(hide.focus,"editor");
  assert.equal(hide.sidebar,native.hide.sidebar);
  const label=(await open(3))[0].title;
  assert.ok(native.hide.menus.View.some(r=>r.title===label && r.enabled));
  await close();
  await page.evaluate(()=>trial.focus("editor"));
  await press("Control+Meta+s");
  const show=await state();
  assert.equal(show.sidebar,native.show.sidebar);
  assert.equal(show.focus,"editor");
  await page.evaluate(()=>trial.translate());
  await tap("view");
  const wide=await page.evaluate(()=>trial.settle());
  const translated=(await page.evaluate(()=>trial.rows()))[0].title;
  assert.ok(wide.visible && wide.height>=44 && !wide.overflow,JSON.stringify(wide));
  assert.equal(translated,profile.rtl?"إخفاء الشريط الجانبي للملاحظات":"Seitenleiste für Notizen ausblenden");
  await checkAccessibility();
  await press("Escape");
  if (session) await session.detach();
  assert.equal((await state()).focus,"editor");
  await page.mouse.click(...await page.evaluate(()=>trial.point("notes")));
  await press("a");
  await press("Enter");
  assert.equal((await state()).archive,native.replace.count+1);
  return {ownership,reads,keys,phases,geometry,ax,sidebar:{label,afterHide:hide.focus,afterShow:show.focus,translated,wide}};
}

// Route a keyboard sequence between two independently mounted pages in the
// same browser context. Headless engines differ in how they report focus.
async function twoPages(first) {
  const second=await first.context().newPage();
  const state=p=>p.evaluate(()=>trial.state());
  const pages=[first,second];
  try {
    for (const p of pages) {
      await p.goto("http://localhost/");
      await p.evaluate(setup,{mode:"light",rtl:false});
      await p.evaluate(()=>trial.ready());
    }
    const steps=[];
    for (const selected of [0,1,0]) {
      const current=pages[selected];
      await current.bringToFront();
      await current.evaluate(()=>trial.focus("editor"));
      await current.keyboard.press("Control+Meta+s");
      const result=await Promise.all(pages.map(state));
      const [left,right]=result.map(s=>s.sidebar);
      assert.equal(result[selected].focus,"editor");
      steps.push([selected,left,right]);
    }
    assert.deepEqual(steps,[[0,false,true],[1,false,false],[0,true,false]]);
    assert.deepEqual(await second.pageErrors(),[]);
    return steps;
  } finally {await second.close();}
}

const results=[];
for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    for (const mode of ["light","open","closed"]) {
      const rtl=mode==="closed",profile={mode,rtl};
      const context=await browser.newContext({viewport:mode==="light"?{width:800,height:460}:{width:390,height:844},
        deviceScaleFactor:mode==="light"?1:2,hasTouch:true,colorScheme:rtl?"dark":"light",
        reducedMotion:rtl?"reduce":"no-preference"});
      const page=await context.newPage();
      page.setDefaultTimeout(3500);
      await context.route("http://localhost/**",route=>{
        const path=new URL(route.request().url()).pathname;
        if (path==="/") return route.fulfill({contentType:"text/html",body:'<!doctype html><link rel="stylesheet" href="/commands.css"><main></main>'});
        if (!/^\/[a-z0-9.-]+\.(mjs|css)$/.test(path)) return route.abort();
        return route.fulfill({path:join(folder,path)});
      });
      const result=await run(page,profile);
      if (mode==="light") result.pages=await twoPages(page);
      assert.deepEqual(await page.pageErrors(),[]);
      results.push({engine:engine.name(),version:browser.version(),...profile,...result});
      await context.close();
    }
  } finally {await browser.close();}
}
console.log(JSON.stringify(results,null,2));
for (const {ownership,reads} of results) {
  if (before) {
    for (const id of ["fresh","inactive","aria"])
      assert.deepEqual(ownership[id],{available:true,shortcut:["outer"],invoked:true,actions:["outer","inner"]});
    assert.deepEqual(ownership.disabled,{available:false,shortcut:["outer"],invoked:false,actions:["outer"]});
    assert.deepEqual(ownership.revoked,["inner"]);
    assert.deepEqual(ownership.removed,["inner"]);
    assert.equal(reads,2);
  } else {
    assert.equal(reads,1);
    assert.deepEqual(ownership.fresh,{available:true,shortcut:["inner"],invoked:true,actions:["inner","inner"]});
    for (const id of ["inactive","aria","disabled"])
      assert.deepEqual(ownership[id],{available:false,shortcut:[],invoked:false,actions:[]});
    assert.deepEqual(ownership.revoked,[]);
    assert.deepEqual(ownership.removed,[]);
  }
  assert.deepEqual(ownership.sibling,["outer"]);
  assert.deepEqual(ownership.released,["outer"]);
  assert.deepEqual(ownership.global,["help"]);
}
