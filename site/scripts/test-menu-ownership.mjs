// Exercise the actual command rows and native button listeners in an
// isolated document. Pass the extracted module or package root to test the ZIP.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const baseline=process.argv.includes("--baseline");
const path=process.argv.slice(2).find(arg=>!arg.startsWith("--")) ?? process.env.GLASSLOOM_WEB_PACKAGE;
let folder=path ? resolve(path) : fileURLToPath(new URL("../../ports/web/",import.meta.url));
const files=await readdir(folder);
if (!files.includes("commands.mjs")) {
  const versions=files.filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
  assert.equal(versions.length,1,"Expected a single Web module");
  folder=join(folder,versions[0]);
}

async function setup() {
  const {mountCommands}=await import("/commands.mjs");
  window.trial=dir=>{
    const root=document.body.appendChild(document.createElement("section"));
    root.dir=dir;
    root.innerHTML='<input id="editor" aria-label="Current map"><nav></nav>';
    const editor=root.querySelector("input"), bar=root.querySelector("nav");
    bar.style.cssText="position:fixed;left:48px;top:54px";
    const actions=[];
    let place="Lake";
    const item=label=>({id:label,label,enabled:()=>label!=="Satellite",
      run:target=>actions.push([target.place,label])});
    const menu=mountCommands(root,{bar,context:()=>({place,element:editor}),
      menus:[{label:"Layers",groups:[{id:"view",items:["Contours","Relief","Terrain","Satellite"].map(item)}]}]});
    const [button]=menu.triggers, panel=root.querySelector('[role="menu"]');
    button.style.cssText="width:119px;height:50px";
    const open=()=>panel.matches(":popover-open");
    const show=(ms=400)=>{
      button.dispatchEvent(new PointerEvent("pointerdown",{pointerType:"touch",isPrimary:true,bubbles:true}));
      button.dispatchEvent(new MouseEvent("click",{detail:1,bubbles:true}));
      const animation=panel.getAnimations().find(a=>a.effect.target===panel);
      if (animation) {
        animation.pause();
        animation.currentTime=ms;
      }
      return [...panel.children];
    };
    const state=()=>{
      const el=document.activeElement;
      const focus=el===editor?"editor":el===button?"trigger":el===panel?"panel":
        panel.contains(el)?el.textContent:"other";
      return {actions:[...actions],open:open(),focus};
    };
    const point=row=>{
      const {left,top,width,height}=row.getBoundingClientRect();
      return {x:left+width/2,y:top+height/2};
    };
    return {button,panel,editor,menu,show,point,state,select:()=>{place="Hill";},
      destroy(){menu.destroy();root.remove();}};
  };
}

