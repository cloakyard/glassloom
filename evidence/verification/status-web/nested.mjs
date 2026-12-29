// Verify that focus inside a panel-owned document stays with the panel.
// Compare the shared popover and the status panel on the same package.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {createRequire} from "node:module";
import {join,resolve} from "node:path";

const {chromium,firefox,webkit}=createRequire(new URL("../../../site/package.json",import.meta.url))("playwright");
const modules=resolve(process.argv[2]);
const versions=(await readdir(modules)).filter(file=>/^glassloom-[a-f0-9]{16}$/.test(file));
assert.equal(versions.length,1);
const dir=join(modules,versions[0]), files=new Set(await readdir(dir));
const report={module:versions[0],runs:[]};
const html=`<!doctype html><link rel="stylesheet" href="/layout.css">
<style>button{height:44px}dialog{inset:auto;margin:0}iframe{display:block;width:220px;height:72px}</style>
<main><div id="bar"></div><dialog aria-label="Capture"><button id="next">Next device</button>
<iframe title="Settings" srcdoc='<input aria-label="Caption" style="height:44px">'></iframe></dialog></main>`;

async function sample(browser,kind,touch) {
  const page=await browser.newPage({hasTouch:touch,viewport:{width:460,height:510},reducedMotion:"reduce"});
  const errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  page.setDefaultTimeout(3500);
  try {
    await page.route("**/*",route=>{
      const file=new URL(route.request().url()).pathname.slice(1);
      if (!file) return route.fulfill({body:`<!doctype html>
        <input id="peer" style="height:44px"><iframe width=410 height=380 src="/app"></iframe>`,
        contentType:"text/html"});
      if (file==="app") return route.fulfill({body:html,contentType:"text/html"});
      if (!files.has(file)) return route.abort();
      return route.fulfill({path:join(dir,file),contentType:file.endsWith(".css")?"text/css":"text/javascript"});
    });
    await page.goto("http://127.0.0.1/");
    const app=page.frame({url:"http://127.0.0.1/app"});
    await app.evaluate(async kind=>{
      const {mountPopover,mountMenuExtra}=await import("/index.mjs");
      const bar=document.querySelector("#bar");
      const options={dialog:document.querySelector("dialog"),initial:document.querySelector("#next")};
      window.blurs=0;
      window.addEventListener("blur",event=>{if (event.isTrusted) blurs++;});
      if (kind==="popover") {
        const opener=document.createElement("button");
        opener.textContent="Capture";
        bar.append(opener);
        mountPopover({opener,...options});
      } else {
        window.extra=mountMenuExtra(document.querySelector("main"),{bar,label:"Capture",groups:[],...options});
        window.extra.setPanel(true);
      }
    },kind);
    const press=el=>touch?el.tap():el.click();
    async function enter() {
      await press(app.getByRole("button",{name:"Capture"}));
      assert(await app.locator("#next").evaluate(el=>document.activeElement===el));
      await press(app.frameLocator("iframe").getByRole("textbox",{name:"Caption"}));
      await page.keyboard.type("x");
      // Let the blur task finish before checking the retained panel.
      await app.evaluate(()=>new Promise(resolve=>setTimeout(resolve,0)));
    }
    await enter();
    const latest=await app.evaluate(()=>{
      const frame=document.querySelector("iframe");
      return {
        blurs,
        open:document.querySelector("dialog").open,
        expanded:document.querySelector("#bar button").getAttribute("aria-expanded")==="true",
        ownsFocus:document.activeElement===frame,
        text:frame.contentDocument.querySelector("input").value,
      };
    });
    if (kind==="extra") {
      const peer=page.locator("#peer");
      await peer.click();
      await page.keyboard.type("y");
      await app.locator("dialog").waitFor({state:"hidden"});
      latest.peerText=await peer.inputValue();
      latest.dismissed=await app.evaluate(()=>document.querySelector("#bar button").getAttribute("aria-expanded")==="false");
      assert.equal(latest.peerText,"y");
      assert(latest.dismissed);
      if (latest.open) {
        for (const action of ["hide","switch"]) {
          await enter();
          const cleaned=await app.evaluate(action=>{
            const dialog=document.querySelector("dialog");
            if (!dialog.open) return false;
            if (action==="hide") window.dispatchEvent(new PageTransitionEvent("pagehide",{persisted:true}));
            else window.extra.setPanel(false);
            return !dialog.open && !window.extra.expanded && !window.extra.opener.inert &&
              window.extra.opener.getAttribute("aria-haspopup")===(action==="hide"?"dialog":"menu");
          },action);
          assert(cleaned,action);
          latest[action]=cleaned;
        }
        await app.evaluate(()=>window.extra.destroy());
      }
    }
    assert.deepEqual(errors,[]);
    return {engine:browser.browserType().name(),version:browser.version(),kind,touch,...latest};
  } finally {await page.close();}
}
for(const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    for(const touch of [false,true]) {
      for(const kind of ["popover","extra"]) report.runs.push(await sample(browser,kind,touch));
    }
  } finally {await browser.close();}
}
console.log(JSON.stringify(report,null,2));
for(const run of report.runs) {
  assert(run.blurs>0, "Expected a native window focus transition");
  assert(run.open && run.expanded && run.ownsFocus && run.text==="x",
    run.engine+" "+run.kind+" lost the nested caption field");
}
