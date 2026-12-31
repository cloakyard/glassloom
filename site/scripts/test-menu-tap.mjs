// Exercise stationary releases before the hold timer, compatibility
// clicks on later frames, and placement while the opener is still raised.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv[2];
const [version] = (await readdir(folder)).filter(n=>/^glassloom-[a-f0-9]{16}$/.test(n));
assert(version,"Pass one packaged Web build");
const baseline = process.argv.includes("--baseline");

async function replay(slowFrame) {
  const {mountCommands,mountToolbarTitleMenu} = await import("/index.mjs");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const report = {};
  const bounds = el=>el.getBoundingClientRect();
  const sample = (el,t)=>{
    for (const anim of el.getAnimations()) {
      anim.pause();
      anim.currentTime=t;
    }
    return bounds(el);
  };
  const springs = el=>el.getAnimations().filter(a=>a.effect.getKeyframes().some(f=>f.scale));
  const check = (ok,why)=>{ if (!ok) throw Error(why); };
  const change = (a,b)=>Math.max(Math.abs(a.width-b.width),Math.abs(a.height-b.height));
  const moved = (a,b)=>Math.max(Math.abs(a.x-b.x),Math.abs(a.y-b.y));
  for (const kind of ["commands","title"]) {
    const root = document.createElement("nav");
    root.style.cssText = "position:fixed;top:220px;right:30px";
    document.body.append(root);
    let commands=0;
    const chosen = ()=>{ commands++; };
    const items = ["Contours","Relief","Terrain"].map(label=>({id:label,label,run:chosen}));
    if (kind==="title") root.append(document.createElement("button"));
    const menu = kind==="commands" ?
      mountCommands(document.body,{bar:root,menus:[{label:"Layers",groups:[{id:"view",items}]}]}) :
      mountToolbarTitleMenu(root.firstChild,{items,value:"Contours",label:"Layers",onChange:chosen});
    const opener = root.querySelector("button");
    opener.style.cssText="box-sizing:border-box;width:119px;height:51.5px";
    const panel = document.querySelector(kind==="commands" ? "[role=menu]" : "dialog");
    const opened = ()=>opener.getAttribute("aria-expanded")==="true";
    const rest = bounds(opener);
    const contact = (phase,dy=0,pointerType="touch")=>opener.dispatchEvent(new PointerEvent(
      phase==="lostpointercapture" ? phase : "pointer"+phase,{
      pointerType,pointerId:20,isPrimary:true,button:0,bubbles:true,cancelable:true,
      buttons:phase==="down" || phase==="move" ? 1 : 0,
      clientX:rest.left+30,clientY:rest.top+20+dy}));
    const activate = ()=>opener.dispatchEvent(new MouseEvent("click",{bubbles:true,detail:1,cancelable:true}));
    function reset() {
      sample(panel,0);
      if(kind==="commands") menu.close();
      else menu.dismiss();
      check(!opened() && !commands && !opener.getAnimations().length &&
        !document.querySelector(".gl-menu-return"),kind+" menu state leaked on dismissal");
    }
    const row=report[kind]={taps:0,releaseJump:0,clickJump:0,placement:0,settling:0,slideDrift:0};
    const nextFrame = async (first = false)=>{
      // Simulate a scheduling delay longer than the 400 ms panel reveal.
      if (slowFrame && first && !reduced) await new Promise(resolve=>setTimeout(resolve,520));
      await new Promise(resolve=>requestAnimationFrame(resolve));
    };
    try {
      contact("down");
      contact("up");
      activate();
      const target=bounds(panel);
      sample(opener,40);
      reset();
      for(const held of [45,93,158,198]) for(const wait of [0,8.5,17,33.5,56]) {
        contact("down");
        const before=sample(opener,held);
        contact("up");
        check(!opened() && !opener.hasAttribute("data-gl-menu-pressed"),"Pointer lift activated the command");
        const atLift=sample(opener,0);
        const delayed=sample(opener,wait);
        row.releaseJump=Math.max(row.releaseJump,change(before,atLift));
        activate();
        check(opened(),"No native click path");
        const atClick=bounds(opener);
        row.clickJump=Math.max(row.clickJump,change(delayed,atClick));
        row.placement=Math.max(row.placement,moved(target,bounds(panel)));
        if(reduced) check(!panel.getAnimations().length && !opener.getAnimations().length,"Animated reduced motion");
        else if(wait<40 && change(atClick,rest)>.05) row.settling++;
        if(wait>=40) check(change(atClick,rest)<.01,"A late click replayed the lift");
        check(change(sample(opener,40),rest)<.01,"Lift outlasted the pinch");
        row.taps++;
        reset();
      }
      // The modal title menu follows its launcher during contraction.
      contact("down");
      sample(opener,175);
      contact("move",-35);
      check(opened(),"Slide did not open");
      // Seek both effects before yielding. A slow frame can otherwise
      // finish the reveal and remove it before reset() rewinds it to zero.
      // Closing a completed reveal legitimately starts a return fade.
      for(const ms of [0,12,24,40]) {
        sample(opener,ms);
        sample(panel,ms);
        await nextFrame(ms===0);
        row.slideDrift=Math.max(row.slideDrift,moved(target,bounds(panel)));
      }
      contact("up",-35);
      reset();
      // A gesture can be claimed after the reveal starts, while both
      // the shrinking trigger and the expanding surface are visible.
      row.revealJump=row.revealRegrip=row.continued=row.cancelled=0;
      const exits=["cancel","lostpointercapture",kind==="commands"?"tab":"escape"];
      for (const type of ["touch","pen"]) for (const phase of exits)
        for (const ms of [0,8.5,17,33.5]) {
          contact("down",0,type);
          sample(opener,175);
          contact("move",-35,type);
          check(opened(),"No reveal to cancel");
          const before=sample(opener,ms);
          sample(panel,ms);
          const [lift]=springs(opener);
          check(reduced ? !lift && !panel.getAnimations().length : lift,"Incorrect lift before cancellation");
          const alpha=getComputedStyle(opener).opacity;
          if (phase==="tab" || phase==="escape") {
            panel.dispatchEvent(phase==="tab" ? new KeyboardEvent("keydown",{key:"Tab",bubbles:true}) :
              new Event("cancel",{cancelable:true}));
            contact("up",-35,type);
          } else contact(phase,-35,type);
          const restored=getComputedStyle(opener).opacity;
          check(!opened() && !commands && (reduced ? alpha==="0" && restored==="1" :
            Math.abs(alpha-restored)<.002),"Cancelled reveal left incorrect trigger ink or live commands");
          row.revealJump=Math.max(row.revealJump,change(before,bounds(opener)));
          if (!reduced && ms===8.5 && phase==="cancel") {
            // A short return can finish before the 40 ms contraction.
            const shell=document.querySelector(".gl-menu-return");
            shell.getAnimations()[0].finish();
            await nextFrame();
            await nextFrame();
            check(!shell.isConnected,"A finished return remained visible");
          }
          if (lift && springs(opener)[0]===lift) {
            lift.currentTime=ms+4;
            if (bounds(opener).width<before.width) row.continued++;
          }
          const mid=bounds(opener);
          contact("down",0,type);
          row.revealRegrip=Math.max(row.revealRegrip,change(mid,bounds(opener)));
          contact("move",-35,type);
          check(opened(),"Re-grip failed to reveal");
          check(change(sample(opener,40),rest)<.01,"Re-grip kept the trigger raised");
          contact("up",-35,type);
          reset();
          row.cancelled++;
        }
      if(kind==="title") {
        // Only the press scale is decorative. An ancestor transform
        // must still move the panel, even inside the contraction.
        contact("down");
        sample(opener,175);
        contact("move",-35);
        sample(opener,12);
        sample(panel,12);
        await nextFrame(true);
        const before=bounds(panel);
        root.style.transform="translate(-5px,7px)";
        await nextFrame();
        // After a stall no placement frame may be pending. Allow the
        // intersection observer to schedule one if the panel has not
        // moved yet. Never skip a misplaced intermediate position.
        if (!moved(before,bounds(panel))) await nextFrame();
        const after=bounds(panel);
        row.translation=[after.x-before.x,after.y-before.y];
        check(Math.abs(row.translation[0]+5)<.1 && Math.abs(row.translation[1]-7)<.1,
          "Popup lost its moving owner");
        root.style.transform="";
        sample(panel,0);
        contact("cancel");
        sample(opener,40);
        reset();
      }
      // The platform can claim a gesture before the hold fires. Also
      // cover a drag whose first excursion arrives on the final sample.
      row.interrupted=0;
      row.cancelJump=row.regripJump=row.recovering=0;
      for (const type of ["touch","pen"]) for(const held of [45,93,158,198])
        for(const phase of ["cancel","lostpointercapture","up"]) {
          contact("down",0,type);
          const before=sample(opener,held);
          contact(phase,phase==="up" ? 20 : 0,type);
          activate();
          check(!opened() && !commands && !opener.hasAttribute("data-gl-menu-pressed"),
            "Interrupted press was still active");
          row.cancelJump=Math.max(row.cancelJump,change(before,sample(opener,0)));
          const mid=sample(opener,17);
          if (change(mid,rest)>.05 && change(mid,before)>.05) row.recovering++;
          if (held<150) {
            check(change(sample(opener,40),rest)<.01,"Interrupted press did not settle");
          } else {
            contact("down",0,type);
            row.regripJump=Math.max(row.regripJump,change(mid,sample(opener,0)));
            check(springs(opener).length===(reduced?0:1),"Re-grip compounded a previous lift");
            window.dispatchEvent(new Event("blur"));
            check(!springs(opener).length,"Page interruption left a pressed trigger");
          }
          row.interrupted++;
        }
      // A missing click can leave a second press inside the contraction.
      contact("down");
      sample(opener,158);
      contact("up");
      const mid=sample(opener,17);
      contact("down");
      row.repress=change(mid,sample(opener,0));
      check(springs(opener).length===(reduced?0:1),"Press compounded a previous lift");
      contact("cancel");
      check(!opened() && change(sample(opener,40),rest)<.01,"Cancel left a pressed trigger");
      contact("down");
      sample(opener,158);
      contact("up");
      sample(opener,17);
    } finally {
      menu.destroy();
      check(!opener.getAnimations().length && commands===0,"Teardown leaked a lift or command");
      root.remove();
    }
  }
  return report;
}

