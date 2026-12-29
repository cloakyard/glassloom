// Run against ports/web or the extracted glassloom-<digest> module directory.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium,firefox,webkit} from "playwright";

const folder = process.argv[2] ?? "ports/web";
const before = process.argv[3] === "--before";
const settled = JSON.parse(await readFile(new URL(
  "../../evidence/interaction/convergence/menu/settled.json",import.meta.url)));
const cases = [];
for (const model of ["iPhone","iPad"]) {
  const url = new URL("../../evidence/interaction/apple-27/catalog/0.3/sequence/"+model+".json",import.meta.url);
  const reference = JSON.parse(await readFile(url));
  assert(reference.plan.testToolbarMenus.targets.ToolbarOverflowMenu.includes("duplicate"));
  for (const [mode,results] of Object.entries(reference.modes)) {
    assert.equal(results.tests.testToolbarMenus,"Passed");
    const {width,height,scale,appearance,os,page} = results.conditions.testToolbarMenus;
    assert.equal(appearance,mode);
    assert.equal(page,"chrome");
    assert.equal(os,"Version 27.3 (Build 24C64)");
    cases.push({model,width,height,scale,mode,rtl:false});
    if (mode==="light") cases.push({model,width,height,scale,mode,rtl:true});
  }
}
assert.equal(cases.length,6);

async function install(page,rtl) {
  await page.route("https://overflow.test/**",async route=>{
    const file = new URL(route.request().url()).pathname.slice(1);
    if (!file) return route.fulfill({contentType:"text/html",body:`<!DOCTYPE html><meta charset="utf-8">
      <meta name="viewport" content="width=device-width, initial-scale=1">
      <link rel="stylesheet" href="layout.css">
      <style>body {margin:0;color-scheme:light dark} #bar {margin-top:12px}</style>
      <div class="gl-toolbar" id="bar" role="group" aria-label="Trip">
        <strong data-toolbar-title>Trip</strong>
        <div class="gl-control-group" aria-label="File"><button id="save">Save</button></div>
        <div class="gl-control-group" aria-label="Copies" data-overflow-only hidden>
          <button id="duplicate">Duplicate trip</button>
        </div>
        <button id="more" data-more hidden>More</button>
      </div>`});
    if (!/^[a-z-]+\.(css|mjs)$/.test(file)) return route.abort();
    return route.fulfill({path:join(folder,file)});
  });
  await page.goto("https://overflow.test/");
  await page.evaluate(async rtl=>{
    const {mountToolbar} = await import("/toolbar.mjs");
    const bar = document.querySelector("#bar");
    bar.dir = rtl ? "rtl" : "ltr";
    window.actions = [];
    bar.addEventListener("click",event=>{
      if (event.target.closest(".gl-control-group")) actions.push(event.target.id);
    });
    window.tool = mountToolbar(bar,{placement:"topBarTrailing",titleWidth:114});
    window.dialog = bar.querySelector("dialog");
    window.resize = width=>{
      bar.style.width = width+"px";
      tool.refresh({live:true});
    };
    window.frames = async n=>{while (n--) await new Promise(requestAnimationFrame);};
    window.finish = () => document.getAnimations().forEach(a=>a.finish());
  },rtl);
}

// Count only placements initiated by the library after native observers settle.
// The opener remains fixed and the menu remains open throughout the interval.
async function idle(page) {
  const reads = await page.evaluate(async () => {
    await frames(8);
    let count = 0;
    const measure = dialog.getBoundingClientRect;
    dialog.getBoundingClientRect = function() { ++count; return measure.call(this); };
    await frames(16);
    delete dialog.getBoundingClientRect;
    if (!dialog.open) throw Error("Dialog closed during idle sampling");
    return count;
  });
  if (before) assert(reads>=15,reads);
  else assert.equal(reads,0);
  return reads;
}

// The same cramped split pane has More in both builds. Also check a move
// without a resize, since an idle popup must still track its launcher.
async function positioning(page,{model,width}) {
  await page.evaluate(()=>resize(142));
  await page.locator("#more").tap();
  await page.evaluate(()=>finish());
  const measured = await page.locator("dialog").evaluate(node=>node.getBoundingClientRect().width);
  const reference = settled[model].samples[0][1];
  assert.equal(measured,before && model==="iPad" ? 240 : reference);
  const reads = await idle(page);
  const shift = await page.evaluate(async ()=>{
    const top = dialog.getBoundingClientRect().top;
    bar.style.transform = "translateY(21px)";
    await frames(6);
    return dialog.getBoundingClientRect().top-top;
  });
  assert(Math.abs(shift-21)<.1,shift);
  await page.keyboard.press("Escape");
  await page.evaluate(width=>{finish();bar.style.transform="";resize(width);},width);
  return {measured,reference,reads,shift};
}

