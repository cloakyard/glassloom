// Disable a focused search without a subsequent outside pointer event.
// Use GLASSLOOM_WEB_PACKAGE to check an extracted Web distribution.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,readdir,rm} from "node:fs/promises";
import {join,resolve} from "node:path";
import {tmpdir} from "node:os";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const html=`<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="/layout.css"><link rel="stylesheet" href="/editor.css">
<style>body{margin:0}fieldset{display:contents}main{position:fixed;bottom:12px;inset-inline:0}</style>
<section id="places">Places</section><section id="saved">Saved</section>
<fieldset id="host"><main>
  <div data-gl-tab-rail><nav class="gl-destinations">
    <div data-gl-section="places" role="tablist" aria-label="Library">
      <button id="map" role="tab" aria-controls="places">Map</button>
      <button id="trips" role="tab" aria-controls="saved">Trips</button>
    </div>
  </nav></div>
  <div id="field" data-gl-search-field>
    <button id="find" type="button"><span>Search</span></button>
    <input id="term" type="search" aria-label="Search places" inert>
  </div>
  <button id="back" type="button" data-gl-search-back inert><span>Back</span></button>
  <button id="close" type="button" data-gl-search-close inert><span>Close</span></button>
</main></fieldset><input id="after" aria-label="After search">`;

async function mount({rtl,wideClose=false}) {
  document.documentElement.dir=rtl ? "rtl" : "ltr";
  const {mountTabDock,mountTabSearch}=await import("/index.mjs");
  const root=document.querySelector("main"), bar=document.querySelector("nav");
  const changes=[], destinations=[], losses=[];
  const dock=mountTabDock(bar,{selection:"trips",adaptive:{container:root,breakpoints:{shortHeight:1}},
    onChange:id=>destinations.push(id)});
  const view=mountTabSearch(root,dock,{wideClose,onChange:stage=>changes.push(stage)});
  const term=document.getElementById("term");
  term.addEventListener("focusout",event=>losses.push(event.relatedTarget?.id ?? null));
  window.test={view,term,bar,changes,destinations,losses};
}

const scenarios=[
  ["term","disabled"],["host","disabled"],["term","hidden"],["field","hidden"],
  ["term","inert"],["host","inert"],["term","aria-disabled"],["term","blur"],
];
const failures=[];
const baseline=process.argv.includes("--baseline");
const splitOnly=process.argv.includes("--split");

// Interrupt Space before it activates Close. Advance the shared clock
// 48 ms into the return, then reopen before another frame is displayed.
async function interruptClose(page,engine,version,reduced,id,attribute) {
  await page.goto("http://localhost/");
  await page.evaluate(mount,{rtl:reduced,wideClose:true});
  await page.evaluate(()=>{
    // Take the clock before the first launch. Editing can already read
    // 1 during overshoot while another real frame is still scheduled.
    const start=performance.now()+2000;
    const frames=new Map();
    let count=0;
    window.requestAnimationFrame=fn=>{ frames.set(++count,fn); return count; };
    window.cancelAnimationFrame=id=>frames.delete(id);
    test.step=ms=>{
      const now=start+ms;
      performance.now=()=>now;
      const run=[...frames.values()];
      frames.clear();
      for (const fn of run) fn(now);
    };
    test.view.focus();
    test.step(0);
  });
  await page.keyboard.type("Lake");
  await page.evaluate(()=>{
    test.term.setSelectionRange(1,3);
    const close=document.getElementById("close");
    close.focus();
    if (document.activeElement!==close) throw Error("Close did not take focus");
    close.addEventListener("focusout",()=>{test.lost=true;},{once:true});
  });
  await page.keyboard.down("Space");
  await page.evaluate(([id,attribute])=>document.getElementById(id).setAttribute(attribute,"true"),[id,attribute]);
  const hiddenBox=attribute==="hidden" && await page.locator("#close").isVisible();
  if (!baseline || !hiddenBox) await page.waitForFunction(()=>test.lost,null,{polling:10});
  await page.keyboard.up("Space");
  const state=await page.evaluate(([id,attribute])=>{
    const {term,view,bar}=test;
    test.step(48);
    const interrupted=view.stage;
    const width=()=>term.parentElement.getBoundingClientRect().width;
    const before=width();
    document.getElementById(id).removeAttribute(attribute);
    view.focus();
    const after=width();
    test.step(1500);
    return {interrupted,before,after,focused:document.activeElement.id,selection:[term.selectionStart,term.selectionEnd],
      width:width(),query:term.value,editing:view.editing,inert:bar.inert};
  },[id,attribute]);
  await page.keyboard.press("Escape");
  const final=await page.evaluate(()=>{
    test.step(3000);
    return {changes:test.changes,destinations:test.destinations,focus:document.activeElement.id,
      tabs:!test.bar.inert,progress:test.view.progress,query:test.term.value};
  });
  const row={engine,version,reduced,owner:"close",id,attribute,hiddenBox,...state,final};
  console.log(JSON.stringify(row));
  if (baseline) return;
  try {
    assert.equal(hiddenBox,false);
    assert.equal(state.interrupted,"selected");
    if (reduced) assert.deepEqual([state.before,state.after],[44,280]);
    else {
      assert(state.before>44 && state.before<280);
      assert.equal(state.before,state.after);
    }
    assert.deepEqual([state.focused,state.selection,state.width,state.query,state.editing,state.inert],
      ["term",[1,3],280,"Lake",1,true]);
    assert.deepEqual(final,{changes:["editing","selected","editing","tabs"],destinations:[],
      focus:"find",tabs:true,progress:0,query:"Lake"});
  } catch { failures.push(row); }
}

