import assert from "node:assert/strict";
import {join} from "node:path";
import {tabKey} from "./tab-key.mjs";
import {waitForPresentation} from "./presentation-ready.mjs";

// Place the panel at each edge of an embedded app. Two same-origin
// documents separate its field from the status item's window.
export async function checkStatusPanels(browser,touch,folder,files,before) {
  const page = await browser.newPage({hasTouch:touch,viewport:{width:600,height:520},
    reducedMotion:touch?"no-preference":"reduce",colorScheme:touch?"dark":"light"});
  const tab = await tabKey(page), errors = [];
  page.on("pageerror",error=>errors.push(error.message));
  page.setDefaultTimeout(5000);
  const width = touch ? 390 : 500, height = 380;
  const fixtures = {
    host:`<input id="peer" style="height:44px"><iframe id="app" width="${width}" height="${height}" src="/app" style="display:block"></iframe>`,
    app:`<link rel="stylesheet" href="/layout.css">
      <style>body{margin:0}#bar{position:fixed}#bar button{width:71px;height:${touch?44:24}px}
      dialog{width:288px;height:162px}dialog button{height:44px}iframe{display:block;border:0}</style>
      <main><div id="bar"></div><dialog aria-label="Capture">
      <button id="next">Next device</button><button id="done">Done</button>
      <iframe title="Editor" width="240" height="70" src="/editor"></iframe></dialog></main>`,
    editor:'<iframe title="Caption" width="210" height="54" style="border:0" src="/caption"></iframe>',
    caption:'<input aria-label="Caption" style="height:44px;box-sizing:border-box;width:180px">',
  };
  const report = {engine:browser.browserType().name(),version:browser.version(),touch,width,height,cases:[]};
  const press = node => touch ? node.tap() : node.click();
  const peer = page.locator("#peer");
  try {
    await page.route("**/*",route=>{
      const file = new URL(route.request().url()).pathname.slice(1);
      if (Object.hasOwn(fixtures,file)) return route.fulfill({body:"<!doctype html>"+fixtures[file],contentType:"text/html"});
      if (!files.has(file)) return route.abort();
      return route.fulfill({path:join(folder,file),contentType:file.endsWith(".css")?"text/css":"text/javascript"});
    });
    await page.goto("http://127.0.0.1/host");
    const app = page.frame({url:"http://127.0.0.1/app"});
    async function mount() {
      const {mountMenuExtra} = await import("/index.mjs");
      const dialog = document.querySelector("dialog");
      window.extra = mountMenuExtra(document.querySelector("main"),{label:"Capture",groups:[],
        bar:document.querySelector("#bar"),dialog,initial:document.querySelector("#next")});
      extra.setPanel(true);
      extra.opener.addEventListener("click",()=>{
        window.opening = {initial:document.activeElement.id,
          animations:dialog.getAnimations().map(item=>item.effect.getTiming().duration)};
      });
    }
    await app.evaluate(mount);
    const dialog = app.locator("dialog");
    const caption = app.frameLocator("iframe").frameLocator("iframe").getByRole("textbox");
    const expanded = () => app.evaluate(()=>extra.expanded && document.querySelector("dialog").open);
    const turns = () => app.evaluate(async()=>{
      await new Promise(resolve=>setTimeout(resolve,0));
      await new Promise(requestAnimationFrame);
    });
    for (const [i,action] of ["escape","leave","reload","toggle"].entries()) {
      await app.locator("#bar").evaluate((bar,i)=>{
        bar.style.cssText=(i%2?"right":"left")+":10px;"+(i>=2?"bottom":"top")+":10px";
      },i);
      await press(app.locator("#bar button"));
      await waitForPresentation(dialog);
      const row = await dialog.evaluate((el,action)=>{
        const rect = node=>{
          const {x,y,width,height} = node.getBoundingClientRect();
          return [x,y,width,height];
        };
        return {action,...window.opening,side:el.dataset.side,anchor:rect(extra.opener),
          panel:rect(el),buttons:[...el.querySelectorAll("button")].map(button=>button.textContent)};
      },action);
      assert.equal(row.initial,"next");
      assert.equal(row.side,i>=2?"top":"bottom");
      assert.deepEqual(row.buttons,["Next device","Done"]);
      const [x,y,w,h] = row.panel;
      const [,ay,,ah] = row.anchor;
      assert.equal(i>=2?ay-y-h:y-ay-ah,touch&&before?-ah:13);
      assert.deepEqual([w,h],[288,162]);
      assert(x>=8 && y>=8 && x+w<=width-8 && y+h<=height-8,JSON.stringify(row));
      assert.equal(row.animations.length,touch&&!before?1:0,JSON.stringify(row));
      await page.keyboard.press(tab);
      assert.equal(await app.evaluate(()=>document.activeElement.id),"done");
      await page.keyboard.press(tab);
      assert.equal(await app.evaluate(()=>document.activeElement.id),"next");
      if (action==="toggle") {
        await app.evaluate(()=>extra.activate());
      } else {
        await press(caption);
        await turns();
        if (action==="reload") {
          await app.locator("iframe").evaluate(el=>new Promise(resolve=>{
            el.addEventListener("load",()=>resolve(),{once:true});
            el.src="/editor?replacement";
          }));
          await press(caption);
          await turns();
        }
        await page.keyboard.type("x");
        assert((await caption.inputValue()).endsWith("x"));
        assert(await expanded());
        if (action==="escape") {
          // Give the editor the first Escape. Only a subsequent,
          // unconsumed Escape may dismiss its owner's status panel.
          await caption.evaluate(el=>el.addEventListener("keydown",event=>event.preventDefault(),{once:true}));
          await page.keyboard.press("Escape");
          assert(await expanded());
          await page.keyboard.press("Escape");
        } else {
          await peer.click();
          await page.keyboard.type("y");
          assert(await peer.evaluate(el=>el===document.activeElement));
        }
      }
      await turns();
      row.open = await expanded();
      row.returned = await app.evaluate(()=>document.activeElement===extra.opener);
      const exit = action==="leave" || action==="reload";
      assert.equal(row.open,before && action!=="toggle",JSON.stringify(row));
      assert.equal(row.returned,!exit && !row.open,JSON.stringify(row));
      report.cases.push(row);
      if (row.open) await app.evaluate(()=>extra.activate());
    }
    report.edits = await peer.inputValue();
    assert.equal(report.edits,"yy");
    assert(await app.evaluate(()=>{
      extra.setPanel(false);
      const restored = extra.opener.hasAttribute("data-gl-menu-trigger") &&
        extra.opener.getAttribute("aria-haspopup")==="menu";
      extra.destroy();
      return restored;
    }));
    // Exercise the identical controller in a top-level document.
    await page.emulateMedia({reducedMotion:"reduce"});
    await page.goto("http://127.0.0.1/app");
    await page.evaluate(mount);
    await page.locator("#bar").evaluate(bar=>bar.style.cssText="right:10px;bottom:10px");
    await press(page.locator("#bar button"));
    await waitForPresentation(page.locator("dialog"));
    report.standalone = await page.evaluate(()=>{
      const dialog = document.querySelector("dialog");
      return {...window.opening,side:dialog.dataset.side,
        gap:extra.opener.getBoundingClientRect().top-dialog.getBoundingClientRect().bottom};
    });
    assert.deepEqual(report.standalone,{initial:"next",animations:[],side:"top",gap:touch&&before?-44:13});
    await page.keyboard.press("Escape");
    assert(await page.evaluate(()=>!extra.expanded && document.activeElement===extra.opener));
    await page.evaluate(()=>extra.destroy());
    assert.deepEqual(errors,[]);
    return report;
  } finally { await page.close(); }
}
