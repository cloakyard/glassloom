import {waitForPresentation} from "./presentation-ready.mjs";
import assert from "node:assert/strict";
import {checkDividers} from "./test-divider-touch.mjs";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const url = name => new URL("/showcase/"+name+"/",process.env.SITE_URL || "http://localhost:4321").href;

// Deliver the same contact IDs and interruptions on all three engines, then
// compare with a separate Chromium touchscreen run through browser input.
async function gesture(target, from, to, finish = "release", pointerType = "touch") {
  await target.evaluate((el,{from,to,finish,pointerType}) => {
    const r = el.getBoundingClientRect();
    const point = (type, fraction, extra = {}) => el.dispatchEvent(new PointerEvent(type,{
      bubbles:true,cancelable:true,pointerType,pointerId:41,isPrimary:true,
      clientX:r.left+fraction*r.width,clientY:r.top+r.height*.5,...extra,
    }));
    if (finish === "late") {
      point("pointermove",to);
      point("pointerup",to);
      return;
    }
    point("pointerdown",from);
    point("pointermove",to);
    if (finish === "hold") return;
    if (finish === "palm") {
      point("pointerdown",.05,{pointerType:"touch",pointerId:42});
      point("pointermove",.95,{pointerType:"touch",pointerId:42});
      point("pointerup",.95,{pointerType:"touch",pointerId:42});
    }
    if (finish === "barrel") point("pointermove",.75,{buttons:3,button:2});
    if (finish === "second") point("pointerdown",.5,{pointerId:42,isPrimary:false});
    if (finish === "escape") el.dispatchEvent(new KeyboardEvent("keydown",{key:"Escape",bubbles:true}));
    if (finish === "cancel") point("pointercancel",to);
    if (finish === "lost") point("lostpointercapture",to);
    if (finish === "resize") window.dispatchEvent(new Event("resize"));
    if (finish === "reverse") point("pointermove",from);
    point("pointerup",finish === "reverse" ? from : to);
  },{from,to,finish,pointerType});
}

async function picker(page) {
  const group = page.getByRole("radiogroup",{name:"Notification sound"});
  const option = name => group.getByRole("radio",{name});
  const bell = option("Bell"), drop = option("Drop"), ping = option("Ping");
  const sound = page.locator("output[name=sound]");
  await group.evaluate(el => el.scrollIntoView({block:"center",behavior:"instant"}));
  const sizes = await group.evaluate(el => {
    if (!matchMedia("(any-pointer: coarse)").matches) return null;
    return [...el.children,el.closest("form").elements.repeats].map(button => {
      const box = button.getBoundingClientRect();
      return [Math.floor(box.width), Math.floor(box.height)];
    });
  });
  if (sizes) assert(sizes.every(([w,h]) => Math.min(w,h) >= 44),JSON.stringify(sizes));
  async function check(name) {
    assert.equal(await sound.innerText(),name);
    assert.equal(await group.locator('[aria-checked=true]').innerText(),name);
    assert.equal(await group.locator('[tabindex="0"]').innerText(),name);
    assert.equal(await group.locator("[data-pressed]").count(),0);
  }
  await ping.tap({position:{x:4,y:4}});
  await check("Ping");
  const interrupted = ["second","lost","escape","resize","cancel"];
  for (const finish of interrupted) {
    await gesture(bell,.5,.5,finish);
    await check("Ping");
  }
  // The next two probes require an uncovered Bell label. Before the
  // spring lands, a press there can legitimately catch the moving face.
  await page.waitForFunction(el=>el.style.getPropertyValue("--gl-index")==="2" &&
    el.style.getPropertyValue("--gl-lift")==="0",await group.elementHandle());
  // A small drift across a shared boundary cancels regardless of the host.
  await gesture(bell,.97,1.03);
  await check("Ping");
  // A standalone unselected label cannot start a drag. In a scrolling
  // host it can land on a label without picking up the selected face.
  const standalone = await page.addStyleTag({content:"html, body {overflow:hidden !important}"});
  await gesture(bell,.5,1.5,"reverse");
  await check("Ping");
  await standalone.evaluate(el => el.remove());
  await gesture(bell,.5,1.5,"reverse");
  await check("Bell");
  await ping.tap();
  await gesture(ping,.5,-.5,"reverse");
  await check("Ping");
  await gesture(drop,.5,.5,"hold");
  assert.equal(await group.locator("[data-pressed]").innerText(),"Drop");
  await page.keyboard.press("d");
  await gesture(drop,.5,.5,"late");
  await check("Ping");
  await page.keyboard.press("d");
  await gesture(bell,.5,.5,"hold");
  await page.keyboard.press("ArrowLeft");
  await gesture(bell,.5,.5,"late");
  await page.keyboard.press("Space");
  await check("Drop");
  await gesture(drop,.5,.5,"hold");
  await gesture(drop,.5,.5,"cancel");
  await bell.evaluate(el => el.click());
  await check("Bell");
  await gesture(bell,.5,1.5,"release","pen");
  await check("Drop");
  return {minimumTarget:sizes ? Math.min(...sizes.flat()) : null,interrupted,
    boundaryCancelled:true,disabledDuringPress:true,keyboard:"Drop",assistiveClick:"Bell",penDrag:"Drop"};
}

