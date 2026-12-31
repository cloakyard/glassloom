// The embedding page, app and editor use browser focus routing. Serve the
// editor at a different port without sending any request off the test page.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {basename,join,resolve} from "node:path";
import {chromium,firefox,webkit} from "playwright";
import {waitForPresentation} from "./presentation-ready.mjs";

const folder=resolve(process.argv[2]), files=new Set(await readdir(folder));
const ownership=process.argv.includes("--ownership");
const baseline=process.argv.includes("--before");
const home="http://127.0.0.1:7011", external="http://127.0.0.1:7012/edit";
const report={module:basename(folder),runs:[]};
async function run(browser,touch) {
  const page=await browser.newPage({hasTouch:touch,viewport:{width:570,height:550},
    reducedMotion:touch?"no-preference":"reduce",colorScheme:touch?"dark":"light"});
  const width=touch?390:500;
  const docs={
    host:`<input aria-label="Outside" style="height:44px"><iframe width="${width}" height="440" style="display:block" src="${home}/app"></iframe>`,
    app:`<link rel="stylesheet" href="/layout.css"><style>dialog{width:288px;height:190px}
        iframe{width:240px;height:76px;border:0;display:block}button{height:44px}</style>
      <main><div id="bar"></div><dialog id="panel" aria-label="Capture">
      <button id="next">Next device</button><iframe title="Editor" src="${external}"></iframe>
      <button id="more">Help</button><dialog id="guide"><button id="back">Back</button>
      <iframe title="Guide" src="/edit"></iframe></dialog></dialog></main>`,
    wrapper:`<style>body{margin:0}</style><iframe src="${external}" width="220" height="66" style="border:0"></iframe>`,
    local:`<style>body{margin:0}dialog{padding:0;margin:0;border:0}iframe{width:220px;height:44px;border:0}</style>
      <button id="launch">Help</button><dialog id="details"><button id="done">Done</button>
      <iframe title="Detail" src="/edit"></iframe></dialog>`,
    edit:'<input aria-label="Caption" style="height:44px;width:180px">',
  };
  const result={engine:browser.browserType().name(),version:browser.version(),touch,width,departures:[]};
  const press=target=>touch?target.tap():target.click();
  page.setDefaultTimeout(3500);
  try {
    await page.route("**/*",route=>{
      const file=new URL(route.request().url()).pathname.slice(1);
      if (Object.hasOwn(docs,file)) return route.fulfill({contentType:"text/html",body:"<!doctype html>"+docs[file]});
      if (!files.has(file)) return route.abort();
      return route.fulfill({path:join(folder,file),contentType:file.endsWith(".css")?"text/css":"text/javascript"});
    });
    await page.goto((touch?new URL(external).origin:home)+"/host");
    const app=page.frame({url:home+"/app"});
    const panel=app.locator("#panel"), opener=app.locator("#bar button"), peer=page.getByRole("textbox");
    const frame=app.locator("iframe[title=Editor]");
    await app.evaluate(async()=>{
      const {mountMenuExtra,mountHelpLink}=await import("/index.mjs");
      const el=id=>document.getElementById(id);
      window.extra=mountMenuExtra(document.querySelector("main"),{label:"Capture",groups:[],
        bar:el("bar"),dialog:el("panel"),initial:el("next")});
      extra.setPanel(true);
      window.reasons=[];
      window.help=mountHelpLink({opener:el("more"),label:"Capture help",dialog:el("guide"),
        done:el("back"),onClose:reason=>reasons.push(reason)});
    });
    const open=async()=>{
      await press(opener);
      await waitForPresentation(panel);
      assert(await app.evaluate(()=>extra.expanded && document.activeElement.id==="next"));
    };
    const navigate=src=>frame.evaluate((node,src)=>new Promise(resolve=>{
      node.addEventListener("load",()=>resolve(),{once:true});
      node.src=src;
    }),src);
    if (ownership) {
      await navigate("/local");
      const inner=frame.contentFrame();
      await inner.locator("#launch").evaluate(async opener=>{
        const {mountHelpLink}=await import("/index.mjs");
        window.reasons=[];
        window.help=mountHelpLink({opener,label:"Details",dialog:document.querySelector("#details"),
          done:document.querySelector("#done"),onClose:reason=>reasons.push(reason)});
      });
      await open();
      await press(inner.locator("#launch"));
      const field=inner.frameLocator("iframe").getByRole("textbox");
      if (baseline) await field.focus();
      else {
        await waitForPresentation(inner.locator("#details"));
        await page.keyboard.press("Tab");
        assert(await field.evaluate(el=>document.activeElement===el && document.hasFocus()));
      }
      await page.keyboard.press("Escape");
      result.wrapper=await app.evaluate(()=>{
        const frame=document.querySelector("iframe").contentDocument;
        return [extra.expanded,frame.querySelector("dialog").open,frame.activeElement.id,...frame.defaultView.reasons];
      });
      if (!baseline) assert.deepEqual(result.wrapper,[true,false,"launch","escape"]);
      await app.evaluate(()=>{
        document.querySelector("iframe").contentWindow.help.destroy();
        if (extra.expanded) extra.activate();
        document.querySelector("#guide iframe").remove();
      });
      await open();
      await press(app.locator("#more"));
      await waitForPresentation(app.locator("#guide"));
      await app.locator("#guide").evaluate(dialog=>{
        dialog.insertAdjacentHTML("beforeend",'<iframe title="Late" src="/edit"></iframe>');
      });
      await app.frameLocator("iframe[title=Late]").getByRole("textbox").focus();
      await page.keyboard.press("Escape");
      result.late=await app.evaluate(()=>[extra.expanded,document.getElementById("guide").open,
        document.activeElement.id,...reasons]);
      if (!baseline) assert.deepEqual(result.late,[true,false,"more","escape"]);
      await app.evaluate(()=>{help.destroy();extra.destroy()});
      assert.deepEqual(await page.pageErrors(),[]);
      return result;
    }
    for (const mode of ["direct","wrapper","navigate"]) {
      if (mode!=="direct") await navigate(mode==="wrapper"?"/wrapper":"/edit");
      await open();
      if (mode==="navigate") {
        await press(frame.contentFrame().getByRole("textbox"));
        await navigate(external+"?reload");
      }
      const child=mode==="wrapper"?frame.contentFrame().frameLocator("iframe"):frame.contentFrame();
      const caption=child.getByRole("textbox");
      assert(await frame.evaluate(node=>(node.contentDocument?.querySelector("iframe")??node).contentDocument===null));
      await press(caption);
      await page.keyboard.type("x");
      assert.equal(await caption.inputValue(),"x");
      assert(await app.evaluate(()=>extra.expanded && document.hasFocus()));
      await press(peer);
      await page.keyboard.type("y");
      if (baseline) await app.evaluate(()=>new Promise(resolve=>setTimeout(resolve,250)));
      else await panel.waitFor({state:"hidden"});
      await page.keyboard.type("z");
      assert(await peer.evaluate(node=>node===document.activeElement));
      const stayed=await app.evaluate(()=>extra.expanded);
      assert.equal(stayed,await panel.isVisible());
      result.departures.push({mode,stayed});
      assert.equal(stayed,baseline,JSON.stringify(result));
      if (stayed) await app.evaluate(()=>extra.activate());
    }
    result.outside=await peer.inputValue();
    assert.equal(result.outside,"yzyzyz");
    await open();
    const guide=app.locator("#guide");
    await press(app.locator("#more"));
    await waitForPresentation(guide);
    const local=app.frameLocator("iframe[title=Guide]").getByRole("textbox");
    await press(local);
    await local.evaluate(node=>node.addEventListener("keydown",event=>event.preventDefault(),{once:true}));
    await page.keyboard.press("Escape");
    assert(await guide.isVisible() && await panel.isVisible());
    await page.keyboard.press("Escape");
    result.escape=await app.evaluate(()=>[extra.expanded,document.getElementById("guide").open,
      document.activeElement.id,...reasons]);
    if (!baseline) {
      assert.deepEqual(result.escape,[true,false,"more","escape"]);
      await page.keyboard.press("Escape");
      assert(await app.evaluate(()=>!extra.expanded && document.activeElement===extra.opener));
    }
    if (!baseline) {
      // Count reads in the app, never in the foreign editor. While editing,
      // only the foreground check should repeat. Switching back to a local
      // control or unmounting must leave no background work.
      await open();
      await app.evaluate(()=>{
        const focused=document.hasFocus.bind(document);
        window.reads=0;
        document.hasFocus=()=>{reads++;return focused()};
      });
      const quiet=async()=>{
        const reads=await app.evaluate(async()=>{
          await new Promise(resolve=>setTimeout(resolve,150));
          window.reads=0;
          await new Promise(resolve=>setTimeout(resolve,250));
          return window.reads;
        });
        assert.equal(reads,0);
        return reads;
      };
      const caption=frame.contentFrame().getByRole("textbox");
      result.idle=await quiet();
      await press(caption);
      await app.waitForFunction(()=>reads>=2);
      await app.locator("#next").focus();
      assert(await app.evaluate(()=>extra.expanded && document.activeElement.id==="next"));
      result.returned=await quiet();
      await press(caption);
      await app.waitForFunction(()=>reads>=2);
      await app.evaluate(()=>{help.destroy();extra.destroy()});
      result.destroyed=await quiet();
      assert(!await panel.isVisible());
    } else await app.evaluate(()=>{help.destroy();extra.destroy()});
    assert.deepEqual(await page.pageErrors(),[]);
    return result;
  } finally {await page.close()}
}
for (const type of [chromium,firefox,webkit]) {
  const browser=await type.launch();
  try {for (const touch of [false,true]) report.runs.push(await run(browser,touch))}
  finally {await browser.close()}
}
console.log(JSON.stringify(report,null,2));