// Route a tap through the browser's actual pointerup and compatibility
// click listeners. Seek only the pressure clock, keeping event order native.
async function routedTap(page,reduced,sibling=false) {
  await page.evaluate(async sibling=>{
    const {mountCommands}=await import("/index.mjs");
    const bar=document.body.appendChild(document.createElement("nav"));
    bar.style.cssText="position:fixed;top:90px;left:70px";
    const actions=[];
    const items=["Contours","Relief"].map(label=>({label,id:label,run:()=>actions.push(label)}));
    const menus=[{label:"Layers",groups:[{id:"map",items}]}];
    if(sibling) menus.push({label:"View",groups:[{id:"view",items:[{label:"Fit",id:"fit",run:()=>actions.push("fit")}]}]});
    const menu=mountCommands(document.body,{bar,menus});
    const [button,other]=menu.triggers;
    button.style.cssText="box-sizing:border-box;width:119px;height:51.5px";
    other?.click();
    const width=()=>button.getBoundingClientRect().width;
    const trace={};
    document.addEventListener("pointerup",e=>{
      for(const a of button.getAnimations()) {
        a.pause();
        a.currentTime=158;
      }
      trace.lift=e.isTrusted && e.pointerType==="touch" && width();
    },{capture:true,once:true});
    button.addEventListener("pointerup",()=>{
      // Keep the outgoing menu open and freeze the next trigger's
      // contraction. Its own click must not cancel that effect.
      if(other) {
        trace.before=other.getAttribute("aria-expanded");
        for(const a of button.getAnimations()) { a.pause(); a.currentTime=0; }
      }
      trace.up=width();
    },{once:true});
    button.addEventListener("click",e=>{
      trace.open=e.isTrusted && button.getAttribute("aria-expanded")==="true" && width();
      if(other) trace.after=other.getAttribute("aria-expanded");
    },{once:true});
    window.trial={trace,actions,menu,bar};
  },sibling);
  await page.getByRole("button",{name:"Layers"}).tap();
  const trace=await page.evaluate(()=>{
    const {trace,menu,actions,bar}=window.trial;
    menu.destroy();
    bar.remove();
    delete window.trial;
    return {...trace,actions};
  });
  assert.deepEqual(trace.actions,[]);
  assert(Math.abs(trace.lift-(reduced?119:134.47))<.1 && trace.open && trace.up);
  if(!baseline) assert(Math.abs(trace.up-trace.lift)<.1,"Routed touch jumped before click");
  if(sibling) {
    assert.equal(trace.before,"true");
    assert.equal(trace.after,"false");
    if(!baseline) assert(Math.abs(trace.open-trace.up)<.1,"Switching menus cancelled the new trigger's lift");
  }
  return trace;
}

