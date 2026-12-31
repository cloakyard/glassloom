// Replay both picker presentations with real browser key and mouse delivery.
// The optional directory is the versioned module folder from a Web ZIP.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {isDeepStrictEqual} from "node:util";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {build} from "esbuild";
import {chromium, firefox, webkit} from "playwright";
import {tabKey} from "./tab-key.mjs";

const root = process.argv[2] ?? fileURLToPath(new URL("../../ports/web/",import.meta.url));
const {outputFiles} = await build({entryPoints:[join(root,"picker.mjs")],
  bundle:true,write:false,format:"iife",globalName:"controls",loader:{".wgsl":"text"}});
const css = await Promise.all(["layout","editor"].map(file=>readFile(join(root,file+".css"),"utf8")));

// Start from pointer focus outside the control, then cancel before lift.
// Chromium can route the finger through the browser. The other engines
// and pen cases send PointerEvents to the same controls and use real keys.
async function cancelDrag(page,kind,next) {
  await page.evaluate(()=>{
    fixture.start(0,[1]);
    fixture.escaped = false;
  });
  await page.locator("#editor").click();
  const session = kind==="touch" && page.context().browser().browserType()===chromium
    ? await page.context().newCDPSession(page) : null;
  async function pointer(phase,id) {
    const b = await page.locator("#"+id).boundingBox();
    const point = {x:b.x+b.width/2,y:b.y+b.height/2};
    if (session) {
      const type = {down:"touchStart",move:"touchMove",up:"touchEnd"}[phase];
      return session.send("Input.dispatchTouchEvent",{type,touchPoints:phase==="up"?[]:[point]});
    }
    await page.evaluate(({kind,phase,id,point})=>{
      document.getElementById(id).dispatchEvent(new PointerEvent("pointer"+phase,{
        pointerType:kind,pointerId:11,isPrimary:true,button:0,buttons:phase==="up"?0:1,
        clientX:point.x,clientY:point.y,bubbles:true,cancelable:true,
      }));
    },{kind,phase,id,point});
  }
  const sample = ()=>page.evaluate(()=>{
    const {read,radios} = fixture;
    const ring = getComputedStyle(document.activeElement,"::after");
    return [...read(),radios.findIndex(el=>el.hasAttribute("data-pressed")),
      ring.content!=="none" && ring.outlineStyle==="solid"];
  });
  try {
    // Reversing a layout change before lift must not revive a stale grip.
    const interrupted={};
    for (const cause of ["resize","mirror","translate","scroll"]) {
      await pointer("down","near");
      await pointer("move","far");
      const press = await page.evaluate(async cause=>{
        const {group,radios} = fixture, pane=group.parentElement;
        const pressed = ()=>radios.findIndex(el=>el.hasAttribute("data-pressed"));
        const before = pressed(), dir=pane.dir;
        const paint=()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
        if (cause==="resize") pane.style.width="200px";
        if (cause==="mirror") pane.dir=dir==="rtl"?"ltr":"rtl";
        if (cause==="translate") pane.style.transform="translateY(48px)";
        if (cause==="scroll") pane.scrollTop=90;
        await paint();
        const during = pressed();
        pane.style.width="300px";
        pane.dir=dir;
        pane.style.transform="";
        pane.scrollTop=0;
        await paint();
        return [before,during];
      },cause);
      await pointer("up","far");
      interrupted[cause]=[...press,...(await sample()).slice(2,5)];
    }
    await pointer("down","near");
    await pointer("move","far");
    const drag = await sample();
    await page.keyboard.press("Escape");
    const escape = await sample();
    await pointer("up","far");
    const late = await sample();
    const escaped = await page.evaluate(()=>fixture.escaped);
    await page.keyboard.press(next);
    const preview = await sample();
    await page.keyboard.press("Space");
    return {...interrupted,drag,escape,late,escaped,preview,commit:await sample()};
  } finally { await session?.detach(); }
}

