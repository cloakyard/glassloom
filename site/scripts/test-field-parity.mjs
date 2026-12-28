// Exercise the shipped controls with a disposable editor and synthetic input.
// Only lengths, positions, state and aggregate pixel measurements leave the page.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";
import sharp from "sharp";

const root=process.env.GLASSLOOM_WEB_PACKAGE;
assert(root,"Set GLASSLOOM_WEB_PACKAGE to the unpacked preview");
const modules=(await readdir(root)).filter(file=>/^glassloom-[0-9a-f]{16}$/.test(file));
assert.equal(modules.length,1);
const folder=join(root,modules[0]);
const html=`<!DOCTYPE html><meta name="color-scheme" content="light dark">
<link rel="stylesheet" href="/layout.css">
<style>
body { margin:0; font:13px system-ui }
form.gl-form:where(:not([hidden])) { padding:48px 56px 0; grid-template-columns:1fr; gap:15px }
form .gl-field > span:first-child { justify-self:start; height:8px }
input { font:inherit; box-sizing:border-box; width:304px; height:24px }
</style>
<form class="gl-form" autocomplete="off">
<label class="gl-field"><span>Enter name</span><input id="name" type="text" spellcheck="false"></label>
<label class="gl-field"><span>Enter password</span><input id="password" type="password" autocomplete="off"></label>
</form>`;

function changed(a,b,x,y) {
  const offset=(y*832+x)*3;
  return Math.max(...[0,1,2].map(i=>Math.abs(a[offset+i]-b[offset+i])))>36;
}

// Measure changes well away from the editable text. This detects focus moving
// between fields even when DOM focus and range updates arrive before paint.
function paint(idle,image) {
  return [71,133].map(top=>{
    let count=0;
    for (let y=(top-5)*2;y<(top+29)*2;y++)
      for (let x=400;x<640;x++) if (changed(idle,image,x,y)) count++;
    return count;
  });
}

function runs(empty,ink,top) {
  const ranges=[];
  for(let x=114;x<244;x++) {
    let n=0;
    for(let y=(top+4)*2;y<(top+20)*2;y++) if(changed(empty,ink,x,y)) n++;
    if(n<3) continue;
    if(ranges.at(-1)?.[1]===x/2) ranges.at(-1)[1]=(x+1)/2;
    else ranges.push([x/2,(x+1)/2]);
  }
  return ranges;
}

async function replay(page) {
  await page.route("http://fields.test/**",route=>{
    const file=new URL(route.request().url()).pathname.slice(1);
    if(!file) return route.fulfill({body:html,contentType:"text/html"});
    assert.match(file,/^[\w.-]+\.(mjs|css)$/);
    return route.fulfill({path:join(folder,file),contentType:file.endsWith(".css")?"text/css":"text/javascript"});
  });
  await page.goto("http://fields.test/");
  await page.evaluate(async()=>{
    const {mountSecureField}=await import("/index.mjs");
    const field=document.getElementById("password");
    const mounted=mountSecureField(field);
    window.unmount=()=>mounted.destroy();
    window.returns=0;
    field.addEventListener("keydown",e=>{
      if(e.key==="Enter" && !e.repeat && !e.isComposing) {
        e.preventDefault();
        field.select();
        window.returns++;
      }
    });
  });
  const plain=page.getByLabel("Enter name",{exact:true}), secret=page.getByLabel("Enter password",{exact:true});
  await Promise.all([plain.waitFor(),secret.waitFor()]);
  assert(await plain.evaluate(el=>el.type==="text" && el.labels.length===1));
  assert(await secret.evaluate(el=>el.type==="password" && el.labels.length===1));
  const rects=await Promise.all([plain.boundingBox(),secret.boundingBox()]);
  const snap=async()=>sharp(await page.screenshot({caret:"hide"})).removeAlpha().raw().toBuffer();
  const states={};
  const state=async name=>{
    states[name]=await page.evaluate(()=>{
      const name=document.getElementById("name"), password=document.getElementById("password");
      const active=document.activeElement;
      return [name.value.length,password.value.length,active.id||"none",
        active.selectionStart||0,(active.selectionEnd-active.selectionStart)||0,window.returns];
    });
  };
  const idle=await snap();
  await state("initial");
  await page.keyboard.press("Tab");
  await state("name");
  const focus=await snap();
  await page.keyboard.type("lake");
  await state("fourth");
  const before=await snap();
  await page.keyboard.press("Shift+ArrowLeft");
  await state("left");
  await page.keyboard.press("Shift+ArrowLeft");
  await state("pair");
  const selected=await snap();
  await page.keyboard.insertText("kek");
  await state("shorten");
  assert(await plain.evaluate(el=>el.value==="lakek"));
  await page.keyboard.press("Tab");
  await state("password");
  const empty=await snap();
  for (const name of ["mask","more","three"]) {
    await page.keyboard.insertText("x");
    await state(name);
  }
  const ink=await snap();
  const selectAll=process.platform==="darwin"?"Meta+a":"Control+a";
  await page.keyboard.press(selectAll);
  // Replace the whole synthetic sample with different letters of equal
  // length. Mask geometry and ink must not depend on the characters.
  await page.keyboard.insertText("mWi");
  const sameMask=(await snap()).equals(ink);
  assert(sameMask,"Mask changed for a different three-character value");
  await page.keyboard.press(selectAll);
  await state("select");
  const attempt=()=>secret.evaluate(el=>["copy","cut","dragstart","deleteByCut","deleteByDrag"].map(op=>{
    const options={bubbles:true,cancelable:true};
    const event=op.startsWith("delete") ? new InputEvent("beforeinput",{...options,inputType:op}) : new Event(op,options);
    return !el.dispatchEvent(event);
  }));
  const blocked=await attempt();
  await state("blocked-cut");
  await page.keyboard.insertText("y");
  await state("replace");
  await page.keyboard.insertText("z");
  await state("append");
  await page.keyboard.press("Backspace");
  await state("erase");
  await page.keyboard.press("Enter");
  await state("submit");
  await page.keyboard.press("Shift+Tab");
  await state("previous");
  await page.evaluate(()=>window.unmount());
  const detached=await attempt();
  return {rects,states,blocked,detached,sameMask,focus:[paint(idle,focus),paint(idle,empty)],
    mask:runs(empty,ink,133),selection:runs(before,selected,71)};
}

const report={module:modules[0],platform:process.platform==="darwin"?execFileSync("sw_vers",["-buildVersion"],{encoding:"utf8"}).trim():process.platform,browsers:{}};
for(const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    const group=report.browsers[engine.name()]={version:browser.version()};
    for(const colorScheme of ["light","dark"]) {
      const page=await browser.newPage({colorScheme,viewport:{width:416,height:206},deviceScaleFactor:2,
        reducedMotion:colorScheme==="light"?"no-preference":"reduce"});
      group[colorScheme]=await replay(page);
      await page.close();
    }
  } finally { await browser.close(); }
}
console.log(JSON.stringify(report,null,2));
