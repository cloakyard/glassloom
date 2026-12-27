// Isolate Chromium's shadow rasterization on a live hardware WebGPU canvas.
// Run node site/scripts/check-inspection-shadows.mjs from the checkout.
import assert from "node:assert/strict";
import {cpus,release} from "node:os";
import {fileURLToPath} from "node:url";
import {launch,openScene} from "./inspect/browser.mjs";
import {verifyAdapter} from "./inspect/adapter.mjs";
import {quiet} from "./inspect/contact.mjs";
import {build,sha256,sources} from "./inspect/package.mjs";
import {compareRepaint} from "./inspect/repaint.mjs";

const bundle = await build(await sources(fileURLToPath(new URL("../../",import.meta.url))));
const options = {scene:"scroll/soundings",scenario:"wheel-overlap",adapter:"hardware",renderer:"webgpu",
  appearance:"dark",reducedMotion:true,viewport:{width:402,height:874},scale:3};
const clip = {x:110,y:130,width:182,height:120};
const browser = await launch(options.adapter);
try {
  const {page} = await openScene(browser,options,bundle,bundle.id);
  await page.waitForSelector("#lens",{state:"visible"});
  const device = await verifyAdapter(page,options.adapter);
  const read = ()=>page.evaluate(()=>{
    const {frames,paints,paintedY} = window.soundings.trace;
    const center = id=>{
      const b = document.getElementById(id).getBoundingClientRect();
      return [b.x+b.width/2,b.y+b.height/2];
    };
    return {frames,paints,paintedY,scrollY:document.getElementById("water").scrollTop,
      moving:center("moving"),fixed:center("fixed")};
  });
  await page.mouse.move(20,437);
  await page.mouse.wheel(0,250);
  const stationary = await quiet(page,read,p=>p.paintedY===250);
  assert.equal(stationary.scrollY,250);
  assert.equal(stationary.paintedY,250);
  assert.deepEqual(stationary.fixed,[201,187]);
  assert.deepEqual(stationary.moving,stationary.fixed);

  const report = {module:bundle.version,build:bundle.id,cpu:cpus()[0].model,os:process.platform+" "+release(),
    chromium:browser.version(),device,options,clip,stationary,runs:[]};
  const hide = selector=>page.addStyleTag({content:selector+" {box-shadow:none!important}"});
  const capture = ()=>page.screenshot({type:"png",clip});
  let plain;
  // Fixed groups. Neither a bad comparison nor a match adds a capture.
  // Do not repaint Glassloom. Only the two CSS shadows can change.
  for (const [shadows,settle] of [[0,false],[1,false],[2,false],[2,true]]) {
    const override = shadows===2 ? null : await hide(shadows===1 ? "#moving > span" : "button.gl-button > span");
    const run = {shadows,settle,pairs:[]};
    for (let i=0;i<12;i++) {
      const style = await hide("button.gl-button > span");
      const bare = await capture();
      plain ??= bare;
      assert.equal((await compareRepaint(plain,bare)).changedPixels,0);
      await style.evaluate(el=>el.remove());
      await style.dispose();
      if (settle) assert.deepEqual(await quiet(page,read),stationary);
      const first = await capture();
      assert.deepEqual(await quiet(page,read),stationary);
      const second = await capture();
      const pair = await compareRepaint(first,second);
      run.pairs.push(pair);
      if (i===0) {
        run.firstPair = [sha256(first),sha256(second)];
        assert.equal((await compareRepaint(plain,second)).changedPixels===0,shadows===0);
      }
      if (shadows===0) assert.equal(pair.changedPixels,0);
      if (settle) assert(pair.maxChannelDelta<=1);
    }
    const visible = await page.locator("button.gl-button > span").evaluateAll(faces=>
      faces.filter(face=>getComputedStyle(face).boxShadow!=="none").length);
    assert.equal(visible,shadows);
    assert.deepEqual(await read(),stationary);
    report.runs.push(run);
    if (override) {
      await override.evaluate(el=>el.remove());
      await override.dispose();
    }
  }
  assert.deepEqual(await verifyAdapter(page,options.adapter),device);
  console.log(JSON.stringify({...report,plain:sha256(plain)},null,2));
} finally { await browser.close(); }
