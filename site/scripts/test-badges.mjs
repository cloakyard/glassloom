// Run against ports/web or the inner module directory from an extracted preview.
import assert from "node:assert/strict";
import {build} from "esbuild";
import {readFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium, firefox, webkit} from "playwright";

const root = resolve(process.argv[2] ?? fileURLToPath(new URL("../../ports/web/", import.meta.url)));
const {outputFiles} = await build({stdin:{contents:`
  export {mountTree} from "./collections.mjs";
  export {mountTabs, mountTabDock} from "./navigation.mjs";
  export {tabDockLayers} from "./dock-lens.mjs";`,resolveDir:root},write:false,bundle:true,
  format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
const sheets = await Promise.all(["layout.css","editor.css"].map(file=>readFile(join(root,file),"utf8")));
const ids = ["Inbox","Saved","Explore"];
const initial = [0,"New",12], changed = [7,null,128];
const fixture = `<style>
  html { color-scheme: light dark; font: 16px system-ui; }
  body { margin:0; }
  #dock { margin:60px auto; width:min(100% - 40px,490px); }
  #dock[data-gl-space=phone] { width:266px; --gl-tab-height:54px; --gl-dock-radius:31px; }
  #dock[data-gl-space=tablet] { width:253.5px; }
  #dock[data-gl-space=tablet] svg { display:none; }
  #dock[data-gl-space=tablet] #Inbox { flex-basis:75px; }
  #dock[data-gl-space=tablet] #Saved { flex-basis:80px; }
  #dock[data-gl-space=tablet] #Explore { flex-basis:90.5px; }
  #folders { width:min(100% - 50px,340px); margin:auto }
  #notice { text-align:center; }
</style>
<div id="dock" class="gl-destinations">
  <div role="tablist" aria-label="Sections" data-gl-section="tabs">
    ${ids.map((name,i)=>`<button id="${name}" role="tab" aria-controls="panel${i}"
      ${i===1?'aria-describedby="extra" aria-label="Saved"':""}>
      <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor">
        <path d="${["M3 14L6 5H18L21 14V19H3ZM3 14H8L10 16H14L16 14H21","M6 4H18V20L12 15L6 20Z","M12 2L22 12L12 22L2 12Z"][i]}"/>
      </svg><span>${name}</span></button>`).join("")}
  </div>
</div>
${ids.map((name,i)=>`<div id="panel${i}" role="tabpanel" aria-labelledby="${name}"></div>`).join("")}
<div id="folders" aria-label="Folders"></div>
<div id="notice" role="status" aria-atomic="true"></div>
<div id="extra" hidden>Bookmarks</div>`;

async function setup(page, dir) {
  await page.setContent(fixture);
  for (const content of sheets) await page.addStyleTag({content});
  await page.addScriptTag({content:outputFiles[0].text});
  await page.evaluate(({dir,ids,initial})=>{
    document.documentElement.dir = dir;
    window.changes = [];
    window.tabs = controls.mountTabDock(dock,{adaptive:{container:document.documentElement},
      onChange:value=>changes.push(value)});
    const leaf = Object.freeze({id:"reports",name:"Reports",badge:0});
    window.tree = controls.mountTree(folders,{sections:[{id:"routes",name:"Routes",items:[
      {id:"trails",name:"Trails",badge:"Reviewed",children:[leaf]}
    ]}],expanded:["trails"],onChange:()=>changes.push("tree")});
    window.setValues = values=>ids.map((name,i)=>tabs.setBadge(name,values[i]));
    window.read = ()=>ids.map(name=>{
      const tab = document.getElementById(name), badge = tab.querySelector(".gl-badge");
      const r = tab.getBoundingClientRect();
      const result = {name,width:r.width,height:r.height,x:r.x,y:r.y};
      if (!badge) return result;
      const b = badge.getBoundingClientRect(), label = tab.querySelector("span").getBoundingClientRect();
      const x = dir==="rtl" ? r.right-b.right : b.left-r.left;
      const overlap = b.top<label.bottom && b.bottom>label.top && b.left<label.right && b.right>label.left;
      const hit = document.elementFromPoint(b.left+b.width/2,b.top+b.height/2)?.closest("button");
      return {...result,badge:{text:badge.textContent,x,y:b.top-r.top,width:b.width,height:b.height,overlap,
        fits:badge.scrollWidth<=badge.clientWidth,hit:hit===tab}};
    });
    setValues(initial);
  },{dir,ids,initial});
}

async function check(page, engine, width, mode) {
  const dir = mode==="rtl" ? "rtl" : "ltr";
  await setup(page,dir);
  const measure = async (values, label)=>{
    const rows = await page.evaluate(()=>read());
    if (process.env.GLASSLOOM_BADGE_CAPTURE) await page.locator("#dock").screenshot({
      path:join(process.env.GLASSLOOM_BADGE_CAPTURE,`${engine}-${width}-${mode}-${label}.png`)});
    for (const [i,row] of rows.entries()) {
      const b = row.badge;
      assert(row.width>=44 && row.height>=44);
      assert.equal(b?.text,values[i] ? String(values[i]) : undefined);
      if (b) {
        assert(b.hit && b.fits && !b.overlap,JSON.stringify(row));
        assert(b.x>=row.width/2 && b.y>=-4 && b.x+b.width<=row.width+.1,JSON.stringify(row));
      }
    }
    return rows;
  };
  const first = await measure(initial,"initial");
  await page.locator("#Inbox").focus();
  const update = await page.evaluate(changed=>{
    const message = "Seven unread reports";
    window.before = document.activeElement;
    const delta = setValues(changed);
    tree.setBadge("trails","Pending");
    const row = tree.setBadge("reports",7,{status:notice,message});
    const quiet = tree.setBadge("reports",7,{status:notice,message:"Duplicate"});
    return {delta,row,quiet,announcement:notice.textContent,focus:before.id,
      retained:document.activeElement===before,changes,labels:[...folders.querySelectorAll('[role=treeitem]')].map(n=>n.getAttribute("aria-label"))};
  },changed);
  assert.deepEqual(update,{delta:[true,true,true],row:true,quiet:false,announcement:"Seven unread reports",
    focus:"Inbox",retained:true,changes:[],labels:["Trails Pending","Reports 7"]});
  const second = await measure(changed,"changed");
  assert.deepEqual(second.map(({badge,...r})=>r),first.map(({badge,...r})=>r));
  await page.keyboard.press(dir==="rtl"?"ArrowLeft":"ArrowRight");
  assert.equal(await page.evaluate(()=>tabs.value),"Saved");
  const explore = page.locator("#Explore");
  assert.equal(await explore.getAttribute("aria-selected"),"false");
  await page.locator("#Explore .gl-badge").evaluate(node=>{
    const box = node.getBoundingClientRect();
    window.target = [box.left+box.width/2,box.top+box.height/2];
  });
  await page.touchscreen.tap(...await page.evaluate(()=>target));
  assert.equal(await explore.getAttribute("aria-selected"),"true");
  assert.deepEqual(await measure(changed,"selected"),second);
  const restore = await page.evaluate(initial=>{
    setValues(initial);
    const same = tabs.setBadge("Explore",12,{status:notice,message:"Duplicate"});
    const cleared = tabs.setBadge("Inbox",0);
    tree.setBadge("reports",0,{status:notice,message:"No unread reports"});
    tree.setBadge("trails","Reviewed");
    return {same,cleared,notice:notice.textContent,selection:tabs.value,changes,
      labels:[...folders.querySelectorAll('[role=treeitem]')].map(n=>n.getAttribute("aria-label"))};
  },initial);
  assert.deepEqual(restore,{same:false,cleared:false,notice:"No unread reports",selection:"Explore",
    changes:["Saved","Explore"],labels:["Trails Reviewed","Reports"]});
  assert.deepEqual(await measure(initial,"restored"),first);
  return {width,mode,first,second,...await exercise(page,engine)};
}

async function exercise(page,engine) {
  let status;
  if (engine==="chromium") {
    const cdp = await page.context().newCDPSession(page);
    const {nodes} = await cdp.send("Accessibility.getFullAXTree");
    const names = nodes.filter(n=>n.role.value==="tab");
    const labels = Object.fromEntries(names.map(n=>[n.name.value,n.description?.value??""]));
    assert.deepEqual(labels,{Inbox:"",Saved:"Bookmarks New",Explore:"12"});
    const region = nodes.find(n=>n.role.value==="status");
    status = Object.fromEntries(region.properties.map(({name,value})=>[name,value.value]));
    assert.equal(status.live,"polite");
    assert.equal(status.atomic,true);
    await cdp.detach();
  }
  await page.waitForFunction(()=> !tabs.pressurePending && tabs.indicator.getAnimations().length===0);
  const ink = await page.evaluate(()=>{
    const painted = [], type = CanvasRenderingContext2D.prototype, fill = type.fillText;
    const layers = controls.tabDockLayers(tabs);
    const draw = ()=>layers[0].material(dock.getBoundingClientRect(),devicePixelRatio,
      matchMedia("(prefers-color-scheme:dark)").matches).foregroundKey;
    type.fillText = function(text,...args) {painted.push(text);return fill.call(this,text,...args);};
    try {
      const before = draw();
      layers[0].present({live:true});
      const style = getComputedStyle(Explore.lastElementChild);
      const visible = style.opacity==="1" && !style.webkitTextFillColor?.endsWith(", 0)");
      tabs.setBadge("Explore",128,{status:notice,message:"128 items in Explore"});
      const after = draw();
      return {titles:[...new Set(painted)],same:after===before,visible,message:notice.textContent};
    } finally {
      type.fillText = fill;
      for (const layer of layers) layer.destroy();
    }
  });
  assert.deepEqual(ink,{titles:ids,same:true,visible:true,message:"128 items in Explore"});
  const drag = await page.evaluate(()=>{
    const send = (type,tab)=>{
      const r = tab.getBoundingClientRect();
      Explore.dispatchEvent(new PointerEvent(type,{buttons:type==="pointerup"?0:1,pointerType:"touch",
        pointerId:73,isPrimary:true,bubbles:true,cancelable:true,clientX:r.left+r.width/2,clientY:r.top+r.height/2}));
    };
    changes.length = 0;
    send("pointerdown",Explore);
    send("pointermove",Saved);
    tabs.setBadge("Saved","Open");
    const held = [tabs.value,changes.length];
    send("pointercancel",Saved);
    const cancel = [tabs.value,changes.length];
    send("pointerdown",Explore);
    send("pointermove",Saved);
    tabs.setBadge("Explore",0);
    send("pointerup",Saved);
    return {held,cancel,selected:tabs.value,changes};
  });
  assert.deepEqual(drag,{held:["Explore",0],cancel:["Explore",0],selected:"Saved",changes:["Saved"]});
  const rows = await page.evaluate(()=>{
    const row = id=>folders.querySelector('[data-key="'+id+'"]');
    row("reports").focus();
    tree.setBadge("reports","0");
    const focused = row("reports")===document.activeElement && row("reports").getAttribute("aria-label")==="Reports 0";
    row("trails").querySelector(".gl-disclosure").click();
    tree.setBadge("reports",42);
    row("trails").querySelector(".gl-disclosure").click();
    const expanded = !row("reports").hidden && row("reports").getAttribute("aria-label")==="Reports 42";
    document.documentElement.style.fontSize="32px";
    tree.setBadge("reports","ملاحظات قيد المراجعة");
    const item = row("reports"), badge = item.lastElementChild;
    const fits = item.scrollWidth<=item.clientWidth+1 && badge.scrollWidth<=badge.clientWidth+1;
    const long = "Mehrere neue Nachrichten";
    tabs.setBadge("Explore",long);
    const text = Explore.lastElementChild;
    const clipped = text.scrollWidth>text.clientWidth && text.textContent===long && text.id===Explore.getAttribute("aria-describedby");
    const rejected = !tabs.setBadge("missing",12) && !tree.setBadge("missing",12);
    const prior = Saved.getAttribute("aria-describedby");
    Saved.setAttribute("aria-describedby",prior+" extra2");
    tabs.destroy();
    tree.destroy();
    const clean = !dock.querySelector(".gl-badge") && Saved.getAttribute("aria-describedby")==="extra extra2" &&
      !tabs.setBadge("Saved",3) && !tree.setBadge("reports",1);
    const flat = controls.mountTabs(dock.firstElementChild);
    const mounted = flat.setBadge("Inbox",2) && Inbox.lastElementChild.textContent==="2";
    flat.destroy();
    return {focused,expanded,fits,clipped,rejected,clean,flat:mounted && !Inbox.hasAttribute("aria-describedby")};
  });
  assert.deepEqual(rows,{focused:true,expanded:true,fits:true,clipped:true,rejected:true,clean:true,flat:true});
  return {announcer:status?.live,ink,drag,rows};
}

const report = {};
for (const engine of [chromium,webkit,firefox]) {
  const browser = await engine.launch();
  try {
    const runs = [];
    for (const width of [402,820]) for (const mode of ["light","dark","rtl"]) {
      const page = await browser.newPage({viewport:{width,height:width===402?874:1180},hasTouch:true,
        deviceScaleFactor:width===402?3:2,colorScheme:mode==="dark"?"dark":"light",
        reducedMotion:mode==="rtl"?"reduce":"no-preference"});
      const errors = [];
      page.on("pageerror",e=>errors.push(e.message));
      const result = await check(page,engine.name(),width,mode);
      assert.deepEqual(errors,[]);
      runs.push(result);
      await page.close();
    }
    report[engine.name()] = {version:browser.version(),runs};
  } finally {await browser.close();}
}
console.log(JSON.stringify(report,null,2));
