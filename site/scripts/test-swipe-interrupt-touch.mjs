// Chromium routes the contacts, including capture, click and hit testing.
// Pause just the release animations so a second catch hits the same place.
import assert from "node:assert/strict";
import {basename,join} from "node:path";
import {withTouch} from "./inspect/contact.mjs";
import {chromium} from "playwright";
const folder = process.argv[2], baseline = process.argv.includes("--baseline");
assert(folder,"Pass a versioned Web module directory");

const browser = await chromium.launch();
try {
  const page = await browser.newPage({viewport:{width:390,height:520},isMobile:true,hasTouch:true});
  await page.route("http://localhost/**",route=>{
    const path = new URL(route.request().url()).pathname;
    return path==="/" ? route.fulfill({contentType:"text/html",
      body:`<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
        <link rel="stylesheet" href="/presentation.css">
        <style>body{margin:15px}.gl-swipe{width:360px}button{width:100%;height:82px}</style>
        <main style="height:160px;overflow:auto"><div class="gl-swipe"><button>Message</button></div>
          <div style="height:300px"></div></main>`}) :
      route.fulfill({path:join(folder,path)});
  });
  for (const dir of ["ltr","rtl"]) for (const side of ["leading","trailing"]) {
    const sign = (dir==="ltr")===(side==="leading") ? 1 : -1;
    const x = u=>sign>0 ? 15+u : 375-u;
    await page.goto("http://localhost/");
    await page.evaluate(async ({dir,side,sign})=>{
      const {mountSwipeActions} = await import("/swipe.mjs");
      document.body.dir = dir;
      const root = document.querySelector(".gl-swipe"), button = root.firstChild;
      root.parentElement.attachShadow({mode:"open"}).innerHTML =
        '<div style="height:260px;overflow:auto"><slot></slot></div>';
      const calls = [], samples = [];
      const actions = ["Later","Flag"].map((label,i)=>({label,color:i?"orange":"blue",fullSwipe:!i,run:()=>calls.push(label)}));
      const row = mountSwipeActions(root,{button,actionWidth:70.375,activate:()=>calls.push("read"),[side]:actions});
      const tray = root.lastChild;
      for (const type of ["pointerdown","pointermove","pointerup","pointercancel","click"]) {
        window.addEventListener(type,e=>{
          const effects = root.getAnimations({subtree:true});
          if (type==="pointerup") for (const a of effects) {a.pause(); a.currentTime=16;}
          samples.push({type,trusted:e.isTrusted,button:e.target===button,x:e.clientX,labels:tray.textContent,
            edge:+(sign*(button.getBoundingClientRect().x-15)).toFixed(2),effects:effects.length});
        });
      }
      window.study = {samples,calls,row,root,button,tray,actions};
    },{dir,side,sign});
    await withTouch(page, async touch=>{
      await touch.start(x(42),56);
      for (const u of [74,88,281]) await touch.move(x(u),56);
      await page.waitForFunction(()=>Math.abs(study.button.getBoundingClientRect().x-15)>195);
      await touch.lift();
      await touch.start(x(232),56);
      await touch.lift();
      await touch.start(x(232),56);
      await touch.move(x(244),56);
      await touch.lift();
    });
    const result = await page.evaluate(async ()=>{
      const {calls,samples,row,root,button,tray} = window.study;
      for (const a of root.getAnimations({subtree:true})) a.finish();
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      return {samples,calls,restored:!row.open && tray.hidden && tray.inert && button.getBoundingClientRect().x===15 &&
        !root.getAnimations({subtree:true}).length && document.activeElement===button};
    });
    const downs = result.samples.filter(s=>s.type==="pointerdown");
    const ups = result.samples.filter(s=>s.type==="pointerup");
    assert.equal(downs.length,3);
    assert.equal(ups.length,3);
    assert(result.samples.every(s=>s.trusted && s.button && s.type!=="pointercancel"));
    assert(ups.every(s=>s.effects===2));
    assert(downs[2].edge>189 && result.restored);
    if (!baseline) {
      assert(downs.slice(1).every(s=>s.labels==="Later"));
      assert.deepEqual(result.calls,["Later"]);
    }
    // A recycled callback can change before the action is armed. A row
    // can also leave and re-enter its old bounds without a pointer move.
    const stale = [];
    for (const cause of ["callback","replace","scroll","slotted","direction","translate","cover"]) {
      await page.evaluate(()=>{study.row.close();study.calls.length=0;});
      await withTouch(page,async touch=>{
        await touch.start(x(42),56);
        await touch.move(x(88),56);
        await page.evaluate(cause=>{
          const {actions,calls}=study;
          if (cause==="callback") actions[0].run=()=>calls.push("new");
          if (cause==="replace") actions[0]={...actions[0]};
        },cause);
        await touch.move(x(281),56);
        await page.waitForFunction(()=>study.tray.textContent==="Later",null,{timeout:2000});
        await page.evaluate(async cause=>{
          const host=study.root.parentElement;
          const pane=cause==="slotted" ? host.shadowRoot.firstChild : host;
          if (cause==="scroll" || cause==="slotted") pane.scrollTop=100;
          if (cause==="cover") {
            const mask=document.createElement("div");
            mask.style.cssText="position:fixed;inset:0;z-index:99";
            document.body.append(mask);
          }
          if (cause==="direction") pane.dir=document.body.dir==="rtl"?"ltr":"rtl";
          if (cause==="translate") pane.style.transform="translateY(48px)";
          await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
          pane.scrollTop=0;
          pane.removeAttribute("dir");
          pane.style.transform="";
        },cause);
        await touch.lift();
      });
      if (await page.evaluate(()=>study.calls.length)) stale.push(cause);
    }
    console.log(JSON.stringify({module:basename(folder),version:browser.version(),dir,side,...result,stale}));
    if (!baseline) assert.deepEqual(stale,[]);
    assert.deepEqual(await page.pageErrors(),[]);
  }
} finally {await browser.close();}
