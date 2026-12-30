// Replay browser-owned Escape from an embedded caption and a focus change
// that fits between two checks of an opaque editor. All requests are local.
// Pass an extracted glassloom-web/glassloom-<hash> module directory.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {basename,join,resolve} from "node:path";
import {release} from "node:os";
import {chromium,firefox,webkit} from "playwright";
import {waitForPresentation} from "./presentation-ready.mjs";

const before=process.argv[3]==="--before";
assert.equal(process.argv.length,before?4:3,"Usage: node site/scripts/test-panel-escape.mjs MODULE [--before]");
const folder=resolve(process.argv[2]),files=new Set(await readdir(folder));
const home="http://127.0.0.1:7011",foreign="http://127.0.0.1:7012";
const report={module:basename(folder),platform:process.platform,release:release(),
  input:"Browser keyboard with mouse or emulated touch. Brief departure uses programmatic focus in one task.",
  runs:[]};

async function run(browser,touch,opaque,nested) {
  const width=touch?390:500;
  const page=await browser.newPage({viewport:{width:570,height:550},hasTouch:touch,
    reducedMotion:touch?"no-preference":"reduce",colorScheme:touch?"dark":"light"});
  const result={engine:browser.browserType().name(),version:browser.version(),touch,width,opaque,nested};
  const editor='<iframe title="Editor" src="'+(opaque?foreign:home)+'/edit"></iframe>';
  const content=nested ? '<button id="help">Help</button><dialog id="guide"><button id="back">Back</button>'+
    editor+'</dialog>' : editor;
  const docs={
    host:'<input aria-label="Outside" style="height:44px"><iframe width="'+width+'" height="440" style="display:block" src="/app"></iframe>',
    app:'<link rel="stylesheet" href="/layout.css"><style>dialog{width:288px;height:190px}iframe{display:block;width:220px;height:72px;border:0}button{height:44px}</style>'+
      '<main><div id="bar"></div><dialog id="capture" aria-label="Capture"><button id="next">Next device</button>'+
      content+'<button id="done">Done</button></dialog></main>',
    edit:'<input aria-label="Caption" style="height:44px;width:180px">'
  };
  const press=node=>touch?node.tap():node.click();
  page.setDefaultTimeout(4000);
  try {
    await page.route("**/*",route=>{
      const {origin,pathname}=new URL(route.request().url());
      const name=pathname.slice(1);
      if (origin!==home && !(origin===foreign && name==="edit")) return route.abort();
      if (Object.hasOwn(docs,name)) return route.fulfill({contentType:"text/html",body:"<!doctype html>"+docs[name]});
      if (!files.has(name)) return route.abort();
      return route.fulfill({path:join(folder,name),contentType:name.endsWith(".css")?"text/css":"text/javascript"});
    });
    await page.goto(home+"/host");
    const app=page.frame({url:home+"/app"}),panel=app.locator("#capture");
    const opener=app.locator("#bar button"),field=app.frameLocator("iframe").locator("input");
    const peer=page.getByRole("textbox");
    await app.evaluate(async()=>{
      const {mountMenuExtra,mountHelpLink}=await import("/index.mjs");
      const dialog=document.querySelector("dialog"),next=document.querySelector("#next");
      window.extra=mountMenuExtra(document.querySelector("main"),{label:"Capture",groups:[],
        bar:document.querySelector("#bar"),dialog,initial:next});
      extra.setPanel(true);
      const guide=document.querySelector("#guide");
      window.helpPanel=guide && mountHelpLink({opener:document.querySelector("#help"),label:"Details",
        dialog:guide,done:document.querySelector("#back")});
      window.log={checks:0,cancels:0,actions:0};
      const hasFocus=document.hasFocus.bind(document);
      document.hasFocus=()=>{log.checks++;return hasFocus()};
      document.addEventListener("cancel",()=>log.cancels++,true);
      for (const button of dialog.querySelectorAll("button:not(#help)"))
        button.addEventListener("click",()=>log.actions++);
    });
    await field.evaluate(input=>{
      window.escapes=[];
      input.addEventListener("keydown",event=>{
        if (event.key!=="Escape") return;
        if (!escapes.length) event.preventDefault();
        escapes.push({trusted:event.isTrusted,consumed:event.defaultPrevented});
      });
    });
    assert.equal(await app.locator("iframe").evaluate(el=>el.contentDocument===null),opaque);
    const enter=async()=>{
      await press(opener);
      await waitForPresentation(panel);
      assert(await app.evaluate(()=>extra.expanded && document.activeElement.id==="next"));
      if (nested) {
        await press(app.locator("#help"));
        await waitForPresentation(app.locator("#guide"));
      }
      await press(field);
      assert(await field.evaluate(node=>document.hasFocus() && document.activeElement===node));
    };
    const state=()=>app.evaluate(()=>{
      const active=document.activeElement;
      const guide=document.querySelector("#guide");
      return {expanded:extra.expanded,open:document.querySelector("#capture").open,
        guide:guide?.open??false,focus:active===extra.opener?"opener":active.id||active.localName,cancels:log.cancels};
    });
    await enter();
    await page.keyboard.type("x");
    await page.keyboard.press("Escape");
    result.consumed=await state();
    assert.deepEqual(result.consumed,{expanded:true,open:true,guide:nested,focus:"iframe",cancels:0});
    await page.keyboard.type("y");
    assert.equal(await field.inputValue(),"xy");
    await page.keyboard.press("Escape");
    await app.evaluate(()=>new Promise(resolve=>setTimeout(resolve,250)));
    result.escape=await state();
    result.editorKeys=await field.evaluate(()=>escapes);
    assert.deepEqual(result.editorKeys,[
      {trusted:true,consumed:true},{trusted:true,consumed:false}
    ]);
    // Some browsers leave Escape inside the foreign frame. Check that
    // the user can keep editing, then leave by keyboard without activating
    // a button. If a browser delivers Escape directly, verify its target.
    if (nested?result.escape.guide:result.escape.open) {
      assert(opaque);
      assert.deepEqual(result.escape,result.consumed);
      await page.keyboard.type("z");
      assert.equal(await field.inputValue(),"xyz");
      await page.keyboard.press("Shift+Tab");
      result.reverseTab=(await state()).focus;
      assert((nested?["back","guide"]:["next","capture"]).includes(result.reverseTab));
      await page.keyboard.press("Escape");
    }
    if (nested) {
      result.afterHelp=await state();
      assert(result.afterHelp.expanded && result.afterHelp.open && !result.afterHelp.guide && result.afterHelp.focus==="help");
      await page.keyboard.press("Escape");
    }
    result.closed=await state();
    assert(!result.closed.expanded && !result.closed.open && !result.closed.guide && result.closed.focus==="opener");
    if (opaque && !nested) {
      await enter();
      const initial=await app.evaluate(()=>log.checks);
      await app.waitForFunction(n=>log.checks>=n+2,initial);
      // Two real focus transitions in one task, with no chance for the
      // delegated-focus timer to fire between them. Read the host's
      // focus from the app document only. The editor stays opaque.
      result.brief=await app.evaluate(async before=>{
        const wasFocused=document.hasFocus();
        const outside=parent.document.querySelector("input");
        outside.focus();
        const away=!document.hasFocus() && parent.document.activeElement===outside;
        document.querySelector("#next").focus();
        const back=document.hasFocus() && document.activeElement.id==="next";
        await Promise.resolve();
        if (extra.expanded!==before) throw Error("Unexpected panel state after the focus transfer");
        return {wasFocused,away,back};
      },before);
      assert.deepEqual(result.brief,{wasFocused:true,away:true,back:true});
      await app.evaluate(()=>new Promise(resolve=>setTimeout(resolve,250)));
      result.returned=await state();
      assert.equal(result.returned.open,before);
      assert.equal(result.returned.expanded,before);
      assert.equal(result.returned.focus,before?"next":"opener");
      assert(await app.evaluate(()=>document.hasFocus()));
      if (!before) {
        await enter();
        // An old focus transfer must not dismiss the next opening.
        await app.evaluate(()=>{
          parent.document.querySelector("input").focus();
          extra.activate();
          extra.activate();
        });
        await waitForPresentation(panel);
        assert(await app.evaluate(()=>extra.expanded && document.hasFocus() && document.activeElement.id==="next"));
      }
      await press(field);
      await press(peer);
      await page.keyboard.type("a");
      await panel.waitFor({state:"hidden"});
      await page.keyboard.type("b");
      result.outside=await peer.inputValue();
      assert.equal(result.outside,"ab");
      assert(await peer.evaluate(node=>document.activeElement===node));
      assert(!await app.evaluate(()=>extra.expanded));
    }
    result.actions=await app.evaluate(()=>{helpPanel?.destroy();extra.destroy();return log.actions});
    assert.equal(result.actions,0);
    assert.deepEqual(await page.pageErrors(),[]);
    return result;
  } finally {await page.close()}
}

for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    for (const touch of [false,true]) for (const opaque of [false,true]) for (const nested of [true,false]) {
      try { report.runs.push(await run(browser,touch,opaque,nested)); }
      catch (cause) {
        throw Error(engine.name()+" "+JSON.stringify({touch,opaque,nested}),{cause});
      }
    }
  } finally {await browser.close()}
}
console.log(JSON.stringify(report,null,2));
