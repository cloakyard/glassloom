import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {disableGlassAPIs} from "./opaque-rendering.mjs";
import {checkInputBorder} from "./test-input-border.mjs";

const url = new URL("/showcase/quill/", process.env.SITE_URL || "http://localhost:4321");
const file = name => readFile(new URL("../../" + name, import.meta.url), "utf8");
const desktop = new Map((await file("evidence/interaction/quill/mac/edits.tsv")).trim().split("\n").map(line => {
  const [name,a,b,undo,redo,align,spans,bytes] = line.split("\t");
  return [name, {range:[+a,+b], history:undo+redo, align, spans, text:Buffer.from(bytes, "hex").toString()}];
}));
const native = JSON.parse(await file("evidence/interaction/quill/mac/swiftui/conditions.json")).states;
const steps = (await file("ports/quill.steps")).trim().split("\n").map(row => row.split(":")[0]);
assert.deepEqual(steps, [...desktop.keys()]);

function observe(field) {
  const mirror = field.previousElementSibling;
  let spans = "", at = 0;
  for (const node of mirror.childNodes) {
    const end = at + node.textContent.length;
    if (node.nodeType === 1) {
      const s = node.style;
      spans += at+"-"+end+":"+Number(s.fontWeight === "700")+Number(s.fontStyle === "italic")+
        Number(s.textDecoration.includes("underline"))+",";
    }
    at = end;
  }
  const enabled = id => Number(!document.getElementById(id).disabled);
  return {text:field.value, range:[field.selectionStart,field.selectionEnd], spans,
    history:""+enabled("undo")+enabled("redo"), align:getComputedStyle(field).textAlign};
}

