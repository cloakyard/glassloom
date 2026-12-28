// Synthetic canvas tiles isolate the observer's crop, scaling and error paths.
// The simulator tests exercise the real renderer and the WebGL readback fence.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {chromium,firefox,webkit} from "playwright";

const code = readFileSync(new URL("../../reference/Orbit/WebKit/observe.js",import.meta.url),"utf8");

async function check(browser,scale,complete,readArtwork) {
  const page = await browser.newPage({offline:true,viewport:{width:360,height:360}});
  await page.setContent(`
    <canvas hidden id="glass" width="360" height="360"></canvas>
    <canvas hidden id="art"></canvas>
    <div id="player" data-gl-live style="position:fixed;inset:40px"></div>
    <div id="renderer">WebGPU</div>
  `);
  await page.evaluate(({scale,complete,readArtwork})=>{
    window.readArtwork = readArtwork;
    const art = document.querySelector("#art");
    art.width = art.height = 360*scale;
    const ctx = art.getContext("2d");
    ctx.fillStyle = "red";
    ctx.fillRect(0,0,art.width,art.height);
    if (!complete) ctx.clearRect(180*scale,180*scale,scale*3,scale*3);
    // Only the exact 16 px crop is visible. A shifted read must fail.
    const panel = document.querySelector("#glass").getContext("2d");
    panel.fillStyle = "blue";
    panel.fillRect(172,172,16,16);
    window.webkit = {messageHandlers:{contact:{postMessage:value=>window.receipt = JSON.parse(value)}}};
  },{scale,complete,readArtwork});
  await page.addScriptTag({content:code});
  const {graphics,pixels} = await page.evaluate(async()=>{
    document.querySelector("#glass").hidden = false;
    await Promise.resolve();
    return window.receipt;
  });
  if (!complete && readArtwork) {
    assert.equal(graphics.length,1);
    assert.equal(graphics[0].stage,"artwork");
    assert.equal(graphics[0].detail,"Incomplete artwork sample");
    assert.equal(pixels.length,0);
  } else {
    assert.deepEqual(graphics,[]);
    assert.equal(pixels.length,1);
    assert.equal(pixels[0].visible,256);
    assert.equal(pixels[0].changed,readArtwork ? 256 : undefined);
  }
  await page.close();
}

for (const engine of [chromium,webkit,firefox]) {
  const browser = await engine.launch();
  try {
    for (const scale of [1,2]) {
      await check(browser,scale,true,true);
      await check(browser,scale,false,true);
      await check(browser,scale,false,false);
    }
    console.log(engine.name(),browser.version(),"passed six Orbit observer cases");
  } finally { await browser.close(); }
}
