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
  document.body.dir = rtl ? "rtl" : "ltr";
  const bar = document.querySelector("nav"), editor = document.querySelector("input");
  bar.style.cssText = "position:fixed;display:flex;gap:6px;inset-inline-start:12px;" +
    (bottom?"bottom":"top")+":84px";
  if (mode==="resize") bar.className = "responsive";
  const count = mode==="scroll" ? 36 : 1;
  const actions = [], touches = [];
  const labels = ["Edit","View"];
  const menu = mountCommands(document.body,{
    bar,context:()=>({element:editor}),
    ...(mode==="native" ? {} : {touchPlacement:"avoid-overlap"}),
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
        if (!matchMedia("(prefers-reduced-motion: reduce)").matches)
          check(buttons[index].hasAttribute("data-gl-menu-covered"),"uncovered at rest");
      }
      if (mode==="native") {
        check(at(other)===panel.firstElementChild,"native overlap");
        return;
      }
      check(visible(other) && [[0,0],[-21,-21],[21,-21],[-21,21],[21,21]].every(
        ([x,y])=>at(other,x,y)===other),"covered target");
      if (at(buttons[index])===buttons[index]) check(visible(buttons[index]),"invisible opener");
      if (mode==="scroll") check(panel.scrollHeight>panel.clientHeight && box.height>=44,"scroll range");
    },
    row() {
      panel.scrollTop = panel.scrollHeight;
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
      buttons[first].focus();
    },
    keyboard(index) {
      check(expanded(index) && !panel.hasAttribute("data-touch") &&
        document.activeElement===panel.firstElementChild,"keyboard focus");
      if (mode==="scroll") check(panel.offsetHeight>=innerHeight-13,"stale height cap");
    },
    cleanup() {
      document.removeEventListener("pointerdown",observe,true);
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
    if (mode==="resize") {
      await page.evaluate(()=>trial.inspect(0,false));
      await resize(402,874);
      await page.evaluate(()=>trial.inspect(0,false));
      await resize(820,1180);
      await page.evaluate(()=>trial.inspect(0,false));
      await resize(402,874);
    }
    await page.evaluate(([i,mid])=>trial.inspect(i,mid),[first,mode==="mid"]);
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
      for (const mode of ["forward","reverse","scroll","native",...(reduced?[]:["mid"]),...(width===820?["resize"]:[])]) {
        passes[mode]=0;
        for (const bottom of [false,true]) for (const rtl of [false,true]) {
          try {
            await run(page,{bottom,rtl,mode});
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
