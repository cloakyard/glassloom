import assert from "node:assert/strict";
import {tabKey} from "./tab-key.mjs";
import {waitForPresentation} from "./presentation-ready.mjs";
import {readFile} from "node:fs/promises";
import {disableGlassAPIs} from "./opaque-rendering.mjs";

const file = path => readFile(new URL("../../"+path,import.meta.url),"utf8");
const origin = process.env.SITE_URL || "http://localhost:4321";

function observe() {
  const visible = el => !!el.getClientRects().length;
  const label = el => el.getAttribute("aria-label") ?? el.textContent.trim();
  const buttons = sel => [...document.querySelectorAll(sel)].filter(visible);
  return {
    focus:label(document.activeElement),
    source:label(document.querySelector('#devices [aria-pressed="true"],#options [aria-checked="true"]')),
    menu:buttons('[role="menuitem"]').map(el => [label(el),!el.disabled]),
    bar:buttons("#actions button").map(label),
    dialog:!!document.querySelector("dialog[open]"),
  };
}

function destinations() {
  // Never hand off to a real destination or change the user's clipboard.
  window.calls = [];
  window.copies = [];
  Object.defineProperty(navigator,"share",{value:async value => {
    window.calls.push(value);
    if (window.calls.length === 1) throw new DOMException("Cancelled","AbortError");
    if (window.calls.length === 2) throw new DOMException("Denied","NotAllowedError");
  }});
  Object.defineProperty(navigator,"clipboard",{value:{writeText:async value => window.copies.push(value)}});
}

