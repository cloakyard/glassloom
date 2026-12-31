// Stop the asynchronous foreground read, never the actual draw, to inspect
// which ink is visible when a photo moves ahead of its previous readback.
import assert from "node:assert/strict";
import {mkdir,readdir,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {chromium,webkit} from "playwright";
import {trackAppleGPU,checkAppleGPU} from "./apple-gpu.mjs";

const folder=resolve(process.env.GLASSLOOM_WEB_PACKAGE);
const motion=process.argv.includes("--motion");
const flag=process.argv.indexOf("--apple");
const apple=flag<0?null:process.argv[flag+1];
if(flag>=0) assert(motion && ["chromium","webkit"].includes(apple),"Use --motion --apple chromium|webkit");
const output=resolve(process.argv[2] || "target/luminance-photos");
const versions=(await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(versions.length,1);
const root=join(folder,versions[0]);
const files=new Set(await readdir(root));
const photos=["coffee","camera","rocket","chelsea"];
const html=`<!doctype html><link rel="stylesheet" href="/layout.css"><style>
body {margin:0;background:black;font:600 13px/18px system-ui}
canvas, main {position:absolute;inset:0;width:100%;height:100%}
main {display:flex;align-items:center;justify-content:space-around}
button.gl-button>span {width:160px;height:48px}
.gl-legible {display:flex;align-items:center;gap:6px}
.under .gl-legible>*,.mask canvas {opacity:0}
.mask .gl-legible {color:white!important;background:transparent!important;box-shadow:none!important}
.mask .gl-button>span {box-shadow:none!important}
.reverse {background:white}
.reverse .gl-legible {color:black!important}
</style><body><canvas></canvas><canvas hidden></canvas><main></main>`;

async function mount({backend,theme,photos,keyed}) {
  const {mountSurface,mountGlassButton,setAdaptiveMaterial,loadShader}=await import("/index.mjs");
  const [art,canvas]=document.querySelectorAll("canvas");
  const labels=[],images={};
  for (const photo of photos) {
    const img=new Image();
    img.src="/"+photo+".png";
    await img.decode();
    images[photo]=img;
  }
  const layers=[0,.5,1].map(strength=>{
    const button=document.querySelector("main").appendChild(document.createElement("button"));
    button.innerHTML='<span><span class="gl-legible"><svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.75" aria-hidden="true"><circle cx="6.5" cy="6.5" r="5"/><path stroke-linecap="round" d="M10 10L14.5 14.5"/></svg><span>Search</span></span></span>';
    labels.push(button.querySelector(".gl-legible"));
    const {layer}=mountGlassButton(button,{invalidate:()=>surface.invalidate()});
    return {...layer,material:(...args)=>({...layer.material(...args),strength})};
  });
  let inspectPaint,inspectDraw,readBytes=0,capacity=0;
  let pose,painted,state,frames=0,reads=0,blocked=false,release;
  function paintBackdrop(el) {
    inspectPaint?.();
    const ctx=el.getContext("2d");
    const img=images[pose?.photo??photos[0]];
    const x=Math.round((img.width-192)*(pose?.step??0)/5);
    ctx.setTransform(2,0,0,2,0,0);
    for (const offset of [0,192,384])
      ctx.drawImage(img,x,Math.floor(img.height/2)-40,192,80,offset,0,192,80);
    painted=pose;
  }
  if (backend==="WebGPU") {
    const map=GPUBuffer.prototype.mapAsync;
    GPUBuffer.prototype.mapAsync=async function(...args) {
      await map.apply(this,args);
      if (args[0]===GPUMapMode.READ) {
        if (blocked) await new Promise(resolve=>{release=resolve});
        readBytes=Math.max(readBytes,args[2]);
        capacity=Math.max(capacity,this.size);
        reads++;
      }
    };
  } else {
    const proto=WebGL2RenderingContext.prototype;
    const read=proto.getBufferSubData,wait=proto.clientWaitSync;
    proto.clientWaitSync=function(...args) {
      if (blocked) {release=()=>{};return this.TIMEOUT_EXPIRED}
      return wait.apply(this,args);
    };
    proto.getBufferSubData=function(...args) {
      const result=read.apply(this,args);
      if (args[0]===this.PIXEL_PACK_BUFFER) {
        readBytes=Math.max(readBytes,args[4]);
        capacity=Math.max(capacity,args[2].byteLength);
        reads++;
      }
      return result;
    };
  }
  setAdaptiveMaterial(true);
  const surface=mountSurface({art,canvas,layers,paintBackdrop,backdropKey:keyed?()=>pose?.id??-1:undefined,shader:loadShader,
    pixelRatio:2,appearance:()=>theme,webgpu:backend==="WebGPU",webgl:backend==="WebGL 2",
    adaptiveForeground:labels,foregroundTimeoutMs:10000,onState:s=>{state=s;frames++;inspectDraw?.()}});
  const tick=()=>new Promise(requestAnimationFrame);
  async function wait(test) {
    const start=performance.now();
    while (!test()) {
      if (state?.reason || performance.now()-start>12000)
        throw Error(JSON.stringify({backend,theme,reason:String(state?.reason),mode:state?.mode,
          reads,frames,pose,elapsedMs:Math.round(performance.now()-start),readBytes,capacity}));
      await tick();
    }
    await tick();
  }
  function choices() {
    return labels.map(el=>({
      live:el.parentNode.hasAttribute("data-gl-live"),
      tone:el.parentNode.dataset.glTone,ink:getComputedStyle(el).color,backing:el.dataset.glContrastBacking??null,
      bounds:["x","y","width","height"].map(key=>el.getBoundingClientRect()[key])
    }));
  }
  await wait(()=>state?.backend===backend && reads===1);
  // With live reads, record label attributes at submission and again
  // when the next paint begins. Neither point proves physical scanout.
  window.runMotion=async()=>{
    const poses=[];
    for (let pass=0;pass<3;pass++) for (const photo of photos) {
      for (const step of [0,1,2,3,4,5,4,3,2,1])
        poses.push({photo,step,id:poses.length});
    }
    const start=reads,submitted=[],nextPaint=[],intervals=[];
    // Observe submission cadence separately from the asynchronous reads.
    // Neither is a display timestamp.
    const began=performance.now();
    let last=began;
    function ink() {
      return labels.map(el=>{
        const color=el.style.color,backing=el.dataset.glContrastBacking;
        if(!el.parentNode.hasAttribute("data-gl-live") || !["black","white"].includes(color) ||
           (backing && backing!==(color==="black"?"light":"dark"))) throw Error("Missing foreground");
        return backing?color[0].toUpperCase():color[0];
      }).join("");
    }
    inspectPaint=()=>{if(submitted.length) nextPaint.push(ink())};
    inspectDraw=()=>{
      if(painted!==poses[submitted.length]) throw Error("Unexpected backdrop");
      const now=performance.now();
      intervals.push(now-last);
      last=now;
      submitted.push(ink());
      if(submitted.length<poses.length) {
        pose=poses[submitted.length];
        surface.invalidate();
      } else {
        inspectPaint=inspectDraw=null;
      }
    };
    pose=poses[0];
    surface.invalidate();
    await wait(()=>submitted.length===poses.length);
    const movingReads=reads-start;
    for(let i=0;i<12;i++) await tick();
    const atRest=ink(),restReads=reads;
    for(let i=0;i<5;i++) await tick();
    if(ink()!==atRest || reads!==restReads) throw Error("Unstable rest");
    intervals.sort((a,b)=>a-b);
    return {submitted,nextPaint,atRest,movingReads,reads:reads-start,readBytes,capacity,
      elapsedMs:Math.round(last-began),p95Ms:+intervals[Math.ceil(intervals.length*.95)-1].toFixed(2)};
  };
  window.movePhoto=async next=>{
    document.body.className="";
    const before=reads;
    blocked=true;
    pose=next;
    surface.invalidate();
    await wait(()=>painted===pose && release);
    if (reads!==before) throw Error("Unexpected intermediate read");
    return choices();
  };
  window.finishPhoto=async()=>{
    document.body.className="";
    const before=reads;
    blocked=false;
    release();
    release=null;
    await wait(()=>reads===before+1);
    return choices();
  };
}

await mkdir(output,{recursive:true});
const report={package:versions[0],runs:[]};
for (const backend of ["WebGPU","WebGL 2"]) {
  const args=backend==="WebGPU"?["--enable-unsafe-webgpu","--use-angle=swiftshader",
    "--enable-features=Vulkan","--use-vulkan=swiftshader"]:["--use-angle=swiftshader","--enable-unsafe-swiftshader"];
  // Partial tile repaints can round the same shadow differently by one
  // color level. Request complete tiles only for bytewise comparisons.
  if (!motion) args.push("--disable-partial-raster");
  const browser=apple ? await ({chromium,webkit})[apple].launch({headless:false}) : await chromium.launch({args});
  try {
    report.browser=browser.version();
    let adapter;
    if (!apple) {
      const session=await browser.newBrowserCDPSession();
      const {gpu}=await session.send("SystemInfo.getInfo");
      adapter=gpu.devices[0].deviceString;
    }
    for (const theme of ["light","dark"]) {
      const stem=backend.replace(" ","").toLowerCase()+"-"+theme;
      const page=await browser.newPage({viewport:{width:576,height:80},deviceScaleFactor:2,colorScheme:theme});
      if (apple) await page.addInitScript(trackAppleGPU,apple);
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
      const keyed=!motion || theme==="light";
      await page.evaluate(mount,{backend,theme,photos,keyed});
      if(motion) {
        const run=await page.evaluate(()=>window.runMotion());
        assert.deepEqual(await page.pageErrors(),[]);
        if (apple) {
          const info=await checkAppleGPU(page,backend,stem);
          adapter=info.adapter ?? info.renderer;
        }
        assert.equal(run.submitted.length,120);
        assert(new Set(run.submitted).size>1,"No ink changes across photos");
        assert.deepEqual(run.nextPaint,run.submitted.slice(0,-1),"Ink changed before next draw");
        report.runs.push({stem,backend,theme,adapter,keyed,...run});
        assert(run.readBytes>0 && run.capacity>=run.readBytes);
        console.log(stem,run.reads,"reads",run.readBytes,"bytes in",run.capacity,
          "elapsed",run.elapsedMs,"ms, p95 interval",run.p95Ms,"ms",run.atRest);
        await writeFile(join(output,"motion.json"),JSON.stringify(report)+"\n");
        await page.close();
        continue;
      }
      async function capture(name,style="") {
        await page.evaluate(async style=>{
          document.body.className=style;
          // Let the compositor paint the overlay change before readback.
          // The preview still holds the foreground sample until finishPhoto.
          await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
        },style);
        return page.screenshot({path:join(output,stem+"-"+name+".png")});
      }
      await capture("mask","mask");
      await capture("reverse","mask reverse");
      const poses=[];
      for (const photo of photos) for (let step=0;step<=5;step++) {
        const pose={photo,step,id:poses.length};
        const preview=await page.evaluate(p=>window.movePhoto(p),pose);
        await capture(pose.id+"-preview");
        await capture(pose.id+"-preview-under","under");
        const settled=await page.evaluate(()=>window.finishPhoto());
        await capture(pose.id+"-settled");
        await capture(pose.id+"-settled-under","under");
        for (const [i,el] of settled.entries()) {
          assert(el.live && preview[i].live);
          assert.equal(el.tone,preview[i].tone);
          assert.deepEqual(el.bounds,preview[i].bounds);
        }
        poses.push({...pose,preview,settled});
      }
      assert.deepEqual(await page.pageErrors(),[]);
      report.runs.push({stem,backend,theme,adapter,poses});
      console.log(stem,adapter,poses.length,"poses");
      await writeFile(join(output,"capture.json"),JSON.stringify(report,null,2)+"\n");
      await page.close();
    }
  } finally {await browser.close()}
}
