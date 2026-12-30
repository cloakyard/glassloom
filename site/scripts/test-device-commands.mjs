// Exercise the public package without application samples or access to devices.
// The captured scanner, photo and sketch transfers use generated PNG files.
import assert from "node:assert/strict";
import {mkdir,readdir} from "node:fs/promises";
import {join,resolve} from "node:path";
import {release} from "node:os";
import {chromium,firefox,webkit} from "playwright";
import {installOpeningClock} from "./inspect/step-opening.mjs";

const root=resolve(process.argv[2]);
const modules=(await readdir(root)).filter(n=>/^glassloom-[a-f0-9]{16}$/.test(n));
assert.equal(modules.length,1);
const folder=join(root,modules[0]),files=new Set(await readdir(folder));
const shots=process.argv.includes("--shots") && resolve(process.argv[process.argv.indexOf("--shots")+1]);
if (shots) await mkdir(shots);
const report={module:modules[0],platform:process.platform,release:release(),races:[],transfers:[],navigation:[]};
const html='<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">'+
  '<link rel="stylesheet" href="/commands.css"><style>:root{color-scheme:light dark}'+
  'nav{margin:48px auto;display:flex;justify-content:center}nav button{min-height:44px}</style><main></main>';
async function fixture(browser,model) {
  const [width,height,scale]=({desktop:[740,520,2],phone:[402,874,3],tablet:[820,1180,2]})[model];
  const page=await browser.newPage({viewport:{width,height},deviceScaleFactor:scale,hasTouch:model!=="desktop",
    reducedMotion:model==="tablet"?"reduce":"no-preference",colorScheme:model==="desktop"?"dark":"light"});
  page.setDefaultTimeout(5500);
  await page.route("**/*",route=>{
    const url=new URL(route.request().url()),file=url.pathname.slice(1);
    if (url.origin!=="http://127.0.0.1") return route.abort();
    if (!file) return route.fulfill({contentType:"text/html",body:html});
    if (!files.has(file)) return route.abort();
    return route.fulfill({path:join(folder,file),contentType:file.endsWith(".css")?"text/css":"text/javascript"});
  });
  if (process.argv.includes("--step-openings")) await page.addInitScript(installOpeningClock);
  await page.goto("http://127.0.0.1/");
  await page.evaluate(async()=>{window.api=await import("/index.mjs")});
  return page;
}

// A provider can signal removal while one of its properties is being read.
// The replacement also offers Scan Document, so checking the ID is insufficient.
function stageRace(stage) {
  window.probe?.commands.destroy();
  const root=document.querySelector("main");
  root.innerHTML="<nav></nav>";
  const bar=root.firstElementChild;
  let source="original",revoked=false;
  const actions=[];
  function change(point) {
    if (revoked || point!==stage) return;
    revoked=true;
    source="replacement";
    if (stage.endsWith("destroy")) commands.destroy();
    else if (stage.endsWith("switch")) other.click();
    else commands.close();
  }
  const command={id:"scan",get label(){change("label");return "Scan Document"},
    shortcut:"Ctrl+K",
    enabled() {
      for(const point of ["enabled","enabled-destroy","enabled-switch"]) change(point);
      return true;
    },
    run(target){actions.push(target.source)},
  };
  const commands=api.mountCommands(root,{bar,apple:false,context(){
    const value={source,element:opener};
    change("context");
    return value;
  },menus:[
    {label:"Capture",active(){change("active");return true},groups:[{id:"devices",items:[command]}]},
    {label:"Edit",groups:[{id:"other",items:[{id:"copy",label:"Copy",run:()=>actions.push("Copy")}]}]},
  ]});
  const [opener,other]=commands.triggers;
  const panel=root.querySelector('[role=menu]');
  if (stage.startsWith("toggle")) panel.addEventListener("beforetoggle",event=>{
    if (stage==="toggle-veto") event.preventDefault();
    else change(stage);
  },{once:true});
  opener.focus();
  window.probe={commands,read(){
    return {actions,expanded:commands.triggers.filter(b=>b.getAttribute("aria-expanded")==="true").map(b=>b.textContent),
      visible:panel.matches(":popover-open")?panel.getAttribute("aria-label"):null,
      rows:[...panel.querySelectorAll('[role=menuitem]')].map(b=>b.getAttribute("aria-label"))};
  }};
}