async function replay(page,name,live) {
  const tab = await tabKey(page);
  const keys = {space:"Space",down:"ArrowDown",tab,"shift-tab":"Shift+"+tab,escape:"Escape",enter:"Enter"};
  const path = "evidence/interaction/"+name+"/";
  const mac = JSON.parse(await file(path+"mac/results.json"));
  const linux = JSON.parse(await file(path+"linux/x11/1/observations.json"));
  const steps = (await file("ports/"+name+".steps")).trim().split("\n").map(line => line.split(":"));
  assert.deepEqual(steps.map(([key]) => key),linux.map(row => row.state));
  const sharing = name === "postcard";
  if (sharing) await page.addInitScript(destinations);
  await page.goto(new URL("/showcase/"+name+"/",origin).href);
  await page.waitForFunction(() => /^(WebGPU|Opaque)/.test(document.querySelector("#renderer").innerText));
  assert.equal(await page.locator(".gl-doc-board canvas").nth(1).isVisible(), live);
  const result = {states:steps.length,live,focus:{},measurements:{}};
  const preview = {"panel-image":"image","panel-icon":"icon","panel-text":"text","panel-url":"url"};
  const clicks = {sources:"Sidebar",details:"Inspector","moved-click":"Sidebar",cleared:"Clear","close-details":"Inspector",
    "panel-image":"Share","panel-retry":"Share","panel-link":"Share",failed:"Choose…",cancelled:"Cancel",accepted:"Choose…"};
  const entry = page.locator(sharing ? "#share" : "#extra button");
  let expectedImage = "No image";
  for (const [i,[step,,,op]] of steps.entries()) {
    if (step === "outside") await page.mouse.click(6,6);
    else if (step in clicks) await page.getByRole("button",{name:clicks[step],exact:true}).click();
    else if (op) await page.keyboard.press(keys[op] ?? op);
    const controls = linux[i].controls;
    const target = controls.find(c => c.focused).name;
    if (["done","outside","panel-escape"].includes(step)) {
      await page.waitForFunction(() => !document.querySelector('dialog[open], #extra [aria-expanded="true"]'));
    }
    const actual = await page.evaluate(observe);
    assert.equal(actual.focus,target,step + " focus");
    assert.equal(actual.source,controls.find(c => c.checked).name,step);
    assert.equal(actual.dialog,controls.some(c => c.role === "dialog"),step);
    if (step === "start" || step === "outside" || step === "unavailable" || step === "panel-reverse" || step === "panel-escape") {
      result.focus[step] = actual.focus;
    }
    if (sharing) {
      if (step in preview) {
        const kind = preview[step], visual = page.locator("[data-kind]");
        assert.equal(await visual.getAttribute("data-kind"),kind);
        if (["image","icon"].includes(kind)) {
          // The preview scales with its dialog from 94% on entry. Measure
          // the settled artwork after the immediate focus checks above.
          await Promise.all([visual.evaluate(img => img.decode()),
            waitForPresentation(page.locator("dialog[open]"))]);
          const box = await visual.evaluate(el => el.getBoundingClientRect().toJSON());
          assert.equal(box.width,64);
          assert.equal(box.height,box.width);
          // The older Mac archive has separate picture and icon sizes.
          assert(mac.artworkAreaPt2[kind] > .9*(kind==="image" ? 68 : 40)**2);
          result.measurements[kind] = box.width;
        } else assert.equal(mac.artworkAreaPt2[kind],0);
        assert((await page.locator(".gl-share-preview").innerText()).includes(await page.locator("#payload").innerText()));
      }
      if (step in mac.outcomes) {
        const outcome = await page.locator("#outcome").getAttribute("data-result");
        assert.equal(outcome,mac.outcomes[step],step);
        result.measurements[step] = outcome;
      }
    } else {
      assert.deepEqual(actual.bar,controls.slice(0,controls.findIndex(c => c.role === "radio button")).map(c => c.name),step);
      assert.deepEqual(actual.menu,controls.filter(c => c.role === "menu item").map(c => [c.name,c.enabled]),step);
      if (step in mac.imports) {
        expectedImage = mac.imports[step];
        const image = page.locator(step === "photo" ? "#photo" : "#page");
        assert(await image.isVisible());
        if (step === "photo") await image.evaluate(img => img.decode());
        else {
          const ink = await image.evaluate(el => [...el.getContext("2d").getImageData(4,4,1,1).data]);
          assert.deepEqual(ink,step === "sketch" ? [228,242,235,255] : [255,247,231,255]);
        }
        result.measurements[step] = expectedImage;
      }
      if (step === "cleared") expectedImage = "No image";
      assert.equal(await page.locator("#caption").innerText(),expectedImage,step);
      if (step === "sources" || step === "moved-click") assert.equal(await page.locator("#sources").isVisible(),step === "sources");
      if (step === "details" || step === "close-details") assert.equal(await page.locator("#details").isVisible(),step === "details");
    }
  }
  if (sharing) {
    const [text,url] = (await file(path+"linux/x11/1/actions.tsv")).split("\n")
      .filter(line => line.includes("Copied")).map(line => line.split("\t")[2]);
    const {copies,calls} = await page.evaluate(() => ({copies:window.copies,calls:window.calls}));
    assert.deepEqual(copies,[text,url]);
    assert.deepEqual(calls,[{url,title:"Evening on the bay"},{text,title:"West jetty"},{url}]);
    result.copies = copies;
    // A picker preview leaves the pending share item alone until commit.
    const group = page.getByRole("radiogroup",{name:"Preview"});
    const link = group.getByRole("radio",{name:"Link"});
    const message = group.getByRole("radio",{name:"Text"});
    await link.press("ArrowLeft");
    assert(await message.evaluate(el => el === document.activeElement));
    assert.equal(await page.locator("#payload").innerText(),url);
    await page.keyboard.press("Escape");
    assert(await link.evaluate(el => el === document.activeElement && el.tabIndex === 0));
    await page.keyboard.press("ArrowLeft");
    await page.keyboard.press("Space");
    assert(await message.isChecked());
    assert(await message.evaluate(el => el === document.activeElement));
    assert.equal(await page.locator("#payload").innerText(),text);
  } else assert.equal(await page.locator("#total").innerText(),"2");
  await page.setViewportSize({width:360,height:720});
  await entry.tap();
  if (sharing) {
    await waitForPresentation(page.locator("dialog[open]"));
    await page.getByRole("button",{name:"Cancel"}).tap();
  } else {
    await waitForPresentation(page.getByRole("menu"));
    await page.getByRole("menuitem",{name:"Take Photo"}).tap();
    assert.equal(await page.locator("#total").innerText(),"3");
    // Simulate the camera going offline while the shared command menu
    // returns focus. The old action must not import a fourth image.
    await entry.press("ArrowDown");
    const photo = page.getByRole("menuitem",{name:"Take Photo"});
    assert(await photo.evaluate(el => el === document.activeElement && !el.disabled));
    await page.getByRole("button",{name:"Offline"}).evaluate(offline => {
      document.querySelector("#extra button").addEventListener("focus", () => offline.click(), {once:true});
    });
    await page.keyboard.press("Enter");
    assert.equal(await page.locator("#device").textContent(),"Offline");
    assert.equal(await page.locator("#available").textContent(),"No device available");
    assert.equal(await page.locator("#total").innerText(),"3");
    assert.equal(await entry.getAttribute("aria-expanded"),"false");
  }
  assert(await entry.evaluate(el => el === document.activeElement));
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth+1));
  return {...result,touchReturn:true};
}

async function check(name,browser,accelerated) {
  const result = {version:browser.version()}, errors = [];
  for (const colorScheme of ["light","dark"]) {
    const live = accelerated && colorScheme === "light";
    const page = await browser.newPage({viewport:{width:1110,height:950},hasTouch:true,colorScheme});
    try {
      page.setDefaultTimeout(6500);
      page.on("pageerror",e => errors.push(e.message));
      if (!live) await page.addInitScript(disableGlassAPIs);
      result[colorScheme] = await replay(page,name,live);
      console.log(browser.browserType().name(),colorScheme,name,"passed");
    } finally { await page.close(); }
  }
  assert.deepEqual(errors,[]);
  return result;
}

export const checkLightbox = (browser,live) => check("lightbox",browser,live);
export const checkPostcard = (browser,live) => check("postcard",browser,live);
