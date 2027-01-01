// Replay actual touch targets. A selector-driven tap can wait for the menu
// to move and miss the outgoing command that occupied the intended point.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv[2];
assert(folder,"Pass the extracted Web package or the output folder of ports/web/build.mjs");
const [version] = (await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert(version,"Missing Web package");
const baseline = process.argv.includes("--baseline");

async function mount({bottom,rtl,mode}) {
  const {mountCommands} = await import("/commands.mjs");
  document.body.innerHTML = '<nav></nav><input readonly>';
  if (mode==="zoom") document.body.style.zoom = innerWidth>500 ? 2 : 1.25;
  document.body.dir = rtl ? "rtl" : "ltr";
  const bar = document.querySelector("nav"), editor = document.querySelector("input");
  bar.style.cssText = "position:fixed;display:flex;gap:6px;inset-inline-start:12px;" +
    (bottom?"bottom":"top")+":84px";
  if (mode==="resize") bar.className = "responsive";
  if (mode==="follow") {
    bar.style.position="absolute";
    document.body.style.minHeight="150vh";
  }
  const count = mode==="scroll" || mode==="viewport" ? 36 : 1;
  const originalView = Object.getOwnPropertyDescriptor(window,"visualViewport");
  if (mode==="viewport") {
    Object.defineProperty(window,"visualViewport",{value:new EventTarget(),configurable:true});
    Object.defineProperty(navigator,"virtualKeyboard",{value:new EventTarget(),configurable:true});
  }
  const actions = [], touches = [];
  const labels = ["Edit","View"];
  const menu = mountCommands(document.body,{
    bar,context:()=>({element:editor}),
    ...(["native","follow"].includes(mode) ? {} : {touchPlacement:"avoid-overlap"}),
    menus:labels.map(label=>({label,groups:[{id:"actions",items:Array.from({length:count},(_,i)=>({
      label:"Apply "+label+(i?" "+i:""),id:label+i,run:()=>actions.push(label+i),
    }))}]})),
  });
  const panel = document.querySelector('[role="menu"]'), buttons = menu.triggers;
  const center = node=>{
    const b = node.getBoundingClientRect();
    return [b.left+b.width/2,b.top+b.height/2];
  };
  const at = (node,dx=0,dy=0)=>{
    const [x,y] = center(node);
    return document.elementFromPoint(x+dx,y+dy)?.closest("button");
  };
  const visible = button=>!button.hasAttribute("data-gl-menu-covered") &&
    Number(getComputedStyle(button).opacity)>.99;
  const check = (value,name)=>{ if (!value) throw Error(name); };
  const reflow = async ready=>{
    for (let i=0;i<6 && !ready();i++) await new Promise(requestAnimationFrame);
    return ready();
  };
  const observe = event=>{
    if (event.isTrusted && event.pointerType==="touch") touches.push(event.target.closest("button")?.textContent);
  };
  document.addEventListener("pointerdown",observe,true);
  const finish = ()=>document.getAnimations().forEach(a=>a.finish());
  const expanded = index=>panel.matches(":popover-open") && panel.ariaLabel===labels[index] &&
    buttons.every((b,i)=>b.ariaExpanded===String(i===index));
  const closed = ()=>!panel.matches(":popover-open") && buttons.every(b=>b.ariaExpanded==="false") &&
    document.activeElement===editor;
  window.trial = {
    point:index=>center(buttons[index]),
    inspect(index,mid) {
      check(expanded(index) && panel.hasAttribute("data-touch") && document.activeElement===panel,"open");
      if (mid) {
        const [animation] = panel.getAnimations();
        check(animation,"missing reveal");
        animation.pause();
        animation.currentTime=130;
      } else finish();
      const other = buttons[1-index];
      const box = panel.getBoundingClientRect();
      check(box.left>=5 && box.top>=5 && box.right<=innerWidth-5 && box.bottom<=innerHeight-5,"bounds");
      if (mode==="resize" && innerWidth===820) {
        check(at(buttons[index])===panel.firstElementChild,"failed to reattach");
        check(buttons[index].hasAttribute("data-gl-menu-covered"),"uncovered at rest");
      }
      if (mode==="follow") return;
      if (mode==="native") {
        if (mid) return;
        check(at(other)===panel.firstElementChild,"native overlap");
        check(getComputedStyle(buttons[index]).opacity==="0","trigger showing through menu");
        return;
      }
      check(visible(other) && [[0,0],[-21,-21],[21,-21],[-21,21],[21,21]].every(
        ([x,y])=>at(other,x,y)===other),"covered target");
      if (at(buttons[index])===buttons[index]) check(visible(buttons[index]),"invisible opener");
      if (count>1) check(panel.scrollHeight>panel.clientHeight && box.height>=44,"scroll range");
    },
    revealing() {
      const clip=getComputedStyle(panel).clipPath;
      check(panel.getAnimations()[0]?.currentTime===130 && clip!=="none","reflow skipped reveal");
      return clip;
    },
    async follow() {
      // A scrolling opener must carry the revealing surface with it.
      // Dismiss halfway and verify the return begins at the new bounds.
      const before=panel.getBoundingClientRect();
      const clip=this.revealing();
      scrollTo(0,32);
      await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
      check(before.top-panel.getBoundingClientRect().top===32,"panel lost opener");
      check(this.revealing()===clip,"scroll changed reveal");
      // A banner shifts the bar without a scroll or viewport resize.
      // Preserve the opening and closing outlines across both shifts.
      const dx=rtl?-28:28;
      bar.style.translate=dx+"px";
      check(await reflow(()=>panel.getBoundingClientRect().left===before.left+dx),"reflow lost opener");
      const box=panel.getBoundingClientRect();
      check(this.revealing()===clip,"reflow changed reveal");
      menu.close();
      const shell=document.querySelector(".gl-menu-return");
      check(shell && closed() && !actions.length,"scroll skipped return");
      const [animation]=shell.getAnimations();
      animation.pause();
      animation.currentTime=0;
      check(shell.getBoundingClientRect().top===box.top &&
        getComputedStyle(shell).clipPath===clip,"jump during return");
      // A fling can keep moving the bar after dismissal. A re-grip
      // should pick up the same outline at the new position.
      const opener=buttons[0];
      for (const a of [animation,...opener.getAnimations()]) {
        a.pause();
        a.currentTime=120;
      }
      const returning=getComputedStyle(shell).clipPath;
      scrollTo(0,64);
      await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
      check(shell.isConnected && shell.getBoundingClientRect().top===box.top-32 &&
        animation.currentTime===120 && getComputedStyle(shell).clipPath===returning,"return lost opener");
      bar.style.translate="";
      check(await reflow(()=>shell.getBoundingClientRect().left===before.left) &&
        animation.currentTime===120 && getComputedStyle(shell).clipPath===returning,"reflow lost return");
      opener.dispatchEvent(new PointerEvent("pointerdown",{pointerType:"touch",isPrimary:true}));
      opener.dispatchEvent(new MouseEvent("click",{bubbles:true,detail:1}));
      const outline=clip=>clip.match(/-?[\d.]+(?=px)/g)?.map(Number);
      const resumed=outline(getComputedStyle(panel).clipPath), expected=outline(returning);
      check(!shell.isConnected && expanded(0) && expected.length===resumed?.length &&
        expected.every((v,i)=>Math.abs(v-resumed[i])<.01),
        "scroll restarted reveal on re-grip");
    },
    async collapse() {
      bar.className="";
      check(await reflow(()=>visible(buttons[0]) && at(buttons[1])===buttons[1]),"reflow covered sibling");
      bar.className="responsive";
      check(await reflow(()=>buttons[0].hasAttribute("data-gl-menu-covered")),"reflow left opener exposed");
    },
    async enlarge() {
      const font=document.documentElement.style;
      const label=panel.firstElementChild.firstChild, original=label.data;
      const before=panel.getBoundingClientRect();
      try {
        font.fontSize="200%";
        label.data="Apply edits to all selected pages and export a high-resolution document";
        check(await reflow(()=>{
          const box=panel.getBoundingClientRect();
          return box.height>before.height && box.right<=innerWidth-5 && box.bottom<=innerHeight-5;
        }),"text resizing clipped commands");
      } finally {
        font.fontSize="";
        label.data=original;
      }
      check(await reflow(()=>{
        const box=panel.getBoundingClientRect();
        return box.left===before.left && box.top===before.top;
      }),"text resizing lost opener");
    },
    async row() {
      if (mode==="viewport") {
        // Simulate zoom, a pan, then a keyboard overlay while the same
        // long menu is open. The browser still lays out and scrolls it.
        const view=window.visualViewport, keys=navigator.virtualKeyboard;
        const inside=height=>{
          const b=panel.getBoundingClientRect();
          return b.left>=view.offsetLeft+5 && b.right<=view.offsetLeft+view.width-5 &&
            b.top>=view.offsetTop+5 && b.bottom<=view.offsetTop+height-5;
        };
        Object.assign(view,{width:190,height:320,offsetLeft:32,offsetTop:24});
        view.dispatchEvent(new Event("resize"));
        check(inside(320),"zoom clipped menu");
        Object.assign(view,{offsetLeft:92,offsetTop:144});
        view.dispatchEvent(new Event("scroll"));
        check(inside(320),"pan clipped menu");
        keys.boundingRect=new DOMRect(0,344,innerWidth,120);
        keys.dispatchEvent(new Event("geometrychange"));
        check(inside(200),"keyboard clipped menu");
      }
      panel.scrollTop = panel.scrollHeight;
      if (mode==="scroll" && panel.offsetHeight<innerHeight-12) {
        // Moving the bar away gives the scrolled panel more room.
        // Measuring its uncapped height must not scroll the last row out.
        const height=panel.offsetHeight;
        bar.style.translate=bottom?"0 18px":"0 -18px";
        check(await reflow(()=>panel.offsetHeight===height+18),"reflow lost panel height");
      }
      const row = panel.lastElementChild;
      check(at(row)===row,"last row");
      return center(row);
    },
    done(first,last) {
      const native = mode==="native";
      const expected = [labels[first],...(native?[]:[labels[last]]),
        "Apply "+labels[last]+(count===1?"":" "+(count-1))];
      check(touches.join()===expected.join(),"touch delivery");
      check(actions.join()===labels[last]+(count-1) && closed(),"callback or focus");
      const shell = document.querySelector(".gl-menu-return");
      if (shell) {
        check(getComputedStyle(shell).pointerEvents==="none","interactive return");
        const p = shell.getBoundingClientRect(), b = buttons[last].getBoundingClientRect();
        if (p.bottom<=b.top || p.top>=b.bottom) check(visible(buttons[last]),"return fade");
      }
      finish();
      check(buttons.every(visible),"stale fade");
      if (mode==="viewport") {
        Object.assign(window.visualViewport,{width:innerWidth,height:innerHeight,offsetLeft:0,offsetTop:0});
        navigator.virtualKeyboard.boundingRect=new DOMRect();
      }
      buttons[first].focus();
    },
    keyboard(index) {
      check(expanded(index) && !panel.hasAttribute("data-touch") &&
        document.activeElement===panel.firstElementChild,"keyboard focus");
      if (count>1) check(panel.offsetHeight>=innerHeight-13,"stale height cap");
      if (mode==="viewport") {
        const row=panel.children[12], keys=navigator.virtualKeyboard;
        row.focus();
        keys.boundingRect=new DOMRect(0,300,innerWidth,innerHeight-300);
        keys.dispatchEvent(new Event("geometrychange"));
        const rect=row.getBoundingClientRect();
        check(document.activeElement===row && rect.top>=6 && rect.bottom<=294,"keyboard hid focus");
      }
    },
    cleanup() {
      if (mode==="viewport") {
        Object.defineProperty(window,"visualViewport",originalView);
        delete navigator.virtualKeyboard;
      }
      if (mode==="follow") {
        scrollTo(0,0);
        document.body.style.minHeight="";
      }
      document.removeEventListener("pointerdown",observe,true);
      if (mode==="zoom") document.body.style.zoom="";
      menu.destroy();
      delete window.trial;
    },
    result:()=>closed() && actions.length===1 && !document.querySelector(".gl-menu-return"),
  };
  editor.focus();
}

async function run(page,params) {
  const {mode} = params, first = mode==="reverse"?1:0, last = mode==="native"?first:1-first;
  const tap = async index=>page.touchscreen.tap(...await page.evaluate(i=>trial.point(i),index));
  const resize = async (width,height)=>{
    await page.setViewportSize({width,height});
    await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done()))));
  };
  await page.evaluate(mount,params);
  try {
    await tap(first);
    if (mode==="native" && !params.reduced) {
      // Settle a partial reveal, then resume normal motion. Neither
      // preference change should bring the opener back through the glass.
      await page.evaluate(()=>trial.inspect(0,true));
      await page.emulateMedia({reducedMotion:"reduce"});
      await page.waitForFunction(()=>!document.querySelector('[role=menu]').getAnimations().length &&
        !document.querySelector("nav button").getAnimations().length,null,{timeout:2000});
      await page.evaluate(()=>trial.inspect(0,false));
      await page.emulateMedia({reducedMotion:"no-preference"});
    }
    if (mode==="follow") {
      await page.evaluate(()=>trial.inspect(0,true));
      return await page.evaluate(()=>trial.follow());
    }
    if (mode==="resize") {
      await page.evaluate(mid=>trial.inspect(0,mid),!params.reduced);
      await page.evaluate(()=>trial.collapse());
      await resize(402,874);
      if (!params.reduced) await page.evaluate(()=>trial.revealing());
      await page.evaluate(()=>trial.inspect(0,false));
      await resize(820,1180);
      await page.evaluate(()=>trial.inspect(0,false));
      await resize(402,874);
    }
    await page.evaluate(([i,mid])=>trial.inspect(i,mid),[first,mode==="mid"]);
    if (mode==="native") await page.evaluate(()=>trial.enlarge());
    await tap(1-first);
    if (mode!=="native") {
      await page.evaluate(i=>trial.inspect(i,false),last);
      await page.touchscreen.tap(...await page.evaluate(()=>trial.row()));
    }
    await page.evaluate(([a,b])=>trial.done(a,b),[first,last]);
    await page.keyboard.press("ArrowDown");
    await page.evaluate(i=>trial.keyboard(i),first);
    await page.keyboard.press("Escape");
    assert(await page.evaluate(()=>trial.result()),"dismissal");
  } finally {
    await page.evaluate(()=>trial.cleanup());
    if (mode==="resize") await resize(820,1180);
  }
}

