// Run from the repository root, optionally pointing GLASSLOOM_WEB_PACKAGE at an extracted ZIP.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const baseline=process.argv.includes("--baseline");
const path=process.env.GLASSLOOM_WEB_PACKAGE;
let folder=path ? resolve(path) : fileURLToPath(new URL("../../ports/web/",import.meta.url));
const files=await readdir(folder);
if (!files.includes("commands.mjs")) {
  const versions=files.filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
  assert.equal(versions.length,1,"Expected a single Web module");
  folder=join(folder,versions[0]);
}

async function setup(mode) {
  const {mountCommands}=await import("/commands.mjs");
  const host=document.querySelector("article");
  let scope=mode==="light" || mode==="slotted" ? host : host.attachShadow({mode:mode==="nested"?"closed":mode});
  let sibling;
  if (mode==="nested") {
    sibling=scope.appendChild(document.createElement("input"));
    scope=scope.appendChild(document.createElement("div")).attachShadow({mode:"open"});
  }
  scope.innerHTML='<link rel="stylesheet" href="/commands.css"><section><nav></nav><input id="editor"></section>';
  await new Promise(resolve=>scope.querySelector("link").onload=resolve);
  const root=scope.querySelector("section"),bar=root.querySelector("nav"),editor=root.querySelector("#editor");
  // Light DOM with a scrolling wrapper in the host's shadow tree.
  let pane=root;
  if (mode==="slotted") {
    pane=host.attachShadow({mode:"open"}).appendChild(document.createElement("div"));
    pane.appendChild(document.createElement("slot"));
  }
  const commands=[];
  const items=["Coast","Lake","River"].map(label=>({id:label,label,run:()=>commands.push(label)}));
  // A custom element can mount its children before it joins the document.
  if (mode==="nested") host.remove();
  const menu=mountCommands(root,{bar,menus:[{label:"Places",groups:[{id:"maps",items}]}]});
  if (mode==="nested") {
    document.body.prepend(host);
    // Reconnecting the host can cause the shadow stylesheet to reload.
    const link=scope.querySelector("link");
    if (!link.sheet) await new Promise(resolve=>link.onload=resolve);
  }
  const panel=root.querySelector('[role="menu"]'),[button]=menu.triggers;
  button.style.cssText="height:48px;width:100px";
  const center=node=>{
    const {left,top,width,height}=node.getBoundingClientRect();
    return [left+width/2,top+height/2];
  };
  const click=(row,stamp)=>{
    const e=new MouseEvent("click",{bubbles:true,cancelable:true,detail:1});
    if (stamp!=null) Object.defineProperty(e,"timeStamp",{value:stamp});
    return row.dispatchEvent(e);
  };
  const press=(row,id,pointerType="touch")=>{
    const [clientX,clientY]=center(row);
    return (type,ms=0)=>{
      const event=new PointerEvent(type,{pointerType,pointerId:id,isPrimary:true,
        clientX,clientY,buttons:type==="pointerdown" || type==="pointermove"?1:0,bubbles:true,composed:true,cancelable:true});
      Object.defineProperty(event,"timeStamp",{value:id*100+ms});
      (row.isConnected?row:button).dispatchEvent(event);
    };
  };
  window.test={
    open:()=>panel.matches(":popover-open"),
    triggerStyle() {
      const style=getComputedStyle(button);
      return [style.userSelect || style.webkitUserSelect,style.touchAction];
    },
    state:()=>{
      const focus=root.getRootNode().activeElement;
      return {open:window.test.open(),commands,focus:focus===button?"trigger":focus===panel?"panel":focus?.id||focus?.textContent};
    },
    button:()=>center(button),row:()=>center(panel.children[1]),
    exposedTrigger() {
      // On iPadOS the second tap can begin at the first lift but be
      // delivered to the exposed button after the native row click.
      const coast=panel.firstElementChild, count=commands.length;
      const first=press(coast,1);
      first("pointerdown");
      first("pointerup",100);
      click(coast,203);
      const queued=press(button,2);
      queued("pointerdown");
      queued("pointerup",51);
      if (click(button) || window.test.open() || commands.slice(count).join()!=="Coast")
        throw Error("Queued tap reopened the exposed trigger");
      const fresh=press(button,3);
      fresh("pointerdown");
      fresh("pointerup",60);
      click(button);
      if (!window.test.open()) throw Error("Fresh press could not re-open the menu");
    },
    repeatRow(earlyClick) {
      const [first,next]=panel.children;
      const before=commands.length;
      const tap=(row,id,{cancel=false,last=false}={})=>{
        const pointer=press(row,id);
        const touch=type=>{
          const event=new Event(type,{bubbles:true,composed:true,cancelable:true});
          Object.defineProperty(event,"changedTouches",{value:[{identifier:id}]});
          return row.dispatchEvent(event);
        };
        pointer("pointerdown",0);
        touch("touchstart");
        if (!window.test.open()) throw Error("Repeat committed before lift");
        // WebKit may deliver the first click between the second down and up.
        if (last && earlyClick) {
          click(row);
          if (window.test.open()) throw Error("Delayed native click was lost");
        }
        pointer(cancel?"pointercancel":"pointerup",60);
        const native=touch(cancel?"touchcancel":"touchend");
        if (last) {
          if (window.test.open()) throw Error("Second same-row lift lost its command");
          if (native) throw Error("Repeat left a compatibility click for the exposed opener");
          click(row);
        } else if (!native || !window.test.open()) throw Error("Unrelated tap lost native activation");
      };
      tap(first,1);
      tap(next,2);
      if (click(first) || !window.test.open()) throw Error("Old row stole the new tap");
      tap(next,3,{cancel:true});
      tap(next,4);
      tap(next,6); // Two releases 200 ms apart are separate taps.
      panel.dispatchEvent(new KeyboardEvent("keydown",{key:"Home",bubbles:true,composed:true}));
      tap(next,7);
      tap(next,8,{last:true});
      if (window.test.open() || commands.slice(before).join()!=="Lake") throw Error("Expected one row action");
      return performance.now();
    },
    handoff(owner) {
      const [,lake,river]=panel.children;
      const touch=press(lake,1);
      touch("pointerdown");
      touch("pointerup",60);
      const pointerType=owner==="touchSlide"?"touch":"pen";
      const next=press(river,2,pointerType);
      if (owner==="touchSlide" || owner==="penSlide") {
        press(lake,2,pointerType)("pointerdown");
        next("pointermove",30);
        if (!river.hasAttribute("data-gl-preview")) throw Error("Slide did not take over");
      } else if (owner==="pen") next("pointerdown");
      else panel.dispatchEvent(new KeyboardEvent("keydown",{key:"Home",bubbles:true,composed:true}));
      // Sometimes the touch click never arrives. A new mouse press on
      // the same row must still work without an intervening click.
      if (owner==="mouse") return;
      if (click(lake) || !window.test.open()) throw Error("Delayed tap stole "+owner+" input");
      if (owner!=="keyboard") {
        next("pointerup",60);
        if (owner==="pen") click(river);
      }
    },
    coverSlide(pointerType) {
      const [start,end]=panel.children;
      const send=(type,row,buttons)=>{
        const [clientX,clientY]=center(row);
        start.dispatchEvent(new PointerEvent(type,{pointerType,pointerId:7,isPrimary:true,
          clientX,clientY,buttons,bubbles:true,composed:true,cancelable:true}));
      };
      send("pointerdown",start,1);
      send("pointermove",end,1);
      if (!end.hasAttribute("data-gl-preview")) throw Error("Missing preview before cover");
      const cover=document.body.appendChild(document.createElement("div"));
      cover.popover="manual";
      cover.style.cssText="position:fixed;inset:0;margin:0;width:100%;height:100%";
      cover.showPopover();
      if (document.elementFromPoint(...center(end))!==cover) throw Error("Menu still exposed");
      send("pointermove",end,1);
      const preview=panel.querySelector("[data-gl-preview]");
      send("pointerup",end,0);
      cover.remove();
      if (preview || commands.length || !window.test.open()) throw Error("Covered row accepted a slide");
    },
    prepareScroll() {
      pane.style.cssText="height:180px;overflow:auto";
      bar.style.marginBlock="80px 200px";
    },
    async scroll() {
      // Scroll does not bubble across a shadow boundary. Keep the menu
      // over its button both before dismissal and during the contraction.
      const shift=async (target,y)=>{
        const top=target.getBoundingClientRect().top;
        pane.scrollTop=y;
        await new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)));
        if (pane.scrollTop!==y || target.getBoundingClientRect().top!==top-24)
          throw Error("Scroll left "+target.className+" behind");
      };
      await shift(panel,24);
      menu.close();
      if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
        const shell=root.querySelector(".gl-menu-return");
        const [animation]=shell.getAnimations();
        animation.pause();
        await shift(shell,48);
      }
    },
    focus:()=>button.focus(),other:()=>editor.focus(),
    openFromEditor:()=>{editor.focus();button.click();},sibling:()=>sibling.focus(),
    settled:()=>Promise.all(panel.getAnimations().map(a=>a.finished)),
  };
}

