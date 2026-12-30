// Run against an extracted Web package. --baseline records the old behavior.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv[2], baseline = process.argv.includes("--baseline");
assert(folder,"Pass the directory containing glassloom-<hash>");
const modules = (await readdir(folder)).filter(s=>/^glassloom-[a-f0-9]{16}$/.test(s));
assert.equal(modules.length,1);

const html = `<!doctype html><meta name="viewport" content="width=device-width">
  <link rel="stylesheet" href="/presentation.css">
  <style>:root{color-scheme:light dark} #scroll{height:140px;overflow:auto} #text{height:240px}</style>
  <button id="source">Notes</button>
  <dialog class="gl-sheet gl-translucent" aria-label="Notes">
    <div id="grip">Height</div>
    <details><summary id="more">More</summary><button id="copy">Copy</button></details>
    <section aria-disabled="true"><button id="locked">Locked</button></section>
    <div contenteditable="true" id="rich" role="textbox" aria-label="Title"><span contenteditable="true">A</span></div>
    <div contenteditable="true" tabindex="-1">Programmatic</div>
    <button style="visibility:hidden">Hidden</button>
    <div contenteditable="plaintext-only" id="plain" role="textbox" aria-label="Caption"></div>
    <div id="scroll"><div id="text">Pull down</div></div>
    <button id="done">Done</button>
  </dialog>`;

async function mount() {
  const {mountPresentation} = await import("/index.mjs");
  const get = id=>document.getElementById(id);
  const dialog = document.querySelector("dialog");
  const grip = get("grip"), changes = [];
  const sheet = mountPresentation(dialog,{initial:grip,grip,scroller:get("scroll"),closeButton:get("done"),
    detents:[360,640],onChange:h=>changes.push(h)});
  get("source").focus();
  sheet.open(get("source"));
  for (const effect of dialog.getAnimations()) effect.finish();
  window.test = {sheet,dialog,grip,changes,get};
}

// Use the same touch and composition boundaries in all engines. These events
// omit isComposing as an IME can do on an intermediate or final key.
function editDuringPull() {
  const {sheet,dialog,grip,changes,get} = window.test;
  const editor = get("plain");
  editor.focus();
  const send = (key,keyCode)=>editor.dispatchEvent(new KeyboardEvent("keydown",
    {key,keyCode,cancelable:true,bubbles:true}));
  const compose = type=>editor.dispatchEvent(new CompositionEvent("composition"+type,{bubbles:true}));
  const touch = (type,y)=>{
    const point = {identifier:1,clientX:100,clientY:y};
    return !get("text").dispatchEvent(Object.assign(new Event("touch"+type,{bubbles:true,cancelable:true}),
      {touches:type==="end"?[]:[point],changedTouches:[point]}));
  };
  const value = ()=>Number(grip.getAttribute("aria-valuenow"));
  const processKey = send("Tab",229);
  editor.focus();
  compose("start");
  const tab = send("Tab");
  const focus = document.activeElement.id;
  compose("end");
  editor.focus();
  compose("start");
  touch("start",20);
  const claimed = touch("move",180), preview = value();
  const escape = send("Escape"), held = value();
  compose("end");
  send("Escape");
  touch("end",210);
  return {processKey,tab,focus,claimed,preview,escape,held,restored:value(),open:dialog.open,
    height:sheet.height,changes};
}

// Replace a browser-owned marked range. A synthetic intermediate Tab lacks
// isComposing. If the sheet stole focus the replacement misses the editor.
async function replaceMarkedText(page) {
  const session = await page.context().newCDPSession(page);
  try {
    const editor = page.locator("#plain");
    await editor.focus();
    await session.send("Input.imeSetComposition",{text:"みず",selectionStart:2,selectionEnd:2});
    const draft = await editor.textContent();
    const tab = await editor.evaluate(el=>el.dispatchEvent(new KeyboardEvent("keydown",
      {key:"Tab",bubbles:true,cancelable:true})));
    await session.send("Input.insertText",{text:"水"});
    const committed = await editor.textContent();
    await page.keyboard.press("Tab");
    return {draft,tab,committed,next:await page.evaluate(()=>document.activeElement.id)};
  } finally {await session.detach()}
}

for (const engine of [chromium,webkit,firefox]) {
  const browser = await engine.launch();
  try {
    for (const [width,height,deviceScaleFactor] of [[402,874,3],[820,1180,2]]) {
      for (const colorScheme of ["light","dark"]) for (const reduced of [false,true]) {
        const page = await browser.newPage({viewport:{width,height},deviceScaleFactor,hasTouch:true,
          colorScheme,reducedMotion:reduced?"reduce":"no-preference"});
        await page.route("http://localhost/**",route=>{
          const path = new URL(route.request().url()).pathname;
          return path==="/" ? route.fulfill({body:html,contentType:"text/html"})
            : route.fulfill({path:join(folder,modules[0],path)});
        });
        await page.goto("http://localhost/");
        await page.evaluate(mount);
        const focus = ()=>page.evaluate(()=>document.activeElement.id);
        async function cycle(key,count) {
          await page.locator("#grip").focus();
          const stops = [];
          while (count--) {
            await page.keyboard.press(key);
            stops.push(await focus());
          }
          return stops;
        }
        const forward = await cycle("Tab",5), reverse = await cycle("Shift+Tab",5);
        await page.locator("#more").focus();
        await page.keyboard.press("Enter");
        const expanded = await cycle("Tab",6);
        await page.locator("#copy").focus();
        await page.locator("#copy").evaluate(el=>el.setAttribute("aria-disabled","true"));
        await page.keyboard.press("Tab");
        const resumed = await focus();
        const marked = engine===chromium ? await replaceMarkedText(page) : undefined;
        await page.locator("#grip").focus();
        await page.keyboard.press("End");
        const edit = await page.evaluate(editDuringPull);
        await page.keyboard.press("Escape");
        const returned = await focus();
        console.log(JSON.stringify({module:modules[0],engine:engine.name(),version:browser.version(),
          width,colorScheme,reduced,forward,reverse,expanded,resumed,marked,edit,returned}));
        assert.deepEqual(await page.pageErrors(),[]);
        await page.close();
        if (baseline) continue;
        assert.deepEqual(forward,["more","rich","plain","done","grip"]);
        assert.deepEqual(reverse,["done","plain","rich","more","grip"]);
        assert.deepEqual(expanded,["more","copy","rich","plain","done","grip"]);
        assert.equal(resumed,"rich");
        if (engine===chromium) assert.deepEqual(marked,{draft:"みず",tab:true,committed:"水",next:"done"});
        assert.deepEqual(edit,{processKey:true,tab:true,focus:"plain",claimed:true,preview:480,escape:true,
          held:480,restored:640,open:true,height:640,changes:[640]});
        assert.equal(returned,"source");
      }
    }
  } finally {await browser.close()}
}
