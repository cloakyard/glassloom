// Compare two unpacked glassloom-web packages. The current package must
// pass the same checks as the normal consumer. Preserve earlier failures.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {join,resolve} from "node:path";
import {chromium,firefox,webkit} from "playwright";
import {checkTabClock,sampleTabClock} from "./test-tab-clock.mjs";
import {checkContactMotion,sampleContactMotion} from "./test-contact-motion.mjs";

const tabs = process.argv[2]==="--tabs";
const packages = process.argv.slice(tabs ? 3 : 2);
assert.equal(packages.length,2,"Pass the earlier and current glassloom-web folders");
const report = {input:"Synthetic pointer events and manual paint clock",engines:{}};
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const runs = report.engines[engine.name()] = {version:browser.version()};
    for (const [i,folder] of packages.entries()) {
      const versions = (await readdir(folder)).filter(name=>/^glassloom-[0-9a-f]{16}$/.test(name));
      assert.equal(versions.length,1,"Expected one Web module in "+folder);
      const [version] = versions;
      const root = resolve(folder,version);
      const page = await browser.newPage({hasTouch:true,viewport:{width:820,height:720}});
      await page.route("**/*",route=>{
        const {origin,pathname} = new URL(route.request().url());
        if (origin!=="http://localhost") return route.abort();
        if (pathname==="/") return route.fulfill({contentType:"text/html",body:
          '<!doctype html><link rel="stylesheet" href="layout.css"><link rel="stylesheet" href="editor.css"><body></body>'});
        return route.fulfill({path:join(root,pathname)});
      });
      await page.goto("http://localhost/");
      const replay = tabs ? (i ? checkTabClock : sampleTabClock)
        : (i ? checkContactMotion : sampleContactMotion);
      const records = await replay(page,"/index.mjs");
      assert.equal(records.length,tabs ? 154 : 117);
      assert.deepEqual(await page.pageErrors(),[]);
      runs[i ? "current" : "earlier"] = {module:version,matched:records.filter(r=>r.matched).length,records};
      await page.close();
    }
  } finally {
    await browser.close();
  }
}
console.log(JSON.stringify(report,null,2));