async function revoke(browser) {
  const page=await fixture(browser,"desktop");
  const engine=browser.browserType().name();
  const errors=[];
  page.on("pageerror",e=>errors.push(e.name));
  const capture=page.getByRole("button",{name:"Capture"});
  const common=["active","context","enabled"];
  const rows=[];
  for(const path of ["shortcut","invoke","enabled","open"]){
    const stages=path==="open"?[...common,"label","enabled-switch","enabled-destroy",
      "toggle-veto","toggle-close","toggle-switch","toggle-destroy"]:common;
    for(const stage of stages){
      await page.evaluate(stageRace,stage);
      const run=async()=>{
        if(path==="shortcut") await page.keyboard.press("Control+k");
        else if(path==="open") await page.keyboard.press("ArrowDown");
        else return page.evaluate(path=>probe.commands[path]("scan"),path);
        return null;
      };
      const result=await run();
      const state=await page.evaluate(()=>probe.read());
      const row={path,stage,result,...state,errors:errors.splice(0)};
      if(!stage.endsWith("destroy")){
        await page.evaluate(()=>probe.commands.close());
        await capture.focus();
        const next=await run();
        if(path==="open") await page.keyboard.press("Enter");
        row.fresh={result:next,...await page.evaluate(()=>probe.read())};
        assert.deepEqual(errors,[]);
      }
      rows.push(row);
    }
  }
  report.races.push({engine,version:browser.version(),rows});
  await page.close();
}

// Count DOM operations instead of relying on headless frame timing. Run a
// complete forward and reverse traversal, including separators and wrapping.
function work() {
  const {panel,bar,rows}=window.list;
  const {matches,querySelectorAll}=Element.prototype, read=window.getComputedStyle;
  const counts={keys:0,queries:0,checks:0,directions:0};
  try {
    Element.prototype.matches=function(selector){
      if (this.parentNode===panel && selector===":disabled") counts.checks++;
      return matches.call(this,selector);
    };
    panel.querySelectorAll=function(selector){
      counts.queries++;
      return querySelectorAll.call(this,selector);
    };
    window.getComputedStyle=function(node,...args){
      if(node===bar) counts.directions++;
      return read(node,...args);
    };
    let index=0;
    for (const step of [1,-1]) for (let i=0;i<rows.length;i++) {
      const key=step>0?"ArrowDown":"ArrowUp";
      rows[index].dispatchEvent(new KeyboardEvent("keydown",{key,bubbles:true,cancelable:true}));
      index=(index+rows.length+step)%rows.length;
      if (document.activeElement!==rows[index]) throw Error("Unexpected focus at "+index);
      counts.keys++;
    }
  } finally {
    Element.prototype.matches=matches;
    delete panel.querySelectorAll;
    window.getComputedStyle=read;
  }
  return counts;
}