async function slider(page) {
  await page.goto(url("web"));
  const volume = page.locator("#volume");
  await volume.waitFor();
  await volume.evaluate(el => {
    window.log = [];
    for (const type of ["input","change"]) el.addEventListener(type,() => window.log.push(type+" "+el.value));
  });
  const events = () => page.evaluate(() => window.log.splice(0));
  const bounds = await volume.boundingBox();
  await volume.tap({position:{x:bounds.width*.8,y:12}});
  assert.equal(await volume.getAttribute("aria-valuetext"),"80%");
  assert.deepEqual(await events(),["input 0.8","change 0.8"]);
  const cancelled = ["cancel","lost","second","escape","resize"];
  for (const finish of cancelled) {
    await gesture(volume,.8,.2,finish);
    assert.deepEqual(await events(),["input 0.2","input 0.8"],finish);
    assert.equal(await volume.getAttribute("aria-valuetext"),"80%");
  }
  await gesture(volume,.8,-.2);
  assert.deepEqual(await events(),["input 0","change 0"]);
  await volume.evaluate(el => { el.dir = "rtl"; });
  await gesture(volume,1,-.1);
  assert.equal(await volume.inputValue(),"1");
  assert.deepEqual(await events(),["input 1","change 1"]);
  // Leave horizontal RTL key conventions to the native range. ArrowDown
  // decreases the value in all engines after a mirrored touch drag.
  await volume.press("ArrowDown");
  assert.equal(await volume.getAttribute("aria-valuetext"),"90%");
  await volume.evaluate(el => { el.dir = "ltr"; });
  await volume.click({position:{x:bounds.width*.5,y:10}});
  assert.equal(await volume.getAttribute("aria-valuetext"),"50%");
  await events();
  await gesture(volume,.5,.8,"hold");
  await volume.press("ArrowDown");
  await gesture(volume,.8,.2,"late");
  assert.deepEqual(await events(),["input 0.8","input 0.7","change 0.7"]);
  assert.equal(await volume.getAttribute("aria-valuetext"),"70%");
  await gesture(volume,.7,1,"hold");
  await volume.press("End");
  await page.waitForFunction(() => window.log.includes("change 1"));
  await gesture(volume,1,.2,"late");
  assert.deepEqual(await events(),["input 1","change 1"]);
  assert.equal(await volume.inputValue(),"1");
  await gesture(volume,1,.2,"lost","pen");
  assert.deepEqual(await events(),["input 0.2","input 1"]);
  await gesture(volume,1,.4,"release","pen");
  assert.deepEqual(await events(),["input 0.4","change 0.4"]);
  await gesture(volume,.4,.7,"palm","pen");
  assert.deepEqual(await events(),["input 0.7","change 0.7"]);
  await gesture(volume,.7,.2,"barrel","pen");
  assert.deepEqual(await events(),["input 0.2","input 0.7"]);
  assert.equal(await volume.getAttribute("aria-valuetext"),"70%");
  return {tap:80,cancelled,ends:[0,100],mirroredKey:90,mouse:50,handedToKey:70,confirmedLimit:100,
    pen:40,palmDuringPen:70,barrelCancelled:true};
}

