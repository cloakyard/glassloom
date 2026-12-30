// Three different origins. Only the browser driver can observe all three.
// The outer page and caption do not relay any events to the application.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {basename,join,resolve} from "node:path";
import {release} from "node:os";
import {chromium,firefox,webkit} from "playwright";
import {waitForPresentation} from "./presentation-ready.mjs";

assert.equal(process.argv.length,3,"Usage: node site/scripts/test-panel-parent.mjs MODULE");
const folder=resolve(process.argv[2]),files=new Set(await readdir(folder));
const [home,foreign,outer]=[7011,7012,7013].map(port=>"http://127.0.0.1:"+port);
const report={module:basename(folder),platform:process.platform,release:release(),
  input:"Brief exit uses focus() for 20 ms. Sustained exit uses mouse or emulated touch and browser keyboard.",
  runs:[]};

async function run(browser,touch,nested) {
  const width=touch?390:500;
  const page=await browser.newPage({viewport:{width:570,height:550},hasTouch:touch,
    reducedMotion:touch?"no-preference":"reduce",colorScheme:touch?"dark":"light"});
  const result={engine:browser.browserType().name(),version:browser.version(),touch,width,nested};
  const editor='<iframe title="Editor" src="'+foreign+'/edit"></iframe>';
  const content=nested ? '<button id="help">Help</button><dialog id="guide"><button id="back">Back</button>'+
    editor+'</dialog>' : editor;
  const docs={
    host:'<input aria-label="Outside" style="height:44px"><iframe width="'+width+'" height="440" style="display:block" src="'+home+'/app"></iframe>',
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
      if (origin!==(name==="host"?outer:name==="edit"?foreign:home)) return route.abort();
      if (Object.hasOwn(docs,name)) return route.fulfill({contentType:"text/html",body:"<!doctype html>"+docs[name]});
      if (!files.has(name)) return route.abort();
      return route.fulfill({path:join(folder,name),contentType:name.endsWith(".css")?"text/css":"text/javascript"});
    });
    await page.goto(outer+"/host");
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
      // Observe the native answer without changing polling or focus.
      window.log={checks:0,away:0,blurs:0,actions:0};
      const hasFocus=document.hasFocus.bind(document);
      document.hasFocus=()=>{
        const focused=hasFocus();
        log.checks++;
        if (!focused) log.away++;
        return focused;
      };
      window.addEventListener("blur",()=>log.blurs++);
      for (const button of dialog.querySelectorAll("button:not(#help)"))
        button.addEventListener("click",()=>log.actions++);
    });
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
    // Inspect only the local frame boundaries from the application.
    assert(await app.evaluate(()=>window!==parent && window.frameElement===null &&
      document.querySelector("iframe").contentDocument===null));
    const state=()=>app.evaluate(()=>{
      const guide=document.querySelector("#guide");
      return {capture:document.querySelector("#capture").open,expanded:extra.expanded,
        help:guide?.open??false,helpExpanded:document.querySelector("#help")?.getAttribute("aria-expanded")==="true"};
    });
    const closed={capture:false,expanded:false,help:false,helpExpanded:false};
    const open={capture:true,expanded:true,help:nested,helpExpanded:nested};
    await enter();
    await page.keyboard.type("x");
    assert.equal(await field.inputValue(),"x");
    assert.deepEqual(await state(),open);
    await peer.evaluate(input=>{
      window.transitions=[];
      for (const type of ["focus","blur"]) input.addEventListener(type,event=>{
        transitions.push({type:event.type,ms:performance.now(),trusted:event.isTrusted});
      });
    });

    // Start after two fresh focus checks. The driver addresses each input
    // in its own document. Measure the actual interval on one clock.
    const outside=await peer.elementHandle(),inside=await field.elementHandle();
    const focus=input=>{
      input.focus();
      return document.hasFocus() && document.activeElement===input;
    };
    const initial=await app.evaluate(()=>log.checks);
    await app.waitForFunction(n=>log.checks>=n+2,initial);
    await app.evaluate(()=>{log.away=log.blurs=0});
    assert(await outside.evaluate(focus));
    await page.evaluate(()=>new Promise(resolve=>setTimeout(resolve,20)));
    const returned=await inside.evaluate(focus);
    const events=await page.evaluate(()=>transitions);
    assert(events.every(event=>event.trusted));
    await app.evaluate(()=>new Promise(resolve=>setTimeout(resolve,250)));
    const brief=await state();
    result.briefOpen=brief.capture;
    if (brief.capture) {
      assert.deepEqual(brief,open);
      assert(returned);
      assert.deepEqual(events.map(event=>event.type),["focus","blur"]);
      result.briefMs=Number((events[1].ms-events[0].ms).toFixed(1));
      assert(result.briefMs>0 && result.briefMs<100,"Repeat the trial with a sub-100 ms transfer");
      await page.keyboard.type("y");
      assert.equal(await field.inputValue(),"xy");
    } else {
      // A check during the excursion can legitimately preempt the return.
      assert.deepEqual(brief,closed);
      assert.equal(events[0]?.type,"focus");
      result.briefMs=events[1]?Number((events[1].ms-events[0].ms).toFixed(1)):null;
    }
    const {away,blurs}=await app.evaluate(()=>log);
    result.briefUnfocusedChecks=away;
    result.briefWindowBlurs=blurs;
    if (!brief.capture) await enter();

    // Do not refocus between keystrokes. A hidden but still open child
    // dialog or a restored launcher stealing the keyboard must fail.
    await press(peer);
    await page.keyboard.type("a");
    await app.evaluate(()=>new Promise(resolve=>setTimeout(resolve,350)));
    await page.keyboard.type("b");
    const sustained=await state();
    assert.deepEqual(sustained,closed);
    result.sustainedOpen=sustained.capture;
    assert(await peer.evaluate(node=>document.hasFocus() && document.activeElement===node));
    result.outside=await peer.inputValue();
    assert.equal(result.outside,"ab");
    result.actions=await app.evaluate(()=>{helpPanel?.destroy();extra.destroy();return log.actions});
    assert.equal(result.actions,0);
    assert.deepEqual(await page.pageErrors(),[]);
    return result;
  } finally {await page.close()}
}

for (const engine of [chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    for (const touch of [false,true]) for (const nested of [false,true]) {
      try { report.runs.push(await run(browser,touch,nested)); }
      catch (cause) { throw Error(engine.name()+" "+JSON.stringify({touch,nested}),{cause}); }
    }
  } finally {await browser.close()}
}
console.log(JSON.stringify(report,null,2));