async function navigation(browser) {
  const page=await fixture(browser,"desktop");
  const engine=browser.browserType().name(), result={engine,version:browser.version(),colors:{},focus:[]};
  await page.evaluate(()=>{
    const root=document.querySelector("main");
    const bar=root.appendChild(document.createElement("nav"));
    const actions=[];
    const items=Array.from({length:64},(_,i)=>({
      id:String(i),label:["Scan Document","Save Snapshot","Add Sketch","Take Photo"][i]??"Device "+i,
      shortcut:i?"":"Ctrl+Shift+S",run:()=>actions.push(i),
    }));
    const commands=api.mountCommands(root,{bar,apple:false,menus:[{label:"Capture",groups:[
      {id:"devices",items:items.slice(0,4)},{id:"sources",items:items.slice(4)},
    ]}]});
    const panel=root.querySelector('[role=menu]');
    commands.triggers[0].focus();
    window.list={commands,bar,panel,actions};
  });
  const scan=page.getByRole("menuitem",{name:"Scan Document"});
  const state=()=>scan.evaluate(el=>{
    const {color,backgroundColor}=getComputedStyle(el);
    const hint=getComputedStyle(el.querySelector("kbd"));
    return {color,backgroundColor,hint:hint.color,opacity:Number(hint.opacity)};
  });
  await page.keyboard.press("Enter");
  for (const colorScheme of ["light","dark"]){
    await page.emulateMedia({colorScheme});
    await scan.hover();
    const colors=result.colors[colorScheme]={hover:await state()};
    await page.mouse.move(2,2);
    await page.keyboard.press("Home");
    colors.focus=await state();
    if (engine==="chromium"){
      if (shots) await scan.screenshot({path:join(shots,"hint-"+colorScheme+".png")});
      await page.emulateMedia({contrast:"more"});
      colors.more=await state();
      await page.emulateMedia({contrast:"no-preference"});
      await scan.evaluate(el=>el.style.cssText="--selected:#fedcba;--gl-command-ink:#123456");
      colors.custom=await state();
      await page.emulateMedia({forcedColors:"active"});
      colors.forced=await state();
      await page.emulateMedia({forcedColors:"none"});
      await scan.evaluate(el=>el.removeAttribute("style"));
    }
    await scan.evaluate(el=>el.parentElement.focus());
  }
  await page.keyboard.press("Home");
  result.hint=await scan.locator("kbd").textContent();
  result.binding=await scan.getAttribute("aria-keyshortcuts");
  await page.evaluate(()=>{list.rows=[...list.panel.querySelectorAll("button")]});
  result.work=await page.evaluate(work);
  // Ensure the optimized traversal never uses cached order or availability.
  await page.evaluate(()=>{
    const {rows}=list;
    rows[1].disabled=true;
    rows[2].inert=true;
    rows[3].setAttribute("aria-disabled","true");
    rows[4].before(rows[63]);
  });
  for (const key of ["ArrowDown","ArrowUp","ArrowUp","Home","End","s","s","a","Enter"]){
    if (key==="End") await page.evaluate(()=>{list.rows[1].disabled=false});
    await page.keyboard.press(key);
    result.focus.push(await page.evaluate(()=>list.rows.indexOf(document.activeElement)));
  }
  result.actions=await page.evaluate(()=>{
    if (list.panel.matches(":popover-open") || document.activeElement!==list.commands.triggers[0])
      throw Error("Activation did not restore the opener");
    return list.actions;
  });
  await page.evaluate(()=>list.commands.destroy());
  assert.deepEqual(await page.pageErrors(),[]);
  report.navigation.push(result);
  await page.close();
}

