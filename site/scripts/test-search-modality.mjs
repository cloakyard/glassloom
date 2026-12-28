// Run node site/scripts/test-search-modality.mjs from the repository root.
// Set GLASSLOOM_WEB_PACKAGE to an extracted package to test the release ZIP.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

function observe() {
  const bar = document.querySelector(".bar");
  const search = bar.querySelector("[aria-label=Search]");
  const changes = [], clicks = [];
  let space, contact;
  new MutationObserver(records=>{
    for (const record of records) changes.push(record.oldValue);
  }).observe(bar,{attributeFilter:["data-gl-tab-search"],attributeOldValue:true});
  search.addEventListener("pointerup",event=>{
    if (event.isTrusted && event.pointerType==="touch") contact = event.timeStamp;
  });
  search.addEventListener("keydown",event=>{
    if (event.key!==" " || event.repeat || !event.isTrusted) return;
    space = {gap:Math.round(event.timeStamp-contact),held:false};
    requestAnimationFrame(()=>{ if (space) space.held = search.matches(":active"); });
  });
  search.addEventListener("keyup",event=>{
    if (event.key===" " && event.isTrusted && space) space.released = search.matches(":active");
  });
  bar.addEventListener("click",event=>{
    const button = event.target.closest("button[aria-label]");
    if (button) clicks.push([button.getAttribute("aria-label"),event.isTrusted,event.detail!==0]);
  },true);
  window.readSearch = ()=>new Promise(resolve=>requestAnimationFrame(()=>{
    resolve({from:changes.splice(0),stage:bar.dataset.glTabSearch,clicks:clicks.splice(0),space,
      focus:document.activeElement.getAttribute("aria-label"),query:bar.querySelector("input").value,
      route:bar.querySelector("[aria-selected=true]")?.id,title:document.querySelector("h1").textContent});
    space = undefined;
  }));
}