let failed=0;
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    for (const width of [402,820]) for (const reduced of [false,true]) {
      const page = await browser.newPage({viewport:{width,height:width===402?874:1180},
        deviceScaleFactor:width===402?3:2,hasTouch:true,isMobile:engine!==firefox,
        reducedMotion:reduced?"reduce":"no-preference"});
      await page.route("http://localhost/**",route=>{
        const path = new URL(route.request().url()).pathname;
        if(path==="/") return route.fulfill({contentType:"text/html",body:`<!doctype html>
          <meta name="viewport" content="width=device-width,initial-scale=1">
          <link rel="stylesheet" href="commands.css">
          <style>nav button { width:138px; height:46px }
          @media (min-width:600px) { .responsive { gap:300px !important } }</style><body>`});
        return route.fulfill({path:join(folder,version,path)});
      });
      await page.goto("http://localhost/");
      const errors={}, passes={};
      for (const mode of ["forward","reverse","zoom","scroll","viewport","native",...(reduced?[]:["mid","follow"]),...(width===820?["resize"]:[])]) {
        passes[mode]=0;
        for (const bottom of [false,true]) for (const rtl of [false,true]) {
          try {
            await run(page,{bottom,rtl,mode,reduced});
            passes[mode]++;
          } catch(error) {
            failed++;
            const id = [mode,bottom?"bottom":"top",rtl?"rtl":"ltr"].join("/");
            const message = error.message.split("\n")[0].replace(/^page\.evaluate: (Error: )?/,"");
            (errors[message]??=[]).push(id);
          }
        }
      }
      assert.deepEqual(await page.pageErrors(),[]);
      console.log(JSON.stringify({version,engine:engine.name(),browser:browser.version(),width,reduced,passes,errors}));
      await page.close();
    }
  } finally { await browser.close(); }
}
if (!baseline) assert.equal(failed,0,"Failed menu pair trials");
