// Exercise the exact WKUserScript without launching a simulator.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFileSync} from "node:fs";
import {resolve,join} from "node:path";
import {fileURLToPath} from "node:url";
import {runInNewContext} from "node:vm";
import {webkit} from "playwright";
import {launch,installAdapterProbe,verifyAdapter} from "./inspect/adapter.mjs";
import {withTouch} from "./inspect/contact.mjs";

const base=fileURLToPath(new URL("../..",import.meta.url));
const input=process.argv[2] ?? process.env.GLASSLOOM_WEB_PACKAGE;
// Hosted Linux exercises the exact hook on SwiftShader. Keep real WebKit
// and the hardware adapter check in the default Apple run.
const software=process.argv[3]==="--software";
if (!input || process.argv.length>4 || (process.argv[3] && !software))
  throw Error("Usage: test-search-submission.mjs <extracted Web package> [--software]");
const adapter=software ? "software" : "hardware";
const folder=resolve(input);
const script=execFileSync(process.env.PYTHON ?? "python3",["-c",`
import runpy,textwrap
capture = runpy.run_path("scripts/capture-search-pair")
source = capture["observer"](8080, submission=True, completion=True)
print(textwrap.dedent(source.split('source: """')[1].split('""", injectionTime:')[0]))
`],{encoding:"utf8",cwd:base});

function checkPass({backend,calls,blits,leadingBlits},release) {
  assert([calls,blits,leadingBlits].every(Number.isInteger));
  assert(calls>=1 && leadingBlits>=0 && leadingBlits<=blits);
  if (backend==="WebGPU") assert.equal(blits,0);
  else if (calls<2) {
    assert(release,"The initial press must draw the bar and lens");
    assert(leadingBlits>0,"A lone lens draw must restore the bar first");
  }
}

// A retained plate may be copied back before the moving lens is drawn.
// Reproduce that order even when the browser redraws all layers on lift.
async function checkRetainedPass() {
  class GL {
    constructor(canvas) { this.canvas=canvas; }
    blitFramebuffer() {}
    drawArrays() {}
  }
  const canvas={}, gl=new GL(canvas), sibling=new GL({}), edges=[{}];
  let now=0;
  const source=readFileSync(join(base,"reference/search-web/ObserveSubmission.js"),"utf8");
  const observe=runInNewContext(source+"\nobserveSubmission", {
    window:{WebGL2RenderingContext:GL}, document:{timeline:{currentTime:0}},
    performance:{now:()=>now}, queueMicrotask
  });
  observe({querySelector:()=>canvas},edges);
  gl.blitFramebuffer();
  sibling.drawArrays();
  await Promise.resolve();
  assert.equal(edges[0].submission,undefined,"A copy alone cannot confirm lens travel");
  now=1;
  gl.blitFramebuffer();
  now=2;
  gl.drawArrays();
  await Promise.resolve();
  const retained=edges[0].submission;
  assert.deepEqual([retained.leadingBlits,retained.blits,retained.calls],[1,1,1]);
  assert.deepEqual([retained.first,retained.last],[2,2]);
  checkPass(retained,true);
  assert.throws(()=>checkPass(retained,false),/initial press/);
  assert.throws(()=>checkPass({...retained,leadingBlits:0},true),/restore the bar first/);
  edges.push({});
  now=3;
  gl.drawArrays();
  now=4;
  gl.drawArrays();
  now=5;
  gl.blitFramebuffer();
  await Promise.resolve();
  const fresh=edges[1].submission;
  assert.deepEqual([fresh.leadingBlits,fresh.blits,fresh.calls],[0,1,2]);
  assert.deepEqual([fresh.first,fresh.last],[3,5]);
  checkPass(fresh,false);
}
await checkRetainedPass();
for (const engine of software ? ["chromium"] : ["chromium","webkit"]) {
  const browser=engine==="webkit" ? await webkit.launch() : await launch(adapter);
  try {
    const cases=software ? [["light",1],["dark",1],["dark",2]] : [["light",2],["dark",2]];
    for (const [colorScheme,deviceScaleFactor] of cases) {
      const webgpu=engine==="chromium" && colorScheme==="light";
      const backend=webgpu ? "WebGPU" : "WebGL 2";
      const page=await browser.newPage({viewport:{width:820,height:1180},deviceScaleFactor,
        colorScheme,hasTouch:true,isMobile:true});
      try {
        page.setDefaultTimeout(software ? 45000 : 10000);
        if (webgpu) await installAdapterProbe(page,adapter);
        else await page.addInitScript(()=>Object.defineProperty(navigator,"gpu",{value:undefined}));
        await page.addInitScript({content:`
          window.webkit={messageHandlers:{turn:{postMessage:s=>window.receipt=JSON.parse(s)}}};
          document.addEventListener("DOMContentLoaded",()=>{${script}});
        `});
        await page.route("http://localhost/**",route=>route.fulfill({path:join(folder,new URL(route.request().url()).pathname)}));
        await page.goto("http://localhost/explore.html");
        await page.waitForSelector('#coast[data-renderer="'+backend+'"]');
        await page.getByRole("button",{name:"Search",exact:true}).tap();
        await page.waitForFunction(()=>document.querySelector(".bar").style.getPropertyValue("--gl-search-fold")==="1");
        if (engine==="chromium") await withTouch(page,async touch=>{
          await touch.start(304,54);
          await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
          await touch.lift();
        });
        else await page.touchscreen.tap(304,54);
        const handle=await page.waitForFunction(()=>window.receipt);
        const receipt=await handle.jsonValue();
        console.log(engine,colorScheme,deviceScaleFactor,JSON.stringify(receipt.edges));
        assert.deepEqual(await page.pageErrors(),[]);
        assert.deepEqual(receipt.viewport,[820,1180,deviceScaleFactor]);
        assert.equal(receipt.live,true);
        assert.equal(receipt.backend,backend);
        assert.equal(receipt.selected,"guide");
        assert.equal(receipt.edges.length,2);
        for(const [index,{received,submission}] of receipt.edges.entries()) {
          assert.equal(submission.backend,backend);
          checkPass(submission,index===1);
          assert(submission.first>=received && submission.last>=submission.first);
          assert(Number.isFinite(submission.frame));
          assert.equal(submission.fault,undefined);
          assert(Number.isFinite(submission.observed) && submission.observed>=submission.last);
          if (!webgpu) assert(Number.isInteger(submission.polls) && submission.polls>0);
          assert([1,2].includes(submission.contacts));
          if (engine==="chromium") assert.equal(submission.contacts,1);
          if (submission.contacts===2) assert.deepEqual(receipt.edges[0].submission,receipt.edges[1].submission);
        }
        if (webgpu) await verifyAdapter(page,adapter);
      } finally { await page.close(); }
    }
  } finally { await browser.close(); }
}