// Use actual Files, decode them with the browser and copy to the import
// canvas only for the current request. No platform pairing is simulated.
async function mountTransfers() {
  const root=document.querySelector("main");
  root.innerHTML='<nav></nav><canvas width="48" height="32" aria-label="Imported picture"></canvas><output>Empty</output>';
  const bar=root.firstElementChild,picture=root.querySelector("canvas"),status=root.querySelector("output");
  const labels=["Take Photo","Scan Document","Add Sketch"];
  const enabled={Scanner:[1],Tablet:[0,2],Offline:[],Camera:[0]};
  const titles=["Delta survey","Field record","Contour study"];
  const files=await Promise.all(titles.map(async (name,index)=>{
    const sheet=document.createElement("canvas");
    sheet.width=48;sheet.height=32;
    const draw=sheet.getContext("2d");
    draw.fillStyle=["#c82030","#38a850","#3468d0"][index];
    draw.fillRect(0,0,48,32);
    draw.fillStyle="#fefefe";draw.fillRect(32,0,16,32);
    const blob=await new Promise(resolve=>sheet.toBlob(resolve,"image/png"));
    return new File([blob],name+".png",{type:"image/png"});
  }));
  const image=picture.getContext("2d",{willReadFrequently:true});
  const commits=[];
  let device="Scanner",pending,hold=false,release,malformed=false,disposed=0,late=0;
  async function transfer({source},index){
    const request=pending={};
    status.textContent="Loading";
    let bitmap;
    try {
      const file=malformed?new File(["invalid"],"scan.png",{type:"image/png"}):files[index];
      malformed=false;
      bitmap=await createImageBitmap(file);
      if (hold) {
        hold=false;
        await new Promise(resolve=>{release=resolve});
      }
      if (pending!==request) { late++;return; }
      image.drawImage(bitmap,0,0);
      status.textContent=titles[index];
      commits.push({source,title:titles[index],file:file.name,width:bitmap.width,height:bitmap.height});
    } catch {
      if (pending===request) status.textContent="Invalid image";
    } finally {
      if (bitmap) { bitmap.close(); disposed+=Number(bitmap.width===0 && bitmap.height===0); }
      if (pending===request) pending=null;
    }
  }
  const items=labels.map((label,index)=>({label,id:String(index),
    enabled:target=>!pending && enabled[target.source].includes(index),
    run:target=>transfer(target,index),
  }));
  const commands=api.mountCommands(root,{bar,context:()=>({source:device,element:opener}),
    menus:[{label:"Capture",groups:[{id:"devices",items}]}]});
  const [opener]=commands.triggers,panel=root.querySelector('[role=menu]');
  opener.focus();
  let motion;
  const observer=new MutationObserver(()=>{
    if (!panel.matches(":popover-open")) return;
    const selected=panel.children[1];
    const opacity=()=>Number(getComputedStyle(selected).opacity);
    const current=motion={duration:panel.getAnimations().map(a=>a.effect.getTiming().duration),trace:[]};
    if (window.stepOpening?.(panel,current,opacity)) return;
    const start=performance.now();
    function sample(){
      if (current!==motion || !panel.matches(":popover-open")) return;
      current.trace.push([+(performance.now()-start).toFixed(2),+opacity().toFixed(4)]);
      if (panel.getAnimations().length) requestAnimationFrame(sample);
    }
    sample();
  });
  observer.observe(opener,{attributes:true,attributeFilter:["aria-expanded"]});
  const focus=()=>document.activeElement===opener?"Capture":document.activeElement===panel?"menu":
    document.activeElement?.getAttribute("aria-label");
  window.study={
    connect(name){
      if (pending) status.textContent="Cancelled";
      pending=null;
      device=name;
      commands.close();
    },
    state:()=>({focus:focus(),status:status.textContent,open:panel.matches(":popover-open"),
      count:commits.length,disposed,late,held:!!release,
      pixels:[8,40].map(x=>[...image.getImageData(x,16,1,1).data])}),
    motion:()=>motion,focus,commits,hold:()=>{hold=true},bad:()=>{malformed=true},
    release:()=>{release();release=null},destroy(){observer.disconnect();commands.destroy()},
  };
}