// An input revoked while the compact editor is open can blur before the
// split pane grows. The default wide layout also removes Close. Neither
// event should strand the dock or redirect an outside editor's focus.
const splitCases=[
  ["close","term","disabled"],["close","field","hidden"],["close","term","aria-disabled"],
  ["term","term","disabled"],["term","term","inert"],["term","term","hidden"],
  ["after","term","disabled"],["term","host","disabled"],
  ["after","term",null],["after","term",null,true],
  // Plain blur has no new keyboard owner. Keep the editor open.
  ["","term",null],
  ["close","term",null],["term","term","aria-disabled"],["close","term","disabled",true],
];

async function widen(page,engine,version,reduced,settle,[owner,id,attribute,wideClose=false]) {
  await page.goto("http://localhost/");
  await page.evaluate(()=>{document.querySelector("main").style.width="402px";});
  await page.evaluate(mount,{rtl:reduced,wideClose});
  await page.evaluate(()=>test.view.focus());
  await page.keyboard.type("Lake");
  await settle();
  await page.evaluate(owner=>{
    test.term.setSelectionRange(1,3);
    if (owner) document.getElementById(owner).focus();
    else test.term.blur();
  },owner);
  assert.equal(await page.evaluate(()=>document.activeElement.id),owner);
  const hold=owner==="close" && !wideClose;
  if (hold) await page.keyboard.down("Space");
  if (attribute) await page.evaluate(([id,key])=>{
    document.getElementById(id).setAttribute(key,"true");
  },[id,attribute]);
  const locked=attribute && !(owner==="term" && attribute==="aria-disabled");
  if (locked && owner==="term") await page.waitForFunction(()=>document.activeElement!==test.term);
  assert.equal(await page.evaluate(()=>test.view.stage),"editing");
  // Change the host width only. Exercise ResizeObserver without relying
  // on a separate viewport resize event or a second tap to reset Search.
  await page.evaluate(()=>{document.querySelector("main").style.width="820px";});
  await page.waitForSelector("main[data-gl-search-wide]");
  if (hold) await page.keyboard.up("Space");
  await settle();
  if (owner==="after") {
    await page.keyboard.type("Other");
    assert.equal(await page.locator("#after").inputValue(),"Other");
  }
  const state=await page.evaluate(([id,key])=>{
    const {term,view,bar}=test;
    const kept=!key || document.getElementById(id).hasAttribute(key);
    return {stage:view.stage,focused:document.activeElement.id,editing:view.editing,inert:bar.inert,
      kept,query:term.value,selection:[term.selectionStart,term.selectionEnd]};
  },[id,attribute]);
  const recover=owner==="after" || (locked && !wideClose);
  if (recover && state.stage==="selected" && !state.inert) {
    // Remove only a fieldset-wide lock. The restored destinations must
    // already be usable alongside an individually unavailable input.
    if (id==="host") await page.evaluate(()=>{document.getElementById("host").disabled=false;});
    await page.locator("#map").tap();
    await settle();
  }
  const end=await page.evaluate(()=>({changes:test.changes,destinations:test.destinations,query:test.term.value}));
  const row={engine,version,reduced,owner,id,attribute,wideClose,...state,end};
  console.log(JSON.stringify(row));
  if (baseline) return;
  try {
    const focus=recover ? {close:"back",term:"",after:"after"}[owner] : wideClose ? "close" : owner && "term";
    assert.deepEqual(state,{stage:recover?"selected":"editing",focused:focus,editing:recover?0:1,
      inert:!recover,kept:true,query:"Lake",selection:[1,3]});
    assert.deepEqual(end,{changes:recover?["editing","selected","tabs"]:["editing"],
      destinations:recover?["map"]:[],query:"Lake"});
  } catch { failures.push(row); }
}

