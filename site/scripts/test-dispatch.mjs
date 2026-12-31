import {waitForPresentation} from "./presentation-ready.mjs";
import assert from "node:assert/strict";
import {readFile,writeFile} from "node:fs/promises";
import {disableGlassAPIs} from "./opaque-rendering.mjs";
import {tabKey} from "./tab-key.mjs";

const url = new URL("/showcase/dispatch/",process.env.SITE_URL || "http://localhost:4321");
const file = path => readFile(new URL("../../"+path,import.meta.url),"utf8");
const mac = JSON.parse(await file("evidence/interaction/dispatch/mac/results.json"));
const linux = JSON.parse(await file("evidence/interaction/dispatch/linux/x11/1/observations.json"));
const steps = (await file("ports/dispatch.steps")).trim().split("\n").map(line => line.split(":"));
assert.deepEqual(steps.map(([key]) => key),linux.map(row => row.state));

function observe() {
  const first = document.querySelector(".gl-swipe:not([hidden])");
  const tray = first.querySelector(".gl-swipe-actions");
  const origin = first.closest(".inbox").getBoundingClientRect().x;
  const box = tray.getBoundingClientRect();
  const edges = [...tray.children].map(item => {
    const cell = item.getBoundingClientRect();
    return [Math.max(box.left,cell.left)-origin,Math.min(box.right,cell.right)-origin];
  }).filter(([left,right]) => left < right);
  const focus = document.activeElement;
  return {edges, names:tray.inert ? [] : [...tray.children].map(b => b.textContent),
    focus:focus.getAttribute("aria-label") ?? focus.textContent.trim(),
    sheet:document.querySelector(".gl-sheet").getBoundingClientRect().height,
    cover:document.querySelector(".gl-cover").open,
    count:document.querySelectorAll(".gl-swipe:not([hidden])").length,
    stamp:first.querySelector(".stamp").textContent};
}

// These paths measure travel from a resting detent. The grip receives
// focus before its slide from below the viewport has finished.
async function restingGrip(page) {
  await waitForPresentation(page.locator(".gl-sheet[open]"));
  return page.locator("#grip").boundingBox();
}

// The grip commits on release. The sheet still paints the drag height
// while its spring travels to the recorded resting detent.
async function checkSnap(page,height) {
  assert.equal(await page.locator("#grip").getAttribute("aria-valuenow"),String(height));
  await waitForPresentation(page.locator(".gl-sheet[open]"));
}

