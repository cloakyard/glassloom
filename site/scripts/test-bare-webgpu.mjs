// Verify the browser compositor as well as synchronous WebGPU canvas
// snapshots. Repaint a live backdrop in place after removing the last lens.
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {join} from "node:path";
import {firefox} from "playwright";
import sharp from "sharp";

const [folder] = process.argv.slice(2);
assert(folder,"Usage: node site/scripts/test-bare-webgpu.mjs glassloom-web");
const versions = (await readdir(folder)).filter(name=>/^glassloom-[0-9a-f]{16}$/.test(name));
assert.equal(versions.length,1);
const [version] = versions;
const files = new Map();
for (const name of await readdir(join(folder,version))) files.set("/"+name,await readFile(join(folder,version,name)));
const browser = await firefox.launch({headless:false});
try {
  const viewport = {width:419,height:157};
  const page = await browser.newPage({viewport,deviceScaleFactor:1,colorScheme:"light"});
  await page.route("**/*",route=>{
    const path = new URL(route.request().url()).pathname;
    if (path==="/") return route.fulfill({contentType:"text/html",body:"<!doctype html><body></body>"});
    if (!files.has(path)) return route.abort();
    return route.fulfill({body:files.get(path),contentType:path.endsWith(".mjs") ? "text/javascript" : "text/plain"});
  });
  await page.goto("http://127.0.0.1/");
  const background = [36,22,67,255];
  await page.evaluate(async background=>{
    const {mountSurface,loadShader} = await import("/index.mjs");
    const gpu = window.gpu = {active:0,bare:0,bareTextures:0};
    const request = GPUAdapter.prototype.requestDevice;
    GPUAdapter.prototype.requestDevice = function(...args) {
      const {vendor,architecture,isFallbackAdapter} = this.info;
      gpu.adapter = {vendor,architecture,isFallbackAdapter};
      return request.apply(this,args);
    };
    document.body.innerHTML = "<canvas></canvas><canvas></canvas><div></div>";
    const [art,canvas,button] = document.body.children;
    art.style.cssText = canvas.style.cssText = "position:fixed;inset:0;width:419px;height:157px";
    art.style.visibility = "hidden";
    button.style.cssText = "position:fixed;left:249px;top:37px;width:110px;height:58px";
    const read = document.createElement("canvas").getContext("2d",{willReadFrequently:true});
    read.canvas.width = 419;
    read.canvas.height = 157;
    let visible = true, pending;
    const submit = GPUQueue.prototype.submit;
    GPUQueue.prototype.submit = function(...args) {
      if (pending) gpu[visible ? "active" : "bare"]++;
      return submit.apply(this,args);
    };
    const create = GPUDevice.prototype.createTexture;
    GPUDevice.prototype.createTexture = function(...args) {
      if (pending && !visible) gpu.bareTextures++;
      return create.apply(this,args);
    };
    const measure = window.measure = () => {
      read.drawImage(canvas,0,0);
      return read.getImageData(0,0,419,157).data.reduce((n,v,i)=>n+Number(v!==background[i%4]),0);
    };
    const surface = mountSurface({art,canvas,shader:loadShader,
      layers:[{target:button,enabled:()=>visible,material:()=>({radius:26,strength:1})}],
      paintBackdrop(el) {
        const ctx = el.getContext("2d");
        ctx.fillStyle = "#241643";
        ctx.fillRect(0,0,el.width,el.height);
      },
      onState(state) {
        if (!pending || !state.backend && !state.reason) return;
        const {ok,fail,immediate} = pending;
        pending = undefined;
        if (state.backend!=="WebGPU") return fail(new Error(state.mode));
        ok(immediate ? measure() : null);
      }});
    window.render = (enabled,immediate=false) => new Promise((ok,fail)=>{
      const timeout = setTimeout(()=>fail(new Error("Missing WebGPU paint")),10000);
      visible = enabled;
      pending = {ok:value=>{ clearTimeout(timeout); ok(value); },fail,immediate};
      surface.invalidate();
    });
  },background);
  const settle = () => page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(()=>done(null)))));
  const capture = async () => {
    const pixels = await sharp(await page.screenshot()).ensureAlpha().raw().toBuffer();
    assert.equal(pixels.length,viewport.width*viewport.height*4);
    return pixels.reduce((n,v,i)=>n+Number(v!==background[i%4]),0);
  };
  const trials = [];
  for (const immediate of [false,true,false,true]) {
    await page.evaluate(()=>window.render(true));
    await settle();
    const raised = await capture();
    const copy = await page.evaluate(read=>window.render(false,read),immediate);
    await settle();
    const screenshot = await capture();
    const later = await page.evaluate(()=>window.measure());
    trials.push({raised,copy,screenshot,later});
  }
  const gpu = await page.evaluate(()=>window.gpu);
  console.log(JSON.stringify({version,firefox:browser.version(),viewport,background,gpu,trials}));
  assert.equal(gpu.bareTextures,0,"Clearing the lens should not allocate any textures");
  for (const [i,t] of trials.entries()) {
    assert(t.raised>1000,"The active lens must affect the screenshot");
    assert.deepEqual([t.copy,t.screenshot,t.later],[i%2 ? 0 : null,0,0],"Previous lens survived removal");
  }
  assert.deepEqual(await page.pageErrors(),[]);
} finally { await browser.close(); }
