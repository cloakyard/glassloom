// Use the same table, coordinates, scroll distance and drop targets as XCTest.
import assert from "node:assert/strict";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const fixture = fileURLToPath(new URL("../../reference/search-web/TableScroll.html",import.meta.url));
const module = process.argv[2] || fileURLToPath(new URL("../../ports/web",import.meta.url));
const baseline = process.argv.includes("--baseline");
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width:390,height:844}});
    const errors = [], records = [], writes = [];
    page.setDefaultTimeout(6000);
    page.on("pageerror",error=>errors.push(error.message));
    await page.route("http://localhost/**",route=>{
      const path = new URL(route.request().url()).pathname;
      if (path==="/") return route.fulfill({path:fixture});
      if (path==="/trace") {
        records.push(route.request().postDataJSON().records.at(-1));
        return route.fulfill({status:204});
      }
      if (!path.startsWith("/current/")) return route.abort();
      return route.fulfill({path:join(module,path.slice(9))});
    });
    for (const action of ["hold","edge","cancel"]) {
      await page.goto("http://localhost/");
      const body = page.locator(".gl-table-body"), line = page.locator(".gl-table-line");
      await body.locator('[data-key="0"] .gl-table-move').waitFor();
      await page.mouse.move(303,171);
      await page.mouse.down();
      // Moving across the same gap must not hide and reveal the line.
      await page.mouse.move(303,237);
      await line.evaluate(el=>{
        window.writes = 0;
        window.changes = new MutationObserver(items=>window.writes+=items.length);
        window.changes.observe(el,{attributes:true,attributeFilter:["hidden"]});
      });
      await page.mouse.move(203,237,{steps:10});
      const count = await page.evaluate(()=>{
        window.changes.disconnect();
        return window.writes;
      });
      writes.push(count);
      assert.equal(count,baseline ? 20 : 0);
      await page.mouse.move(303,291);
      await page.waitForFunction(()=>document.querySelector(".gl-table-body").scrollTop===902);
      await page.waitForFunction(()=>!document.querySelector('.gl-table-body [data-key="0"]'));
      if (action==="edge") {
        await page.mouse.move(303,436);
        await page.waitForFunction(()=>document.querySelector(".gl-table-body").scrollTop!==902);
      } else if (action==="cancel") {
        await page.keyboard.press("Escape");
        assert.equal(await body.evaluate(el=>el.scrollTop),0);
        assert(await line.isHidden());
      }
      const trace = page.waitForResponse("http://localhost/trace");
      await page.mouse.up();
      await trace;
      const {input,trusted,grip,before,scrolled,release,moves,hidden} = records.at(-1);
      assert(trusted && input==="mouse" && grip==="0" && hidden);
      assert.deepEqual(before,{offset:0,marker:281,mounted:true});
      assert.deepEqual(scrolled,{offset:902,marker:baseline ? 281 : 303,mounted:false});
      if (action==="cancel") {
        assert.deepEqual(moves,[]);
        assert.equal(release.marker,null);
      } else {
        assert.equal(action==="edge" && release.offset<902,baseline && action==="edge");
        const index = Math.round((release.y-149+release.offset)/44);
        assert.deepEqual(moves,[{row:"0",parent:null,before:String(index)}]);
        if (action==="hold") assert.equal(index,24);
        else if (!baseline) assert(index>=27);
      }
    }
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({engine:engine.name(),version:browser.version(),writes,records}));
  } finally {
    await browser.close();
  }
}