function replay({dir,reduced}) {
  const result={};
  const play=(name,run)=>{
    const app=window.trial(dir);
    try {run(app);result[name]=app.state();}
    finally {app.destroy();}
  };
  if (!reduced) for (const type of ["touch","pen","mouse"]) {
    play("hold-"+type,({panel,show,point})=>{
      const [first]=show(130);
      const {x,y}=point(first);
      if (!panel.hasAttribute("data-gl-slide") || Number(getComputedStyle(first).opacity)!==0 ||
          document.elementFromPoint(x,y)!==first) throw Error("Missing short menu with transparent ink");
      const send=(event,buttons)=>first.dispatchEvent(new PointerEvent(event,{pointerType:type,
        pointerId:7,clientX:x,clientY:y,isPrimary:true,bubbles:true,cancelable:true,buttons}));
      send("pointerdown",1);
      panel.getAnimations().forEach(a=>a.finish());
      if (Number(getComputedStyle(first).opacity)!==1) throw Error("Missing visible command");
      send("pointerup",0);
      first.dispatchEvent(new MouseEvent("click",{detail:1,bubbles:true,cancelable:true}));
    });
  }
  for (const name of ["removed","dismissed","reopened","reattached"]) {
    play(name,({show,menu,select,panel})=>{
      const [old]=show();
      if (name==="removed") old.remove();
      else {
        menu.close();
        select();
        if (name!=="dismissed") show();
        if (name==="reattached") panel.append(old);
      }
      old.click();
    });
  }
  // Opening a command menu moves focus synchronously, inside the
  // trigger's drag. A late lift must never reach a replacement menu.
  for (const cause of ["pointercancel","lostpointercapture","withdrawn","replacement"]) {
    play(cause,({editor,button,menu,panel,point,select})=>{
      editor.focus();
      const send=(type,{x,y}=point(button))=>button.dispatchEvent(new PointerEvent(type,{
        pointerType:cause==="lostpointercapture"?"pen":"touch",pointerId:7,isPrimary:true,
        clientX:x,clientY:y,buttons:type==="pointerup"?0:1,bubbles:true,cancelable:true}));
      let focused=false;
      panel.addEventListener("focus",()=>{
        focused=true;
        if (cause==="pointercancel" || cause==="lostpointercapture") return send(cause);
        menu.close();
        if (cause==="withdrawn") return;
        select();
        button.click();
      },{once:true});
      const {x,y}=point(button);
      send("pointerdown");
      send("pointermove",{x,y:y+18});
      if (!focused) throw Error("Missing focus transfer");
      send("pointermove",{x,y:y+24});
      panel.getAnimations().forEach(a=>a.finish());
      send("pointerup",point(panel.children[1] ?? button));
      button.dispatchEvent(new MouseEvent("click",{detail:1,bubbles:true,cancelable:true}));
    });
  }
  for (const name of ["disabled","inert","hidden","removed"]) play("focus-"+name,({show,editor,menu})=>{
    show();
    if (name==="removed") editor.remove();
    else editor[name]=true;
    menu.close();
  });
  play("aria-disabled",({show})=>{
    const [first]=show();
    first.setAttribute("aria-disabled","TRUE");
    first.click();
  });
  play("keyboard",({show,panel})=>{
    const [first]=show();
    first.setAttribute("aria-disabled","true");
    panel.dispatchEvent(new KeyboardEvent("keydown",{key:"ArrowDown",bubbles:true,cancelable:true}));
    document.activeElement.click();
  });
  // A responsive toolbar can withdraw the pressed command before the
  // click arrives. The next key should reach the first remaining choice.
  for (const mode of ["hidden","display","visibility"]) {
    const hide=first=>{
      if (mode==="hidden") first.hidden=true;
      else if (mode==="display") first.style.display="none";
      else first.style.visibility="hidden";
    };
    play("late-"+mode,({show})=>{
      const [first]=show();
      hide(first);
      first.click();
    });
    play("skip-"+mode,({show,panel})=>{
      const [first]=show();
      hide(first);
      panel.dispatchEvent(new KeyboardEvent("keydown",{key:"ArrowDown",bubbles:true,cancelable:true}));
      document.activeElement.click();
    });
  }
  play("hide-toolbar",({show,editor,button})=>{
    const [first]=show();
    editor.addEventListener("focus",()=>button.parentElement.hidden=true,{once:true});
    first.click();
  });
  for (const pointerType of ["touch","pen"]) play("withdraw-"+pointerType,({show,point})=>{
    const [first,next]=show();
    const send=(type,{x,y})=>first.dispatchEvent(new PointerEvent(type,{
      pointerType,pointerId:7,isPrimary:true,bubbles:true,cancelable:true,
      buttons:type==="pointerup"?0:1,clientX:x,clientY:y}));
    send("pointerdown",point(first));
    first.style.visibility="hidden";
    send("pointermove",point(next));
    send("pointerup",point(next));
  });
  play("disabled-trigger",({button,editor})=>{
    editor.focus();
    button.setAttribute("aria-disabled","true");
    button.dispatchEvent(new KeyboardEvent("keydown",{key:"ArrowDown",bubbles:true,cancelable:true}));
  });
  play("restored",({show,point})=>{
    const [first]=show();
    const {x,y}=point(first);
    const contact={pointerType:"touch",pointerId:7,isPrimary:true,bubbles:true,cancelable:true,clientX:x,clientY:y};
    first.setAttribute("aria-disabled","true");
    first.dispatchEvent(new PointerEvent("pointerdown",{...contact,buttons:1}));
    first.removeAttribute("aria-disabled");
    first.dispatchEvent(new PointerEvent("pointerup",contact));
    first.dispatchEvent(new MouseEvent("click",{detail:1,bubbles:true,cancelable:true}));
  });
  // Scrollable menus leave touch and pen taps to the browser. A same-task
  // revoke and restore can precede both the observer and the native click.
  for (const pointerType of ["touch","pen"]) play("scroll-"+pointerType,({show,point,panel})=>{
    const [first]=show();
    panel.style.maxHeight="84px";
    if (panel.clientHeight>=panel.scrollHeight) throw Error("Expected a scrollable menu");
    const {x,y}=point(first);
    const contact={pointerType,pointerId:7,isPrimary:true,bubbles:true,cancelable:true,clientX:x,clientY:y};
    first.dispatchEvent(new PointerEvent("pointerdown",{...contact,buttons:1}));
    first.disabled=true;
    first.disabled=false;
    first.dispatchEvent(new PointerEvent("pointerup",contact));
    first.dispatchEvent(new MouseEvent("click",{detail:1,bubbles:true,cancelable:true}));
  });
  play("valid",({show})=>{show()[1].click();});
  return result;
}