async function calendar(page) {
  await page.goto(url("almanac"));
  const arrival = page.locator("#arrival"), grid = arrival.locator(".gl-calendar-days");
  const cursor = () => arrival.locator('[tabindex="0"]').getAttribute("data-date");
  const chosen = () => page.locator("#arrival-date").innerText();
  const dates = page.locator("#sessions"), picks = () => dates.getAttribute("data-selection");
  await grid.waitFor();
  const before = await picks();
  await gesture(grid,.82,.22);
  assert.equal(await cursor(),"2024-02-29");
  assert.equal(await chosen(),"2024-01-31");
  for (const finish of ["cancel","second","lost","reverse"]) {
    await gesture(grid,.2,.82,finish);
    assert.equal(await cursor(),"2024-02-29",finish);
  }
  await gesture(grid,.38,.48);
  assert.equal(await cursor(),"2024-02-29");
  const leap = arrival.locator('[data-date="2024-02-29"]');
  const dimensions = await leap.evaluate(el => [el.offsetWidth,el.offsetHeight,el.firstChild.offsetWidth]);
  assert.deepEqual(dimensions,[44,44,30]);
  const viewport = page.viewportSize();
  await page.setViewportSize({width:320,height:640});
  assert(await grid.evaluate(el => document.documentElement.scrollWidth <= innerWidth &&
    [...el.querySelectorAll("button")].every(day => {
      const box = day.getBoundingClientRect();
      return box.width >= 44 && box.height >= 44 && box.left >= 0 && box.right <= innerWidth;
    })), "All seven columns must remain tappable on a narrow phone");
  await leap.tap({position:{x:2,y:2}});
  assert.equal(await chosen(),"2024-02-29");
  await page.setViewportSize(viewport);
  await page.locator("#mirror").tap();
  await gesture(grid,.2,.82);
  assert.equal(await cursor(),"2024-03-15");
  await gesture(grid,.2,.82);
  assert.equal(await cursor(),"2024-03-15");
  await gesture(grid,.82,.2);
  assert.equal(await cursor(),"2024-02-29");
  assert.equal(await chosen(),"2024-02-29");
  assert.equal(await picks(),before);
  const session = dates.locator('[data-date="2024-02-07"]');
  await session.tap({position:{x:41,y:41}});
  assert.equal(await page.locator("#count").innerText(),"3 selected");
  await session.tap();
  assert.equal(await picks(),before);
  await page.locator("#limit").tap();
  assert.equal(await chosen(),"2024-02-05");
  await gesture(grid,.8,.1);
  assert.equal(await cursor(),"2024-02-05");
  assert(await arrival.locator('[data-date="2024-02-14"]').isDisabled());
  return {cell:dimensions.slice(0,2),marker:dimensions[2],edgeTap:true,mirrored:true,bounded:true};
}

async function menus(page) {
  const term = page.locator("#term"), menu = page.locator(".gl-title-menu");
  const row = menu.getByRole("menuitemradio",{name:"Spring studio"});
  const height = el => el.evaluate(button => button.offsetHeight);
  await term.tap();
  const first = await height(row);
  assert(first >= 44);
  // A row can have its final hit box while the opening mask still hides
  // the label. The menu intentionally ignores taps on invisible commands.
  await waitForPresentation(menu);
  await row.tap();
  assert.equal(await term.innerText(),"Spring studio");
  await term.press("ArrowDown");
  const keyboard = await height(row);
  assert(keyboard < first);
  await page.keyboard.press("Escape");
  assert(await term.evaluate(el => document.activeElement === el));
  await term.tap();
  assert.equal(await height(row),first);
  await page.touchscreen.tap(3,5);
  assert(!await menu.isVisible());
  await term.click();
  assert.equal(await height(row),keyboard);
  await page.keyboard.press("Escape");
  await page.goto(url("notebook"));
  const trigger = page.locator("#commands button").first();
  await trigger.tap();
  const popup = page.getByRole("menu");
  assert(await popup.evaluate(el => [...el.querySelectorAll("button")].every(b => b.offsetHeight >= 44)));
  await page.keyboard.press("Escape");
  await trigger.press("ArrowDown");
  assert(!await popup.evaluate(el => el.hasAttribute("data-touch")));
  await page.keyboard.press("Escape");
  return {titleRows:[first,keyboard],outside:true,commandSwitch:true};
}

