// Alternate two packaged Coastline builds on the same hardware browser.
// Compare application events, without a timer gate or a GPU completion query.
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {join} from "node:path";
import {installAdapterProbe,launch,verifyAdapter} from "./inspect/adapter.mjs";

const [before,after,option,...extra]=process.argv.slice(2);
const phases=option==="--webgpu-stages";
if (!before || !after || (option && !phases) || extra.length)
  throw Error("Usage: measure-coast-latency.mjs BEFORE_WEB_PACKAGE AFTER_WEB_PACKAGE [--webgpu-stages]");

async function files(folder) {
  const modules=(await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
  assert.equal(modules.length,1);
  const [version]=modules,assets=new Map();
  for (const name of ["explore.html","explore.mjs",
    ...(await readdir(join(folder,version))).map(path=>version+"/"+path)]) {
    if (!/\.(mjs|css|html|wgsl)$/.test(name)) continue;
    const contentType=({mjs:"text/javascript",css:"text/css",html:"text/html",wgsl:"text/plain"})[name.split(".").at(-1)];
    assets.set("/"+name,{body:await readFile(join(folder,name)),contentType});
  }
  return {version,assets};
}

function track({webgl,phases}) {
  if (webgl) Object.defineProperty(navigator,"gpu",{value:undefined});
  const marks=window.marks={};
  if (phases) {
    // Mark the last invocation and last completion of each stage, including
    // the three pipelines created together. Do not query GPU completion.
    const mark=name=>{marks[name]=performance.now();};
    function spy(holder,key,title) {
      const fn=holder[key];
      holder[key]=function(...args) {
        mark(title+"Start");
        const result=fn.apply(this,args);
        if (result?.then) result.then(()=>mark(title+"Done"),()=>{});
        else mark(title+"Done");
        return result;
      };
    }
    spy(navigator.gpu,"requestAdapter","adapter");
    spy(GPUAdapter.prototype,"requestDevice","device");
    spy(GPUDevice.prototype,"createRenderPipelineAsync","pipeline");
    spy(GPUCanvasContext.prototype,"configure","configure");
    spy(Response.prototype,"text","text");
    spy(window,"fetch","fetch");
    spy(GPUQueue.prototype,"submit","submit");
  }
  const original=HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext=function(type,...args) {
    if (type==="2d" && this.matches("#coast > canvas:first-child")) marks.art ??= performance.now();
    return original.call(this,type,...args);
  };
  const observer=new MutationObserver(()=>{
    const host=document.querySelector("#coast"),bar=host?.querySelector(".bar");
    if (!bar || bar.inert || bar.dataset.glTabSearch!=="tabs") return;
    marks.interactive ??= performance.now();
    if (host.dataset.renderer) marks.firstState ??= performance.now();
    if (bar.querySelector("[data-gl-live]") && !host.querySelector("canvas+canvas").hidden) {
      marks.live=performance.now();
      observer.disconnect();
      HTMLCanvasElement.prototype.getContext=original;
      requestAnimationFrame(()=>{marks.nextFrame=performance.now();});
    }
  });
  observer.observe(document,{subtree:true,attributes:true,
    attributeFilter:["data-gl-tab-search","inert","data-renderer","data-gl-live","hidden"]});
}

async function measure(browser,app,backend,width) {
  const page=await browser.newPage({viewport:{width,height:width===402?874:1180},deviceScaleFactor:2,
    hasTouch:true,isMobile:true,colorScheme:"light"});
  try {
    if (backend==="WebGPU") await installAdapterProbe(page,"hardware");
    await page.addInitScript(track,{webgl:backend==="WebGL 2",phases});
    await page.route("**/*",route=>{
      const url=new URL(route.request().url()),file=app.assets.get(url.pathname);
      return url.origin==="http://localhost" && file ? route.fulfill(file) : route.abort();
    });
    await page.goto("http://localhost/explore.html");
    await page.waitForFunction(()=>window.marks.nextFrame);
    const {marks,renderer,driver}=await page.evaluate(()=>{
      const renderer=document.querySelector("#coast").dataset.renderer;
      let driver;
      if (renderer==="WebGL 2") {
        const gl=document.querySelector("#coast canvas+canvas").getContext("webgl2");
        const info=gl.getExtension("WEBGL_debug_renderer_info");
        driver=info && gl.getParameter(info.UNMASKED_RENDERER_WEBGL);
      }
      return {marks:window.marks,renderer,driver};
    });
    assert.equal(renderer,backend);
    const hardware=backend==="WebGPU" ? await verifyAdapter(page,"hardware") : driver;
    assert(hardware && !/swiftshader|llvmpipe|software/i.test(String(hardware)));
    assert(marks.interactive<=marks.art && marks.art<=marks.firstState && marks.firstState<=marks.live);
    if (phases) assert(marks.pipelineDone<=marks.configureDone && marks.configureDone<=marks.submitStart &&
      marks.submitStart<=marks.live,"Expected a configured WebGPU canvas before the first live draw");
    return {hardware,marks};
  } finally { await page.close(); }
}

const builds=await Promise.all([files(before),files(after)]);
const browser=await launch("hardware");
try {
  for (const backend of phases ? ["WebGPU"] : ["WebGL 2","WebGPU"]) for (const width of [402,820]) {
    let hardware;
    const pairs=[];
    // Warm both programs once. The simulator trace separately covers cold launches.
    for (let i=-1;i<(phases?14:8);i++) {
      const pair=[];
      for (const index of i%2 ? [1,0] : [0,1]) {
        const result=await measure(browser,builds[index],backend,width);
        hardware ??= result.hardware;
        assert.deepEqual(result.hardware,hardware);
        pair[index]=result.marks;
      }
      if (i>=0) pairs.push(pair);
    }
    console.log(JSON.stringify({browser:browser.version(),backend,width,hardware,
      versions:builds.map(app=>app.version),pairs},(_,v)=>typeof v==="number" ? +v.toFixed(3) : v));
  }
} finally { await browser.close(); }