async function replay(page, live) {
  await page.goto(url.href);
  await page.waitForFunction(() => /^(WebGPU|Opaque)/.test(document.querySelector("#renderer").textContent));
  assert.equal(await page.locator(".gl-doc-board canvas").last().isVisible(), live);
  const field = page.locator("#editor"), query = page.locator("#query");
  // Replay the same line, document and page movements using the native
  // textarea shortcuts. Plain PageUp on macOS only scrolls the viewport.
  const mac = process.platform === "darwin";
  const lineStart = mac ? "Meta+ArrowLeft" : "Home", lineEnd = mac ? "Meta+ArrowRight" : "End";
  const top = mac ? "Meta+ArrowUp" : "Control+Home", bottom = mac ? "Meta+ArrowDown" : "Control+End";
  const key = {
    title:"Shift+"+lineEnd,bold:"Control+b",mixed:"Shift+ArrowDown",undoformat:"Control+z",redoformat:"Control+Shift+z",
    italic:"Control+i",lineend:lineEnd,newline:"Enter",typex:"x",typexy:"y",undotype:"Control+z",
    redotype:"Control+Shift+z",top,across:"Shift+ArrowDown",two:"Shift+"+lineEnd,
    uncut:"Control+z",recut:"Control+Shift+z",last:bottom,lastline:"Shift+"+lineStart,page:mac ? "Alt+PageUp" : "PageUp",
    begin:top,emoji:lineEnd,grapheme:"Shift+ArrowLeft",removeemoji:"Backspace",undoemoji:"Control+z",
    wrapend:lineEnd,wrapnext:"ArrowRight",wrapstart:lineStart,wrapselect:"Shift+"+lineEnd,
  };
  const controls = {uniform:"Bold",underline:"Underline",center:"Align center",right:"Align right",left:"Align left",
    plain:"Plain",cut:"Cut",paste:"Paste",first:"Next",second:"Next",third:"Next",wrapped:"Next",
    previous:"Previous",replace:"Replace all",unreplace:"Undo",rereplace:"Redo",
    square:"Square",round:"Round",capsule:"Capsule"};
  const report = {states:steps.length, native:[], selections:{}, fieldRadii:[], glass:live};
  const select = async (a,b=a) => field.evaluate((el,[start,end]) => {
    el.focus(); el.setSelectionRange(start,end); el.dispatchEvent(new Event("select"));
  }, [a,b]);
  const button = name => page.getByRole("button", {name,exact:true});
  await field.focus();
  let clear, title;
  for (const step of steps) {
    if (step in key) await field.press(key[step]);
    else if (step in controls) await button(controls[step]).click();
    else if (["restart","restore","reset","finish"].includes(step)) {
      await button("Revert").click();
      if (await page.locator("dialog").isVisible()) await button("Discard changes").click();
    } else if (step === "wheel" || step === "backwheel") {
      await field.hover();
      const down = step === "wheel";
      await page.mouse.wheel(0, down ? 180 : -600);
      await page.waitForFunction(down => (document.querySelector("#editor").scrollTop > 0) === down, down);
    } else if (step === "press" || step === "drag") {
      const box = await field.boundingBox();
      if (step === "press") {
        await page.mouse.move(box.x+13, box.y+22);
        await page.mouse.down();
      } else await page.mouse.move(box.x+200, box.y+64, {steps:4});
    } else if (step === "release") await page.mouse.up();
    else if (step === "unicode") await select(46);
    else if (step === "paragraph") await select(61);
    else if (step === "find") await query.focus();
    else if (step === "replacebox" || step === "backfield") {
      await page.keyboard.press(step === "replacebox" ? "Tab" : "Shift+Tab");
      assert.equal(await page.evaluate(() => document.activeElement.id), step === "replacebox" ? "with" : "query");
    } else if (step === "clear" || step === "frost") {
      if (live) {
        await page.locator("#strength").press(step === "clear" ? "Home" : "End");
        const image = await page.locator(".gl-doc-board canvas").last().screenshot();
        if (step === "clear") clear = image;
        else assert(!image.equals(clear), "Changing strength did not repaint the editor");
      }
    } else if (step === "nomatch") {
      await query.selectText(); await query.press("z");
      assert.equal(await query.inputValue(), "z");
    } else if (step === "queryundo") {
      await query.press("ControlOrMeta+z"); assert.equal(await query.inputValue(), "Blue");
    } else assert.equal(step,"start");

    const {range, ...actual} = await field.evaluate(observe);
    const {range:expected, ...target} = desktop.get(step);
    assert.deepEqual(actual, target, step + " " + JSON.stringify(actual).slice(-150));
    report.selections[step] = range;
    if (step in native) {
      assert.equal(actual.text, native[step].text, step);
      assert.deepEqual(range, native[step].selection, step);
      report.native.push(step);
    }
    if (["square","round","capsule"].includes(step)) {
      const radius = await query.evaluate(el => {
        const {width,height} = el.getBoundingClientRect();
        return Math.min(parseFloat(getComputedStyle(el).borderTopLeftRadius),width/2,height/2)+"px";
      });
      report.fieldRadii.push(radius);
    }
    if (step === "title" || step === "bold") {
      const shot = await field.screenshot();
      if (step === "title") title = shot;
      else assert(!shot.equals(title), "Bold command left the rendered selection unchanged");
    }
    // Visual line endings and pointer positions follow each engine's font metrics.
    if (step === "page") assert(range[0] >= 0 && range[0] < 295);
    else if (["drag","release"].includes(step)) assert(range[0] === 0 && range[1] > 19);
    else if (steps.indexOf(step) >= steps.indexOf("wrapend") && step !== "finish") {
      if (step === "wrapend") assert(range[0] > 61 && range[0] < 230);
      if (step === "wrapselect") assert(range[1] > range[0]);
    } else assert.deepEqual(range, expected, step + " " + range + " vs " + expected);
  }
  assert.deepEqual(report.fieldRadii, ["0px","10px","22px"]);
  return report;
}

// Replay Writing Desk's two keyed drafts inside the current tab. Seed each
// new document explicitly, then compare against the focused Linux AX entry.
const studio = JSON.parse(await file("evidence/interaction/studio/linux/x11/1/observations.json"));
const draftStates = studio.slice(studio.findIndex(row => row.state === "draft"),
  studio.findIndex(row => row.state === "home") + 1);