async function replay(page,dock,dir) {
  await page.setContent(`<style>${css.join("\n")}</style><input id="editor">
    <fieldset style="border:0;padding:0;margin:0"><div dir="${dir}" style="width:300px">
      <div class="${dock ? "" : "gl-segmented"}" data-gl-section="range" role="radiogroup" aria-label="Range">
        <button role="radio" id="near">Near</button>
        <button role="radio" id="mid">Mid</button>
        <button role="radio" id="far">Far</button>
      </div>
    </div></fieldset><input id="after">`);
  await page.evaluate(dock=>{
    const group = document.querySelector("[role=radiogroup]");
    const radios = [...group.children];
    let changes = [], wakes = 0;
    const picker = controls.mountPicker(group,i=>{
      changes.push(i);
      picker.update(i,[1]);
    },dock ? {dock:{invalidate:()=>wakes++}} : {});
    const [layer] = picker.layers;
    window.fixture = {
      picker,radios,group,
      read:()=>[document.activeElement.id,radios.map(el=>el.tabIndex),
        radios.findIndex(el=>el.ariaChecked==="true"),changes.slice()],
      start(index,blocked=[]) {
        changes = [];
        picker.update(index,blocked);
        picker.focus();
      },
      // Read only canvas draws made by the actual ink layer. A cached full
      // strength texture after disable must fail even if CSS has dimmed it.
      ink() {
        if (layer.enabled && !layer.enabled()) return [];
        const samples = [];
        const proto = CanvasRenderingContext2D.prototype, draw = proto.fillText;
        proto.fillText = function(text,...args) {
          if (text==="Mid") samples.push(Number(this.globalAlpha.toFixed(4)));
          return draw.call(this,text,...args);
        };
        try {
          layer.material(layer.target.getBoundingClientRect(),2,matchMedia("(prefers-color-scheme:dark)").matches);
        } finally { proto.fillText = draw; }
        return samples;
      },
      resetWake:()=>{ wakes=0; },
      woke:()=>wakes>0,
    };
    group.parentElement.addEventListener("keydown",e=>{
      if (e.key==="Escape") fixture.escaped = true;
    });
    fixture.start(0);
  },dock);
  const key = key=>page.keyboard.press(key);
  const next = dir==="ltr" ? "ArrowRight" : "ArrowLeft";
  const read = ()=>page.evaluate(()=>fixture.read());
  const frame = ()=>page.evaluate(()=>new Promise(requestAnimationFrame));
  const results = {};
  // A breakpoint can hide the selected radio without changing any boxes.
  // Loan the stop to a visible choice, keeping the binding on Near.
  const tab = await tabKey(page);
  // A panel can mount a picker while unavailable, then enable it without
  // another update(). A reachable but still ARIA-disabled radio is stale.
  for (const lock of ["fieldset","aria-disabled","inert","hidden","disabled"]) {
    await page.evaluate(async lock=>{
      const {group,radios,picker}=fixture;
      document.querySelector("#editor").focus();
      const targets=lock==="fieldset" ? [group.closest("fieldset")] : radios;
      const attr=lock==="fieldset" ? "disabled" : lock;
      for (const el of targets) el.setAttribute(attr,"true");
      picker.update(0,lock==="disabled"?[0,1,2]:[]);
      if (group.ariaDisabled!=="true" || radios.some(r=>r.tabIndex===0)) throw Error("Missing lock "+lock);
      for (const el of targets) el.removeAttribute(attr);
      await Promise.resolve();
      if (group.ariaDisabled==="true" || radios[0].tabIndex!==0) throw Error("Stale lock "+lock);
    },lock);
    await key(tab);
    await key(next);
    await key("Space");
    assert.deepEqual((await read()).slice(2),[1,[1]],lock);
    await page.evaluate(()=>fixture.start(0));
  }
  await page.evaluate(()=>{
    const {picker,group,radios}=fixture;
    group.ariaDisabled="true";
    picker.update(0);
    radios[2].click();
    if (group.ariaDisabled!=="true" || fixture.read()[3].length) throw Error("Overrode host lock");
    group.removeAttribute("aria-disabled");
  });
  await page.evaluate(async ()=>{
    const {picker,group,radios}=fixture, panel=group.closest("fieldset");
    for (const immediate of [false,true]) {
      panel.disabled=true;
      await Promise.resolve();
      if (group.ariaDisabled!=="true") throw Error("Missing fieldset lock");
      // The host takes ownership without changing the attribute value.
      group.setAttribute("aria-disabled","true");
      panel.disabled=false;
      if (immediate) picker.update(0);
      else await Promise.resolve();
      radios[2].click();
      if (group.ariaDisabled!=="true" || fixture.read()[3].length) throw Error("Lost overlapping host lock");
      group.removeAttribute("aria-disabled");
    }
  });
  await page.evaluate(()=>{
    document.querySelector("#editor").focus();
    fixture.picker.update(0,[1]);
    fixture.radios[0].style.visibility="hidden";
  });
  await key(tab);
  results.forward = await read();
  await page.evaluate(()=>{
    document.querySelector("#after").focus();
    fixture.radios[0].style.cssText="display:none";
  });
  await key(tab.replace("Tab","Shift+Tab"));
  results.backward = await read();
  results.focus = await page.evaluate(()=>{
    document.querySelector("#editor").focus();
    fixture.picker.focus();
    return fixture.read();
  });
  await page.evaluate(()=>{
    document.querySelector("#editor").focus();
    fixture.radios[0].style.cssText="";
  });
  await key(tab);
  results.restored = await read();
  await page.evaluate(()=>fixture.start(0));
  await page.evaluate(()=>fixture.radios[1].style.visibility="hidden");
  await key(next);
  results.compact = await read();
  await key("Escape");
  await page.evaluate(()=>fixture.radios[1].style.removeProperty("visibility"));
  await key(next);
  await page.evaluate(()=>{
    const {radios,picker} = fixture;
    radios[1].addEventListener("blur",()=>document.querySelector("#editor").focus(),{once:true});
    picker.update(0,[1]);
  });
  results.redirect = await read();
  results.disabled = await page.evaluate(()=>{
    fixture.start(0);
    fixture.picker.update(0,[0,1,2]);
    return fixture.read();
  });
  for (const confirm of ["Enter","Space"]) {
    await page.evaluate(()=>fixture.start(0,[0]));
    await key(next);
    await page.evaluate(()=>fixture.radios[2].setAttribute("aria-disabled","true"));
    await key(confirm);
    results[confirm] = await read();
    await page.evaluate(()=>fixture.radios[2].removeAttribute("aria-disabled"));
  }
  await page.evaluate(()=>{fixture.start(0); fixture.radios[2].focus();});
  await key("Enter");
  results.direct = await read();
  await page.evaluate(()=>fixture.start(0,[1]));
  await key(next);
  results.skip = await read();
  await key("Escape");
  results.escape = await read();
  await key(next);
  await key("Space");
  results.commit = await read();

  await page.evaluate(()=>fixture.start(0));
  await frame();
  if (dock) {
    await page.evaluate(async ()=>{
      // The previous activation can still be gliding. Sample the
      // stationary texture before testing invalidation.
      const marker = fixture.group.parentElement.querySelector(".gl-selection");
      await Promise.allSettled(marker.getAnimations().map(a=>a.finished));
      fixture.ink();
      fixture.resetWake();
    });
    await page.evaluate(()=>fixture.picker.update(0,[1]));
    await frame();
    results.woke = await page.evaluate(()=>fixture.woke());
    results.dimmed = await page.evaluate(()=>fixture.ink());
    results.cached = await page.evaluate(()=>fixture.ink());
  }
  await page.evaluate(()=>{
    fixture.picker.update(0);
    fixture.radios[1].setAttribute("aria-disabled","true");
  });
  await frame();
  results.opacity = await page.evaluate(()=>Number(getComputedStyle(fixture.radios[1]).opacity));
  const at = async id=>{
    const b=await page.locator("#"+id).boundingBox();
    await page.mouse.move(b.x+b.width/2,b.y+b.height/2);
  };
  await at("near");
  await page.mouse.down();
  await at("mid");
  await frame();
  await frame();
  results.held = await page.evaluate(()=>fixture.ink());
  await at("far");
  results.tracking = (await read()).slice(2);
  await key("Escape");
  await page.mouse.up();
  results.late = (await read()).slice(2);
  await at("near");
  await page.mouse.down();
  await at("mid");
  await page.mouse.up();
  results.blocked = (await read()).slice(2);
  await at("near");
  await page.mouse.down();
  await at("mid");
  await at("far");
  await page.mouse.up();
  results.recovery = (await read()).slice(2);
  if (!dock) {
    await page.evaluate(()=>{
      const pane=fixture.group.parentElement;
      pane.style.cssText="width:300px;height:75px;overflow:auto";
      pane.appendChild(document.createElement("div")).style.height="200px";
    });
    results.touch = await cancelDrag(page,"touch",next);
    results.pen = await cancelDrag(page,"pen",next);
  }
  await page.evaluate(()=>{
    const {picker,group}=fixture;
    picker.update(0,[0,1,2]);
    group.setAttribute("aria-disabled","true");
    picker.destroy();
    if (group.ariaDisabled!=="true") throw Error("Lost host lock on destroy");
  });
  return results;
}

