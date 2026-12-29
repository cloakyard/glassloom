// Run the extracted launch view without access to any host documents.
// Native references cover cancellation and command state. Byte, collision,
// provider, focus and motion checks exercise the public browser contract.
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
assert(folder,"Pass an extracted Web package or Web build directory");
const modules = (await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(modules.length,1);
const [version] = modules;
const profiles = [];
for (const device of ["iPhone","iPad"]) {
  const file = new URL("../../evidence/interaction/apple-27/catalog/0.3/sequence/"+device+".json",import.meta.url);
  const {modes,plan} = JSON.parse(await readFile(file,"utf8"));
  for (const colorScheme of ["light","dark"]) {
    const {tests,conditions} = modes[colorScheme];
    const {width,height,scale,os} = conditions.testFileTransfers;
    for (const [test,controls] of [
      ["testFileImporter",["fileImporter"]],
      ["testFileTransfers",["fileExporter","fileMover"]],
      ["testLocalCommands",["RenameButton","EditButton"]],
    ]) {
      assert.equal(tests[test],"Passed");
      for (const name of controls) assert(plan[test].targets[name]);
      const c = conditions[test];
      assert.deepEqual([c.appearance,c.width,c.height,c.scale,c.os,c.reduceMotion,c.reduceTransparency,c.increaseContrast],
        [colorScheme,width,height,scale,os,false,false,false]);
    }
    profiles.push({device,colorScheme,viewport:{width,height},deviceScaleFactor:scale});
  }
}

async function open(browser,{viewport,colorScheme,deviceScaleFactor}) {
  const page = await browser.newPage({viewport,colorScheme,deviceScaleFactor,hasTouch:true,reducedMotion:"no-preference"});
  page.setDefaultTimeout(7000);
  await page.route("http://localhost/**",route=>{
    const path = new URL(route.request().url()).pathname;
    return path==="/" ? route.fulfill({contentType:"text/html",body:`<!doctype html>
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <link rel="stylesheet" href="/documents.css">
      <div class="gl-documents"><div class="gl-doc-board"><div id="launcher"></div></div></div>`})
    : route.fulfill({path:join(folder,version,path)});
  });
  await page.goto("http://localhost/");
  await page.evaluate(async ()=>{
    const {createDocumentLibrary,mountDocumentLaunchView} = await import("/index.mjs");
    const root = document.querySelector("#launcher");
    window.reset = () => {
      window.launch?.destroy();
      window.library = createDocumentLibrary();
      window.launch = mountDocumentLaunchView(root,{library,templates:[
        {name:"Route.txt",text:"Lagoon"},{name:"Second.md",text:"Second draft"},
      ]});
    };
    window.state = () => ({
      files:library.files.map(file=>file.path),recents:library.recents.map(file=>file.path),
      current:launch.current.path,focus:document.activeElement.textContent,mode:root.querySelector("dialog[open]")?.dataset.mode,
      status:root.querySelector('[role="status"]').textContent,
    });
    reset();
  });
  return page;
}

// Hold provider reads and retain previous buttons to simulate late input.
// Check model state even when the visible controls have been replaced.
async function races() {
  const button = title=>[...document.querySelectorAll("button")].find(b=>b.textContent===title);
  const dialog = ()=>document.querySelector("dialog[open]");
  const settle = ()=>new Promise(resolve=>setTimeout(resolve,0));
  const select = (picker,file,pending)=>{
    const transfer = new DataTransfer();
    transfer.items.add(file);
    picker.files = transfer.files;
    if (pending) picker.files[0].arrayBuffer = ()=>pending;
    picker.dispatchEvent(new Event("change",{bubbles:true}));
  };
  const result = {};
  const opener = button("Export");
  opener.addEventListener("click",event=>event.preventDefault(),{capture:true,once:true});
  opener.click();
  result.veto = !dialog();
  reset();
  document.querySelector("#launcher").inert=true;
  button("Export").click();
  document.querySelector("#launcher").inert=false;
  result.inert = !dialog();
  reset();
  button("Export").click();
  dialog().querySelector("input").dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",repeat:true,bubbles:true}));
  await settle();
  result.heldReturn = !library.files.length && state().mode==="export";
  reset();
  button("Export").click();
  const save = button("Save to Shelf");
  dialog().close();
  button("Second").click();
  button("Export").click();
  save.click();
  await settle();
  result.staleConfirmation = !library.files.length && state().mode==="export";

  reset();
  button("Import").click();
  const old = document.querySelector('[type="file"]');
  button("Cancel").click();
  button("Import").click();
  select(old,new File(["late"],"Late.txt"));
  await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
  result.stalePicker = !library.files.length && state().mode==="import";

  for (const scenario of ["dismiss","hostClose","destroy"]) {
    reset();
    button("Import").click();
    const archive = library;
    let complete;
    const pending = new Promise(resolve=>{complete=resolve});
    const file = new File(["late"],"Late.txt");
    // Keep the browser's real FileList, only delay this file's read.
    const picker = document.querySelector('[type="file"]');
    select(picker,file,pending);
    if (scenario==="dismiss") {
      result.busy = dialog().ariaBusy==="true" && button("Choose from device").disabled &&
        button("Cancel")===document.activeElement;
      button("Cancel").click();
    }
    if (scenario==="hostClose") dialog().close();
    if (scenario==="destroy") launch.destroy();
    complete(await new Blob(["late"]).arrayBuffer());
    await settle();
    result[scenario] = !archive.files.length && !archive.recents.length;
  }

  reset();
  const abort = new AbortController();
  let release, outcome;
  const blocked = new Promise(resolve=>{release=resolve});
  const read = new File(["pending"],"Blocked.txt");
  read.arrayBuffer = ()=>blocked;
  const operation = library.importFiles([read],{signal:abort.signal}).catch(error=>{outcome=error.name});
  abort.abort();
  await settle();
  result.abortBeforeReadReturns = outcome==="AbortError";
  release(new ArrayBuffer(0));
  await operation;
  result.cancelledBatch = !library.files.length;

  let reads = 0;
  const rejected = new File(["again"],"cafe\u0301.MD");
  rejected.arrayBuffer = async ()=>{ reads++; return new ArrayBuffer(0); };
  const duplicate = await library.importFiles([new File(["first"],"Café.md"),rejected]).then(()=>false,()=>true);
  result.conflictBeforeIO = duplicate && !reads && !library.files.length;

  let finish;
  const file = new File(["second"],"Ridge.txt");
  file.arrayBuffer = ()=>new Promise(resolve=>{ finish=resolve; });
  const slow = library.importFiles([file]).then(()=>false,()=>true);
  await library.importFiles([new File(["first"],"RIDGE.TXT")]);
  finish(new TextEncoder().encode("second").buffer);
  result.concurrentConflict = await slow && library.files.length===1 && library.files[0].text==="first";
  const denied = new File(["denied"],"Missing.txt");
  denied.arrayBuffer = async ()=>{ throw new DOMException("Provider denied access","NotReadableError"); };
  result.providerFailure = await library.importFiles([new File(["ok"],"ok.txt"),denied]).then(()=>false,
    error=>error.name==="NotReadableError" && library.files.length===1 && library.recents.length===1);

  // The file provider may cease to serve the File after it was read.
  const disk = new File(["Lagoon"],"Route.txt");
  const [snapshot] = await library.importFiles([disk]);
  disk.arrayBuffer = async ()=>{ throw new DOMException("Gone","NotReadableError"); };
  result.snapshot = await snapshot.blob.arrayBuffer().then(bytes=>new TextDecoder().decode(bytes)==="Lagoon",()=>false);
  library.forget(["inbox/ROUTE.TXT"]);
  result.canonicalForget = !library.recents.includes(snapshot) && library.lookup(snapshot.path)===snapshot;

  reset();
  button("Export").click();
  button("Save to Shelf").click();
  await settle();
  button("Move").click();
  library.move("Shelf/Route.txt","Archive");
  library.exportCopy(library.draft("Route.txt","Replacement"));
  library.rename("Archive/Route.txt","Original");
  button("Move file").click();
  await settle();
  result.replacedSource = library.files.some(f=>f.path==="Shelf/Route.txt" && f.text==="Replacement");
  reset();
  return result;
}

const payload = Buffer.from("\ufeffCafé 🌊\r\n<em>review</em>");
async function replay(page) {
  const dialog = page.getByRole("dialog");
  const status = page.getByRole("status");
  const button = name=>page.getByRole("button",{name,exact:true});
  const tap = name=>button(name).tap();
  const snapshot = ()=>page.evaluate(()=>state());
  const paths = async expected=>assert.deepEqual((await snapshot()).files,expected);
  const focused = async name=>assert.equal((await snapshot()).focus,name);
  const closed = async ()=>dialog.waitFor({state:"hidden"});
  const open = async (name,title)=>{
    await tap(name);
    await page.getByRole("dialog",{name:title,exact:true}).waitFor();
    if (name!=="Rename") await focused("Cancel");
  };
  const cancel = async (name,title)=>{
    const before = await snapshot();
    await open(name,title);
    await tap("Cancel");
    await closed();
    await focused(name);
    const after = await snapshot();
    assert.equal(after.status,"Cancelled");
    for (const key of ["files","recents","current"]) assert.deepEqual(after[key],before[key]);
  };
  const picker = async files=>{
    await open("Import","Import files");
    const event = page.waitForEvent("filechooser");
    await tap("Choose from device");
    const chooser = await event;
    assert(chooser.isMultiple());
    assert.equal(await chooser.element().getAttribute("accept"),".txt,.md");
    await chooser.setFiles(files);
    await closed();
    await focused("Import");
  };
  const save = async name=>{
    await open("Export","Export a copy");
    const field = dialog.getByRole("textbox",{name:"File name"});
    if (name) await field.fill(name);
    await tap("Save to Shelf");
    await closed();
    await focused("Export");
  };
  const downloads = [];
  const download = async (path,bytes)=>{
    const list = page.locator(".gl-library summary");
    await list.tap();
    const pending = page.waitForEvent("download");
    await tap("Download "+path);
    const result = await pending;
    try {
      assert.equal(result.suggestedFilename(),path.split("/").at(-1));
      assert.deepEqual(await readFile(await result.path()),bytes);
      downloads.push([path,bytes.length]);
    } finally { await result.delete(); }
    await list.tap();
  };

  // Same SwiftUI actions as testFileImporter and testFileTransfers.
  await cancel("Import","Import files");
  await cancel("Export","Export a copy");
  await save();
  await cancel("Move","Move to Archive");
  await download("Shelf/Route.txt",Buffer.from("Lagoon"));
  await open("Move","Move to Archive");
  await tap("Move file");
  await closed();
  await focused("Read");
  await paths(["Archive/Route.txt"]);
  await download("Archive/Route.txt",Buffer.from("Lagoon"));

  // Place an unrelated file at the original path. Neither a new export
  // nor a move to a conflicting destination can replace the earlier bytes.
  await tap("Second");
  await save("Route.txt");
  const conflict = ["Archive/Route.txt","Shelf/Route.txt"];
  await paths(conflict);
  await save("ROUTE.TXT");
  assert.equal(await status.getAttribute("data-kind"),"error");
  await paths(conflict);
  await open("Move","Move to Archive");
  await tap("Move file");
  await closed();
  assert.equal(await status.getAttribute("data-kind"),"error");
  await paths(conflict);
  await download("Archive/Route.txt",Buffer.from("Lagoon"));
  await download("Shelf/Route.txt",Buffer.from("Second draft"));

  // The SwiftUI local command enters rename. Stem validation, selection,
  // extension preservation and focus recovery are launcher checks.
  const rename = async stem=>{
    await open("Rename","Rename file");
    const field = dialog.getByRole("textbox");
    assert.deepEqual(await field.evaluate(f=>[f.value,f.selectionStart,f.selectionEnd]),["Route",0,5]);
    if (stem) await field.fill(stem);
    await page.keyboard.press(stem?"Enter":"Escape");
    await closed();
    await focused("Rename");
  };
  await rename();
  await rename("../Bad");
  assert.equal(await status.getAttribute("data-kind"),"error");
  await paths(conflict);
  await rename("Blue");
  await paths(["Archive/Route.txt","Shelf/Blue.txt"]);
  await download("Shelf/Blue.txt",Buffer.from("Second draft"));

  const upload = {name:"Review.md",mimeType:"text/markdown",buffer:payload};
  for (const invalid of [
    {name:"map.csv",buffer:Buffer.from("x,y")},
    {name:"invalid.txt",buffer:Buffer.from([0xff])},
    {name:"large.txt",buffer:Buffer.alloc(65537)},
    {name:"REVIEW.MD",buffer:payload},
  ]) {
    const before = await snapshot();
    await picker([upload,{mimeType:"text/plain",...invalid}]);
    const after = await snapshot();
    assert.equal(await status.getAttribute("data-kind"),"error");
    for (const key of ["files","recents","current"]) assert.deepEqual(after[key],before[key]);
  }
  const limit = {name:"Limit.txt",mimeType:"text/plain",buffer:Buffer.alloc(65536,65)};
  await picker([upload,limit]);
  await paths(["Archive/Route.txt","Shelf/Blue.txt","Inbox/Review.md","Inbox/Limit.txt"]);
  assert.equal((await snapshot()).current,"Inbox/Review.md");
  assert(await button("Rename").isDisabled() && await button("Move").isDisabled());
  await tap("Read");
  assert.equal(await dialog.locator("em").count(),0);
  assert.equal(await dialog.locator("pre").textContent(),"Café 🌊\r\n<em>review</em>");
  await page.keyboard.press("Escape");
  await closed();
  await focused("Read");
  await download("Inbox/Limit.txt",limit.buffer);
  await save();
  await download("Shelf/Review.md",payload);

  // Repeat SwiftUI's Edit → Done transition and exercise a real removal.
  await tap("Edit");
  await focused("Done");
  assert(await button("Import").isDisabled() && await button("Forget selected").isDisabled());
  await page.locator('.gl-recent button[title="Inbox/Review.md"]').tap();
  await tap("Forget selected");
  await focused("Done");
  await tap("Done");
  await focused("Edit");
  const {recents} = await snapshot();
  assert(!recents.includes("Inbox/Review.md") && recents.includes("Shelf/Review.md"));
  await download("Inbox/Review.md",payload);
  return {nativeActions:5,rejectedBatches:4,downloads};
}

// Exercise the same controls after the layout doubles and direction changes.
// Only the body of long file lists may scroll, never clip a control horizontally.
async function layout(page) {
  const motion = await page.evaluate(()=>{
    reset();
    const result = {};
    const opener = document.querySelector(".gl-launch-actions button:last-child");
    opener.focus();
    opener.click();
    const dialog = document.querySelector("dialog[open]");
    result.effects = dialog.getAnimations().length;
    result.initial = dialog.contains(document.activeElement);
    return result;
  });
  await page.keyboard.press("Tab");
  motion.tab = await page.evaluate(()=>document.activeElement===document.querySelector("dialog input"));
  await page.keyboard.press("Shift+Tab");
  motion.backTab = (await page.evaluate(()=>state())).focus==="Cancel";
  await page.emulateMedia({reducedMotion:"reduce"});
  await page.waitForFunction(()=>!document.querySelector("dialog[open]").getAnimations().length);
  await page.keyboard.press("Escape");
  const frames = await page.evaluate(()=>{
    const dir = document.documentElement;
    const button = title=>[...document.querySelectorAll("button")].find(b=>b.textContent===title);
    const measure = (size,rtl)=>{
      reset();
      dir.style.fontSize=size+"%";
      dir.dir=rtl?"rtl":"ltr";
      const name="جلسة-"+("Montagne-".repeat(6))+"🌊.txt";
      library.exportCopy(library.draft(name,"Lagoon"));
      button("Edit").click();
      button("Done").click();
      document.querySelector("details").open=true;
      const targets = [...document.querySelectorAll("button,summary")].filter(el=>el.getClientRects().length);
      const wide = document.querySelector(".gl-doc-board");
      button("Export").click();
      const dialog = document.querySelector("dialog[open]");
      targets.push(...dialog.querySelectorAll("button,input"));
      const clipped = [document.documentElement,wide,dialog,...targets].filter(el=>
        el.scrollWidth>el.clientWidth+1).map(el=>el.tagName+" "+el.className);
      const height = Math.min(...targets.map(el=>el.offsetHeight));
      const width = Math.min(...targets.map(el=>el.offsetWidth));
      const effects = dialog.getAnimations().length;
      dialog.querySelector(".gl-file-footer button:last-child").click();
      return {size,rtl,clipped,height,width,effects};
    };
    const out = [measure(100,false),measure(200,true)];
    dir.style.fontSize="";
    dir.dir="ltr";
    reset();
    return out;
  });
  await page.emulateMedia({reducedMotion:"no-preference"});
  return {motion,frames};
}

for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    for (const profile of profiles) {
      const page = await open(browser,profile);
      const probes = await page.evaluate(races);
      const geometry = await layout(page);
      if (!baseline) {
        const detail = [engine.name(),profile.device,profile.colorScheme].join(" ");
        for (const [name,pass] of Object.entries(probes)) assert(pass,detail+" "+name);
        assert.deepEqual(geometry.motion,{effects:1,initial:true,tab:true,backTab:true},detail);
        for (const frame of geometry.frames) {
          assert(frame.width>=44 && frame.height>=44,detail+" "+JSON.stringify(frame));
          assert.deepEqual(frame.clipped,[],detail);
          assert.equal(frame.effects,0,detail+" reduced motion");
        }
      }
      const transfers = baseline ? undefined : await replay(page);
      console.log(JSON.stringify({engine:engine.name(),browser:browser.version(),version,...profile,probes,geometry,transfers}));
      assert.deepEqual(await page.pageErrors(),[]);
      await page.close();
    }
  } finally { await browser.close(); }
}