// Hold a real browser contact on a transparent row through the fade.
// Follow with a fresh tap at the same point so a stuck guard fails too.
async function trusted(page,dir,pointer) {
  const session=pointer==="touch" ? await page.context().newCDPSession(page) : null;
  const touch=(type,...touchPoints)=>session.send("Input.dispatchTouchEvent",{type,touchPoints});
  const spot=await page.evaluate(({dir,pointer})=>{
    const app=window.held=window.trial(dir);
    const [first]=app.show(130);
    const {x,y}=app.point(first);
    if (document.elementFromPoint(x,y)!==first || Number(getComputedStyle(first).opacity)!==0)
      throw Error("No clipped command under the contact");
    app.down=false;
    first.addEventListener("pointerdown",event=>{app.down=event.isTrusted && event.pointerType===pointer;},{once:true});
    return {x,y};
  },{dir,pointer});
  try {
    if (session) await touch("touchStart",spot);
    else {
      await page.mouse.move(spot.x,spot.y);
      await page.mouse.down();
    }
    await page.evaluate(()=>{
      if (!held.down) throw Error("No trusted press");
      held.panel.getAnimations().forEach(a=>a.finish());
    });
    if (session) await touch("touchEnd");
    else await page.mouse.up();
    const hold=await page.evaluate(()=>held.state());
    if (!hold.open) return {hold};
    if (session) await page.touchscreen.tap(spot.x,spot.y);
    else await page.mouse.click(spot.x,spot.y);
    return {hold,retry:await page.evaluate(()=>held.state())};
  } finally {
    await session?.detach();
    await page.evaluate(()=>held.destroy());
  }
}

// A dismissed popover must also disappear from the accessible tree.
// Drive actual keyboard events through the same menu as the hold cases.
async function keyboardMenu(page,dir) {
  await page.evaluate(dir=>{
    const app=window.keys=window.trial(dir);
    app.editor.focus();
    app.button.focus();
  },dir);
  try {
    const popup=page.getByRole("menu",{name:"Layers"});
    const trigger=page.getByRole("button",{name:"Layers"});
    assert.equal(await popup.count(),0);
    await page.keyboard.press("ArrowDown");
    assert.equal(await trigger.getAttribute("aria-expanded"),"true");
    assert.equal(await popup.count(),1);
    const tree=await popup.ariaSnapshot();
    for (const name of ["Contours","Relief","Terrain","Satellite"])
      assert.equal(await popup.getByRole("menuitem",{name,exact:true}).count(),1);
    assert.equal(await popup.getByRole("menuitem",{disabled:true,name:"Satellite"}).count(),1);
    const route=[];
    for (const key of [null,"ArrowUp","ArrowDown","r","Escape"]) {
      if (key) await page.keyboard.press(key);
      route.push(await page.evaluate(()=>keys.state().focus));
    }
    assert.deepEqual(route,["Contours","Terrain","Contours","Relief","editor"]);
    assert.equal(await popup.count(),0);
    assert.equal(await trigger.getAttribute("aria-expanded"),"false");
    assert.deepEqual(await page.evaluate(()=>keys.state().actions),[]);
    await page.evaluate(()=>{keys.show()[0].hidden=true;});
    assert.equal(await popup.getByRole("menuitem",{name:"Contours"}).count(),0);
    await page.keyboard.press("Home");
    assert.equal(await page.evaluate(()=>keys.state().focus),"Relief");
    await page.keyboard.press("Escape");
    // Hold the reveal before the first label appears. A modifier, an
    // IME boundary or a key consumed by the host cannot transfer focus.
    await page.evaluate(()=>{
      keys.show(130);
      for (const init of [{isComposing:true},{keyCode:229},null]) {
        const event=new KeyboardEvent("keydown",{key:"ArrowDown",bubbles:true,cancelable:true,...init});
        if (!init) event.preventDefault();
        keys.panel.dispatchEvent(event);
      }
    });
    await page.keyboard.press("Shift");
    assert(await page.evaluate(()=>keys.state().focus==="panel" &&
      keys.panel.hasAttribute("data-gl-menu-direct") && keys.panel.getAnimations().every(a=>a.currentTime===130)));
    await page.keyboard.press("ArrowDown");
    assert(await page.evaluate(()=>keys.state().focus==="Contours" &&
      !keys.panel.hasAttribute("data-gl-menu-direct") && getComputedStyle(keys.panel.firstElementChild).opacity==="1"));
    await page.keyboard.press("Escape");
    assert.deepEqual(await page.evaluate(()=>keys.state()),{open:false,focus:"editor",actions:[]});
    return {tree,route};
  } finally {
    await page.evaluate(()=>keys.destroy());
  }
}

