// Replay the package with real browser input and the public Calendar help label.
import assert from "node:assert/strict";
import {helpSize} from "./help-geometry.mjs";
import {tabKey} from "./tab-key.mjs";
import {waitForPresentation} from "./presentation-ready.mjs";
import {readdir,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {chromium,webkit,firefox} from "playwright";

const root=resolve(process.argv[2]);
const versions=(await readdir(root)).filter(f=>/^glassloom-[a-f0-9]{16}$/.test(f));
assert.equal(versions.length,1);
const dir=join(root,versions[0]),files=new Set(await readdir(dir));
const report={version:versions[0],runs:[]};
for (const engine of [chromium,webkit,firefox]) {
  const browser=await engine.launch();
  try {
    for (const touch of [false,true]) {
      const page=await browser.newPage({viewport:{width:touch?390:688,height:touch?844:484},hasTouch:touch});
      await page.route("**/*",route=>{
        const file=new URL(route.request().url()).pathname.slice(1);
        if (!file) return route.fulfill({contentType:"text/html",body:`<!doctype html>
          <link rel=stylesheet href=layout.css><style>body{height:90vh;text-align:right}
          dialog{width:270px;height:180px;text-align:left}</style>
          <button id="opener">Help</button>
          <dialog id="popup"><p>Plan your visit</p><button id="finish">Done</button></dialog>`});
        if (!files.has(file)) return route.abort();
        return route.fulfill({path:join(dir,file),contentType:file.endsWith(".css")?"text/css":"text/javascript"});
      });
      const tab=await tabKey(page);
      await page.goto("http://127.0.0.1/");
      await page.evaluate(async()=>{
        const {mountHelpLink}=await import("/index.mjs");
        window.calls=[];
        window.help=mountHelpLink({opener:document.getElementById("opener"),label:"Calendar help",
          dialog:document.getElementById("popup"),done:document.getElementById("finish"),
          boundary:document.body,onOpen:()=>calls.push("open"),onClose:c=>calls.push(c)});
      });
      const opener=page.getByRole("button",{name:"Calendar help",exact:true});
      const dialog=page.getByRole("dialog",{name:"Calendar help",exact:true});
      const done=page.getByRole("button",{name:"Done",exact:true});
      const {width,height}=await helpSize(opener,touch?44:24);
      assert.equal(await opener.getAttribute("aria-controls"),"popup");
      assert.equal(await opener.getAttribute("aria-haspopup"),"dialog");
      const steps=[];
      for (const [start,end] of [["Enter","Space"],["pointer","Escape"],["Space","pointer"]]) {
        if (start==="pointer") await (touch?opener.tap():opener.click());
        else await opener.press(start);
        await dialog.waitFor({timeout:2500});
        assert.equal(await page.locator("#opener").getAttribute("aria-expanded"),"true");
        assert.equal(await page.evaluate(()=>document.activeElement.id),"finish");
        if (end==="pointer") await (touch?done.tap():done.click());
        else await page.keyboard.press(end);
        await dialog.waitFor({state:"hidden",timeout:2500});
        assert.equal(await opener.getAttribute("aria-expanded"),"false");
        assert.equal(await page.evaluate(()=>document.activeElement.id),"opener");
        steps.push([start,end]);
      }
      const calls=await page.evaluate(()=>window.calls.splice(0));
      // A Help panel can own another Help panel. Holding Enter must never
      // activate the newly focused Done button or reopen the previous guide.
      await page.evaluate(async()=>{
        const {mountHelpLink}=await import("/index.mjs");
        const outer=document.querySelector("#popup");
        outer.insertAdjacentHTML("beforeend",'<button id="more">More</button><dialog id="inner"><button id="back">Back</button></dialog>');
        window.nested=mountHelpLink({opener:document.querySelector("#more"),label:"Arrival help",
          dialog:document.querySelector("#inner"),done:document.querySelector("#back"),
          onOpen:()=>calls.push("child"),onClose:c=>calls.push("child-"+c)});
      });
      const inner=page.getByRole("dialog",{name:"Arrival help",exact:true});
      const more=page.getByRole("button",{name:"Arrival help",exact:true});
      const focus=async id=>assert.equal(await page.evaluate(()=>document.activeElement.id),id);
      const repeat=async id=>{
        await page.keyboard.down("Enter");
        await page.keyboard.down("Enter");
        await page.keyboard.up("Enter");
        await focus(id);
      };
      await opener.focus();
      await repeat("finish");
      await more.focus();
      await repeat("back");
      await page.keyboard.press(tab);
      await focus("back");
      await page.keyboard.press(tab.replace("Tab","Shift+Tab"));
      await focus("back");
      // A nested guide can gain a disclosure and an editor after opening.
      await inner.evaluate(el=>el.insertAdjacentHTML("beforeend",`
        <details><summary id="tips">Tips</summary><button>Copy</button></details>
        <section aria-disabled="true"><button>Send</button></section>
        <div contenteditable="true" id="draft"><span contenteditable="true">Notes</span></div>`));
      for (const [key,ids] of [[tab,["tips","draft","back"]],[tab.replace("Tab","Shift+Tab"),["draft","tips","back"]]]) {
        for (const id of ids) {
          await page.keyboard.press(key);
          await focus(id);
        }
      }
      await page.locator("#draft").focus();
      const marked=await page.locator("#draft").evaluate(el=>{
        el.dispatchEvent(new CompositionEvent("compositionstart",{bubbles:true}));
        const free=el.dispatchEvent(new KeyboardEvent("keydown",{key:"Tab",bubbles:true,cancelable:true}));
        el.dispatchEvent(new CompositionEvent("compositionend",{bubbles:true}));
        return free;
      });
      assert(marked);
      await focus("draft");
      await page.keyboard.press("Escape");
      await inner.waitFor({state:"hidden",timeout:2500});
      await focus("more");
      assert.equal(await page.locator("#opener").getAttribute("aria-expanded"),"true");
      await (touch?more.tap():more.click());
      await waitForPresentation(inner);
      await focus("back");
      await repeat("more");
      await page.keyboard.press("Escape");
      await dialog.waitFor({state:"hidden",timeout:2500});
      await focus("opener");
      const nested=await page.evaluate(()=>{window.nested.destroy();window.help.destroy();return window.calls});
      assert.deepEqual(nested,["open","child","child-escape","child","child-done","escape"]);
      assert.deepEqual(calls,["open","done","open","escape","open","done"]);
      assert.equal(await page.getByRole("button",{name:"Help",exact:true}).count(),1);
      assert.equal(await opener.count(),0);
      assert.deepEqual(await page.pageErrors(),[]);
      report.runs.push({engine:engine.name(),build:browser.version(),touch,width,height,steps,calls,nested});
      console.log(engine.name(),touch,width,height,calls);
      await page.close();
    }
  } finally {await browser.close()}
}
await writeFile(process.argv[3],JSON.stringify(report,null,2)+"\n");