async function transferRun(browser,model) {
  const page=await fixture(browser,model);
  const engine=browser.browserType().name(),touch=model!=="desktop";
  const row={engine,model,devices:{},checkpoints:{}};
  const opener=page.getByRole("button",{name:"Capture"});
  const menu=page.getByRole("menu",{name:"Capture"});
  const key=k=>page.keyboard.press(k);
  const press=el=>touch?el.tap():el.click();
  const settle=()=>page.waitForFunction(()=>!document.querySelector(".gl-menu-return")&&!document.getAnimations().length);
  const connect=name=>page.evaluate(name=>study.connect(name),name);
  async function checkpoint(name,status) {
    if (status) await page.waitForFunction(status=>study.state().status===status,status);
    await settle();
    row.checkpoints[name]=await page.evaluate(()=>study.state());
  }
  const shot=name=>shots && engine==="chromium"?
    menu.screenshot({path:join(shots,model+"-"+name+".png")}):null;
  await page.evaluate(mountTransfers);
  for(const device of ["Scanner","Tablet","Offline","Camera"]){
    await connect(device);
    await press(opener);
    await menu.waitFor();
    await settle();
    const current=row.devices[device]={
      tree:await menu.ariaSnapshot(),
      bounds:await menu.boundingBox(),
      items:await menu.getByRole("menuitem").evaluateAll(nodes=>nodes.map(n=>
        [n.getAttribute("aria-label"),!n.disabled,n.offsetHeight])),
      focus:[await page.evaluate(()=>study.focus())],
    };
    if(device==="Scanner"){
      row.motion=await page.evaluate(()=>study.motion());
      await shot("open");
    }
    for(let i=0;i<(device==="Tablet"?2:1);i++){
      await key("ArrowDown");
      current.focus.push(await page.evaluate(()=>study.focus()));
    }
    if(device==="Scanner"){
      await shot("skip");
      const selection=()=>menu.getByRole("menuitem",{name:"Scan Document"}).evaluate(node=>{
        const {backgroundColor,color}=getComputedStyle(node);
        return {backgroundColor,color};
      });
      row.colors={standard:await selection()};
      if (engine==="chromium"){
        await page.emulateMedia({contrast:"more"});
        row.colors.more=await selection();
        await page.emulateMedia({contrast:"no-preference"});
        await menu.evaluate(el=>{
          el.style.setProperty("--selected","#fedcba");
          el.style.setProperty("--gl-command-ink","#123456");
        });
        row.colors.custom=await selection();
        await page.emulateMedia({forcedColors:"active"});
        row.colors.forced=await selection();
        row.colors.system=await page.evaluate(()=>{
          const probe=document.createElement("div");
          probe.style.cssText="forced-color-adjust:none;background:Highlight;color:HighlightText";
          document.body.append(probe);
          const {backgroundColor,color}=getComputedStyle(probe);
          probe.remove();
          return {backgroundColor,color};
        });
        await page.emulateMedia({forcedColors:"none"});
        await menu.evaluate(el=>{
          el.style.removeProperty("--selected");
          el.style.removeProperty("--gl-command-ink");
        });
      }
    }
    if(device==="Offline"){
      await key("Enter");
      await checkpoint("offline");
      await key("Escape");
    } else if (touch || device==="Camera") {
      await press(menu.getByRole("menuitem",{name:current.focus.at(-1)}));
    } else await key("Enter");
    await checkpoint(device,({Scanner:"Field record",Tablet:"Contour study",Camera:"Delta survey"})[device]);
  }
  // A failed decode must preserve the last image. Then deliver an old scan
  // after reconnecting the same provider and completing a fresh sketch.
  const start=async()=>{await key("ArrowDown");await key("Enter")};
  await connect("Scanner");
  await page.evaluate(()=>study.bad());
  await start();
  await checkpoint("malformed","Invalid image");
  await page.evaluate(()=>study.hold());
  await start();
  await page.waitForFunction(()=>study.state().held);
  await checkpoint("delayed","Loading");
  await connect("Offline");
  await connect("Scanner");
  await checkpoint("reconnected","Cancelled");
  await connect("Tablet");
  await key("ArrowDown");await key("ArrowDown");await key("Enter");
  await checkpoint("replacement","Contour study");
  await page.evaluate(()=>study.release());
  await page.waitForFunction(()=>study.state().late===1);
  await checkpoint("late","Contour study");
  row.commits=await page.evaluate(()=>study.commits);
  await page.evaluate(()=>study.destroy());
  assert.deepEqual(await page.pageErrors(),[]);
  report.transfers.push(row);
  await page.close();
}

for(const engine of [chromium,firefox,webkit]){
  const browser=await engine.launch();
  try {
    await navigation(browser);
    if (process.argv.includes("--navigation-only")) continue;
    console.error(engine.name(), "revocation");
    await revoke(browser);
    for(const model of ["desktop","phone","tablet"]) {
      console.error(engine.name(),model);
      await transferRun(browser,model);
    }
  } finally {await browser.close()}
}
console.log(JSON.stringify(report));
