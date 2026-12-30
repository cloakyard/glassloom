// Exercise the public extra in an embedded application. Clicking the field in
// the outer document sends a real window blur, including in headless WebKit.
import assert from "node:assert/strict";
import {readdir,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {chromium,firefox,webkit} from "playwright";
import {checkStatusPanels} from "./check-status-panels.mjs";
import {tabKey} from "./tab-key.mjs";
import {waitForPresentation} from "./presentation-ready.mjs";

const root = resolve(process.argv[2]);
const versions = (await readdir(root)).filter(x => /^glassloom-[a-f0-9]{16}$/.test(x));
assert.equal(versions.length,1);
const folder = join(root,versions[0]), files = new Set(await readdir(folder));
const report = {module:versions[0], runs:[]};
const panelsOnly = process.argv.includes("--panels-only");
const before = process.argv.includes("--before");
const site = process.env.SITE_URL;

async function fixture(frame) {
  await frame.evaluate(async () => {
    const {mountMenuExtra} = await import("/index.mjs");
    const total = document.querySelector("#total");
    const items = ["Take Photo","Scan Document","Add Sketch"].map((label,i) => ({
      label,id:"device-"+i,enabled:() => i===1,
      run:() => { total.textContent = String(+total.textContent + 1); }
    }));
    const dialog = document.querySelector("#panel");
    window.extra = mountMenuExtra(document.querySelector("main"),{
      label:"Capture", bar:document.querySelector("#extra"), groups:[{id:"devices",items}],
      dialog,initial:document.querySelector("#next")
    });
    document.querySelector("#done").onclick = () => dialog.close();
    document.querySelector("#style").onclick = () => extra.setPanel(!extra.panel);
  });
}

async function run(browser,touch,lightbox) {
  const page = await browser.newPage({viewport:{width:900,height:1040}, hasTouch:touch,
    colorScheme:touch?"dark":"light",reducedMotion:touch?"no-preference":"reduce"});
  const engine = browser.browserType().name();
  const result = {engine,version:browser.version(),touch,host:lightbox?"Lightbox":"package"};
  const tab = await tabKey(page), errors = [];
  page.on("pageerror",e => errors.push(e.message));
  page.setDefaultTimeout(4200);
  try {
    const origin = lightbox ? new URL(site).origin : "http://127.0.0.1";
    const app = lightbox ? "/showcase/lightbox/" : "/fixture";
    await page.route("**/*",route => {
      const url = new URL(route.request().url());
      if (url.origin !== origin) return route.abort();
      const file = url.pathname.slice(1);
      if (file==="host") return route.fulfill({contentType:"text/html",body:`<!doctype html>
        <input id="peer" aria-label="Other document" style="height:44px;display:block">
        <iframe title="Studio" width="${touch?390:700}" height="940" src="${app}"></iframe>`});
      if (lightbox) return route.continue();
      if (file==="fixture") return route.fulfill({contentType:"text/html",body:`<!doctype html>
        <link rel=stylesheet href="commands.css"><link rel=stylesheet href="layout.css">
        <style>button{min-height:44px}dialog{margin:0;inset:auto;width:275px}</style>
        <main><div id=extra></div><button id=style>Change style</button><output id=total>0</output>
        <dialog id=panel aria-label=Capture><button id=next>Next device</button>
        <button id=done>Done</button></dialog></main>`});
      if (!files.has(file)) return route.abort();
      return route.fulfill({path:join(folder,file),contentType:file.endsWith(".css")?"text/css":"text/javascript"});
    });
    await page.goto(origin+"/host");
    const frame = page.frame({url:origin+app});
    assert(frame);
    if (!lightbox) await fixture(frame);
    const opener = frame.locator("#extra button"), dialog = frame.locator("#panel");
    const peer = page.locator("#peer");
    const menu = frame.getByRole("menu",{name:"Capture",exact:true});
    const scan = frame.getByRole("menuitem",{name:"Scan Document",exact:true});
    const press = node => touch ? node.tap() : node.click();
    const focused = node => node.evaluate(el => el===document.activeElement);
    const open = () => opener.getAttribute("aria-expanded").then(v => v==="true");
    const count = () => frame.locator("#total").textContent();
    await opener.waitFor();
    if (lightbox) {
      const blank = frame.locator("#blank");
      await blank.waitFor();
      assert(await blank.evaluate(el => {
        // The white prompt needs the dark board behind it, including in Light.
        for (let n=el; n && n.id!=="board"; n=n.parentElement)
          if (getComputedStyle(n).backgroundColor!=="rgba(0, 0, 0, 0)") return false;
        return !!el.closest("#board");
      }), "The capture preview covers the empty state's background");
    }
    if (touch) {
      await opener.scrollIntoViewIfNeeded();
      assert(await opener.evaluate(el=>{
        const r = el.getBoundingClientRect();
        const x = r.left + r.width / 2, y = r.top + r.height / 2;
        return [[0,21],[0,-21],[21,0],[-21,0]].every(([dx,dy])=>
          el.contains(document.elementFromPoint(x+dx,y+dy)));
      }),"Capture must accept input across its padded target");
    }
    await frame.evaluate(() => {
      window.departures = 0;
      window.addEventListener("blur",e => { if (e.isTrusted) departures++; });
    });
    async function leave() {
      const n = await frame.evaluate(()=>window.departures);
      await peer.click();
      await frame.waitForFunction(prev => window.departures > prev,n);
      await page.keyboard.type("x");
      assert(await focused(peer));
      assert.equal(await frame.evaluate(()=>document.hasFocus()),false);
      assert.equal(await count(),"0");
      return await open();
    }
    await press(opener);
    await menu.waitFor();
    await waitForPresentation(menu);
    assert(await frame.getByRole("menuitem",{name:"Take Photo"}).isDisabled());
    assert(await frame.getByRole("menuitem",{name:"Add Sketch"}).isDisabled());
    assert(await scan.isEnabled());
    const items = menu.getByRole("menuitem");
    result.commands = await items.evaluateAll(all=>all.map(item=>item.getAttribute("aria-label")));
    result.enabled = await items.evaluateAll(all=>all.map(item=>!item.matches(":disabled")));
    assert.match(await menu.ariaSnapshot(),/menuitem "Scan Document"/);
    if (touch) {
      result.commandHeight = await scan.evaluate(el=>el.offsetHeight);
      assert(result.commandHeight>=44);
    }
    await page.keyboard.press("ArrowDown");
    assert(await focused(scan));
    result.highlighted = await frame.evaluate(()=>document.activeElement.getAttribute("aria-label"));
    result.menuLeftOpen = await leave();
    assert.equal(result.menuLeftOpen,before);
    assert.equal(await menu.isVisible(),before);
    if (before) await frame.evaluate(()=>extra.activate());
    await press(frame.locator("#style"));
    await press(opener);
    await dialog.waitFor();
    await waitForPresentation(dialog);
    assert.equal(await opener.getAttribute("aria-haspopup"),"dialog");
    assert(await focused(frame.getByRole("button",{name:"Next device"})));
    const panel = frame.getByRole("dialog",{name:"Capture",exact:true});
    result.buttons = await panel.getByRole("button").allTextContents();
    assert.match(await panel.ariaSnapshot(),/button "Next device"/);
    if (touch) {
      result.panelHeights = await panel.getByRole("button").evaluateAll(nodes=>nodes.map(el=>el.offsetHeight));
      assert.equal(result.panelHeights.length,2);
      assert(result.panelHeights.every(n=>n>=44),JSON.stringify(result.panelHeights));
    }
    await page.keyboard.press(tab);
    assert(await focused(frame.getByRole("button",{name:"Done",exact:true})));
    result.panelLeftOpen = await leave();
    assert.equal(result.panelLeftOpen,before);
    assert.equal(await dialog.isVisible(),before);
    assert.equal(await peer.inputValue(),"xx");
    result.edits = await peer.inputValue();
    result.departures = await frame.evaluate(()=>window.departures);
    if (!lightbox) {
      if (!before) await frame.evaluate(()=>extra.activate());
      await frame.evaluate(()=>extra.activate());
      result.panelAfterToggle = await open();
      assert.equal(result.panelAfterToggle,before);
      if (before) { assert.deepEqual(errors,[]); return result; }
      assert(await focused(opener));
      // An old queued close must not invalidate a new activation.
      await frame.evaluate(()=>{ extra.activate();extra.activate();extra.activate(); });
      await dialog.waitFor();
      assert(await open());
    } else {
      await press(opener);
      await dialog.waitFor();
    }
    await page.keyboard.press("Escape");
    await dialog.waitFor({state:"hidden"});
    await frame.waitForFunction(()=>document.querySelector("#extra button").getAttribute("aria-expanded")==="false");
    assert(await focused(opener));
    await press(frame.locator("#style"));
    assert.equal(await opener.getAttribute("aria-haspopup"),"menu");
    await press(opener);
    await menu.waitFor();
    await page.keyboard.press("Escape");
    assert(!await open() && await focused(opener));
    await opener.press("ArrowDown");
    assert(await focused(scan));
    await page.keyboard.press("Enter");
    assert(!await open() && await focused(opener));
    assert.equal(await count(),"1");
    result.imports = 1;
    if (lightbox) assert.equal(await frame.locator("#caption").textContent(),"Field record");
    else {
      await frame.evaluate(()=>{extra.activate();extra.setPanel(true);extra.activate();});
      assert(await dialog.isVisible());
      // A bfcache pagehide can be delivered without a window blur.
      await frame.evaluate(()=>window.dispatchEvent(new PageTransitionEvent("pagehide",{persisted:true})));
      assert(!await dialog.isVisible());
      await frame.evaluate(()=>{extra.activate();extra.destroy(); extra.activate(); extra.setPanel(false);});
      assert(!await dialog.isVisible());
      assert.equal(await opener.count(),0);
    }
    assert.deepEqual(errors,[]);
    return result;
  } finally { await page.close(); }
}
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    if (panelsOnly || !before) {
      for (const touch of [false,true]) {
        (report.panels ??= []).push(await checkStatusPanels(browser,touch,folder,files,before));
      }
    }
    if (panelsOnly) continue;
    for (const lightbox of site&&!before?[false,true]:[false]) {
      for (const touch of [false,true]) {
        const row = await run(browser,touch,lightbox);
        console.log(row.engine,row.host,row.touch?"touch":"mouse","passed");
        report.runs.push(row);
      }
    }
  } finally { await browser.close(); }
}
await writeFile(process.argv[3],JSON.stringify(report,null,2)+"\n");
