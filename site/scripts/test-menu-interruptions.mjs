// Replay the packaged overflow menu. Explicit pointer events allow a late
// compatibility click after keyboard navigation, cancellation or reflow.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv.slice(2).find(arg=>!arg.startsWith("--")) || process.env.GLASSLOOM_WEB_PACKAGE;
assert(folder,"Pass a packaged Web directory");
const [version] = (await readdir(folder)).filter(n=>/^glassloom-[a-f0-9]{16}$/.test(n));
assert(version,"Missing Web module");
const load = process.argv.includes("--load");

async function replay() {
  const {mountToolbar} = await import("/index.mjs");
  const {motionFrame} = await import("/spring.mjs");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const results = [];
  const center = el => {
    const {x,y,width,height} = el.getBoundingClientRect();
    return {clientX:x+width/2,clientY:y+height/2};
  };
  const finish = el => el.getAnimations({subtree:true}).forEach(a=>a.finish());
  const check = (condition,message) => { if (!condition) throw Error(message); };
  function keyboard(key) {
    document.activeElement.dispatchEvent(new KeyboardEvent("keydown",{key,bubbles:true,cancelable:true}));
  }

  async function trial(name,dir,pointerType) {
    const root = document.createElement("div");
    root.dir = dir;
    root.className = "gl-toolbar";
    root.style.cssText = "position:fixed;top:32px;left:30px;width:172px";
    if (name==="zoom") {
      root.style.zoom = innerWidth>500 ? 2 : 1.25;
      root.style.top = "auto";
      root.style.bottom = "28px";
    }
    root.innerHTML = '<button data-toolbar-title>Map</button><div class="gl-control-group" aria-label="Layers">'+
      '<button>Terrain</button><button>Relief</button></div><button data-more>More</button>';
    document.body.append(root);
    const actions = [];
    for (const el of root.querySelectorAll(".gl-control-group button")) el.onclick = ()=>actions.push(el.textContent);
    const toolbar = mountToolbar(root,{titleWidth:120});
    const opener = root.querySelector("[data-more]"), dialog = root.querySelector("dialog");
    const group = () => dialog.querySelector("button[aria-haspopup=menu]");
    const send = (target,type,at=target,buttons=type==="pointerup"?0:1) => {
      target.dispatchEvent(new PointerEvent(type,{pointerType,pointerId:7,button:0,isPrimary:true,buttons,
        bubbles:true,cancelable:true,...(at.nodeType ? center(at) : at)}));
    };
    const release = (target,at=target) => {
      send(target,"pointerup",at);
      target.dispatchEvent(new MouseEvent("click",{bubbles:true,cancelable:true,detail:1}));
    };
    const clean = () => !opener.hasAttribute("data-gl-menu-pressed") && !dialog.hasAttribute("data-gl-sliding") &&
      !dialog.querySelector("[data-gl-preview]") && !dialog.style.getPropertyValue("--gl-menu-contact");
    const press = () => {
      const rest = center(opener);
      send(opener,"pointerdown");
      const lift = opener.getAnimations().find(a=>a.effect.getKeyframes().some(k=>k.scale));
      check(!!lift!==reduced,"incorrect pressure animation");
      if (lift) { lift.pause(); lift.currentTime = 175; }
      return rest;
    };
    const slide = () => {
      const at = press();
      send(opener,"pointermove",{...at,clientY:at.clientY+18});
      finish(dialog);
      check(dialog.open && group(),"missing More menu");
      send(opener,"pointermove",group());
      check(group().hasAttribute("data-gl-preview"),"missing group preview");
    };
    try {
      if (name==="queued" || name==="deadline" || name==="overdue" || name==="held") {
        // Simulate input queued behind a long task, without sleeping or
        // letting a timer race a release already in the same event queue.
        const down = new PointerEvent("pointerdown",{pointerType,pointerId:7,button:0,isPrimary:true,
          buttons:1,bubbles:true,cancelable:true,...center(opener)});
        const age = name==="queued" ? 100 : name==="deadline" ? 160 : 260;
        const timeout = window.setTimeout;
        let wait;
        try {
          performance.now = ()=>down.timeStamp+age;
          window.setTimeout = (fn,ms,...args)=>{
            wait = ms;
            return timeout(fn,ms,...args);
          };
          opener.dispatchEvent(down);
        } finally {
          delete performance.now;
          window.setTimeout = timeout;
        }
        check(!dialog.open && wait===(age===100 ? 100 : undefined),"hold restarted or opened synchronously");
        const lift = opener.getAnimations().find(a=>a.effect.getKeyframes().some(k=>k.scale));
        check(reduced ? !lift : Math.abs(lift?.currentTime-Math.min(200,age))<1,"pressure restarted");
        if (name==="deadline") {
          try {
            performance.now = ()=>down.timeStamp+199;
            await new Promise(requestAnimationFrame);
            check(!dialog.open,"opened before hold deadline");
            performance.now = ()=>down.timeStamp+200;
            await new Promise(requestAnimationFrame);
            check(dialog.open && group(),"missed hold deadline");
          } finally { delete performance.now; }
        } else if (name==="held") {
          await new Promise(requestAnimationFrame);
          check(dialog.open && group(),"overdue hold did not reveal the menu");
        } else if (name==="overdue") send(opener,"pointercancel");
        release(opener);
        check(dialog.open===(name!=="overdue") && clean() && !actions.length,"queued contact leaked");
        return;
      }
      if (name==="drill") {
        const at=press();
        send(opener,"pointermove",{...at,clientY:at.clientY+18});
        const reveal=dialog.getAnimations().find(a=>a.effect.getKeyframes()[0].clipPath);
        if (reveal) { reveal.pause(); reveal.currentTime=190; }
        send(opener,"pointermove",group());
        release(opener,group());
        const back=dialog.querySelector("[data-back]"), menu=back?.parentElement;
        check(back && clean(),"missed early submenu selection");
        const [branch]=menu.getAnimations();
        if (branch) { branch.pause(); branch.currentTime=65; }
        const painted=()=>[getComputedStyle(menu).translate,getComputedStyle(menu).opacity].join();
        const before=painted();
        back.click();
        check(group() && !actions.length,"lost parent on early Back");
        if (reduced) check(!dialog.getAnimations({subtree:true}).length,"animated reduced branch");
        else {
          check(reveal?.currentTime===190 && getComputedStyle(dialog).clipPath!=="none","branch jumped to open");
          check(branch && painted()===before,"Back restarted branch travel");
        }
        return;
      }
      if (name==="relocate") {
        const at=press();
        send(opener,"pointermove",{...at,clientY:at.clientY+18});
        release(opener,{clientX:2,clientY:2});
        check(dialog.open && group() && clean(),"missed release outside the rows");
        const reveal=dialog.getAnimations().find(a=>a.effect.getKeyframes()[0].clipPath);
        if (reveal) { reveal.pause(); reveal.currentTime=75; }
        const mask=reveal?.effect.getKeyframes()[0].clipPath;
        root.style.top=innerHeight-56+"px";
        window.dispatchEvent(new Event("scroll"));
        await new Promise(requestAnimationFrame);
        const box=dialog.getBoundingClientRect();
        check(dialog.dataset.side==="top","did not flip above the moved opener");
        if (!reduced) check(reveal?.currentTime===75 && mask!==reveal.effect.getKeyframes()[0].clipPath,
          "menu reveal lost its new anchor or clock");
        dialog.dispatchEvent(new Event("cancel",{cancelable:true}));
        const shell=root.querySelector(".gl-menu-return");
        check(!dialog.open && !actions.length && !!shell!==reduced,"missing return after reposition");
        if (shell) check(Math.abs(shell.getBoundingClientRect().top-box.top)<1,"return jumped to old position");
        return;
      }
      if (name==="shift") {
        const at = press();
        root.style.left = "33px";
        release(opener,at);
        check(!dialog.open && clean(),"moved opener accepted a stale tap");
        return;
      }
      const trigger = name==="zoom" && opener.getBoundingClientRect();
      slide();
      if (name==="zoom") {
        const box = dialog.getBoundingClientRect();
        check(box.top>=0 && box.left>=0 && box.right<=innerWidth &&
          Math.min(Math.abs(box.bottom-trigger.bottom),Math.abs(box.top-trigger.top))<1,"zoomed menu missed its anchor");
      }
      if (name==="branch") {
        const prior = center(group());
        group().focus();
        keyboard(dir==="rtl" ? "ArrowLeft" : "ArrowRight");
        await Promise.resolve(); // Drain observers watching the old command list.
        release(opener,prior);
        check(dialog.open && clean() && document.activeElement.textContent==="Terrain",
          "held trigger dismissed the keyboard branch");
        // Reverse before the first branch animation completes.
        keyboard(dir==="rtl" ? "ArrowRight" : "ArrowLeft");
        check(document.activeElement===group() && !actions.length,"lost parent on immediate return");
        return;
      }
      if (name==="resize") {
        root.style.width = "380px";
        toolbar.refresh({live:true});
        check(!dialog.open && opener.hidden && clean(),"reflow kept trigger pressure");
        root.style.width = "172px";
        toolbar.refresh({live:true});
        opener.click();
        release(opener);
        check(dialog.open && group() && clean() && !actions.length,"old lift affected reopened menu");
        return;
      }
      if (name==="cancel" || name==="barrel") {
        if (name==="cancel") send(opener,"pointercancel");
        else send(opener,"pointermove",group(),3);
        release(opener);
        check(!dialog.open && clean() && !actions.length,"cancelled press survived");
        // Re-grip the same trigger during the return animation.
        slide();
        send(opener,"lostpointercapture");
        release(opener);
        check(!dialog.open && clean() && !actions.length,"lost capture during return");
        return;
      }
      release(opener,group());
      if (name==="zoom") await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
      finish(dialog);
      const [back,first,last] = dialog.querySelectorAll("button");
      check(back.hasAttribute("data-back") && dialog.open && !actions.length,"group release missed submenu");
      send(first,"pointerdown");
      if (name==="missing-up") {
        // A WebKit drag can lose its release. Reusing that pointer ID
        // cannot commit the abandoned command or consume the next lift.
        send(last,"pointerdown");
        check(dialog.open && !actions.length,"new down committed an abandoned command");
        release(last);
        check(!dialog.open && clean() && actions.join()==="Relief","lost fresh tap after missing up");
        return;
      }
      if (name==="keyboard") {
        first.focus();
        keyboard("ArrowDown");
        check(document.activeElement===last,"failed to move keyboard focus");
      } else if (name==="mirror") {
        root.dir = dir==="rtl" ? "ltr" : "rtl";
      } else if (name==="shared-frame") {
        // A video-backed surface can have its paint queued before this drag.
        // Its sample must include the new highlight, even after a long task.
        const batch = motionFrame(window);
        send(first,"pointermove",last);
        const gliding = () => dialog.hasAttribute("data-gl-glide");
        check(gliding()!==reduced,"incorrect initial row motion");
        const offset = () => Math.abs(parseFloat(dialog.style.getPropertyValue("--gl-menu-shift")));
        const start = offset(), now = performance.now();
        batch.sample(now+60);
        if (!reduced) check(offset()<start && offset()>0,"glass painted before its row highlight");
        motionFrame(window).sample(now+520);
        check(!gliding() && last.hasAttribute("data-gl-preview"),"stalled highlight missed shared paint");
      } else if (name==="late-slide") {
        const delayed = performance.now()+520;
        try {
          performance.now = ()=>delayed;
          send(first,"pointermove",last);
          check(last.hasAttribute("data-gl-preview") && !dialog.hasAttribute("data-gl-glide"),
            "a stalled frame replayed a settled highlight");
        } finally { delete performance.now; }
      } else if (name==="reverse" || name==="zoom") {
        for (const button of [last,first,last]) {
          send(first,"pointermove",button);
          check(button.hasAttribute("data-gl-preview"),"wrong direction-change preview");
          if (name==="zoom") {
            const [x,y] = dialog.style.getPropertyValue("--gl-menu-contact").match(/[.\d]+/g).map(Number);
            const box = dialog.getBoundingClientRect(), z = Number(root.style.zoom);
            check(Math.abs(x-(center(button).clientX-box.left)/z)<1 &&
              Math.abs(y-(center(button).clientY-box.top)/z)<1,"contact light missed row");
          }
        }
      }
      const slid = name==="shared-frame" || name==="zoom" || name==="reverse" || name==="late-slide";
      release(first,slid ? last : first);
      if (!slid) {
        check(dialog.open && clean() && !actions.length,"old press invoked a command after handoff");
        send(last,"pointerdown");
        release(last);
      }
      check(!dialog.open && clean() && actions.join()==="Relief","fresh release did not deliver exactly once");
    } finally {
      toolbar.destroy();
      root.remove();
    }
  }
  for (const dir of ["ltr","rtl"]) for (const pointer of ["pen","touch"]) {
    for (const name of ["branch","drill","keyboard","mirror","shift","resize","relocate","reverse","cancel","barrel",
      "queued","deadline","overdue","held","shared-frame","late-slide","zoom","missing-up"]) {
      if (name==="barrel" && pointer!=="pen") continue;
      const row = {name,dir,pointer};
      try { await trial(name,dir,pointer); }
      catch (error) { row.error = error.message; }
      results.push(row);
    }
  }
  return results;
}