async function replay(engine,dir) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({viewport:{width:820,height:1180},deviceScaleFactor:2,hasTouch:true});
    page.setDefaultTimeout(5000);
    await page.route("http://localhost/**",route=>{
      const path=new URL(route.request().url()).pathname;
      return route.fulfill(path==="/" ? {contentType:"text/html",body:html} : {path:join(dir,path)});
    });
    const errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    const settle=()=>page.waitForFunction(()=>{
      const {view}=window.test;
      return view.progress===Number(view.stage!=="tabs") && view.editing===Number(view.stage==="editing");
    });
    const state=()=>page.evaluate(()=>[test.view.stage,document.activeElement.id,test.bar.inert]);
    for (const reduced of [false,true]) {
      await page.emulateMedia({reducedMotion:reduced?"reduce":"no-preference",colorScheme:reduced?"dark":"light"});
      if (!baseline || splitOnly) for (const scenario of splitCases)
        await widen(page,engine.name(),browser.version(),reduced,settle,scenario);
      if (splitOnly) continue;
      for (const [id,attribute] of [["close","disabled"],["close","inert"],["close","hidden"],["host","disabled"],["host","inert"]])
        await interruptClose(page,engine.name(),browser.version(),reduced,id,attribute);
      if (baseline) continue;
      for (const [id,attribute] of scenarios) {
        const control=attribute==="blur" || attribute==="aria-disabled";
        await page.goto("http://localhost/");
        await page.evaluate(mount,{rtl:reduced});
        await page.locator("#find").tap();
        await settle();
        await page.locator("#term").tap();
        await page.keyboard.type("Lake");
        await settle();
        assert.deepEqual(await state(),["editing","term",true]);
        await page.evaluate(([id,attr])=>{
          const target=document.getElementById(id);
          if (attr==="blur") target.blur();
          else target.setAttribute(attr,"true");
        },[id,attribute]);
        // Disabled fields can blur synchronously or after layout. Wait
        // for focus loss independently of the controller's stage.
        if (!control) await page.waitForFunction(()=>document.activeElement!==test.term);
        await settle();
        const lost=await state();
        if (attribute==="blur") await page.evaluate(()=>test.view.focus());
        if (attribute==="aria-disabled") await page.keyboard.type("X");
        await page.keyboard.press("Tab");
        await settle();
        const exit=await state();
        const locked=await page.evaluate(([id,attr])=>{
          const node=document.getElementById(id);
          const kept=attr==="blur" || node.hasAttribute(attr);
          if (attr!=="blur") test.view.focus();
          const stage=test.view.stage;
          node.removeAttribute(attr);
          return kept && stage==="selected";
        },[id,attribute]);
        if (exit[0]==="selected" && !exit[2] && locked) await page.locator("#map").tap();
        const receipt=await page.evaluate(()=>({
          losses:test.losses,stages:test.changes,tabs:test.destinations,query:test.term.value,
        }));
        const row={engine:engine.name(),version:browser.version(),reduced,id,attribute,lost,exit,locked,...receipt};
        console.log(JSON.stringify(row));
        try {
          assert.deepEqual(lost,control ? ["editing",attribute==="blur"?"":"term",true] : ["selected","",false]);
          if (!control) assert.deepEqual(row.losses,[null]);
          assert.equal(exit[0],"selected");
          assert.equal(exit[2],false);
          assert(["back","after"].includes(exit[1]));
          assert(locked);
          assert.equal(row.query,"Lake");
          assert.deepEqual(row.stages,["selected","editing","selected","tabs"]);
          assert.deepEqual(row.tabs,["map"]);
        } catch { failures.push(row); }
      }
    }
    assert.deepEqual(errors,[]);
  } finally {await browser.close()}
}

const supplied=process.env.GLASSLOOM_WEB_PACKAGE;
const scratch=supplied ? null : await mkdtemp(join(tmpdir(),"glassloom-focus-loss-"));
try {
  const folder=supplied ? resolve(supplied) : join(scratch,"web");
  if (!supplied) execFileSync(process.execPath,[fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url)),folder]);
  const versions=(await readdir(folder)).filter(n=>/^glassloom-[a-f0-9]{16}$/.test(n));
  assert.equal(versions.length,1);
  for (const engine of [chromium,firefox,webkit]) await replay(engine,join(folder,versions[0]));
  assert.equal(failures.length,0,JSON.stringify(failures.slice(0,2)));
} finally {
  if (scratch) await rm(scratch,{recursive:true,force:true});
}