async function replay(page,live) {
  await page.goto(url.href);
  await page.waitForFunction(() => /^(WebGPU|Opaque)/.test(document.querySelector("#renderer").innerText));
  assert.equal(await page.locator(".inbox canvas").last().isVisible(),live);
  const base = await page.locator(".inbox").evaluate(el => {
    // Start the recorded integer mouse path on a pixel boundary. In
    // Firefox, subtracting two fractional origins can move even a fully
    // open action across the Mac mask's two-pixel limit.
    const {x,y} = el.getBoundingClientRect();
    el.style.left = Math.round(x)-x+"px";
    el.style.top = Math.round(y)-y+"px";
    return el.getBoundingClientRect().toJSON();
  });
  assert.equal(base.width,704);
  const result = {live,steps:steps.length, actionEdges:{}, sheetHeights:{}, focus:{}};
  const keys = {up:"ArrowUp",down:"ArrowDown",left:"ArrowLeft",right:"ArrowRight",enter:"Enter",
    escape:"Escape",space:"Space",tab:"Tab","shift-tab":"Shift+Tab"};
  const clicks = {mirror:"mirror",clear:"mirror",frost:"frost",reset:"reset",reopen:"read",return:"back",closed:"close"};
  let grip;
  for (const [i,[step,,,command]] of steps.entries()) {
    const [op,x,y] = command.split(",");
    if (step in clicks) await page.locator("#"+clicks[step]).click();
    else if (step === "backdrop") await page.mouse.click(15,25);
    else if (op.startsWith("wheel")) {
      const area = page.locator("#itinerary");
      await area.hover();
      await page.mouse.wheel(0,step === "scroll" ? 90 : -250);
      await page.waitForFunction(name => {
        const top = document.querySelector("#itinerary").scrollTop;
        return name === "scroll" ? top > 0 : name === "top" ? top === 0 :
          document.querySelector(".gl-sheet").offsetHeight === 176;
      },step);
    } else if (command.includes(",")) {
      if (step === "grab" || step === "grabhigh") {
        const box = await restingGrip(page);
        grip = box.y + box.height/2 - Number(y);
      }
      if (y === undefined) await page.mouse.click(base.x+Number(op),base.y+Number(x));
      else {
        await page.mouse.move(base.x+Number(x),(grip ?? base.y)+Number(y));
        if (op === "down") await page.mouse.down();
        if (op === "up") { await page.mouse.up(); grip = undefined; }
      }
    } else if (command) await page.keyboard.press(keys[op]);
    // Match the desktop resting masks after the row finishes its spring.
    if (step==="snap") await checkSnap(page,mac.sheetHeightPt[step]);
    else if (op==="up") await waitForPresentation(page.locator(".message:visible").first());
    const controls = linux[i].controls;
    const actual = await page.evaluate(observe);
    const expected = controls.find(c => c.focused).name;
    if (!["mirror","clear","frost"].includes(step)) assert.equal(actual.focus,expected,step + " focus");
    assert.equal(actual.cover,controls.some(c => c.name === "Trip reader"),step);
    assert.equal(actual.sheet > 0,controls.some(c => c.name === "Trip details"),step);
    assert.deepEqual(actual.names,controls.map(c => c.name).filter(label => ["Archive","Later","Unpin","Pin"].includes(label)),step);
    assert.equal(actual.count, i < steps.findIndex(([key]) => key === "archived") || step === "reset" ? 4 : 3,step);
    if (step in mac.actionEdgesPt) {
      const edges = mac.actionEdgesPt[step];
      // The Mac color masks exclude the two antialiased outside pixels.
      // The desktop probe measures only Archive during the mirrored pull.
      if (step === "rtlpull") assert.deepEqual(actual.edges[1],[116,171]);
      else assert.equal(actual.edges.length,edges.length,step);
      edges.flat().forEach((edge,j) => assert(Math.abs(actual.edges.flat()[j]-edge) <= 2,
        step + " " + JSON.stringify(actual.edges)));
      result.actionEdges[step] = actual.edges;
    }
    if (step in mac.sheetHeightPt) {
      assert(Math.abs(actual.sheet-mac.sheetHeightPt[step]) <= .5,step + " " + actual.sheet);
      result.sheetHeights[step] = actual.sheet;
    }
    if (["archived","show","cycle","previous","reader","back","dismiss","backdrop","reset"].includes(step)) result.focus[step] = actual.focus;
    const stamp = {pinned:"Pinned",unpin:"08:25",later:"Later",rtllater:"Later",reset:"08:25"}[step];
    if (stamp) assert.equal(actual.stamp,stamp);
    if (step === "frosted" && live) await page.locator(".gl-sheet canvas").last().waitFor();
  }
  return result;
}