async function run(engine,viewport) {
  const browser=await engine.launch();
  try {
    const page=await browser.newPage({viewport,hasTouch:true,isMobile:engine!==firefox});
    page.setDefaultTimeout(3000);
    await page.route("http://localhost/**",route=>{
      const path=new URL(route.request().url()).pathname;
      if (path!=="/") return route.fulfill({path:join(folder,path)});
      return route.fulfill({contentType:"text/html",
        body:'<!doctype html><meta name="viewport" content="width=device-width">'+
          '<article></article><button id="outside" style="position:fixed;top:720px;height:56px">Outside</button>'});
    });
    for (const reducedMotion of ["no-preference","reduce"]) for (const mode of ["light","slotted","open","closed","nested"]) {
      await page.emulateMedia({reducedMotion});
      await page.goto("http://localhost/");
      await page.evaluate(setup,mode);
      // Suppress the selection loupe without disabling two-finger zoom.
      if (!baseline) assert.deepEqual(await page.evaluate(()=>window.test.triggerStyle()),
        ["none","pinch-zoom"],engine.name()+" "+mode+" menu trigger");
      const read=()=>page.evaluate(()=>window.test.state());
      const tap=async()=>page.touchscreen.tap(...await page.evaluate(()=>window.test.button()));
      const key=name=>page.keyboard.press(name);
      await tap();
      const touch=(await read()).open;
      if (touch) {
        await page.evaluate(()=>window.test.settled());
        if (!baseline) for (const type of ["touch","pen"])
          await page.evaluate(type=>window.test.coverSlide(type),type);
        await page.touchscreen.tap(...await page.evaluate(()=>window.test.row()));
      }
      const chosen=(await read()).commands.join();
      // Select the same row by keyboard. ArrowDown from the trigger
      // opens on Coast. The next press must advance to Lake.
      await page.evaluate(()=>window.test.focus());
      await key("ArrowDown");
      const first=(await read()).focus;
      await key("ArrowDown");
      const second=(await read()).focus;
      await key("Enter");
      const result=await read();
      console.log(JSON.stringify({engine:engine.name(),version:browser.version(),width:viewport.width,reducedMotion,
        mode,touch,chosen,first,second,result}));
      if (baseline) continue;
      assert.deepEqual({touch,chosen,first,second},{touch:true,chosen:"Lake",first:"Coast",second:"Lake"});
      assert.deepEqual(result,{open:false,commands:["Lake","Lake"],focus:"trigger"});
      await page.evaluate(()=>window.test.openFromEditor());
      assert((await read()).open);
      await key("Escape");
      assert.equal((await read()).focus,"editor");
      await tap();
      assert((await read()).open);
      await page.evaluate(()=>window.test.other());
      assert.equal((await read()).open,false);
      await tap();
      assert((await read()).open);
      await page.locator("#outside").tap();
      assert.equal((await read()).open,false);
      if (mode==="nested") {
        await tap();
        assert((await read()).open);
        await page.evaluate(()=>window.test.sibling());
        assert.equal((await read()).open,false);
      }
      await tap();
      await page.evaluate(()=>window.test.settled());
      await page.evaluate(()=>window.test.exposedTrigger());
      await key("Escape");
      for (const earlyClick of [false,true]) {
        await tap();
        await page.evaluate(()=>window.test.settled());
        const end=await page.evaluate(early=>window.test.repeatRow(early),earlyClick);
        // Firefox can timestamp the next independent press at the early click.
        // Same-tick touches belong to the queued tap tested in exposedTrigger.
        if (earlyClick) await page.waitForFunction(end=>performance.now()>end,end);
      }
      for (const [owner,command] of Object.entries({keyboard:"Coast",pen:"River",penSlide:"River",touchSlide:"River",mouse:"Lake"})) {
        await tap();
        await page.evaluate(()=>window.test.settled());
        const {open,commands}=await read();
        assert(open,"Menu did not reopen before "+owner+" handoff");
        await page.evaluate(owner=>window.test.handoff(owner),owner);
        if (owner==="keyboard") await key("Enter");
        if (owner==="mouse") await page.mouse.click(...await page.evaluate(()=>window.test.row()));
        const state=await read();
        assert.deepEqual(state.commands.slice(commands.length),[command]);
        assert.equal(state.open,false);
      }
      await page.evaluate(()=>window.test.prepareScroll());
      await tap();
      await page.evaluate(()=>window.test.settled());
      await page.evaluate(()=>window.test.scroll());
      assert.deepEqual(await page.pageErrors(),[]);
    }
  } finally { await browser.close(); }
}
for (const viewport of [{width:402,height:874},{width:820,height:1180}])
  await Promise.all([chromium,firefox,webkit].map(engine=>run(engine,viewport)));