for(const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    for(const width of [402,820]) for(const reduced of [false,true]) {
      const page=await browser.newPage({viewport:{width,height:width===402?874:1180},
        deviceScaleFactor:width===402?3:2,hasTouch:true,isMobile:engine!==firefox,
        reducedMotion:reduced?"reduce":"no-preference"});
      await page.route("http://localhost/**",route=>{
        const path=new URL(route.request().url()).pathname;
        if(path==="/") return route.fulfill({contentType:"text/html",body:'<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="layout.css"><link rel="stylesheet" href="editor.css"><link rel="stylesheet" href="commands.css"><body></body>'});
        return route.fulfill({path:join(folder,version,path)});
      });
      await page.goto("http://localhost/");
      const result=await page.evaluate(replay,process.argv.includes("--slow-frame"));
      const routed=await routedTap(page,reduced);
      const sibling=await routedTap(page,reduced,true);
      assert.deepEqual(await page.pageErrors(),[]);
      console.log(JSON.stringify({version,engine:engine.name(),browser:browser.version(),width,reduced,routed,sibling,...result}));
      for(const row of Object.values(result)) {
        assert.equal(row.taps,20);
        if(!baseline) {
          for(const key of ["releaseJump","clickJump","placement","repress","slideDrift","cancelJump","regripJump","revealJump","revealRegrip"])
            assert(row[key]<.1,key+" changed the visible geometry");
          assert.equal(row.cancelled,24);
          assert.equal(row.continued,reduced?0:24);
          assert.equal(row.settling,reduced?0:16);
          assert.equal(row.interrupted,24);
          assert.equal(row.recovering,reduced?0:24);
        }
      }
      await page.close();
    }
  } finally { await browser.close(); }
}