// Hand control to the keyboard while a real pointer is still down. The
// original release must not invoke Archive or snap a sheet a second time.
export async function interruptions(page) {
  const tab = await tabKey(page);
  await page.goto(url.href);
  const face = page.locator(".message:visible").first();
  const focused = async locator => assert(await locator.evaluate(el => document.activeElement===el),
    "Expected focus on "+locator);
  await face.scrollIntoViewIfNeeded();
  const box = await face.boundingBox();
  const pull = async () => {
    await page.mouse.move(box.x+box.width*.93,box.y+30);
    await page.mouse.down();
    await focused(face);
    await page.mouse.move(box.x+box.width*.1,box.y+30);
    assert.equal((await page.evaluate(observe)).edges.length,1);
  };
  await pull();
  await page.keyboard.press("Tab");
  await page.mouse.up();
  let state = await page.evaluate(observe);
  assert.equal(state.count,4,"A late release archived a message after focus left");
  assert.deepEqual(state.edges,[]);
  await pull();
  await page.keyboard.press("ArrowLeft");
  await page.mouse.up();
  state = await page.evaluate(observe);
  assert.equal(state.count,4);
  assert.deepEqual(state.names,["Pin"]);
  // The tray is in the page tab order. Its actions must remain available
  // between pointerdown and click, including when the row has focus.
  const pin = page.getByRole("button",{name:"Pin",exact:true});
  await page.keyboard.press(tab);
  await focused(pin);
  await page.keyboard.press("Escape");
  await focused(face);
  assert.equal(await face.getAttribute("aria-expanded"),"false");
  await page.keyboard.press("ArrowLeft");
  await page.keyboard.press(tab);
  await focused(pin);
  await page.keyboard.press("Enter");
  await focused(face);
  const stamp = face.locator(".stamp");
  assert.equal(await stamp.textContent(),"Pinned");
  await page.keyboard.press("ArrowLeft");
  const unpin = page.getByRole("button",{name:"Unpin",exact:true});
  await unpin.hover();
  await page.mouse.down();
  await focused(unpin);
  await page.mouse.move(5,5);
  await page.mouse.up();
  assert.equal(await stamp.textContent(),"Pinned","An outside release activated Unpin");
  await page.keyboard.press("Escape");
  await focused(face);
  await page.keyboard.press("ArrowLeft");
  await unpin.click();
  await focused(face);
  assert.equal(await stamp.textContent(),"08:25");
  await face.click();
  const grip = page.locator("#grip");
  async function drag() {
    const rect = await restingGrip(page);
    await page.mouse.move(rect.x+rect.width/2,rect.y+10);
    await page.mouse.down();
    await page.mouse.move(rect.x+rect.width/2,rect.y-165);
    assert.equal((await page.evaluate(observe)).sheet,351);
  }
  await drag();
  await page.keyboard.press("Tab");
  await page.mouse.up();
  assert.equal((await page.evaluate(observe)).sheet,176,"Focus left a live resize");
  await drag();
  await page.keyboard.press("End");
  await page.mouse.up();
  state = await page.evaluate(observe);
  assert.equal(state.sheet,456);
  assert.equal(await grip.getAttribute("aria-valuenow"),"456");
  return {inbox:state.count,leading:"Pin",restored:176,expanded:state.sheet};
}