// Use a synthetic contact for the late browser click and seek the pressure
// effect synchronously. The two real taps below use Playwright's touch route.
async function interruptedSlide(page,{width,rtl}) {
  const gesture = await page.evaluate(width=>{
    resize(142);
    const at = node=>{
      const b = node.getBoundingClientRect();
      return {clientX:b.x+b.width/2,clientY:b.y+b.height/2};
    };
    const send = (type,p)=>more.dispatchEvent(new PointerEvent(type,
      {...p,pointerType:"touch",pointerId:17,isPrimary:true,button:0,
       buttons:type==="pointerup"?0:1,bubbles:true,cancelable:true}));
    const origin = at(more);
    send("pointerdown",origin);
    const pressure = more.getAnimations().find(a=>a.effect.getKeyframes().some(k=>k.scale));
    if (pressure) { pressure.pause(); pressure.currentTime=150; }
    const raised = more.getBoundingClientRect().width/44;
    send("pointermove",{...origin,clientY:origin.clientY+20});
    const reveal = dialog.getAnimations().find(a=>a.effect.getKeyframes().some(k=>k.clipPath));
    const duration = reveal?.effect.getTiming().duration ?? 0;
    finish();
    const [primary,custom] = dialog.querySelectorAll("button");
    const preview = [];
    for (const button of [custom,primary,custom]) {
      send("pointermove",at(button));
      preview.push(dialog.querySelector("[data-gl-preview]")?.textContent);
    }
    const release = at(custom);
    resize(width);
    send("pointerup",release);
    more.dispatchEvent(new MouseEvent("click",{...release,bubbles:true,cancelable:true,detail:1}));
    finish();
    return {raised:+raised.toFixed(2),duration,preview,
      cancelled:!dialog.open && !bar.querySelector("[data-gl-sliding],[data-gl-preview],[data-gl-menu-pressed]")};
  },width);
  assert.equal(gesture.duration,rtl ? 0 : 400);
  assert.equal(gesture.raised,rtl ? 1 : 1.13);
  assert.deepEqual(gesture.preview,["Duplicate trip","Save","Duplicate trip"]);
  assert(gesture.cancelled);
  return gesture;
}

