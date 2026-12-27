// Exercise the built app in a separate headed browser using the site's
// installed Playwright. The GPU check requires an actual WebGPU adapter.
import assert from "node:assert/strict";
import {chromium} from "../../site/node_modules/playwright/index.mjs";
import {join} from "node:path";

const [url,captures] = process.argv.slice(2);
assert(url, "Pass the URL of the locally served example");
const browser = await chromium.launch({headless:false});
try {
  const page = await browser.newPage({viewport:{width:1136,height:712},hasTouch:true});
  const shot = name => captures && page.screenshot({path:join(captures,name+".png")});
  await page.addInitScript(()=>{
    window.draws = 0;
    const request = GPUAdapter.prototype.requestDevice;
    GPUAdapter.prototype.requestDevice = function(...args) {
      const {vendor,architecture,isFallbackAdapter} = this.info;
      window.adapter = {vendor,architecture,isFallbackAdapter};
      return request.apply(this,args);
    };
    const submit = GPUQueue.prototype.submit;
    GPUQueue.prototype.submit = function(...args) {
      window.draws++;
      return submit.apply(this,args);
    };
  });
  await page.goto(url);
  const lens = page.locator("#lens"), box = () => lens.boundingBox();
  const pick = shape => page.locator('[data-shape="'+shape+'"]');
  const frames = count => page.evaluate(async count=>{
    while (count--) await new Promise(requestAnimationFrame);
  },count);
  await page.waitForSelector("#lens[data-gl-live]",{timeout:10000});
  const hardware = await page.evaluate(()=>window.adapter);
  assert.equal(hardware.isFallbackAdapter,false);
  const idle = async () => {
    const n = await page.evaluate(()=>window.draws);
    await frames(12);
    assert.equal(await page.evaluate(()=>window.draws),n);
    assert(n>0);
  };
  const original = await box();
  assert.equal(original.width,254);
  await shot("circle");
  await pick("capsule").click();
  await frames(3);
  const moving = await box();
  assert(moving.width>254 && moving.width<386.1 && moving.height<254);
  await pick("tile").click();
  await frames(3);
  await pick("capsule").click();
  await page.waitForTimeout(1100);
  const settled = await box();
  assert(Math.abs(settled.width-386.08)<.02);
  await idle();
  await shot("capsule");
  // Freeze the input clock 35 ms into a shrinking capsule so a slow test
  // runner can still grab the last four pixels with a real captured mouse.
  await page.evaluate(()=>{
    let now = performance.now();
    Object.defineProperty(performance,"now",{configurable:true,value:()=>now});
    document.querySelector('[data-shape="circle"]').click();
    now += 35;
  });
  await frames(2);
  const midway = await box();
  assert(midway.width>350 && midway.width<385);
  const edge = midway.x+midway.width-4;
  await page.mouse.move(edge,333);
  await page.mouse.down();
  await page.evaluate(()=>{delete performance.now;});
  await page.mouse.move(edge-50,323);
  await page.waitForTimeout(1050);
  const caught = await box();
  assert(Math.abs(caught.width-midway.width-16)<.04,"lost the shrinking rim");
  assert(Math.abs(caught.x+caught.width/2-518)<.04);
  assert(await lens.evaluate((el,x)=>document.elementFromPoint(x,323)===el,edge-50));
  // Moving focus to the toolbar must cancel capture before the late up.
  await page.locator("#reset").focus();
  await page.mouse.up();
  await page.waitForTimeout(1050);
  assert.deepEqual(await box(),original);
  await pick("capsule").click();
  await page.waitForTimeout(1050);
  await page.mouse.move(568,333);
  await page.mouse.down();
  await page.mouse.move(300,280,{steps:7});
  await frames(4);
  const held = await box();
  assert(held.width>settled.width && held.x<115);
  await page.keyboard.press("Escape");
  await page.mouse.up();
  await page.waitForTimeout(1100);
  assert.deepEqual(await box(),settled);
  await page.mouse.move(568,333);
  await page.mouse.down();
  await page.mouse.move(426,310,{steps:5});
  await page.mouse.up();
  await frames(3);
  const moved = await box();
  assert(Math.abs(moved.x+moved.width/2-426)<.02);
  await page.emulateMedia({reducedMotion:"reduce"});
  await page.setViewportSize({width:393,height:790});
  await pick("tile").tap();
  await page.locator("#reset").tap();
  await frames(3);
  const tile = await box();
  assert(Math.abs(tile.width-208.29)<.02 && Math.abs(tile.x+tile.width/2-196.5)<.02);
  assert.equal(await pick("tile").getAttribute("aria-pressed"),"true");
  await shot("tile");
  await lens.press("ArrowRight");
  await frames(3);
  assert.equal((await box()).x,tile.x+12);
  await lens.tap();
  assert.equal(await pick("capsule").getAttribute("aria-pressed"),"true");
  await page.locator("#finish").tap();
  assert.equal(await page.locator("#finish").innerText(),"Regular");
  await frames(4);
  await idle();
  assert.deepEqual(await page.pageErrors(),[]);
  const solid = await browser.newPage({reducedMotion:"reduce"});
  await solid.addInitScript(()=>{
    Object.defineProperty(navigator,"gpu",{value:undefined});
    const context = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function(kind,...args) {
      return kind==="webgl2" ? null : context.call(this,kind,...args);
    };
  });
  await solid.goto(url);
  await solid.getByText("Solid preview").waitFor({timeout:5000});
  await solid.getByText("Capsule").click();
  const fallback = await solid.locator("#lens").boundingBox();
  assert(fallback.width>2*fallback.height);
  assert(await solid.locator("#glass").isHidden());
  assert.deepEqual(await solid.pageErrors(),[]);
  console.log(browser.version(),hardware,"passed morph, reversal, pickup, cancellation, drag, reduced motion, idle and solid fallback");
} finally {
  await browser.close();
}
