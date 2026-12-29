// Capture the packaged standard material and DOM ink over repeated photo crops.
// Opposite masks isolate fully painted glyph interiors without estimating alpha.
import assert from "node:assert/strict";
import {mkdir,readdir,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium} from "playwright";

const folder=resolve(process.env.GLASSLOOM_WEB_PACKAGE);
const output=resolve(process.argv[2] || "target/material-photos");
const versions=(await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(versions.length,1);
const root=join(folder,versions[0]);
const files=new Set(await readdir(root));
const photos=["coffee","camera","rocket","chelsea"];
const html=`<!doctype html><link rel="stylesheet" href="/layout.css"><style>
body {margin:0;background:black;font:600 15px/20px system-ui}
canvas, main {position:absolute;inset:0;width:100%;height:100%}
main {display:flex;align-items:center;justify-content:space-around}
section {width:144px;height:64px;border-radius:16px;display:grid;align-content:center;text-align:center}
.gl-material-secondary {font:500 13px/20px system-ui}
.under span,.mask canvas {visibility:hidden}
.mask .gl-material {background:transparent!important}
.mask span {color:white!important}
.reverse {background:white}
.reverse span {color:black!important}
</style><body><canvas></canvas><canvas hidden></canvas><main></main>`;

async function mount({backend,theme,photos}) {
  const {mountSurface,materialLayer,loadShader,thicknesses}=await import("/index.mjs");
  const [art,canvas]=document.querySelectorAll("canvas");
  const images={};
  for (const photo of photos) {
    const img=new Image();
    img.src="/"+photo+".png";
    await img.decode();
    images[photo]=img;
  }
  const layers=thicknesses.map(thickness=>{
    const el=document.querySelector("main").appendChild(document.createElement("section"));
    el.className="gl-material";
    el.innerHTML='<span>Day trip</span><span class="gl-material-secondary">Today</span>';
    return materialLayer(el,thickness);
  });
  let pose={id:-1,photo:photos[0],step:0},painted,drawn,state,paints=0;
  const backdropKey=()=>Math.floor(pose.id/2);
  function paintBackdrop(el) {
    const ctx=el.getContext("2d");
    ctx.setTransform(2,0,0,2,0,0);
    const img=images[pose.photo];
    for (let i=0;i<5;i++) {
      if (img) {
        const x=Math.round((img.width-160)*pose.step/4);
        ctx.drawImage(img,x,Math.floor(img.height/2)-40,160,80,i*160,0,160,80);
      } else {
        ctx.fillStyle="white";
        ctx.fillRect(i*160,0,160,80);
        ctx.fillStyle="black";
        ctx.fillRect(i*160,0,40+20*pose.step,80);
      }
    }
    painted=backdropKey();
    paints++;
  }
  const surface=mountSurface({art,canvas,layers,paintBackdrop,backdropKey,shader:loadShader,
    pixelRatio:2,appearance:()=>theme,webgpu:backend==="WebGPU",webgl:backend==="WebGL 2",
    onState:s=>{state=s;drawn=pose}});
  const tick=()=>new Promise(requestAnimationFrame);
  async function wait() {
    const start=performance.now();
    while (state?.backend!==backend || drawn!==pose || painted!==backdropKey()) {
      if (state?.reason || performance.now()-start>10000)
        throw Error(JSON.stringify({reason:String(state?.reason),mode:state?.mode,pose}));
      await tick();
    }
    await tick();
    for (const {target} of layers)
      if (target.style.getPropertyValue("--gl-material-face")!=="transparent") throw Error("Solid fallback");
  }
  await wait();
  window.change=async next=>{
    const before=paints;
    pose=next;
    for (const layer of layers) layer.protectText=pose.protect;
    surface.invalidate();
    await wait();
    return paints-before;
  };
  return thicknesses;
}

await mkdir(output,{recursive:true});
const report={package:versions[0],runs:[]};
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
      const page=await browser.newPage({viewport:{width:800,height:80},deviceScaleFactor:2,colorScheme:theme});
      await page.route("**/*",route=>{
        const file=new URL(route.request().url()).pathname.slice(1);
        if (!file) return route.fulfill({body:html,contentType:"text/html"});
        if (photos.some(name=>name+".png"===file))
          return route.fulfill({path:fileURLToPath(new URL("../../reference/groups/"+file,import.meta.url)),contentType:"image/png"});
        if (!files.has(file)) return route.abort();
        const contentType=file.endsWith(".mjs")?"text/javascript":file.endsWith(".css")?"text/css":"text/plain";
        return route.fulfill({path:join(root,file),contentType});
      });
      await page.goto("http://127.0.0.1/");
      const thicknesses=await page.evaluate(mount,{backend,theme,photos});
      async function capture(name,style="") {
        await page.evaluate(style=>document.body.className=style,style);
        await page.screenshot({path:join(output,stem+"-"+name+".png")});
      }
      await capture("mask","mask");
      await capture("reverse","mask reverse");
      const poses=[];
      for (const photo of [...photos,"split"]) for (let step=0;step<5;step++) {
        for (const protect of [false,true]) {
          const pose={id:poses.length,photo,step,protect};
          pose.paints=await page.evaluate(next=>window.change(next),pose);
          assert.equal(pose.paints,protect?0:1);
          await capture(pose.id);
          await capture(pose.id+"-under","under");
          poses.push(pose);
        }
      }
      assert.deepEqual(await page.pageErrors(),[]);
      report.runs.push({stem,backend,theme,adapter,thicknesses,poses});
      console.log(stem,poses.length);
      await page.close();
    }
  } finally {await browser.close()}
}
await writeFile(join(output,"capture.json"),JSON.stringify(report)+"\n");