// Losing availability revokes a native button press even when the host
// restores it before release. A fresh press must still work once.
async function suspendedPress(page,dir) {
  const missed=[];
  for (const row of [false,true]) for (const key of [false,true]) {
    for (const attr of ["aria-disabled","hidden","inert","disabled"]) {
      const spot=await page.evaluate(({dir,row,key})=>{
        const app=window.hold=window.trial(dir);
        if (row) app.button.click();
        app.target=row?app.panel.firstElementChild:app.button;
        if (key) app.target.focus();
        return app.point(app.target);
      },{dir,row,key});
      if (key) await page.keyboard.down("Space");
      else {
        await page.mouse.move(spot.x,spot.y);
        await page.mouse.down();
      }
      await page.evaluate(attr=>{
        hold.target.setAttribute(attr,"true");
        hold.target.removeAttribute(attr);
      },attr);
      if (key) await page.keyboard.up("Space");
      else await page.mouse.up();
      const state=await page.evaluate(()=>hold.state());
      if (state.open!==row || state.actions.length) missed.push([row?"row":"trigger",key?"Space":"mouse",attr]);
      else {
        if (key) {
          await page.evaluate(()=>hold.target.focus());
          await page.keyboard.press("Space");
        } else await page.mouse.click(spot.x,spot.y);
        const retry=await page.evaluate(()=>hold.state());
        assert.equal(retry.open,!row);
        assert.deepEqual(retry.actions,row?[["Lake","Contours"]]:[]);
      }
      await page.evaluate(()=>hold.destroy());
    }
  }
  return missed;
}

const runs=[];
for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    for (const [width,height,scale] of [[402,874,3],[820,1180,2]]) {
      const page=await browser.newPage({viewport:{width,height},deviceScaleFactor:scale,
        hasTouch:true,isMobile:engine!==firefox});
      await page.route("http://localhost/**",route=>{
        const name=new URL(route.request().url()).pathname;
        if (name==="/") return route.fulfill({contentType:"text/html",
          body:'<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">'+
               '<link rel="stylesheet" href="commands.css"><body></body>'});
        return route.fulfill({path:join(folder,name)});
      });
      await page.goto("http://localhost/");
      assert.deepEqual(await page.evaluate(()=>[innerWidth,innerHeight,devicePixelRatio]),[width,height,scale]);
      await page.evaluate(setup);
      for (const reduced of [false,true]) {
        await page.emulateMedia({reducedMotion:reduced?"reduce":"no-preference"});
        for (const dir of ["ltr","rtl"]) {
          const rows=await page.evaluate(replay,{dir,reduced});
          const touch=!reduced && engine===chromium ? await trusted(page,dir,"touch") : undefined;
          const mouse=!reduced ? await trusted(page,dir,"mouse") : undefined;
          const keyboard=baseline ? undefined : await keyboardMenu(page,dir);
          const missed=await suspendedPress(page,dir);
          if (!baseline) assert.deepEqual(missed,[]);
          runs.push({missed,engine:engine.name(),version:browser.version(),width,dir,reduced,rows,touch,mouse,keyboard});
        }
      }
      assert.deepEqual(await page.pageErrors(),[]);
      await page.close();
    }
  } finally {await browser.close();}
}
console.log("[\n"+runs.map(row=>JSON.stringify(row)).join(",\n")+"\n]");
if (!baseline) for (const {rows,mouse,touch,engine,width,dir,reduced} of runs) {
  const id=[engine,width,dir,reduced].join(" ");
  for (const sample of [mouse,touch]) if (sample) {
    assert.deepEqual(sample.hold,{open:true,focus:"panel",actions:[]},id+" trusted hold");
    assert.deepEqual(sample.retry,{open:false,focus:"editor",actions:[["Lake","Contours"]]},id+" fresh tap");
  }
  for (const [name,state] of Object.entries(rows)) {
    const command=["valid","keyboard"].includes(name) || name.startsWith("skip-");
    const closed=name.startsWith("focus-") || command ||
      ["dismissed","disabled-trigger","pointercancel","lostpointercapture","withdrawn","hide-toolbar"].includes(name);
    assert.deepEqual(state,{open:!closed,focus:name.startsWith("focus-")?"trigger":closed?"editor":"panel",
      actions:command?[["Lake","Relief"]]:[]},id+" "+name);
  }
}