// Playwright can split an actual single-finger tap into press and lift
// through Chromium's input channel. The original target may be inert by
// release, or it may already have returned to the same position.
async function interruptSearch(page,phone,search,check) {
  const cdp = await page.context().newCDPSession(page);
  const press = key=>page.keyboard.press(key);
  const modes = ["replace","restore","disable","back"];
  if (phone) modes.push("close");
  modes.push("opening");
  for (const mode of modes) {
    await page.emulateMedia({reducedMotion:mode==="opening"?"no-preference":"reduce"});
    let button = search;
    if (mode==="back") {
      await search.tap();
      await check(["tabs"],"selected");
      button = page.locator("[data-gl-search-back]");
    } else if (mode==="close") {
      await search.tap();
      await page.locator("#coast-query").tap();
      await check(["tabs","selected"],"editing","Find places");
      button = page.locator("[data-gl-search-close]");
    }
    await button.focus();
    const box = await button.boundingBox();
    await page.evaluate(()=>{
      window.release = null;
      window.addEventListener("touchend",e=>{window.release = [e.isTrusted,e.defaultPrevented];},{once:true});
    });
    await cdp.send("Input.dispatchTouchEvent",{type:"touchStart",
      touchPoints:[{x:box.x+box.width/2,y:box.y+box.height/2}]});
    if (mode==="disable") {
      await button.evaluate(el=>{
        el.setAttribute("aria-disabled","true");
        el.removeAttribute("aria-disabled");
      });
      await check([]);
    } else if (mode==="back") {
      await press("Escape");
      await press("Enter");
      await check(["selected","tabs"],"selected");
    } else if (mode==="close") {
      await press("Escape");
      await check(["editing"]);
    } else {
      await press("Enter");
      await check(["tabs"],"selected");
      if (mode==="restore") {
        await press("Escape");
        await check(["selected"]);
      }
    }
    await cdp.send("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
    const selected = mode==="replace" || mode==="back" || mode==="opening";
    const {clicks} = await check([],selected?"selected":"tabs");
    assert.deepEqual(clicks,[],mode+" generated a late compatibility click");
    assert.deepEqual(await page.evaluate(()=>window.release),[true,true]);
    if (selected) {
      await press("Escape");
      await check(["selected"]);
    }
  }
  await cdp.detach();
}

// A tab press starts inside the dock while keyboard focus is on its
// sibling Back button. A later lift must respect the keyboard decision.
async function interruptTablet(page,engine,search,check) {
  const cdp = engine===chromium ? await page.context().newCDPSession(page) : null;
  const guide = page.locator("#guide");
  const dock = page.locator(".gl-destinations");
  for (const reduced of [false,true]) {
    await page.emulateMedia({reducedMotion:reduced?"reduce":"no-preference"});
    for (const key of ["Space","Enter","Escape","Tab"]) {
      await search.tap();
      await page.waitForFunction(()=>document.querySelector(".bar").style.getPropertyValue("--gl-search-fold")==="1");
      await check(["tabs"],"selected");
      const box = await guide.boundingBox();
      const point = {x:box.x+box.width/2,y:box.y+box.height/2};
      const touch = down=>cdp ? cdp.send("Input.dispatchTouchEvent",{
        type:down?"touchStart":"touchEnd",touchPoints:down?[point]:[],
      }) : guide.evaluate((el,{down,x,y})=>{
        el.dispatchEvent(new PointerEvent(down?"pointerdown":"pointerup",{bubbles:true,cancelable:true,
          pointerType:"touch",pointerId:17,isPrimary:true,clientX:x,clientY:y,button:0,buttons:+down}));
      },{down,...point});
      await page.evaluate(()=>{
        window.contacts = [];
        for (const type of ["pointerdown","pointerup"]) window.addEventListener(type,e=>{
          window.contacts.push([type,e.pointerType,e.isTrusted]);
          if (type==="pointerdown") window.heldTab = e.target.closest('[role=tab]')?.id;
        },{once:true,capture:true});
      });
      await touch(true);
      await page.waitForTimeout(60);
      assert(await dock.evaluate(el=>el.hasAttribute("data-gl-pressed")),"Missing tablet press");
      if (!reduced) assert(await dock.evaluate(el=>el.hasAttribute("data-gl-accessory-grip")),"Missing Search grip");
      await page.keyboard.press(key);
      const stage = key==="Escape"?"selected":key==="Tab"?"editing":"tabs";
      const focus = stage==="editing"?"Find places":undefined;
      await check(key==="Escape"?[]:["selected"],stage,focus);
      assert.equal(await dock.evaluate(el=>el.hasAttribute("data-gl-pressed")),false,key+" did not cancel the hold");
      // The composited marker can still be moving. Its underlying target
      // must already point at Route when Back has left Search.
      if (stage==="tabs") assert(await dock.evaluate(el=>{
        const marker = el.querySelector(".gl-selection");
        const x = new DOMMatrixReadOnly(marker.style.transform).m41;
        const left = el.getBoundingClientRect().left + el.clientLeft;
        return Math.abs(left+x-el.querySelector("#route").getBoundingClientRect().left)<.1;
      }),key+" left the marker heading toward Search");
      await touch(false);
      // The Chromium path also delivers the browser's compatibility
      // mouse events. A cancelled contact must never take focus back.
      await check([],stage,focus);
      assert.equal(await page.evaluate(()=>window.heldTab),"guide");
      assert.deepEqual(await page.evaluate(()=>window.contacts),
        [["pointerdown","touch",!!cdp],["pointerup","touch",!!cdp]]);
      await page.waitForFunction(()=>!document.querySelector(
        ".gl-destinations:is([data-gl-pressed],[data-gl-accessory-grip],[data-gl-tracking])"));
      await check([],stage,focus);
      if (stage!=="tabs") {
        await page.keyboard.press("Escape");
        await check([stage]);
      }
    }
  }
}

// A consumer can reserve arrows on a focused tab. Composition can also
// own a key even when the event's isComposing flag is absent.
async function keyboardReturn(page,phone,search,check) {
  const route = page.locator("#route");
  const choice = page.getByRole("button",{name:"Lake Cove",exact:true});
  const press = key=>page.keyboard.press(key);
  for (const reducedMotion of ["no-preference","reduce"]) {
    await page.emulateMedia({reducedMotion});
    await search.focus();
    await press("Enter");
    await check(["tabs"],"selected");
    await choice.focus();
    await press("Enter");
    await check(["selected"]);
    if (phone) continue;

    await press("Enter");
    await check(["tabs"],"selected");
    await route.focus();
    const untouched = async()=>{
      await check([],"selected",null);
      assert.equal(await page.evaluate(()=>document.activeElement.id),"route");
    };
    await route.evaluate(tab=>tab.addEventListener("keydown",e=>e.preventDefault(),{once:true}));
    await press("ArrowRight");
    await untouched();
    await route.dispatchEvent("compositionstart");
    await press("Home");
    await untouched();
    await route.dispatchEvent("compositionend");
    await route.evaluate(tab=>tab.dispatchEvent(new KeyboardEvent("keydown",
      {key:"End",keyCode:229,bubbles:true,cancelable:true})));
    await untouched();
    // A fresh key must still select a destination, dismiss Search and
    // leave roving focus on the tab after a round trip.
    await press("ArrowRight");
    assert.equal(await page.evaluate(()=>document.activeElement.id),"saved");
    await press("ArrowLeft");
    await check(["selected"],"tabs",null);
    assert.equal(await page.evaluate(()=>document.activeElement.id),"route");
  }
}

async function exercise(engine,browser,folder,width) {
  const phone = width===402;
  const page = await browser.newPage({viewport:{width,height:phone?874:1180},hasTouch:true,
    isMobile:engine!==firefox,deviceScaleFactor:phone?3:2});
  page.setDefaultTimeout(5000);
  try {
    await page.addInitScript(disableGlassAPIs);
    await page.route("http://localhost/**",route=>
      route.fulfill({path:join(folder,new URL(route.request().url()).pathname)}));
    await page.goto("http://localhost/explore.html");
    await page.waitForSelector(".bar[data-gl-tab-search=tabs]:not([inert])");
    const search = page.locator("[aria-label=Search]");
    const input = page.locator("#coast-query");
    const read = ()=>page.evaluate(()=>window.readSearch());
    const press = (key,delay=0)=>page.keyboard.press(key,{delay});
    await page.locator("#route").tap();
    await search.tap();
    await input.tap();
    await page.keyboard.type("Lake Cove");
    await page.evaluate(observe);
    async function check(from,stage="tabs",focus=stage==="tabs"?"Search":"Back to tabs") {
      const {space,clicks,...state} = await read();
      assert.deepEqual(state,{from,stage,focus,query:"Lake Cove",route:"route",title:"Lake Cove"},
        JSON.stringify({width,space,clicks,state}));
      return {space,clicks};
    }
    // Return is still down when submission restores focus. Repeated
    // keydowns must not trigger Search, Back, or another result.
    for (const [from,to] of [["editing","tabs"],["tabs","selected"],["selected","tabs"]]) {
      await page.keyboard.down("Enter");
      await check([from],to);
      for (let i=0;i<2;i++) {
        await page.keyboard.down("Enter");
        const {clicks}=await check([],to);
        assert.deepEqual(clicks,[]);
      }
      await page.keyboard.up("Enter");
      await check([],to);
    }
    const samples = [];
    // Use real browser time. The touch highlight expires independently
    // of the JS clock. No layout checks between the tap and the hold.
    for (let i=0;i<3;i++) {
      if (i===2) await page.emulateMedia({reducedMotion:"reduce"});
      await search.tap();
      await press("Escape");
      await press("Space",180);
      const {space,clicks} = await check(["tabs","selected","tabs"],"selected");
      const recovered = clicks.length===1;
      assert.deepEqual(clicks,recovered ? [["Search",true,true]] : [["Search",true,true],["Search",true,false]]);
      if (recovered) assert(space.held && !space.released,"Recovery requires observable loss of :active");
      samples.push({...space,recovered});
      await press("Escape");
      await check(["selected"]);
    }

    // Only the intentionally late compatibility clicks are dispatched
    // by the test. Neither format may reopen Search after dismissal.
    const late = kind=>search.evaluate((button,kind)=>{
      const args = {bubbles:true,cancelable:true,detail:1};
      button.dispatchEvent(kind==="touch" ? new PointerEvent("click",{...args,pointerType:"touch"})
        : new MouseEvent("click",args));
    },kind);
    for (const kind of ["touch","mouse"]) {
      await late(kind);
      await check([]);
    }
    // Fresh input after the delayed click must still work. Space in
    // the native input edits the query. Escape restores Search focus.
    await search.tap();
    await input.tap();
    await input.selectText();
    await page.keyboard.type("Lake");
    await press("Space");
    await page.keyboard.type("Cove");
    await check(["tabs","selected"],"editing","Find places");
    await press("Escape");
    await check(["editing"]);

    for (const mode of ["prevented","disabled","repeat","late"]) {
      await search.tap();
      await press("Escape");
      if (mode==="prevented") await page.evaluate(()=>{
        document.addEventListener("keyup",e=>e.preventDefault(),{once:true});
      });
      await page.keyboard.down("Space");
      if (mode==="disabled") await search.evaluate(el=>el.setAttribute("aria-disabled","true"));
      if (mode==="repeat") await page.keyboard.down("Space");
      if (mode==="late") await late("mouse");
      await page.waitForTimeout(180);
      await page.keyboard.up("Space");
      if (mode==="repeat" || mode==="late") {
        await check(["tabs","selected","tabs"],"selected");
        await page.keyboard.down("Space");
        await press("Escape");
        await page.keyboard.up("Space");
        await check(["selected"]);
      } else {
        await check(["tabs","selected"]);
        if (mode==="disabled") await search.evaluate(el=>el.removeAttribute("aria-disabled"));
      }
    }
    await press("Space");
    await check(["tabs"],"selected");
    await press("Enter");
    await check(["selected"]);
    if (phone) {
      // A composition can end via blur without a compositionend. The
      // editor must not keep Escape from the newly focused Close button.
      await search.tap();
      await input.tap();
      await input.dispatchEvent("compositionstart");
      await page.locator("[data-gl-search-close]").focus();
      await press("Escape");
      await check(["tabs","selected","editing"]);
    }
    if (engine===chromium) await interruptSearch(page,phone,search,check);
    if (!phone) await interruptTablet(page,engine,search,check);
    await keyboardReturn(page,phone,search,check);
    assert.deepEqual(await page.pageErrors(),[]);
    return {width,samples};
  } finally { await page.close(); }
}

// Keep the real shader pending while a finger opens Search. Becoming live
// must not restart the editor, collapse a selection, or replay the submit.
async function lateGlass(browser,folder,width) {
  const phone = width===402;
  const page = await browser.newPage({viewport:{width,height:phone?874:1180},
    hasTouch:true,isMobile:true,deviceScaleFactor:phone?3:2});
  page.setDefaultTimeout(10000);
  let release;
  const gate = new Promise(resolve=>{release=resolve;});
  try {
    await page.addInitScript(()=>Object.defineProperty(navigator,"gpu",{value:undefined}));
    await page.route("http://localhost/**",async route=>{
      const path = new URL(route.request().url()).pathname;
      if (path.endsWith(".wgsl")) await gate;
      await route.fulfill({path:join(folder,path)});
    });
    await Promise.all([page.waitForRequest("**/*.wgsl"),page.goto("http://localhost/explore.html")]);
    await page.evaluate(()=>{
      const input = document.querySelector("#coast-query"), touches = [];
      let blurs = 0;
      input.addEventListener("blur",()=>blurs++);
      window.addEventListener("pointerdown",e=>touches.push(e.isTrusted && e.pointerType==="touch"));
      window.readEdit = () => ({
        touches,blurs,focused:document.activeElement===input,query:input.value,
        selection:[input.selectionStart,input.selectionEnd,input.selectionDirection],
        boxes:[input.parentElement,input,document.querySelector(".results button")].map(el=>{
          const {x,y,width,height} = el.getBoundingClientRect();
          return [x,y,width,height];
        }),
      });
    });
    await page.locator("#route").tap();
    await page.getByRole("button",{name:"Search",exact:true}).tap();
    await page.locator("#coast-query").tap();
    await page.keyboard.type("Lake Co");
    await page.keyboard.press("Shift+ArrowLeft");
    await page.keyboard.press("Shift+ArrowLeft");
    await page.waitForFunction(()=>document.querySelector(".bar").style.getPropertyValue("--gl-search-edit")==="1");
    await page.evaluate(observe);
    const {boxes,...state} = await page.evaluate(()=>window.readEdit());
    assert.deepEqual(state,{touches:[true,true,true],blurs:0,focused:true,query:"Lake Co",selection:[5,7,"backward"]});
    assert(await page.evaluate(()=>document.querySelector("#coast > canvas+canvas").hidden));
    release();
    await page.waitForSelector('#coast[data-renderer="WebGL 2"] .bar[data-gl-tab-search=editing] '+
      '[data-gl-search-field][data-gl-live]');
    assert(await page.locator("#coast > canvas+canvas").isVisible());
    assert.deepEqual(await page.evaluate(()=>window.readEdit()),{boxes,...state});
    await page.keyboard.type("Cove");
    await page.keyboard.down("Enter");
    await page.keyboard.down("Enter");
    await page.keyboard.up("Enter");
    const {space,...result} = await page.evaluate(()=>window.readSearch());
    assert.deepEqual(result,{from:["editing"],stage:"tabs",focus:"Search",query:"Lake Cove",
      route:"route",title:"Lake Cove",clicks:[]});
    assert.deepEqual(await page.pageErrors(),[]);
    return {field:boxes[0],input:boxes[1],result:boxes[2]};
  } finally { release(); await page.close(); }
}

async function run(engine,folder) {
  const browser = await engine.launch();
  try {
    for (const width of [402,820]) {
      try {
        const result = await exercise(engine,browser,folder,width);
        if (engine===chromium) result.webglEdit = await lateGlass(browser,folder,width);
        console.log(JSON.stringify({engine:engine.name(),version:browser.version(),...result}));
      } catch (error) { throw new Error(engine.name()+" "+width,{cause:error}); }
    }
  } finally { await browser.close(); }
}

const supplied = process.env.GLASSLOOM_WEB_PACKAGE;
const scratch = supplied ? null : await mkdtemp(join(tmpdir(),"glassloom-search-modality-"));
try {
  const folder = supplied ? resolve(supplied) : join(scratch,"web");
  if (!supplied) execFileSync(process.execPath,[fileURLToPath(new URL("../../ports/web/build.mjs",import.meta.url)),folder]);
  const runs = await Promise.allSettled([chromium,firefox,webkit].map(engine=>run(engine,folder)));
  const failures = runs.filter(r=>r.status==="rejected").map(r=>r.reason);
  if (failures.length) throw new AggregateError(failures,"Search input checks failed");
} finally {
  if (scratch) await rm(scratch,{recursive:true,force:true});
}