// Public indices stay in DOM order even as the visible slots close up.
// Check the resting CSS face and the raised GPU lens on the same strip.
async function hiddenChoices(page,dir,reduced) {
  await page.setContent(`<style>${css.join("\n")}</style>
    <div dir="${dir}" class="gl-segmented" role="radiogroup" style="width:300px">
      <button role="radio">Day</button><button role="radio" hidden>Week</button><button role="radio">Year</button>
    </div>`);
  await page.evaluate(()=>{
    const group=document.querySelector(".gl-segmented");
    const [first,middle,last]=group.children, changes=[];
    const picker=controls.mountPicker(group,i=>{ changes.push(i); picker.update(i); });
    picker.update(2);
    const [ink,lens]=picker.layers;
    window.strip={group,first,middle,last,changes,picker,ink,lens};
  });
  const read=()=>page.evaluate(()=>{
    const {group,middle,last,changes}=strip;
    return [middle.getClientRects().length,last.offsetWidth,+group.style.getPropertyValue("--gl-count"),
      +group.style.getPropertyValue("--gl-index"),last.ariaChecked,changes];
  });
  const row=page.getByRole("radio");
  assert.deepEqual(await read(),[0,150,2,1,"true",[]]);
  await row.last().hover();
  await page.mouse.down();
  if (!reduced) {
    await page.waitForFunction(()=>+strip.group.style.getPropertyValue("--gl-lift")>.85);
    assert(await page.evaluate(()=>{
      const {group,ink,lens,last}=strip;
      ink.material(group.getBoundingClientRect(),2,false);
      const {x,width}=lens.paintBounds(), b=last.getBoundingClientRect();
      return Math.abs(x+width/2-b.x-b.width/2)<1 && width>160 && width<=170;
    }));
  }
  await row.first().hover();
  await page.mouse.up();
  await page.waitForFunction(()=>strip.group.style.getPropertyValue("--gl-index")==="0");
  assert.deepEqual(await read(),[0,150,2,0,"false",[0]]);
  await row.first().hover();
  await page.mouse.down();
  await page.evaluate(()=>strip.middle.hidden=false);
  await row.last().hover();
  await page.mouse.up();
  assert.deepEqual(await read(),[1,100,3,0,"false",[0]]);
  await page.evaluate(()=>strip.first.hidden=true);
  assert.deepEqual(await page.evaluate(()=>[getComputedStyle(strip.group,"::after").display,strip.middle.tabIndex]),["none",0]);
  await page.evaluate(()=>strip.picker.focus());
  await page.keyboard.press(dir==="rtl"?"ArrowLeft":"ArrowRight");
  await page.keyboard.press("Enter");
  await page.waitForFunction(()=>strip.group.style.getPropertyValue("--gl-index")==="1");
  assert.deepEqual(await read(),[1,150,2,1,"true",[0,2]]);
  await page.evaluate(()=>strip.picker.focus());
  await page.keyboard.press(dir==="rtl"?"ArrowRight":"ArrowLeft");
  const cursor=()=>page.evaluate(()=>[document.activeElement.textContent,
    ...Array.from(strip.group.children,el=>el.tabIndex),strip.changes]);
  for (const hidden of [false,true]) {
    await page.evaluate(value=>strip.first.hidden=value,hidden);
    assert.deepEqual(await cursor(),["Week",-1,0,-1,[0,2]]);
  }
  await page.keyboard.press("Escape");
  assert.deepEqual(await cursor(),["Year",-1,-1,0,[0,2]]);
  await page.evaluate(()=>{strip.picker.destroy();strip.first.hidden=false;});
  assert.equal(await page.evaluate(()=>strip.group.style.getPropertyValue("--gl-count")),"");
}

