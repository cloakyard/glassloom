// Exercise the exact WKUserScript without launching a simulator.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {resolve,join} from "node:path";
import {fileURLToPath} from "node:url";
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
source = capture["observer"](8080, True)
print(textwrap.dedent(source.split('source: """')[1].split('""", injectionTime:')[0]))
`],{encoding:"utf8",cwd:base});
for (const engine of software ? ["chromium"] : ["chromium","webkit"]) {
  const browser=engine==="webkit" ? await webkit.launch() : await launch(adapter);
  try {
    for (const colorScheme of ["light","dark"]) {
      const webgpu=engine==="chromium" && colorScheme==="light";
      const backend=webgpu ? "WebGPU" : "WebGL 2";
      const page=await browser.newPage({viewport:{width:820,height:1180},deviceScaleFactor:software ? 1 : 2,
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
        console.log(engine,colorScheme,JSON.stringify(receipt.edges));
        assert.deepEqual(await page.pageErrors(),[]);
        assert.equal(receipt.live,true);
        assert.equal(receipt.backend,backend);
        assert.equal(receipt.selected,"guide");
        assert.equal(receipt.edges.length,2);
        for(const {received,submission} of receipt.edges) {
          assert.equal(submission.backend,backend);
          assert(submission.calls>=(webgpu ? 1 : 2));
          assert(submission.first>=received && submission.last>=submission.first);
          assert(Number.isFinite(submission.frame));
          assert([1,2].includes(submission.contacts));
          if (engine==="chromium") assert.equal(submission.contacts,1);
          if (submission.contacts===2) assert.deepEqual(receipt.edges[0].submission,receipt.edges[1].submission);
        }
        if (webgpu) await verifyAdapter(page,adapter);
      } finally { await page.close(); }
    }
  } finally { await browser.close(); }
}