async function settingsAndSwatches(page) {
  // Use real showcase fields whose input handlers change the scene. A
  // cancelled preview must also restore the value seen by the application.
  for (const [route,selector,output] of [
    ["adaptive","#width","#size"], ["folders","#level","#percent"], ["layers","#gap","#distance"],
    ["layers","#step","#point"],
  ]) {
    await page.goto(url(route));
    const control = page.locator(selector);
    await control.waitFor();
    await control.scrollIntoViewIfNeeded();
    // Adaptive reports measured width in a ResizeObserver. Compare its
    // published layout to the rendered control, including max-width.
    const layoutReady = () => route === "adaptive" && page.waitForFunction(() =>
      document.querySelector("#size").textContent ===
        Math.round(document.querySelector("#controls").getBoundingClientRect().width)+" px");
    await layoutReady();
    const before = await control.inputValue();
    const label = await page.locator(output).textContent();
    await gesture(control,.5,.22,"hold");
    assert.notEqual(await control.inputValue(),before,route);
    await layoutReady();
    assert.notEqual(await page.locator(output).textContent(),label,route);
    await page.keyboard.press("Escape");
    await gesture(control,.5,.84,"late");
    assert.equal(await control.inputValue(),before,route);
    await layoutReady();
    assert.equal(await page.locator(output).textContent(),label,route);
  }
  await page.goto(url("collections"));
  const second = page.locator('#vg [data-gl-index="1"]');
  await second.tap();
  assert.equal(await second.getAttribute("aria-selected"),"true");
  if (await page.evaluate(()=>matchMedia("(any-pointer: coarse)").matches)) {
    const sizes = await page.locator("#board [role=option]").evaluateAll(cells =>
      cells.map(el=>[el.offsetWidth,el.offsetHeight]));
    assert(sizes.length && sizes.every(([w,h])=>w>=44 && h>=44));
  }
  await page.setViewportSize({width:320,height:640});
  await page.goto(url("palette"));
  await page.evaluate(() => { document.documentElement.style.fontSize = "32px"; });
  await page.locator("#details").tap();
  const panel = page.getByRole("dialog");
  assert(await panel.evaluate(el => el.scrollHeight <= el.clientHeight &&
    [...el.querySelectorAll("button,select,input")].every(field => field.offsetHeight >= 44)),
    "Palette controls must fit at 200% text size");
  await page.locator("#done").tap();
}

