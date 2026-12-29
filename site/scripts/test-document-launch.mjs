// Run against an extracted Web package. Only the launcher's session-local
// clipboard is used. Neither the desktop clipboard nor device files are read.
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";
import {editCommands} from "./test-document-commands.mjs";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
const sweep = process.argv.includes("--all-widths") ? Array.from({length:453},(_,i)=>288+i) : undefined;
assert(folder,"Pass the extracted Web package or a Web build directory");
const modules = (await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(modules.length,1);
const [version] = modules;
const reference = file => readFile(new URL("../../evidence/interaction/apple-27/catalog/0.3/"+file,import.meta.url),"utf8");
const profiles = [];
for (const device of ["iPhone","iPad"]) {
  const documents = JSON.parse(await reference("sequence/"+device+".json"));
  const accepted = JSON.parse(await reference("paste/accepted/"+device+"/interactions.json"));
  const unsupported = JSON.parse(await reference("paste/"+device+"/interactions.json"));
  for (const colorScheme of ["light","dark"]) {
    const {width,height,scale,os} = documents.modes[colorScheme].conditions.testDocumentScene;
    for (const [source,test,roles] of [
      [documents,"testDocumentScene",["DocumentGroup","DocumentGroupLaunchScene"]],
      [documents,"testDocumentPreparation",["DocumentLaunchView","NewDocumentButton"]],
      [documents,"testEditingCommands",["TextEditingCommands"]],
      [documents,"testTextCommands",["TextFormattingCommands"]],
      [accepted,"testAcceptedPaste",["PasteButton"]],
      [unsupported,"testUnsupportedPaste",["PasteButton"]],
    ]) {
      const {tests,conditions} = source.modes[colorScheme];
      assert.equal(tests[test],"Passed");
      for (const role of roles) assert(source.plan[test].targets[role]);
      const c = conditions[test];
      assert.deepEqual([c.appearance,c.width,c.height,c.scale,c.os,c.reduceMotion,c.reduceTransparency,c.increaseContrast],
        [colorScheme,width,height,scale,os,false,false,false]);
    }
    const log = await reference("paste/accepted/"+device+"/"+colorScheme+"/contacts.txt");
    assert.match(log,/Paste deliveries after hold: 2/);
    assert.match(log,/Paste deliveries after repeat: 3/);
    profiles.push({device,colorScheme,viewport:{width,height},deviceScaleFactor:scale});
  }
}

async function open(browser,{colorScheme,viewport,deviceScaleFactor}) {
  const page = await browser.newPage({colorScheme,viewport,deviceScaleFactor,hasTouch:true});
  page.setDefaultTimeout(7000);
  await page.route("http://localhost/**",route=>{
    const path = new URL(route.request().url()).pathname;
    return path==="/" ? route.fulfill({contentType:"text/html",body:`<!doctype html>
      <meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
      <link rel="stylesheet" href="/documents.css">
      <link rel="stylesheet" href="/commands.css">
      <div class="gl-documents"><div class="gl-doc-board">
        <section id="launcher" aria-label="Route notes"></section>
        <div class="gl-text-editor" hidden><textarea aria-label="Route"></textarea></div>
      </div></div>`}) : route.fulfill({path:join(folder,version,path)});
  });
  await page.goto("http://localhost/");
  await page.evaluate(async ()=>{
    const {createDocumentLibrary,mountDocumentLaunchView,createDocumentGroup,mountTextEditor} = await import("/index.mjs");
    const root = document.querySelector("#launcher"), field = document.querySelector("textarea");
    const templates = [{name:"New trip.txt",text:"Lagoon · 03"},{name:"Create route.md",text:"Lagoon"}];
    const keys = new WeakMap();
    window.button = title => [...root.querySelectorAll("button")].find(b=>b.textContent===title);
    window.group = createDocumentGroup();
    window.reset = (count=0) => {
      window.view?.destroy();
      window.library = createDocumentLibrary();
      for (let i=0;i<count;i++) library.exportCopy(library.draft("Trip"+i+".txt","Lake "+i));
      window.opened = [];
      window.attempts = [];
      window.mode = "allow";
      window.editing = false;
      window.mount = () => mountDocumentLaunchView(root,{library,templates,
        prepareDraft(file,{signal}) {
          attempts.push({file,signal});
          if (mode==="wait") return new Promise(resolve=>window.complete=resolve);
          if (mode==="error") throw new Error("Unavailable");
          return mode!=="cancel";
        },
        onOpen(file) {
          opened.push(file);
          if (!editing) return;
          if (!keys.has(file)) keys.set(file,"route-"+(group.keys.length+1));
          const model = group.open(keys.get(file),file.text);
          field.parentElement.hidden = false;
          if (!window.editor) window.editor = mountTextEditor(field,model);
          editor.setDocument(model);
        },
      });
      window.view = mount();
    };
    reset();
  });
  return page;
}

// Measure DOM work directly. The library's size and number of commands stay
// fixed so this comparison doesn't depend on browser scheduling or GPU load.
async function probes() {
  reset(64);
  const list = document.querySelector(".gl-recent > div");
  const boxes = [list,document.querySelector(".gl-library > div")];
  let revisions = 0;
  function count(records) {
    for (const record of records) revisions += record.addedNodes.length;
  }
  const observer = new MutationObserver(count);
  for (const box of boxes) observer.observe(box,{childList:true,subtree:true});
  const first = list.firstElementChild;
  const click = title=>button(title).click();
  click("Trip63.txt");
  const recentFocus = document.activeElement===first;
  click("Copy");
  click("Paste");
  const pasteFocus = document.activeElement===button("Paste");
  click("Create route");
  await Promise.resolve();
  const previous = view.current;
  click("Create route");
  await Promise.resolve();
  const newIdentity = view.current!==previous;
  count(observer.takeRecords());
  observer.disconnect();
  const retained = first.isConnected;
  const replace = () => {
    library.rename("Shelf/Trip63.txt","Earlier");
    return library.exportCopy(library.draft("Trip63.txt","Later"));
  };
  replace();
  const selected = view.current;
  click("Trip63.txt");
  const rejectedStale = view.current===selected && document.querySelector('[role="status"]').dataset.kind==="error";
  reset(64);
  click("Edit");
  click("Trip63.txt");
  const other = replace();
  click("Forget selected");
  const keptReplacement = library.recents.includes(other);
  reset();
  return {recentFocus,pasteFocus,newIdentity,retained,rejectedStale,keptReplacement,revisions};
}

async function paste(page,session) {
  const target = page.getByRole("button",{name:"Paste",exact:true});
  const delivery = async expected=>{
    const state = await page.evaluate(()=>opened.map(file=>[file.name,file.text]));
    assert.deepEqual(state,Array.from({length:expected},()=>["Clipping.txt","Lagoon · 03"]));
    return state.length;
  };
  const hold = async (dy=0)=>{
    const {x,y,width,height} = await target.boundingBox();
    const cx = x+width/2, cy = y+height/2;
    if (session) {
      const send = (type,...touchPoints)=>session.send("Input.dispatchTouchEvent",{type,touchPoints});
      await send("touchStart",{x:cx,y:cy});
      await page.waitForTimeout(600);
      if (dy) {
        for (let i=1;i<=10;i++) await send("touchMove",{x:cx,y:cy+dy*i/10});
        await page.waitForTimeout(200);
      }
      await send("touchEnd");
      return;
    }
    await page.mouse.move(cx,cy);
    await page.mouse.down();
    await page.waitForTimeout(600);
    if (dy) {
      await page.mouse.move(cx,cy+dy,{steps:10});
      await page.waitForTimeout(200);
    }
    await page.mouse.up();
  };
  assert(await target.isDisabled());
  const {x,y,width,height} = await target.boundingBox();
  await page.touchscreen.tap(x+width/2,y+height/2);
  await hold();
  const counts = [await delivery(0)];
  await page.getByRole("button",{name:"Copy",exact:true}).tap();
  assert(await target.isEnabled());
  await target.tap();
  counts.push(await delivery(1));
  await hold(182);
  counts.push(await delivery(1));
  await hold();
  counts.push(await delivery(2));
  await target.tap();
  counts.push(await delivery(3));
  assert(await page.evaluate(()=>new Set(opened).size===3 && document.activeElement===button("Paste")));
  await page.keyboard.down("Enter");
  await page.keyboard.down("Enter");
  await page.keyboard.up("Enter");
  await delivery(4);
  await page.evaluate(()=>reset(2));
  return counts;
}

// Verify an async result cannot escape its original command, root or session.
async function interruption() {
  reset(2);
  const root = document.querySelector("#launcher");
  const trigger = button("Create route"), original = view.current;
  const result = {};
  try { mount(); }
  catch { result.singleOwner = root.querySelectorAll(".gl-launch-bar").length===1; }
  trigger.addEventListener("click",event=>event.preventDefault(),{capture:true,once:true});
  trigger.click();
  root.setAttribute("aria-disabled","true");
  trigger.click();
  root.removeAttribute("aria-disabled");
  result.vetoes = !attempts.length && !opened.length;
  mode = "wait";
  trigger.click();
  root.inert = true;
  complete(true);
  await Promise.resolve();
  root.inert = false;
  result.blocked = view.current===original && !opened.length && !trigger.disabled;
  trigger.click();
  const first = complete;
  button("Cancel").click();
  trigger.click();
  const second = complete;
  first(true);
  await Promise.resolve();
  result.retry = !opened.length && trigger.disabled && attempts[1].signal.aborted;
  second(true);
  await Promise.resolve();
  result.resumed = opened.length===1 && opened[0]===attempts.at(-1).file;
  trigger.click();
  view.destroy();
  window.view = mount();
  const next = view.current;
  complete(true);
  await Promise.resolve();
  trigger.click();
  result.destroyed = attempts.length===4 && attempts.at(-1).signal.aborted && opened.length===1 && view.current===next;
  reset();
  return result;
}

function layout() {
  reset(2);
  const doc = document.documentElement;
  const frames = [];
  for (const [size,dir] of [[100,"ltr"],[200,"rtl"]]) {
    doc.style.fontSize = size+"%";
    doc.dir = dir;
    const list = document.querySelector(".gl-recent");
    const tools = [...document.querySelectorAll("#launcher button")].filter(el=>el.getClientRects().length);
    const styles = getComputedStyle(list);
    const divider = dir==="rtl" ? styles.borderLeftWidth : styles.borderRightWidth;
    const compact = getComputedStyle(list.parentElement).display==="flex";
    frames.push({size,dir,minWidth:Math.min(...tools.map(el=>el.offsetWidth)),
      minHeight:Math.min(...tools.map(el=>el.offsetHeight)),line:divider===(compact?"0px":"1px"),
      clipped:[doc,...tools].filter(el=>el.scrollWidth>el.clientWidth+1).length});
  }
  doc.style.fontSize = "";
  doc.dir = "ltr";
  reset();
  return frames;
}

// A word can split across two lines without causing horizontal overflow.
// Include both sides of the compact breakpoint and the six-column tablet row.
function actionLabels(widths = [288,320,350,370,390,402,480,520,580,581,600,630,640,700,710,730,740]) {
  const doc = document.documentElement;
  const board = document.querySelector(".gl-documents");
  const actions = [...document.querySelectorAll(".gl-launch-actions button")];
  const sizes = [100,125,150,175,200];
  const range = document.createRange(), split = [];
  for (const width of widths) {
    board.style.width = width+"px";
    for (const size of sizes) {
      doc.style.fontSize = size+"%";
      for (const el of actions) {
        range.selectNodeContents(el);
        if (range.getClientRects().length>1) split.push([width,size,el.textContent]);
      }
    }
  }
  board.style.width = "";
  doc.style.fontSize = "";
  return {layouts:widths.length*sizes.length,actions:actions.length,split};
}

// Wide Linux system fonts exposed a split at the five- and six-column
// thresholds. Exercise the same advance on narrower hosts without changing
// the real system-font check above. Never tighten wider native lettering.
function actionBounds(widths = [288,402,580,581,598,600,602,708,710,712,740]) {
  const doc = document.documentElement, board = document.querySelector(".gl-documents");
  const row = document.querySelector(".gl-launch-actions"), actions = [...row.querySelectorAll("button")];
  const rename = actions.find(b=>b.textContent==="Rename");
  const labels = actions.map(b=>b.textContent), range = document.createRange();
  const sizes = [100,125,150,175,200];
  const split = [], outside = [];
  let columns;
  board.style.width = "740px";
  range.selectNodeContents(rename);
  const natural = range.getBoundingClientRect().width;
  const em = parseFloat(getComputedStyle(rename).fontSize);
  const extra = Math.max(0,4.2-natural/em)/rename.textContent.length;
  for (const [mode,dir,text] of [
    ["wide","ltr",labels],
    ["de","ltr",["Lesen","Umbenennen","Verschieben","Kopieren","Einfügen","Exportieren"]],
    ["ar","rtl",["قراءة","إعادة تسمية","نقل","نسخ","لصق","تصدير"]],
  ]) {
    doc.dir = dir;
    rename.style.letterSpacing = mode==="wide" && extra ? extra+"em" : "";
    actions.forEach((b,i)=>b.textContent=text[i]);
    for (const width of widths) {
      board.style.width = width+"px";
      for (const size of sizes) {
        doc.style.fontSize = size+"%";
        const box = row.getBoundingClientRect();
        if (mode==="wide" && width===740 && size===100)
          columns = new Set(actions.map(b=>b.offsetLeft)).size;
        for (const el of actions) {
          const rect = el.getBoundingClientRect();
          range.selectNodeContents(el);
          const parts = [...range.getClientRects()];
          if (mode==="wide" && parts.length>1) split.push([width,size,el.textContent]);
          if (rect.width<44 || rect.height<44 || rect.left<box.left-1 || rect.right>box.right+1 ||
              el.scrollWidth>el.clientWidth+1 || el.scrollHeight>el.clientHeight+1 ||
              parts.some(p=>p.left<rect.left-1 || p.right>rect.right+1 || p.top<rect.top-1 || p.bottom>rect.bottom+1))
            outside.push([mode,width,size,el.textContent]);
        }
      }
    }
  }
  board.style.width = "";
  doc.style.fontSize = "";
  doc.dir = "ltr";
  rename.style.letterSpacing = "";
  actions.forEach((b,i)=>b.textContent=labels[i]);
  return {layouts:3*widths.length*sizes.length,columns,split,outside};
}

async function launch(page) {
  const action = name=>page.getByRole("button",{name,exact:true});
  const tap = name=>action(name).tap();
  const state = ()=>page.evaluate(()=>[attempts.length,opened.length,document.activeElement.textContent]);
  await page.evaluate(()=>{ mode="cancel"; window.original=view.current; });
  await tap("New trip");
  assert.deepEqual(await state(),[1,0,"New trip"]);
  assert(await page.evaluate(()=>view.current===original && !button("New trip").disabled));
  await page.evaluate(()=>mode="wait");
  await tap("Create route");
  assert(await action("New trip").isDisabled());
  assert(await page.evaluate(()=>document.querySelector(".gl-launch-body").inert));
  await page.evaluate(()=>{ button("Paste").click(); button("New trip").click(); });
  await page.keyboard.press("Escape");
  assert.deepEqual(await state(),[2,0,"Create route"]);
  assert(await page.evaluate(()=>attempts.at(-1).signal.aborted));
  await tap("New trip");
  await tap("Cancel");
  assert.deepEqual(await state(),[3,0,"New trip"]);
  await page.evaluate(()=>{ complete(true); mode="error"; });
  await tap("New trip");
  assert.equal(await page.getByRole("status").textContent(),"Unavailable");
  assert.deepEqual(await state(),[4,0,"New trip"]);
  await page.evaluate(()=>{ mode="allow"; editing=true; });
  await tap("Create route");
  const field = page.getByRole("textbox",{name:"Route"});
  assert.equal(await field.inputValue(),"Lagoon");
  assert(await field.evaluate(el=>el===document.activeElement));
  await field.fill("Pine");
  assert(await page.evaluate(()=>group.current.text==="Pine" && group.current.dirty && !group.close(group.active)));
  await tap("Create route");
  assert.equal(await field.inputValue(),"Lagoon");
  assert(await page.evaluate(()=>{
    if (group.keys.length!==2 || group.current.canUndo || opened[0]===opened[1]) return false;
    const [first,second] = group.keys;
    if (!group.close(second) || group.active!==first || group.current.text!=="Pine") return false;
    group.current.undo();
    if (group.current.text!=="Lagoon") return false;
    group.current.redo();
    group.current.save();
    group.current.replace("!");
    if (!group.close(first,{discard:true})) return false;
    const restored = group.open(first);
    return restored.text==="Pine" && !restored.dirty && !restored.canUndo;
  }));
  await tap("Trip1.txt");
  await field.fill("Changed");
  await tap("Trip0.txt");
  assert.equal(await field.inputValue(),"Lake 0");
  await tap("Trip1.txt");
  assert.equal(await field.inputValue(),"Changed");
  assert(await page.evaluate(()=>{
    const active = group.active;
    editor.destroy();
    window.editor = null;
    view.destroy();
    window.view = mount();
    button("Trip1.txt").click();
    return group.active===active && group.current.text==="Changed" && group.keys.length===4;
  }));
  await tap("Read");
  const reader = page.getByRole("dialog",{name:"Folio Reader"});
  assert.equal(await reader.locator("pre").textContent(),"Lake 1");
  await page.keyboard.press("Escape");
  await reader.waitFor({state:"hidden"});
  assert(await page.evaluate(()=>document.activeElement===button("Read")));
  return {attempts:await page.evaluate(()=>attempts.length),keys:await page.evaluate(()=>group.keys.length)};
}

for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    for (const profile of profiles) {
      const page = await open(browser,profile);
      const checks = await page.evaluate(probes);
      const result = {engine:engine.name(),browser:browser.version(),version,...profile,checks};
      if (profile.device==="iPad" && profile.colorScheme==="light") {
        result.labels = await page.evaluate(actionLabels,sweep);
        if (!baseline) assert.deepEqual(result.labels,{layouts:sweep?2265:85,actions:6,split:[]});
        result.bounds = await page.evaluate(actionBounds,sweep);
        if (!baseline) assert.deepEqual(result.bounds,{layouts:sweep?6795:165,columns:6,split:[],outside:[]});
      }
      if (!baseline) {
        assert.deepEqual(checks,{recentFocus:true,pasteFocus:true,newIdentity:true,retained:true,
          rejectedStale:true,keptReplacement:true,revisions:0});
        result.layout = await page.evaluate(layout);
        for (const frame of result.layout) {
          assert(frame.minWidth>=44 && frame.minHeight>=44 && frame.line && !frame.clipped,JSON.stringify(frame));
        }
        await page.emulateMedia({reducedMotion:"reduce"});
        result.interruption = await page.evaluate(interruption);
        await page.emulateMedia({reducedMotion:"no-preference"});
        for (const key of ["singleOwner","vetoes","blocked","retry","resumed","destroyed"]) assert(result.interruption[key],key);
        const session = engine===chromium ? await page.context().newCDPSession(page) : null;
        result.hold = session ? "touch" : "mouse";
        result.paste = await paste(page,session);
        await session?.detach();
        result.launch = await launch(page);
        result.commands = await editCommands(page);
      }
      assert.deepEqual(await page.pageErrors(),[]);
      console.log(JSON.stringify(result));
      await page.close();
    }
  } finally { await browser.close(); }
}