const home = ["near",[0,-1,-1],0,[]], fallback = ["mid",[-1,0,-1],0,[]];
const committed = ["far",[-1,-1,0],2,[2]];
const reset = [2,-1,0,[],-1];
const cancelled = {resize:reset,mirror:reset,translate:reset,scroll:reset,
  drag:[...home,2,false],escape:[...home,-1,true],late:[...home,-1,true],escaped:false,
  preview:["far",[-1,-1,0],0,[],-1,true],commit:[...committed,-1,true]};
const visible = ["far",[-1,-1,0],0,[]];
const expected = {forward:visible,backward:visible,focus:visible,restored:home,
  compact:visible,redirect:["editor",[0,-1,-1],0,[]],disabled:["",[-1,-1,-1],0,[]],
  Enter:fallback,Space:fallback,direct:committed,skip:["far",[-1,-1,0],0,[]],escape:home,
  commit:committed,opacity:.45,tracking:[0,[]],late:[0,[]],blocked:[0,[]],recovery:[2,[2]]};
const failures = [];
const records = [];
for (const engine of [chromium,webkit,firefox]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:2});
    const errors = [];
    page.on("pageerror",error=>errors.push(error.message));
    await page.addScriptTag({content:outputFiles[0].text});
    for (const reducedMotion of ["no-preference","reduce"]) for (const dir of ["ltr","rtl"]) {
      await page.emulateMedia({reducedMotion,colorScheme:dir==="ltr"?"light":"dark"});
      await hiddenChoices(page,dir,reducedMotion==="reduce");
      for (const dock of [false,true]) {
        const actual = await replay(page,dock,dir);
        records.push({engine:engine.name(),version:browser.version(),reducedMotion,dir,dock,...actual});
        const wrong = {};
        const extra = dock ? {woke:true,dimmed:[.45],cached:[]} : {touch:cancelled,pen:cancelled};
        for (const [name,value] of Object.entries({...expected,...extra})) {
          if (!isDeepStrictEqual(actual[name],value)) wrong[name]=actual[name];
        }
        if ((reducedMotion!=="reduce" && !actual.held.length) || actual.held.some(v=>Math.abs(v-.45)>.001))
          wrong.held = actual.held;
        if (Object.keys(wrong).length) failures.push({engine:engine.name(),reducedMotion,dir,dock,wrong});
      }
    }
    assert.deepEqual(errors,[]);
    console.error(engine.name(),browser.version(),"8 picker replays");
  } finally { await browser.close(); }
}
console.log("[\n"+records.map(row=>"  "+JSON.stringify(row)).join(",\n")+"\n]");
assert.deepEqual(failures,[]);