async function drafts(page) {
  const field = page.locator("#editor"), picker = page.locator("#draft");
  const tap = id => page.locator("#" + id).tap();
  const result = {};
  await page.setViewportSize({width:390,height:850});
  for (const {state, controls} of draftStates) {
    if (state === "draft" || state === "second") {
      await tap("new");
      assert(await field.evaluate(el => el === document.activeElement && !el.value));
      await field.fill(state === "draft" ? "North" : "Lake");
      await tap("save");
    } else if (["select","replace"].includes(state)) await field.press("ControlOrMeta+a");
    else if (["first","remaining"].includes(state)) await picker.selectOption("Draft 1");
    else if (["back","reopen"].includes(state)) await picker.selectOption("Draft 2");
    else if (["close","closed","home"].includes(state)) await tap("close");
    else if (state === "restore") await tap("undo");
    else if (state === "clean") assert(await page.locator("#undo").isDisabled());
    else if (state === "reuse") {
      await picker.selectOption("North pier");
      await picker.selectOption("Draft 1");
      assert(await page.locator("#redo").isEnabled());
    } else await tap(state);
    const expected = controls.find(item => item.focused && item.name === "Title");
    if (!expected) continue;
    assert.equal(await field.inputValue(), expected.value, state);
    assert.equal(await picker.inputValue(), state === "first" || state === "reuse" || state === "restore" ||
      ["draft","select","cut","remaining"].includes(state) ? "Draft 1" : "Draft 2");
    // The desktop title field selects its full value when opened. A document
    // body preserves its own caret. Compare explicit selects and undo restores.
    if (["select","replace","undo","restore","reuse","remaining"].includes(state)) {
      assert.deepEqual(await field.evaluate(el => [el.selectionStart, el.selectionEnd]), expected.selection, state);
    }
    result[state] = expected.value;
  }
  assert.equal(await picker.locator("option").count(), 3);
  await tap("new");
  await field.fill("Keep this draft");
  await tap("close");
  await tap("cancel");
  assert.equal(await field.inputValue(), "Keep this draft");
  assert(await field.evaluate(el => el === document.activeElement));
  await tap("close");
  await tap("discard");
  assert.equal(await picker.inputValue(), "North pier");
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth+1));
  return {titles:result, cancelledClose:true, reopenedWithoutHistory:true};
}

// Use real browser hit testing and selection. No scripted selection range or
// scroll position should be needed to format a word and scroll the text.
async function touch(browser, errors) {
  const page = await browser.newPage({hasTouch:true, isMobile:true, deviceScaleFactor:2,
    viewport:{width:390, height:850}});
  try {
    page.setDefaultTimeout(6000);
    page.on("pageerror", error => errors.push(error.message));
    await page.addInitScript(disableGlassAPIs);
    await page.goto(url.href);
    const field = page.locator("#editor");
    await field.waitFor();
    const small = await page.locator(".tools button:visible, .find input:visible, .gl-document-settings label:has(input)").evaluateAll(
      nodes => nodes.filter(el => {
        const {width,height} = el.getBoundingClientRect();
        return Math.min(width,height)<44;
      }).map(el => el.getAttribute("aria-label") || el.textContent));
    assert.deepEqual(small, [], "Touch actions need independent 44px targets");
    await field.evaluate(el => el.scrollIntoView({block:"center"}));
    const {x,y} = await field.evaluate(el => {
      const text = el.previousElementSibling.firstChild, start = text.data.indexOf("Blue");
      const range = document.createRange();
      range.setStart(text, start);
      range.setEnd(text, start + 4);
      const rect = range.getBoundingClientRect();
      return {x:rect.x+rect.width/2, y:rect.y+rect.height/2};
    });
    await page.touchscreen.tap(x,y);
    await page.touchscreen.tap(x,y);
    await page.getByRole("button", {name:"Bold", exact:true}).tap();
    const selection = await field.evaluate(el => [el.selectionStart, el.selectionEnd]);
    assert.deepEqual(selection, [11,15]);
    assert.equal(await page.locator(".gl-text-runs span").innerText(), "Blue");
    // A tap during a fling can stop momentum without activating Undo.
    const scroll = await field.evaluateHandle(el => {
      const state = {ended:false};
      el.addEventListener("scrollend", () => { state.ended = true; }, {once:true});
      return state;
    });
    const box = await field.boundingBox();
    const point = dy => ({x:box.x+box.width/2, y:box.y+box.height-dy});
    const session = await page.context().newCDPSession(page);
    const send = (type, ...touchPoints) => session.send("Input.dispatchTouchEvent", {type, touchPoints});
    await send("touchStart", point(28));
    for (const dy of [56,88,124]) await send("touchMove", point(dy));
    await send("touchEnd");
    await page.waitForFunction(state => {
      const field = document.querySelector("#editor");
      return state.ended && field.scrollTop > 30 && field.scrollTop === field.previousElementSibling.scrollTop;
    }, scroll);
    assert.deepEqual(await field.evaluate(el => [el.selectionStart, el.selectionEnd]), selection);
    await page.locator("#undo").tap();
    assert.equal(await page.locator(".gl-text-runs span").count(), 0);
    assert.deepEqual(await field.evaluate(el => [el.selectionStart, el.selectionEnd]), selection);
    return {doubleTap:selection, formatted:"Blue", synchronizedScroll:true, undo:true};
  } finally { await page.close(); }
}

