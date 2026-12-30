// Test a separately installed example against the unmodified packaged app.
// The app, its host and caption all have distinct loopback origins.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {basename,join,resolve} from "node:path";
import {release} from "node:os";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";
import {waitForPresentation} from "./presentation-ready.mjs";

const unguarded=process.argv[3]==="--unguarded-webkit";
assert.equal(process.argv.length,unguarded?4:3,"Usage: node site/scripts/test-panel-frames.mjs MODULE [--unguarded-webkit]");
const folder=resolve(process.argv[2]),files=new Set(await readdir(folder));
const bridge=fileURLToPath(new URL("../../evidence/verification/status-web/bridge/panel-frames.mjs",import.meta.url));
const [home,foreign,outer]=[7011,7012,7013].map(port=>"http://127.0.0.1:"+port);
const report={module:basename(folder),suspendCaption:!unguarded,platform:process.platform,release:release(),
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
    rogue:'<p>unrelated application frame</p>',
    host:'<input aria-label="Outside" style="height:44px"><iframe width="'+width+'" height="440" style="display:block" src="'+home+'/app"></iframe><iframe hidden src="'+home+'/rogue"></iframe>',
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
      if (name==="panel-frames.mjs" && [home,foreign,outer].includes(origin))
        return route.fulfill({path:bridge,contentType:"text/javascript"});
      if (origin!==(name==="host"?outer:name==="edit"?foreign:home)) return route.abort();
      if (Object.hasOwn(docs,name)) return route.fulfill({contentType:"text/html",body:"<!doctype html>"+docs[name]});
      if (!files.has(name)) return route.abort();
      return route.fulfill({path:join(folder,name),contentType:name.endsWith(".css")?"text/css":"text/javascript"});
    });
    await page.goto(outer+"/host");
    const app=page.frame({url:home+"/app"}),panel=app.locator("#capture");
    const opener=app.locator("#bar button"),field=app.frameLocator("iframe").locator("input");
    const peer=page.getByRole("textbox");
    const caption=page.frame({url:foreign+"/edit"});
    const rogue=page.frame({url:home+"/rogue"});
    await app.evaluate(async()=>{
      const {mountMenuExtra,mountHelpLink}=await import("/index.mjs");
      const dialog=document.querySelector("dialog"),next=document.querySelector("#next");
      window.extra=mountMenuExtra(document.querySelector("main"),{label:"Capture",groups:[],
        bar:document.querySelector("#bar"),dialog,initial:next});
      extra.setPanel(true);
      const guide=document.querySelector("#guide");
      window.helpPanel=guide && mountHelpLink({opener:document.querySelector("#help"),label:"Details",
        dialog:guide,done:document.querySelector("#back")});
      window.log={checks:0,actions:0};
      const hasFocus=document.hasFocus.bind(document);
      document.hasFocus=()=>{log.checks++; return hasFocus();};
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
    await caption.evaluate(()=>{
      window.keys=[];
      window.addEventListener("keydown",event=>{
        if (event.key!=="Escape") return;
        const consumed=!keys.length;
        if (consumed) event.preventDefault();
        const offered=window.intent?.offer(event)??false;
        keys.push({trusted:event.isTrusted,consumed,offered});
      });
    });
    const wait=ms=>app.evaluate(ms=>new Promise(resolve=>setTimeout(resolve,ms)),ms);
    const testEscape=async enabled=>{
      await caption.evaluate(()=>{keys.length=0});
      await page.keyboard.press("Escape");
      await wait(50);
      assert.deepEqual(await state(),open);
      await page.keyboard.press("Escape");
      const keys=await caption.evaluate(()=>keys);
      assert.deepEqual(keys,[{trusted:true,consumed:true,offered:false},{trusted:true,consumed:false,offered:enabled}]);
      if (enabled) await app.waitForFunction(n=>!document.querySelector(n).open,nested?"#guide":"#capture");
      await wait(75);
      assert.deepEqual(await state(),!enabled?open:nested?{...closed,capture:true,expanded:true}:closed);
      const focus=await app.evaluate(()=>document.activeElement===extra.opener?"opener":
        document.activeElement.id||document.activeElement.localName);
      assert.equal(focus,enabled?nested?"help":"opener":"iframe");
      if (enabled && nested) {
        await page.keyboard.press("Escape");
        await app.waitForFunction(()=>document.activeElement===extra.opener);
        assert.deepEqual(await state(),closed);
      }
      return {keys,focus};
    };
    await enter();
    await page.keyboard.type("x");
    assert.equal(await field.inputValue(),"x");
    result.disabledEscape=await testEscape(false);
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
    const brief=async enabled=>{
      await page.evaluate(()=>{transitions.length=0});
      const initial=await app.evaluate(()=>log.checks);
      await app.waitForFunction(n=>log.checks>=n+2,initial);
      assert(await outside.evaluate(focus));
      await page.evaluate(()=>new Promise(resolve=>setTimeout(resolve,20)));
      const returned=await inside.evaluate(focus);
      const events=await page.evaluate(()=>transitions);
      assert(events.every(event=>event.trusted));
      await wait(250);
      const panel=await state();
      assert.deepEqual(panel,enabled||!panel.capture?closed:open);
      if (panel.capture) assert(returned);
      if (!returned) assert(await peer.evaluate(node=>document.hasFocus()&&document.activeElement===node));
      const destination=await app.evaluate(()=>!document.hasFocus()?"outside":
        document.activeElement===extra.opener?"opener":document.activeElement.localName);
      const observation={returned,open:panel.capture,focus:destination,
        ms:events[1]?Number((events[1].ms-events[0].ms).toFixed(1)):null};
      if (enabled) {
        const original=await field.inputValue();
        await page.keyboard.type("q");
        observation.hiddenEdit=await field.inputValue()!==original;
        observation.outside=await peer.inputValue();
        if (!unguarded) {
          assert(!observation.hiddenEdit);
          assert.notEqual(destination,"iframe");
          if (!returned) assert.equal(observation.outside,"q");
        }
        if (observation.outside) await peer.fill("");
      }
      return observation;
    };
    result.disabledBrief=await brief(false);
    if (result.disabledBrief.open) await app.evaluate(()=>extra.activate());
    // Keep the original ports to try sending after a close and reopen.
    for (const frame of [page,caption]) await frame.evaluate(()=>{
      window.ports=[];
      addEventListener("message",event=>{if (event.ports.length) ports.push(event.ports[0]);});
    });
    const challenge=async()=>{
      const count=await page.evaluate(()=>ports.length);
      const editors=await caption.evaluate(()=>ports.length);
      await rogue.evaluate(([outer,foreign])=>{
        window.commands??=[];
        for (const [target,origin,kind] of [[parent,outer,"host"],[parent.frames[0].frames[0],foreign,"editor"]]) {
          const {port1,port2}=new MessageChannel();
          port1.onmessage=e=>commands.push(e.data);
          target.postMessage("glassloom:panel-"+kind+":1",origin,[port2]);
        }
      },[outer,foreign]);
      await page.waitForFunction(n=>ports.length>n,count);
      await caption.waitForFunction(n=>ports.length>n,editors);
    };
    const receive=async origin=>{
      await caption.evaluate(async ([origin,unguarded])=>{
        window.intent?.destroy();
        const {editorDismissal}=await import("/panel-frames.mjs");
        // The editor owns the field. An inactive frame can otherwise
        // accept a late programmatic focus in WebKit after dismissal.
        const field=document.querySelector("input");
        window.intent=editorDismissal(origin,unguarded?undefined:active=>{field.inert=!active});
      },[origin,unguarded]);
      await page.evaluate(async origin=>{
        window.detach?.();
        const {observeHostFocus}=await import("/panel-frames.mjs");
        window.detach=observeHostFocus(document.querySelector("iframe"),origin);
      },origin);
    };
    await receive(outer); // The application is not on the host's origin.
    await app.evaluate(async ([hostOrigin,editorOrigin])=>{
      const {bindPanelFrames}=await import("/panel-frames.mjs");
      window.disconnect=bindPanelFrames({extra,dialog:document.querySelector("#capture"),
        editor:document.querySelector("iframe"),hostOrigin,editorOrigin});
    },[outer,foreign]);
    await enter();
    result.wrongOrigin=await testEscape(false);
    await app.evaluate(()=>extra.activate());
    await receive(home);
    await enter();
    // A real postMessage from a second frame on the expected origin
    // must not replace the trusted app's port at either receiver.
    await challenge();
    result.enabledEscape=await testEscape(true);
    await enter();
    await page.evaluate(()=>ports[1].postMessage("outside"));
    await caption.evaluate(()=>ports[1].postMessage("escape"));
    await wait(120);
    assert.deepEqual(await state(),open);
    result.staleIgnored=true;
    await challenge();
    result.enabledBrief=await brief(true);
    assert.deepEqual(await rogue.evaluate(()=>commands),[]);
    result.unrelatedIgnored=true;
    await enter();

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
    await page.evaluate(()=>detach());
    await caption.evaluate(()=>intent.destroy());
    result.actions=await app.evaluate(()=>{disconnect();helpPanel?.destroy();extra.destroy();return log.actions});
    assert.equal(result.actions,0);
    assert.deepEqual(await page.pageErrors(),[]);
    return result;
  } finally {await page.close()}
}

for (const engine of unguarded?[webkit]:[chromium,firefox,webkit]) {
  const browser=await engine.launch();
  try {
    for (const touch of [false,true]) for (const nested of [false,true]) {
      try { report.runs.push(await run(browser,touch,nested)); }
      catch (cause) { throw Error(engine.name()+" "+JSON.stringify({touch,nested}),{cause}); }
    }
  } finally {await browser.close()}
}
console.log(JSON.stringify(report,null,2));