// A real touch can deliver its compatibility mouse events to a different
// button than pointerup. Synthetic clicks on the opener miss that handoff.
async function trusted(page,reduced) {
  await page.evaluate(async()=>{
    const {mountCommands} = await import("/index.mjs");
    const bar = document.body.appendChild(document.createElement("nav"));
    bar.style.cssText = "position:fixed;top:48px;left:48px";
    const actions = [];
    const items = ["Contours","Relief","Terrain"].map(label=>({label,id:label,run:()=>actions.push(label)}));
    const menu = mountCommands(document.body,{bar,menus:[{label:"Layers",groups:[{id:"base",items}]}]});
    menu.triggers[0].style.cssText = "width:119px;height:50px";
    window.study = {menu,bar,actions};
  });
  const session = await page.context().newCDPSession(page);
  const send = (type,...touchPoints)=>session.send("Input.dispatchTouchEvent",{type,touchPoints});
  const point = async el=>{
    const {x,y,width,height} = await el.boundingBox();
    return {x:x+width/2,y:y+height/2};
  };
  const opener = page.getByRole("button",{name:"Layers"}), panel = page.getByRole("menu");
  const terrain = page.getByRole("menuitem",{name:"Terrain"});
  const check = async(focus,...actions)=>{
    const actual = await page.evaluate(()=>({
      focus:document.activeElement.getAttribute("aria-label") || document.activeElement.textContent,
      open:study.menu.triggers[0].getAttribute("aria-expanded")==="true",actions:study.actions.splice(0),
    }));
    assert.deepEqual(actual,{focus,open:!actions.length,actions});
  };
  try {
    await opener.focus();
    const origin = await point(opener);
    if (load) {
      await session.send("Emulation.setCPUThrottlingRate",{rate:4});
      // Time the real holds from contact to DOM expansion, including
      // a capture-phase stall. Do not count the two ordinary taps below.
      await opener.evaluate(button=>{
        const stalls = [0,100,260,160];
        study.holds = [];
        const capture = event=>{
          if (event.target!==button || !event.isTrusted) return;
          const stall = stalls.shift();
          if (!stalls.length) window.removeEventListener("pointerdown",capture,true);
          const end = performance.now()+stall;
          while (performance.now()<end) {}
          const observer = new MutationObserver(()=>{
            if (button.getAttribute("aria-expanded")!=="true") return;
            observer.disconnect();
            study.holds.push({stall,elapsed:Math.round(performance.now()-event.timeStamp)});
          });
          observer.observe(button,{attributeFilter:["aria-expanded"]});
        };
        window.addEventListener("pointerdown",capture,true);
      });
    }
    // Pause on the opening task, before a busy runner could miss the fade.
    if (!reduced) await opener.evaluate(button=>{
      const observer = new MutationObserver(()=>{
        observer.disconnect();
        const popup = document.getElementById(button.getAttribute("aria-controls"));
        const animation = popup.getAnimations().find(a=>a.effect.target===popup);
        animation.pause();
        animation.currentTime = 40;
      });
      observer.observe(button,{attributeFilter:["aria-expanded"]});
    });
    await send("touchStart",origin);
    await panel.waitFor();
    if (!reduced) assert.equal(await panel.evaluate(el=>el.getAnimations()[0].currentTime),40);
    await send("touchEnd");
    await check("Layers");
    await panel.evaluate(el=>el.getAnimations().forEach(a=>a.finish()));

    // Keyboard focus moves to the first row while a finger holds the last.
    await send("touchStart",await point(terrain));
    await page.keyboard.press("ArrowDown");
    await send("touchEnd");
    await check("Contours");
    await page.keyboard.down("Enter");
    await page.keyboard.down("Enter");
    await page.keyboard.up("Enter");
    await check("Layers","Contours");

    // Re-grip during return, then switch to keyboard on the held opener.
    await send("touchStart",origin);
    await panel.waitFor();
    await page.keyboard.press("End");
    await send("touchEnd");
    await check("Terrain");
    await page.keyboard.press("Escape");

    // A new drag and two fresh native taps each deliver exactly once.
    await send("touchStart",origin);
    await panel.waitFor();
    await send("touchMove",await point(terrain));
    await panel.locator("[data-gl-preview]").waitFor();
    await send("touchEnd");
    await check("Layers","Terrain");
    if (load) {
      await send("touchStart",origin);
      await panel.waitFor();
      await send("touchEnd");
      await check("Layers");
      await page.keyboard.press("Escape");
    }
    await opener.tap();
    await panel.evaluate(el=>el.getAnimations().forEach(a=>a.finish()));
    await page.getByRole("menuitem",{name:"Relief"}).tap();
    await check("Layers","Relief");
    if (load) {
      const holds = await page.evaluate(()=>study.holds);
      assert.deepEqual(holds.map(h=>h.stall),[0,100,260,160]);
      console.log(version,"hold ms",page.viewportSize().width,reduced,JSON.stringify(holds));
    }
  } finally {
    await session.detach();
    await page.evaluate(()=>{study.menu.destroy();study.bar.remove();delete window.study;});
  }
}