async function composition(page) {
  const field = page.locator("#editor");
  await field.focus();
  const session = await page.context().newCDPSession(page);
  const initial = await field.inputValue();
  for (const text of ["zhong","zhongguo"]) {
    await session.send("Input.imeSetComposition", {text,selectionStart:text.length,selectionEnd:text.length});
    assert.equal(await field.inputValue(), text + initial);
    assert(await page.locator("#undo").isDisabled());
  }
  await session.send("Input.insertText", {text:"中国"});
  assert.equal(await field.inputValue(), "中国" + initial);
  await field.press("Control+z");
  assert.equal(await field.inputValue(), initial);
  return {committed:"中国", groupedUndo:true};
}

async function checkUnchangedReplacement(page) {
  const field = page.locator("#editor"), query = page.locator("#query");
  await field.evaluate(el=>{
    el.focus();
    el.setSelectionRange(11,13,"backward");
    el.dispatchEvent(new Event("select"));
  });
  const before = await field.evaluate(observe);
  await query.fill("Blue");
  await page.locator("#with").fill("Blue");
  await query.focus();
  assert.deepEqual(await query.evaluate(input=>{
    const enter = keyCode=>input.dispatchEvent(new KeyboardEvent("keydown",
      {bubbles:true,cancelable:true,key:"Enter",keyCode}));
    const process = enter(229);
    input.dispatchEvent(new CompositionEvent("compositionstart",{bubbles:true}));
    const during = enter(13);
    input.dispatchEvent(new CompositionEvent("compositionend",{bubbles:true}));
    return [process,during,input===document.activeElement];
  }),[true,true,true]);
  await page.locator("#replace").click();
  assert.equal(await page.locator("#status").textContent(),"No changes");
  assert.deepEqual(await field.evaluate(observe),before);
  await query.fill("Missing phrase");
  await page.locator("#replace").click();
  assert.equal(await page.locator("#status").textContent(),"No matches");
}

export async function checkQuill(browser, accelerated) {
  const results = {version:browser.version()}, errors = [];
  for (const colorScheme of ["light","dark"]) {
    const live = accelerated && colorScheme === "light";
    const page = await browser.newPage({viewport:{width:1080,height:1160}, colorScheme, hasTouch:true});
    try {
      page.setDefaultTimeout(8000);
      page.on("pageerror", error => errors.push(error.message));
      if (!live) await page.addInitScript(disableGlassAPIs);
      results[colorScheme] = await replay(page, live);
      if (live) results.composition = await composition(page);
      await checkUnchangedReplacement(page);
      if (colorScheme === "dark") results.drafts = await drafts(page);
      console.log(browser.browserType().name(), colorScheme, "Quill passed");
    } finally { await page.close(); }
  }
  if (browser.browserType().name() === "chromium") results.touch = await touch(browser, errors);
  results.outlines = await checkInputBorder(browser);
  assert.deepEqual(errors, []);
  return results;
}
