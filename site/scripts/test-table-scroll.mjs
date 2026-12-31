// Use the same table, coordinates, scroll distance and drop targets as XCTest.
import assert from "node:assert/strict";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,firefox,webkit} from "playwright";

const fixture = fileURLToPath(new URL("../../reference/search-web/TableScroll.html",import.meta.url));
const module = process.argv[2] || fileURLToPath(new URL("../../ports/web",import.meta.url));
const baseline = process.argv.includes("--baseline");
async function checkThumb(page,dir) {
  await page.goto("http://localhost/");
  await page.evaluate(dir=>document.documentElement.dir=dir,dir);
  const thumb = page.locator(".gl-table-thumb"), body = page.locator(".gl-table-body");
  await thumb.waitFor();
  const box = await thumb.boundingBox(), viewport = await body.boundingBox();
  const rtl = dir==="rtl";
  const coarse = await page.evaluate(()=>matchMedia("(pointer: coarse)").matches);
  const width = ()=>thumb.evaluate(el=>getComputedStyle(el,"::before").width);
  const inset = await thumb.evaluate((el,rtl)=>getComputedStyle(el,"::before")[rtl?"left":"right"],rtl);
  assert.deepEqual([box.x,box.y,box.width,box.height,inset,await width()],
    [viewport.x+(rtl?0:viewport.width-17),viewport.y+3,17,coarse?36:24,"3px",coarse?"3px":"6px"]);
  // Start on the transparent edge and drag outside the track.
  await page.mouse.move(box.x+(rtl?16:1),box.y+6);
  if (await page.evaluate(()=>matchMedia("(hover: hover)").matches)) assert.equal(await width(),"11px");
  await page.mouse.down();
  await page.mouse.move(175,box.y+45);
  assert.equal(await width(),"11px");
  assert.ok(await body.evaluate(el=>el.scrollTop>0));
  await page.keyboard.press("Escape");
  await page.mouse.up();
  assert.equal(await body.evaluate(el=>el.scrollTop),0);
  assert.equal(await width(),coarse?"3px":"6px");
  await page.keyboard.press("End");
  const end = await thumb.boundingBox();
  assert.equal(end.y+end.height,viewport.y+viewport.height-3);
}
for (const engine of [chromium,firefox,webkit]) {
  const browser = await engine.launch();
  try {
    const page = await browser.newPage({viewport:{width:390,height:844}});
    const errors = [], records = [], writes = [];
    page.setDefaultTimeout(6000);
    page.on("pageerror",error=>errors.push(error.message));
    const serve = route=>{
      const path = new URL(route.request().url()).pathname;
      if (path==="/") return route.fulfill({path:fixture});
      if (path==="/trace") {
        records.push(route.request().postDataJSON().records.at(-1));
        return route.fulfill({status:204});
      }
      if (!path.startsWith("/current/")) return route.abort();
      return route.fulfill({path:join(module,path.slice(9))});
    };
    await page.route("http://localhost/**",serve);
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
    if (!baseline) {
      for (const hasTouch of [false,true]) {
        const probe = await browser.newPage({hasTouch,reducedMotion:"reduce",viewport:{width:390,height:844}});
        probe.on("pageerror",error=>errors.push(error.message));
        await probe.route("http://localhost/**",serve);
        await probe.route("http://localhost/trace",route=>route.fulfill({status:204}));
        for (const dir of ["ltr","rtl"]) await checkThumb(probe,dir);
        await probe.close();
      }
    }
    assert.deepEqual(errors,[]);
    console.log(JSON.stringify({engine:engine.name(),version:browser.version(),writes,records}));
  } finally {
    await browser.close();
  }
}