async function touch(browser,errors) {
  const page = await browser.newPage({hasTouch:true,isMobile:true,deviceScaleFactor:2,viewport:{width:390,height:780}});
  try {
    page.on("pageerror",e => errors.push(e.message));
    page.setDefaultTimeout(5000);
    await page.addInitScript(disableGlassAPIs);
    await page.goto(url.href);
    const first = page.locator(".message:visible").first();
    await first.evaluate(node => node.scrollIntoView({block:"center"}));
    const box = await first.boundingBox();
    const session = await page.context().newCDPSession(page);
    async function send(type,...touchPoints) {
      // Hold before lifting to end the drag at rest. A one-frame fling
      // makes Chromium consume a subsequent tap to stop momentum.
      if (type === "touchEnd") await page.waitForTimeout(160);
      await session.send("Input.dispatchTouchEvent",{type,touchPoints});
    }
    const point = (x,id=1) => ({x:box.x+box.width*x,y:box.y+box.height/2,id});
    for (const gesture of ["cancel","second","reverse","archive"]) {
      await send("touchStart",point(.92));
      await send("touchMove",point(.12));
      assert((await page.evaluate(observe)).edges[0][1] > 0);
      if (gesture === "second") await send("touchStart",point(.12),point(.5,2));
      if (gesture === "reverse") await send("touchMove",point(.89));
      await send(gesture === "cancel" ? "touchCancel" : "touchEnd");
      await waitForPresentation(first);
      const actual = await page.evaluate(observe);
      assert.equal(actual.count,gesture === "archive" ? 3 : 4,gesture);
      assert.equal(actual.sheet,0);
      assert.deepEqual(actual.edges,[]);
    }
    await first.tap();
    const grip = await restingGrip(page);
    assert(grip.height >= 44,"Touch grip must have a 44px target");
    const move = dy => ({x:grip.x+grip.width/2, y:grip.y+16-dy,id:1});
    await send("touchStart",move(0));
    await send("touchMove",move(180));
    await send("touchCancel");
    assert.equal((await page.evaluate(observe)).sheet,176);
    await send("touchStart",move(0));
    await send("touchMove",move(180));
    await send("touchEnd");
    await checkSnap(page,350);
    assert.equal((await page.evaluate(observe)).sheet,350);
    const middle = await restingGrip(page);
    const rise = dy => ({x:middle.x+middle.width/2, y:middle.y+16-dy,id:1});
    await send("touchStart",rise(0));
    await send("touchMove",rise(98)); // 106 px more height, 8 px less bottom margin.
    await send("touchEnd");
    await restingGrip(page);
    const sheet = page.locator(".gl-sheet");
    assert.deepEqual(await sheet.boundingBox(),{x:0,y:324,width:390,height:456});
    assert.equal(await page.locator("#grip").getAttribute("aria-valuenow"),"456");
    await page.keyboard.press("ArrowDown");
    assert.deepEqual(await sheet.boundingBox(),{x:8,y:422,width:374,height:350});
    await page.locator("#read").tap();
    assert((await page.evaluate(observe)).cover);
    await page.locator("#back").tap();
    assert.equal((await page.evaluate(observe)).focus,"Read full");
    await page.locator("#close").tap();
    assert.equal((await page.evaluate(observe)).focus,"A field guide to tide pools");
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth+1));
    return {cancel:true,secondContact:true,reversal:true,fullSwipe:true,sheet:[176,350,456,350],restored:true};
  } finally { await page.close(); }
}

export async function checkDispatch(browser,accelerated) {
  const errors = [], result = {version:browser.version()};
  for (const colorScheme of ["light","dark"]) {
    const live = accelerated && colorScheme === "light";
    const page = await browser.newPage({viewport:{width:1120,height:990},colorScheme});
    try {
      page.setDefaultTimeout(6500);
      page.on("pageerror",e => errors.push(e.message));
      if (!live) await page.addInitScript(disableGlassAPIs);
      result[colorScheme] = await replay(page,live);
      if (colorScheme === "dark") {
        result.interruptions = await interruptions(page);
        await page.setViewportSize({width:360,height:640});
        await page.goto(url.href);
        await page.evaluate(() => document.documentElement.style.fontSize="200%");
        const first = page.locator(".message").first();
        await first.waitFor();
        assert(await page.locator(".avatar").evaluateAll(nodes =>
          nodes.every(el => el.clientHeight > 0 && el.scrollHeight <= el.clientHeight+1)));
        await first.click();
        await restingGrip(page);
        assert(await page.locator("#subject").evaluate(el => el.scrollWidth <= el.clientWidth+1));
        assert(await page.locator(".stop strong").first().evaluate(el =>
          el.getBoundingClientRect().bottom <= el.closest("#itinerary").getBoundingClientRect().bottom+1));
      }
      console.log(browser.browserType().name(),colorScheme,"Dispatch passed");
    } finally { await page.close(); }
  }
  if (browser.browserType().name() === "chromium") result.touch = await touch(browser,errors);
  assert.deepEqual(errors,[]);
  return result;
}

// Replay the opaque fallback independently from the accelerated site suite.
if (import.meta.main) {
  const {chromium,firefox,webkit}=await import("playwright");
  const results={};
  for (const engine of [chromium,firefox,webkit]) {
    const browser=await engine.launch();
    try { results[engine.name()]=await checkDispatch(browser,false) }
    finally { await browser.close() }
  }
  if (process.argv[2]) await writeFile(process.argv[2],JSON.stringify(results,null,2)+"\n");
}
