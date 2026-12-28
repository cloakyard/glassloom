// One semantic label crossing a sharp edge, with and without the separate
// foreground policy. Save actual compositor pixels for offline grading.
import assert from "node:assert/strict";
import {mkdir,readdir,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {chromium} from "playwright";

const folder=resolve(process.env.GLASSLOOM_WEB_PACKAGE);
const output=resolve(process.argv[2] || "target/luminance-split");
const versions=(await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(versions.length,1);
const root=join(folder,versions[0]);
const files=new Set(await readdir(root));
const fields=[["black"],["white"],...["black","white"].flatMap(color=>[-8,0,8].map(dx=>[color,dx]))];
const html=`<!doctype html><link rel="stylesheet" href="/layout.css"><style>
body {margin:0;background:black}
canvas, main {position:absolute;inset:0;width:100%;height:100%}
main>div {position:absolute;display:grid;place-items:center;width:160px;height:48px;
  border-radius:24px;font:600 17px/21px system-ui}
.under .gl-legible span,.mask canvas {opacity:0}
.mask .gl-legible {color:white!important;background:transparent!important;box-shadow:none!important}
.reverse {background:white}
.reverse .gl-legible {color:black!important}
</style><body><canvas></canvas><canvas hidden></canvas><main></main>`;

async function mount({fields,backend,theme}) {
  const {mountSurface,shapeLayer,setAdaptiveMaterial,loadShader}=await import("/index.mjs");
  const [art,canvas]=document.querySelectorAll("canvas");
  const layers=[], labels=[];
  for (const row of fields.keys()) for (const [col,strength] of [0,.5,1].entries()) {
    const panel=document.querySelector("main").appendChild(document.createElement("div"));
    panel.style.cssText="left:"+(192*col+16)+"px;top:"+(80*row+16)+"px";
    panel.innerHTML='<span class="gl-legible"><span>Contrast</span></span>';
    labels.push(panel.firstChild);
    layers.push(shapeLayer(panel,()=>({strength})));
  }
  function paintBackdrop(el) {
    const ctx=el.getContext("2d");
    ctx.setTransform(2,0,0,2,0,0);
    for (const [row,[color,dx]] of fields.entries()) for (const x of [0,192,384]) {
      ctx.fillStyle=color;
      ctx.fillRect(x,row*80,192,80);
      if (dx===undefined) continue;
      ctx.fillStyle=color==="black"?"white":"black";
      ctx.fillRect(x+96+dx,row*80,96-dx,80);
    }
  }
  let reads=0,state,frames=0;
  if (backend==="WebGPU") {
    const map=GPUBuffer.prototype.mapAsync;
    GPUBuffer.prototype.mapAsync=function(...args) {
      const pending=map.apply(this,args);
      if (args[0]===GPUMapMode.READ) pending.then(()=>reads++,()=>{});
      return pending;
    };
  } else {
    const read=WebGL2RenderingContext.prototype.getBufferSubData;
    WebGL2RenderingContext.prototype.getBufferSubData=function(...args) {
      const result=read.apply(this,args);
      if (args[0]===this.PIXEL_PACK_BUFFER) reads++;
      return result;
    };
  }
  setAdaptiveMaterial(true);
  const surface=mountSurface({art,canvas,layers,paintBackdrop,backdropKey:()=>1,shader:loadShader,
    pixelRatio:2,appearance:()=>theme,webgpu:backend==="WebGPU",webgl:backend==="WebGL 2",
    onState:s=>{state=s;frames++}});
  const tick=()=>new Promise(requestAnimationFrame);
  async function wait(test) {
    const start=performance.now();
    while (!test()) {
      if (state?.reason || performance.now()-start>12000)
        throw Error(JSON.stringify({reason:String(state?.reason),mode:state?.mode,reads,frames}));
      await tick();
    }
    await tick();
  }
  const choices=()=>labels.map(el=>({
    tone:el.parentNode.dataset.glTone, ink:getComputedStyle(el).color, backing:el.dataset.glContrastBacking??null,
    bounds:["x","y","width","height"].map(key=>el.getBoundingClientRect()[key])
  }));
  await wait(()=>state?.backend===backend);
  window.policy=async enabled=>{
    const old=frames;
    surface.setLayout({adaptiveForeground:enabled?labels:false});
    await wait(()=>frames>old && (enabled ? reads>0 : labels.every(el=>!el.style.color)));
    return {reads,labels:choices()};
  };
  return {reads,labels:choices()};
}

await mkdir(output,{recursive:true});
const report={package:versions[0],fields,runs:[]};
for (const backend of ["WebGPU","WebGL 2"]) {
  const args=backend==="WebGPU"?["--enable-unsafe-webgpu","--use-angle=swiftshader",
    "--enable-features=Vulkan","--use-vulkan=swiftshader"]:["--use-angle=swiftshader","--enable-unsafe-swiftshader"];
  const browser=await chromium.launch({args});
  try {
    report.browser=browser.version();
    const session=await browser.newBrowserCDPSession();
    const {gpu}=await session.send("SystemInfo.getInfo");
    const adapter=gpu.devices[0].deviceString;
    for (const theme of ["light","dark"]) {
      const stem=backend.replace(" ","").toLowerCase()+"-"+theme;
      const page=await browser.newPage({viewport:{width:576,height:fields.length*80},deviceScaleFactor:2,colorScheme:theme});
      await page.route("**/*",route=>{
        const file=new URL(route.request().url()).pathname.slice(1);
        if (!file) return route.fulfill({body:html,contentType:"text/html"});
        if (!files.has(file)) return route.abort();
        const contentType=file.endsWith(".mjs")?"text/javascript":file.endsWith(".css")?"text/css":"text/plain";
        return route.fulfill({path:join(root,file),contentType});
      });
      await page.goto("http://127.0.0.1/");
      const face=await page.evaluate(mount,{fields,backend,theme});
      assert.equal(face.reads,0);
      async function capture(name,style="") {
        await page.evaluate(style=>document.body.className=style,style);
        return page.screenshot({path:join(output,stem+"-"+name+".png")});
      }
      const original=await capture("body");
      await capture("bare","under");
      await page.evaluate(()=>document.body.className="");
      const combined=await page.evaluate(()=>window.policy(true));
      assert.equal(combined.reads,1);
      await capture("combined");
      await capture("backing","under");
      await capture("mask","mask");
      await capture("reverse","mask reverse");
      await page.evaluate(()=>document.body.className="");
      const restored=await page.evaluate(()=>window.policy(false));
      assert.deepEqual(restored.labels,face.labels);
      assert.deepEqual(await page.screenshot(),original);
      assert.deepEqual(await page.pageErrors(),[]);
      report.runs.push({stem,backend,theme,adapter,face,combined});
      console.log(stem,adapter,"combined backings",combined.labels.filter(el=>el.backing).length);
      await page.close();
    }
  } finally {await browser.close()}
}
await writeFile(join(output,"capture.json"),JSON.stringify(report,null,2)+"\n");
