// Drive a packaged editor with real key events. The reference enters text in
// the NSTextView backing SwiftUI TextEditor without touching the clipboard.
import assert from "node:assert/strict";
import {readFile,readdir,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {isDeepStrictEqual} from "node:util";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
const modules = (await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(modules.length,1);
const [version] = modules;
const read = async file=>JSON.parse(await readFile(new URL("../../evidence/"+file,import.meta.url),"utf8"));
const quill = await read("interaction/quill/mac/swiftui/conditions.json");
const reference = await read("verification/text-editor/web/swiftui.json");

async function open(browser,dark,{scale,reduceMotion}) {
  const page = await browser.newPage({deviceScaleFactor:scale, colorScheme:dark?"dark":"light",
    reducedMotion:reduceMotion?"reduce":"no-preference",viewport:{width:720,height:480}});
  await page.route("http://localhost/**", route=>{
    const path = new URL(route.request().url()).pathname;
    return path === "/" ? route.fulfill({contentType:"text/html",body:`<!doctype html>
      <link rel="stylesheet" href="/documents.css">
      <style>:root {color-scheme:light dark; --ink:CanvasText;--paper:Canvas;--accent:Highlight}
      .gl-text-editor {width:592px} .gl-text-editor :is(textarea,.gl-text-runs){height:216px}</style>
      <div class="gl-text-editor"><textarea aria-label="Notes" spellcheck="false" dir="auto"></textarea></div>`})
    : route.fulfill({path:join(folder,version,path)});
  });
  await page.goto("http://localhost/");
  await page.evaluate(async ()=>{
    const {mountTextEditor,createTextDocument} = await import("/index.mjs");
    const field = document.querySelector("textarea");
    window.setup = (text,alignment="left")=>{
      window.note = createTextDocument(text,{alignment});
      if (window.editor) editor.setDocument(note);
      else window.editor = mountTextEditor(field,note);
      field.focus();
    };
    window.selection = (start,end=start)=>field.setSelectionRange(start,end);
    window.snapshot = ()=>({text:field.value,selection:[field.selectionStart,field.selectionEnd]});
  });
  const field = page.getByRole("textbox",{name:"Notes"});
  assert.equal(await field.count(),1);
  const {width,height} = await field.boundingBox();
  assert.deepEqual([width,height],[592,216]);
  return page;
}

async function replayQuill(page) {
  await page.evaluate(text=>setup(text),quill.states.start.text);
  const end = process.platform === "darwin" ? "Meta+ArrowRight" : "End";
  const actions = {start:null,title:"Shift+"+end,lineend:end,newline:"Enter",typex:"x",typexy:"y",
    two:[0,13],cut:"Backspace"};
  for (const [step,key] of Object.entries(actions)) {
    if (typeof key === "string") await page.keyboard.press(key);
    else if (key) await page.evaluate(range=>selection(...range),key);
    assert.deepEqual(await page.evaluate(()=>snapshot()),quill.states[step],step);
  }
  return Object.keys(actions).length;
}

async function compare(page,engine,{steps,dark}) {
  const differences = [];
  await page.evaluate(text=>setup(text),steps.initial.text);
  const check = async (step,marked=false)=>{
    const {text,selection} = steps[step];
    const actual = await page.evaluate(()=>snapshot());
    if (!isDeepStrictEqual(actual,{text,selection})) {
      differences.push({step,...actual});
      if (!baseline) assert.deepEqual(actual,{text,selection},step);
    }
    const committed = await page.evaluate(()=>note.text);
    assert.equal(committed,marked ? steps.preedit.text : actual.text,step+" document");
  };
  const key = async (step,command)=>{ await page.keyboard.press(command); await check(step); };
  const select = async step=>{
    await page.evaluate(range=>selection(...range),steps[step].selection);
    await check(step);
  };
  await select("initial");
  await key("delete","Backspace");
  await key("undo-delete","Control+z");
  await page.evaluate(()=>selection(4));
  await key("forward-delete","Delete");
  await key("undo-forward","Control+z");
  await select("selected");
  await key("replace","f");
  await page.keyboard.press("o");
  await key("type","x");
  await key("undo-type","Control+z");
  await key("redo-type","Control+Shift+z");
  await select("preedit");
  const session = engine === "chromium" ? await page.context().newCDPSession(page) : null;
  for (const [step,text] of [["marked","mi"],["candidate","minato"],["commit","港"]]) {
    if (session) {
      if (step==="commit") await session.send("Input.insertText",{text});
      else await session.send("Input.imeSetComposition",{text,selectionStart:text.length,selectionEnd:text.length});
    } else {
      await page.evaluate(([step,text])=>{
        const field = document.querySelector("textarea");
        const send = (name,data)=>field.dispatchEvent(new CompositionEvent(name,{data,bubbles:true}));
        if (step==="marked") send("compositionstart","");
        const start = 8, end = step==="marked" ? field.selectionEnd : field.selectionStart;
        send("compositionupdate",text);
        field.setRangeText(text,start,end,"end");
        field.dispatchEvent(new InputEvent("input",{data:text,inputType:"insertCompositionText",isComposing:true}));
        if (step==="commit") send("compositionend",text);
      },[step,text]);
    }
    await check(step,step!=="commit");
    if (step!=="commit") {
      assert.equal(await page.evaluate(()=>{
        let called = false;
        editor.run(()=>{ called = true; });
        return called;
      }),false);
    }
  }
  await key("undo-commit","Control+z");
  await key("redo-commit","Control+Shift+z");
  if (session) await session.detach();
  return {dark,steps:Object.keys(steps).length,composition:session?"Chromium IME":"synthetic",differences};
}


async function geometry(page,profile,engine) {
  const theme = profile.dark ? "dark" : "light";
  const folder = new URL("../../evidence/verification/text-editor/web/",import.meta.url);
  const field = page.getByRole("textbox",{name:"Notes"});
  assert.equal(profile.role,"AXTextArea");
  assert.deepEqual(profile.frame,[592,216]);
  const text = profile.steps.initial.text;
  await page.evaluate(t=>{setup(t,"start"); selection(4,6)},text);
  const aria = await field.ariaSnapshot();
  assert(aria.includes('textbox "Notes"') && aria.includes(text.replaceAll("\n"," ")),aria);
  const encode = image=>image.toString("base64");
  const pixels = await field.screenshot({caret:"hide"});
  const save = process.argv.indexOf("--frames");
  if (save>0 && engine==="webkit") await writeFile(join(process.argv[save+1],theme+"-web.png"),pixels);
  const [native,web] = await page.evaluate(async imgs=>Promise.all(imgs.map(async src=>{
    const image = new Image();
    image.src = "data:image/png;base64," + src;
    await image.decode();
    const canvas = document.createElement("canvas");
    canvas.width = image.width; canvas.height = image.height;
    const ctx = canvas.getContext("2d");
    ctx.drawImage(image,0,0);
    const {data} = ctx.getImageData(0,0,image.width,image.height);
    const dark = matchMedia("(prefers-color-scheme:dark)").matches;
    const lines = [];
    for (let y=0;y<image.height;y++) {
      let min = image.width, max = -1;
      for (let x=8;x<image.width-8;x++) {
        const green = data[(y*image.width+x)*4+1];
        if (dark ? green > 165 : green < 100) {min=Math.min(min,x);max=x;}
      }
      if (min>max) continue;
      let line = lines.at(-1);
      if (!line || y > line[3]+5) lines.push([min,y,max,y]);
      else {line[0]=Math.min(line[0],min); line[2]=Math.max(line[2],max); line[3]=y}
    }
    return {size:[image.width,image.height],lines};
  })),[encode(await readFile(new URL(theme+"-selected.png",folder))),encode(pixels)]);
  assert.deepEqual(web.size,native.size);
  const edges = result=>result.lines.map(([left,,right])=>left+right<result.size[0]?"left":"right");
  assert.deepEqual(edges(native),["left","right","left"]);
  if (!baseline) assert.deepEqual(edges(web),edges(native));
  const fixed = await page.evaluate(()=>{
    const field = document.querySelector("textarea"), mirror = field.previousElementSibling;
    const changes = [];
    for (const direction of ["left","right","center"]) {
      editor.run(doc=>doc.align(direction));
      changes.push([getComputedStyle(field).textAlign,getComputedStyle(mirror).textAlign]);
      editor.run(doc=>doc.undo());
    }
    return {changes,restored:note.alignment,selected:snapshot().selection};
  });
  assert.deepEqual(fixed.changes,["left","right","center"].map(a=>[a,a]));
  assert.deepEqual(fixed.selected,[4,6]);
  if (!baseline) assert.equal(fixed.restored,"start");
  return {native,web,edges:edges(web)};
}

// Verify the visible formatted letters nominate the same insertion points
// as the native textarea underneath, including after a paragraph reversal.
async function hitTest(page) {
  const offsets = [1,5,9,13], hits = {};
  await page.evaluate(()=>{
    setup("אבג ABC\nABC אבג","start");
    editor.run(doc=>{doc.select(0,doc.text.length);doc.format("underline")});
  });
  for (const dir of ["rtl","auto","ltr"]) {
    const points = await page.evaluate(async ([dir,offsets])=>{
      const field = document.querySelector("textarea");
      field.dir = dir;
      await new Promise(requestAnimationFrame);
      const text = field.previousElementSibling.querySelector("span").firstChild;
      return offsets.map(i=>{
        const range = document.createRange();
        range.setStart(text,i);
        range.collapse(true);
        const {x,y,height} = range.getBoundingClientRect();
        return [x,y + height/2];
      });
    },[dir,offsets]);
    hits[dir] = [];
    for(const [x,y] of points) {
      await page.mouse.click(x,y);
      hits[dir].push(await page.evaluate(()=>snapshot().selection[0]));
    }
    assert.deepEqual(hits[dir],offsets,dir+" insertion points");
  }
  await page.evaluate(()=>{document.querySelector("textarea").dir="auto"});
  return hits;
}

// Styling follows the revision. Plain edits must preserve alignment, history
// and run offsets when a note first gains formatting and later loses it.
async function revisions(page) {
  const result = await page.evaluate(()=>{
    setup("Lake\nLake");
    const edit = action=>editor.run(action);
    edit(doc=>doc.replaceAll("Lake","Bay 🌊"));
    const replaced = snapshot();
    edit(doc=>{doc.select(0,3);doc.format("bold")});
    edit(doc=>doc.replaceAll("Bay","Day"));
    const styled = [note.text,note.runs()];
    edit(doc=>doc.undo());
    edit(doc=>doc.undo());
    const plain = [note.text,note.runs()];
    edit(doc=>doc.undo());
    const original = snapshot();
    for(let i=0;i<3;i++) edit(doc=>doc.redo());
    const redo = [note.text,note.runs()];
    return {replaced,styled,plain,original,redo};
  });
  assert.deepEqual(result.replaced,{text:"Bay 🌊\nBay 🌊",selection:[13,13]});
  assert.deepEqual(result.styled,["Day 🌊\nDay 🌊",[{start:0,end:3,bold:true,italic:false,underline:false}]]);
  assert.deepEqual(result.plain,[result.replaced.text,[]]);
  assert.deepEqual(result.original,{text:"Lake\nLake",selection:[0,9]});
  assert.deepEqual(result.redo,result.styled);
}

async function wrap(page,{wrap}) {
  assert(wrap.end>0 && wrap.end<wrap.line.length && wrap.next>wrap.end && wrap.bottom>wrap.top);
  const source = Array(10).fill(wrap.line).join("\n");
  const field = page.getByRole("textbox",{name:"Notes"});
  const mac = process.platform==="darwin";
  const ranges = [];
  for(const size of [100,200]) {
    await page.evaluate(([text,size])=>{
      document.documentElement.style.fontSize = size+"%";
      setup(text);
      editor.run(doc=>{doc.select(0,doc.text.length);doc.format("underline");doc.select(0)});
    },[source,size]);
    const pos = async key=>{await page.keyboard.press(key);return page.evaluate(()=>snapshot().selection)};
    const [end] = await pos(mac?"Meta+ArrowRight":"End");
    const [next] = await pos("ArrowDown");
    assert(end>0 && end<wrap.line.length && next>end,"wrapped row not traversed");
    const [a,b] = await pos("Shift+ArrowUp");
    assert(a<b && b===next && a<=end+1,"missing reverse selection");
    assert.deepEqual(await pos(mac?"Meta+ArrowDown":"Control+End"),[source.length,source.length]);
    const settle = async offset=>{
      // On Linux, Chromium and WebKit can scroll the padding offscreen
      // while keeping the first character exactly at the viewport edge.
      // Check the visible text and both selections after the native scroll.
      const state = await field.evaluate(async (f,offset)=>{
        for(let i=0;i<5;i++) await new Promise(requestAnimationFrame);
        const mirror = f.previousElementSibling;
        const text = mirror.querySelector("span").firstChild; // One underlined run.
        const range = document.createRange();
        const index = offset===0 ? 0 : offset-1;
        range.setStart(text,index);
        range.setEnd(text,index+1);
        const rect = range.getBoundingClientRect();
        const top = f.getBoundingClientRect().top + f.clientTop;
        return {
          selection:[f.selectionStart,f.selectionEnd],
          model:[note.selection.start,note.selection.end],
          scroll:f.scrollTop, paint:mirror.scrollTop,
          above:rect.top-top, below:top+f.clientHeight-rect.bottom, height:rect.height,
        };
      },offset);
      const detail = `${page.context().browser().browserType().name()} ${size}% at ${offset} ${JSON.stringify(state)}`;
      assert.deepEqual(state.selection,[offset,offset],detail);
      assert.deepEqual(state.model,state.selection,detail);
      assert(Math.abs(state.scroll-state.paint)<=1,`formatted layer drifted ${detail}`);
      assert(state.height>0 && state.above>=-1 && state.below>=-1,`clipped character ${detail}`);
      return state;
    };
    const last = await settle(source.length);
    assert.deepEqual(await pos(mac?"Meta+ArrowUp":"Control+Home"),[0,0]);
    const first = await settle(0);
    assert(first.scroll>=0 && first.scroll<last.scroll,"missing return to the first line");
    assert.equal(await field.inputValue(),source);
    ranges.push({size,end,next,selection:[a,b],bottom:last.scroll,top:first.scroll,
      firstInset:first.above,lastInset:last.below});
  }
  assert(ranges[1].end<ranges[0].end);
  return ranges;
}

for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const original = await open(browser,false,quill);
    const archived = await replayQuill(original);
    await original.close();
    for (const profile of reference.cases) {
      const page = await open(browser,profile.dark,{scale:profile.scale,reduceMotion:reference.reduceMotion});
      const result = await compare(page,engine.name(),profile);
      result.geometry = await geometry(page,profile,engine.name());
      result.hits = await hitTest(page);
      await revisions(page);
      result.wrap = await wrap(page,profile);
      console.log(JSON.stringify({version,engine:engine.name(),browser:browser.version(),archived,...result}));
      assert.deepEqual(await page.pageErrors(),[]);
      await page.close();
    }
  } finally {await browser.close()}
}