// Feed touches through browser hit testing, native range defaults, capture,
// scrolling and compatibility clicks. A DOM event alone skips those paths.
async function touchscreen(browser, errors) {
  const page = await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:2,
    hasTouch:true,isMobile:true,colorScheme:"dark"});
  try {
    page.setDefaultTimeout(9000);
    page.on("pageerror",error => errors.push(error.message));
    await page.addInitScript(disableGlassAPIs);
    const session = await page.context().newCDPSession(page);
    async function send(type,...touchPoints) {
      await session.send("Input.dispatchTouchEvent",{type,touchPoints});
    }
    async function points(target) {
      await target.evaluate(el => el.scrollIntoView({block:"center",behavior:"instant"}));
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      const b = await target.boundingBox();
      return (x,dy = 0,id = 1) => ({id,x:b.x+x*b.width,y:b.y+b.height/2+dy});
    }
    await page.goto(url("web"));
    const volume = page.locator("#volume");
    await volume.waitFor();
    const sound = page.locator("output[name=sound]");
    const strip = await points(page.getByRole("radiogroup",{name:"Notification sound"}));
    await send("touchStart",strip(.85));
    await send("touchStart",strip(.85),strip(.15,0,2));
    await send("touchEnd");
    assert.equal(await sound.innerText(),"Bell");
    const standalone = await page.addStyleTag({content:"html, body {overflow:hidden !important}"});
    await send("touchStart",strip(.85));
    await send("touchMove",strip(.5));
    await send("touchEnd");
    assert.equal(await sound.innerText(),"Bell");
    await standalone.evaluate(el => el.remove());
    await send("touchStart",strip(.85));
    await send("touchMove",strip(.5));
    assert.equal(await sound.innerText(),"Bell");
    await send("touchEnd");
    assert.equal(await sound.innerText(),"Drop");
    await send("touchStart",strip(.85));
    await send("touchEnd");
    await page.waitForFunction(() => document.querySelector("output[name=sound]").value === "Ping");
    // Only the selected face can be picked up and moved by touch.
    await send("touchStart",strip(.85));
    await send("touchMove",strip(.5));
    assert.equal(await sound.innerText(),"Ping");
    await send("touchEnd");
    assert.equal(await sound.innerText(),"Drop");
    await send("touchStart",strip(.5));
    await send("touchMove",strip(.85));
    await send("touchEnd");
    assert.equal(await sound.innerText(),"Ping");
    const ring = () => page.locator('.gl-segmented [tabindex="0"]').evaluate(el => {
      const ring = getComputedStyle(el,"::after");
      return getComputedStyle(el).outlineStyle!=="none" || (ring.content!=="none" && ring.outlineStyle!=="none");
    });
    assert(!await ring(),"Touch left a keyboard ring over the segment");
    await page.keyboard.press("ArrowLeft");
    assert(await ring(),"Keyboard handoff lost the focus ring");
    await page.keyboard.press("Escape");
    const previews = page.locator("input[name=previews]");
    const thumb = await points(previews);
    await previews.evaluate(el=>{
      window.switchEdits = [];
      el.addEventListener("change",()=>switchEdits.push(el.checked));
    });
    await send("touchStart",thumb(.7));
    await send("touchMove",thumb(.25));
    assert(await previews.isChecked());
    await send("touchEnd");
    assert(!await previews.isChecked());
    await previews.tap();
    // A rapid follow-up tap must work with or without a compatibility click.
    await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
    assert.deepEqual(await page.evaluate(()=>switchEdits),[false,true]);
    const point = await points(volume);
    await volume.evaluate(el => {
      window.commits = [];
      el.addEventListener("change",() => window.commits.push(el.value));
    });
    for (const mode of ["cancel","second","release"]) {
      await send("touchStart",point(.5));
      await send("touchMove",point(.8));
      await page.waitForFunction(() => document.querySelector("#volume").value === "0.8");
      if (mode === "second") await send("touchStart",point(.8),point(.1,0,2));
      await send(mode === "cancel" ? "touchCancel":"touchEnd");
      assert.equal(await volume.inputValue(),mode === "release" ? "0.8":"0.5",mode);
      assert.deepEqual(await page.evaluate(() => window.commits),mode === "release" ? ["0.8"] : []);
    }
    await send("touchStart",point(.8));
    await send("touchMove",point(.2));
    await page.waitForFunction(() => document.querySelector("#volume").value === "0.2");
    await page.keyboard.press("ArrowUp");
    assert.equal(await volume.inputValue(),"0.3");
    await send("touchMove",point(.9));
    await send("touchEnd");
    assert.equal(await volume.inputValue(),"0.3");
    assert.deepEqual(await page.evaluate(() => window.commits),["0.8","0.3"]);

    // Use browser pen input, including a new primary pointer while a
    // finger is still down. The old touch must not move the native thumb.
    const pen = (type,fraction) => {
      const {x,y} = point(fraction);
      const move = type === "mouseMoved", up = type === "mouseReleased";
      return session.send("Input.dispatchMouseEvent",{type,x,y,pointerType:"pen",force:up ? 0 : .5,
        button:move ? "none" : "left",buttons:up ? 0 : 1,clickCount:move ? 0 : 1});
    };
    await pen("mousePressed",.3);
    await pen("mouseMoved",.8);
    assert.equal(await volume.inputValue(),"0.8");
    await pen("mouseReleased",.8);
    await send("touchStart",point(.8));
    await send("touchMove",point(.2));
    await page.waitForFunction(() => document.querySelector("#volume").value === "0.2");
    await pen("mousePressed",.8);
    await pen("mouseMoved",.4);
    await pen("mouseReleased",.4);
    assert.equal(await volume.inputValue(),"0.4");
    await send("touchMove",point(.95));
    await send("touchEnd");
    assert.equal(await volume.inputValue(),"0.4");
    // Reverse the order. A second contact on the same range while
    // the pen is down must not claim its preview or commit a second edit.
    await pen("mousePressed",.4);
    await pen("mouseMoved",.7);
    await send("touchStart",point(.1));
    await send("touchMove",point(.2));
    await pen("mouseMoved",.9);
    await pen("mouseReleased",.9);
    await send("touchEnd");
    assert.equal(await volume.inputValue(),"0.9");
    await page.mouse.click(point(.5).x,point(.5).y);
    assert.equal(await volume.inputValue(),"0.5");
    const top = await page.evaluate(() => scrollY);
    await send("touchStart",point(.15));
    for (const dy of [-18,-56,-106,-155]) await send("touchMove",point(.15,dy));
    await send("touchEnd");
    await page.waitForFunction(y => scrollY > y+20,top);
    assert.equal(await volume.inputValue(),"0.5");
    const sliderCommits = await page.evaluate(() => window.commits.map(value => Math.round(value*100)));
    assert.deepEqual(sliderCommits,[80,30,80,40,90,50]);

    await page.goto(url("almanac"));
    const panel = page.locator("#arrival");
    const day = await points(panel.locator(".gl-calendar-days"));
    for (const mode of ["second","cancel","release"]) {
      await send("touchStart",day(.81));
      await send("touchMove",day(.23));
      if (mode === "second") await send("touchStart",day(.23),day(.76,0,2));
      await send(mode === "cancel" ? "touchCancel":"touchEnd");
      assert.equal(await panel.locator('[tabindex="0"]').getAttribute("data-date"),
        mode === "release" ? "2024-02-29":"2024-01-31",mode);
      assert.equal(await page.locator("#arrival-date").innerText(),"2024-01-31");
    }
    await panel.locator('[data-date="2024-02-29"]').tap();
    assert.equal(await page.locator("#arrival-date").innerText(),"2024-02-29");
    const initial = await page.evaluate(() => scrollY);
    await send("touchStart",day(.52));
    for (const dy of [-22,-64,-112]) await send("touchMove",day(.5,dy));
    await send("touchEnd");
    await page.waitForFunction(y => scrollY > y+20,initial);
    assert.equal(await page.locator("#arrival-date").innerText(),"2024-02-29");
    assert.equal(await panel.locator('[tabindex="0"]').getAttribute("data-date"),"2024-02-29");
    await page.goto(url("collections"));
    const grid = page.locator("#colors");
    await grid.scrollIntoViewIfNeeded();
    const cell = await points(grid);
    const selected = () => page.locator("#number").innerText();
    const before = await selected();
    const start = await grid.evaluate(el => el.scrollTop);
    const down = cell(.08,76);
    await send("touchStart",down);
    assert.equal(await grid.locator("[data-gl-pressed]").count(),1);
    for (const dy of [-20,-60,-120]) await send("touchMove",{...down,y:down.y+dy});
    await send("touchEnd");
    await page.waitForFunction(y => document.querySelector("#colors").scrollTop > y+30,start);
    assert.equal(await grid.locator("[data-gl-pressed]").count(),0);
    assert.equal(await selected(),before,"Scrolling must leave the chosen color alone");
    return {pickerAfterInterruptions:"Ping",sliderCommits,penTookOver:true,scrollPreserved:true,month:"2024-02",selected:"2024-02-29",
      interruptions:["second","cancel"]};
  } finally { await page.close(); }
}

export async function checkTouch(browser) {
  const chromium = browser.browserType().name() === "chromium";
  const page = await browser.newPage({viewport:{width:390,height:844},deviceScaleFactor:2,hasTouch:true});
  const result = {version:browser.version()}, errors = [];
  try {
    page.setDefaultTimeout(6500);
    page.on("pageerror",error => errors.push(error.message));
    await page.addInitScript(disableGlassAPIs);
    result.slider = await slider(page);
    result.picker = await picker(page);
    result.calendar = await calendar(page);
    result.menus = await menus(page);
    result.dividers = await checkDividers(page,chromium);
    await settingsAndSwatches(page);
    if (chromium) result.emulated = await touchscreen(browser,errors);
    assert.deepEqual(errors,[]);
  } finally { await page.close(); }
  return result;
}