async function run(engine) {
  const browser = await engine.launch();
  const rows = [];
  try {
    for (const viewport of [{width:402,height:874},{width:820,height:1180}]) {
      const page = await browser.newPage({viewport,hasTouch:true,isMobile:engine===chromium});
      await page.route("http://localhost/**",route=>{
        const path = new URL(route.request().url()).pathname;
        if (path==="/") return route.fulfill({contentType:"text/html",
          body:'<!DOCTYPE html><meta name="viewport" content="width=device-width,initial-scale=1">'+
            '<link rel="stylesheet" href="layout.css"><link rel="stylesheet" href="commands.css"><body></body>'});
        return route.fulfill({path:join(folder,version,path)});
      });
      await page.goto("http://localhost/");
      for (const reducedMotion of ["no-preference","reduce"]) {
        await page.emulateMedia({reducedMotion});
        for (const result of await page.evaluate(replay)) rows.push({width:viewport.width,reducedMotion,...result});
        if (engine===chromium && (load || !process.argv.includes("--baseline"))) {
          await trusted(page,reducedMotion==="reduce");
          console.log(version,"trusted touch",viewport.width,reducedMotion,"passed");
        }
      }
      assert.deepEqual(await page.pageErrors(),[]);
      await page.close();
    }
    const failures = rows.filter(r=>r.error);
    const counts = {};
    for (const row of failures) counts[row.name] = (counts[row.name] ?? 0) + 1;
    console.log(version,engine.name(),browser.version(),rows.length-failures.length+"/"+rows.length,"failure counts",counts);
    if (failures.length && !process.argv.includes("--baseline")) throw Error(JSON.stringify(failures.slice(0,4)));
  } finally { await browser.close(); }
}
for (const engine of [chromium,firefox,webkit]) await run(engine);