async function replay(page,trial) {
  const {width,rtl} = trial;
  const more = page.locator("#more");
  const key = name=>page.keyboard.press(name);
  const focus = async name=>assert.equal(await page.evaluate(()=>document.activeElement.textContent),name);
  const actions = async names=>assert.deepEqual(await page.evaluate(()=>window.actions),names);
  const check = async () => assert.equal(await more.getAttribute("aria-expanded"),"false");
  const full = await page.locator(".gl-control-group:not([hidden]) > button, #more:not([hidden])").allTextContents();
  const anchored = await positioning(page,trial);
  await page.evaluate(()=>{duplicate.setAttribute("aria-pressed","true");resize(142);});
  await more.click();
  const toggled = page.getByRole("menuitemcheckbox");
  const name = await toggled.ariaSnapshot();
  assert(await toggled.evaluate(el=>getComputedStyle(el,"::after").content.includes("✓")));
  await key("Escape");
  if (before) {
    assert.deepEqual(full,["Save","Duplicate trip"]);
    return {full,anchored,name};
  }
  assert.equal(name,'- menuitemcheckbox "Duplicate trip" [checked]');
  await page.evaluate(width=>{duplicate.removeAttribute("aria-pressed");resize(width);},width);
  assert.deepEqual(full,["Save","More"]);
  await more.tap();
  await page.evaluate(()=>finish());
  const box = await page.evaluate(()=>{
    const b = dialog.getBoundingClientRect();
    const a = more.getBoundingClientRect();
    const el = dialog.querySelector("button");
    const row = el.getBoundingClientRect();
    return {width:b.width,radius:parseFloat(getComputedStyle(dialog).borderRadius),
      inset:Math.abs(bar.dir==="rtl" ? b.left-a.left : b.right-a.right),
      target:row.height>=44 && row.width>=44 && document.elementFromPoint(row.x+row.width/2,row.y+row.height/2)===el,
      expanded:more.getAttribute("aria-controls")===dialog.id && more.getAttribute("aria-expanded")==="true"};
  });
  assert(box.target && box.expanded && box.inset<=1,JSON.stringify(box));
  assert.equal(box.radius,width===402 ? 32 : 24);
  assert.equal(box.width,anchored.reference);
  await focus("Duplicate trip");
  await page.getByRole("menuitem",{name:"Duplicate trip"}).tap();
  await actions(["duplicate"]);
  await focus("More");
  await check();
  await page.evaluate(()=>finish());

  const sweep = await page.evaluate(()=>{
    const counts = {primary:0,collapsed:0};
    const rtl = bar.dir==="rtl";
    for (let width=112;width<=320;width++) {
      resize(width);
      const rect = more.getBoundingClientRect();
      const b = bar.getBoundingClientRect();
      if (!duplicate.parentElement.hidden || rect.width!==44 || rect.height!==44 ||
          rect.left<b.left || rect.right>b.right) throw Error("Invalid geometry at "+width);
      if (!save.parentElement.hidden) {
        const s = save.getBoundingClientRect();
        const gap = rtl ? s.left-rect.right : rect.left-s.right;
        if (Math.abs(gap-8)>.04) throw Error("Incorrect More gap at "+width);
        counts.primary++;
      } else counts.collapsed++;
    }
    return counts;
  });
  assert(sweep.primary && sweep.collapsed);
  await page.evaluate(()=>{save.focus();resize(142);});
  await focus("More");
  await key("ArrowDown");
  await focus("Save");
  await key("End");
  await focus("Duplicate trip");
  // Expanding during Space must retire the old row without firing its action.
  await page.keyboard.down("Space");
  await page.evaluate(width=>resize(width),width);
  await page.keyboard.up("Space");
  await check();
  await focus("More");
  await actions(["duplicate"]);
  await page.evaluate(()=>resize(142));
  await key("ArrowUp");
  await focus("Duplicate trip");
  await key("Home");
  await focus("Save");
  await page.evaluate(width=>resize(width),width);
  await focus("Save");
  await check();
  const slide = await interruptedSlide(page,trial);
  await actions(["duplicate"]);
  // A dynamic custom group can contain a disabled command and a checkable
  // action. Mutating the command while Space is down retires the old row.
  await page.evaluate(()=>{
    duplicate.parentElement.insertAdjacentHTML("afterend",
      '<div class="gl-control-group" aria-label="View" data-overflow-only hidden>'+
      '<button id="locked" disabled>Locked</button>'+
      '<button id="grid" aria-pressed="false">Show grid</button></div>');
    tool.refresh();
  });
  await more.focus();
  await key("ArrowUp");
  await focus("View");
  await key(rtl?"ArrowLeft":"ArrowRight");
  await focus("Show grid");
  assert(await page.getByRole("menuitem",{name:"Locked"}).isDisabled());
  const row = page.getByRole("menuitemcheckbox");
  assert.equal(await row.getAttribute("aria-checked"),"false");
  await page.keyboard.down("Space");
  await page.evaluate(()=>{grid.textContent="Hide grid";grid.setAttribute("aria-pressed","true");});
  await page.keyboard.up("Space");
  await actions(["duplicate"]);
  await focus("Hide grid");
  assert.equal(await row.getAttribute("aria-checked"),"true");
  let exposed;
  if (page.context().browser().browserType().name()==="chromium") {
    const session = await page.context().newCDPSession(page);
    const {nodes} = await session.send("Accessibility.getFullAXTree");
    await session.detach();
    const one = (role,name)=>{
      const matches = nodes.filter(n=>!n.ignored && n.role.value===role && n.name.value===name);
      assert.equal(matches.length,1,role+" "+name);
      return Object.fromEntries(matches[0].properties.map(p=>[p.name,p.value.value]));
    };
    const grid = one("menuitemcheckbox","Hide grid");
    exposed = {modal:one("dialog","More").modal,disabled:one("menuitem","Locked").disabled,
      focused:grid.focused,checked:grid.checked};
    one("menu","View");
    assert.deepEqual(exposed,{modal:true,disabled:true,focused:true,checked:"true"});
  }
  await key(rtl?"ArrowRight":"ArrowLeft");
  await focus("View");
  await key("Enter");
  await focus("Hide grid");
  await key("Space");
  await check();
  await focus("More");
  await actions(["duplicate","grid"]);

  // Remove every custom command while More is open. Save remains inline.
  await more.click();
  await page.evaluate(()=>{
    for (const el of bar.querySelectorAll("[data-overflow-only] button")) el.hidden=true;
    tool.refresh();
  });
  await focus("Save");
  assert(await more.isHidden());
  await check();
  const long = await page.evaluate(async ()=>{
    document.documentElement.style.fontSize="200%";
    duplicate.hidden=false;
    duplicate.textContent="نسخ تفاصيل الرحلة إلى مكتبة الأماكن المحفوظة";
    tool.refresh();
    await frames(2);
    return duplicate.textContent;
  });
  await more.tap();
  await page.evaluate(()=>finish());
  const localized = page.getByRole("menuitem",{name:long});
  assert(await localized.evaluate(el=>el.scrollWidth<=el.clientWidth &&
    el.getBoundingClientRect().width>=44 && el.getBoundingClientRect().height>=44));
  await localized.tap();
  await actions(["duplicate","grid","duplicate"]);
  await check();
  await page.evaluate(()=>tool.destroy());
  assert(await page.locator("#duplicate").isHidden());
  assert.equal(await page.locator("dialog").count(),0);
  return {full,anchored,name,box,sweep,slide,exposed,actions:await page.evaluate(()=>window.actions)};
}

const report = {};
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const data = report[engine.name()] = {version:browser.version(),runs:[]};
    for (const trial of cases) {
      const {width,height,scale,mode,rtl} = trial;
      const page = await browser.newPage({viewport:{width,height},deviceScaleFactor:scale,
        hasTouch:true,colorScheme:mode,reducedMotion:rtl?"reduce":"no-preference"});
      page.setDefaultTimeout(5000);
      await install(page,rtl);
      const result = await replay(page,trial);
      data.runs.push({...trial,...result});
      assert.deepEqual(await page.pageErrors(),[]);
      await page.close();
    }
  } finally {await browser.close();}
}
console.log(JSON.stringify(report,null,2));
