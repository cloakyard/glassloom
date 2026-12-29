import {createHash} from "node:crypto";
import assert from "node:assert/strict";
import {mkdir,readdir,writeFile,readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
const {chromium}=await import(resolve("site/node_modules/playwright/index.mjs"));
const folder=resolve(process.env.GLASSLOOM_WEB_PACKAGE);
const output=resolve(process.argv[2]);
const versions=(await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(versions.length,1);
const root=join(folder,versions[0]);
const files=new Set(await readdir(root));
const dir=output;
const shadow=await readFile(join(dir,"shadow.wgsl"),"utf8");
const shaderVariant=await readFile(join(dir, "candidate.wgsl"), "utf8");
const digest=bytes=>createHash("sha256").update(bytes).digest("hex");
const html=`<!doctype html><style>body {margin:0}canvas {position:absolute;inset:0;width:100%;height:100%}section {position:absolute}</style><canvas></canvas><canvas hidden></canvas><main></main>`;
async function mount({backend,theme,scale,variant}) {
 const {mountSurface,defaultGlassLayer,shapeLayer,loadShader}=await import("/index.mjs");
 const [art,canvas]=document.querySelectorAll("canvas");
 const layers=[];
 for(let i=0;i<9;i++) {
   const [r,c]=[Math.floor(i/3),i%3];
   const el=document.querySelector("main").appendChild(document.createElement("section"));
   const [y,w,h,rad]=[[64,128,64,16],[172,76,72,36],[288,128,64,[16,24,32][c]]][r];
   Object.assign(el.style,{width:w+"px",height:h+"px",top:(y-h/2)+"px",left:(100+c*160-w/2)+"px",borderRadius:rad+"px"});
   const finish=()=>({strength:.5,continuous:true});
   layers.push(r===1 ? defaultGlassLayer(el,finish) : shapeLayer(el,finish));
 }
 let dx=null,state,painted,drawn;
 function paintBackdrop(el) {
   const ctx=el.getContext("2d");
   ctx.setTransform(scale,0,0,scale,0,0);
   for(let i=0;i<3;i++) {
     const a=[0,180,340][i],b=[180,340,520][i],x=100+i*160+dx;
     if(dx===null) {
       ctx.fillStyle=["#666666","#923274","#e29d2d"][i];ctx.fillRect(a,0,b-a,352);
     } else {
       ctx.fillStyle=["#2c2c2c","#923274","#1f5c75"][i];ctx.fillRect(a,0,x-a,224);
       ctx.fillStyle=["#b2b2b2","#e29d2d","#e9dfcf"][i];ctx.fillRect(x,0,b-x,224);
       ctx.fillStyle=["#303030","#999999","#e5e5e5"][i];ctx.fillRect(a,224,b-a,128);
     }
   }
   painted=dx;
 }
 const shader=variant??await loadShader();
 const surface=mountSurface({art,canvas,layers,paintBackdrop,shader,pixelRatio:scale,appearance:()=>theme,
   webgpu:backend==="WebGPU",webgl:backend==="WebGL 2",onState:s=>{state=s;drawn=painted}});
 const tick=()=>new Promise(requestAnimationFrame);
 async function wait() {
   const start=performance.now();
   while (state?.backend!==backend || drawn!==dx || canvas.hidden) {
     if (state?.reason || performance.now()-start>10000) throw Error(JSON.stringify({reason:String(state?.reason),mode:state?.mode,dx}));
     await tick();
   }
   await tick();
 }
 await wait();
 window.shift=async next=>{dx=next;surface.invalidate();await wait()};
}
const report={version:versions[0],source:digest(await readFile(join(root,[...files].find(f=>f.endsWith(".wgsl"))))),candidate:digest(shaderVariant),shadow:digest(shadow),cases:[]};
for (const backend of ["WebGPU","WebGL 2"]) {
 const args=backend==="WebGPU"?["--enable-unsafe-webgpu","--use-angle=swiftshader",
    "--enable-features=Vulkan","--use-vulkan=swiftshader"]:["--use-angle=swiftshader","--enable-unsafe-swiftshader"];
 const browser=await chromium.launch({args});
 try {
 const session=await browser.newBrowserCDPSession();
 const {gpu}=await session.send("SystemInfo.getInfo");
 const adapter=gpu.devices[0].deviceString;
 for (const theme of ["dark","light"]) for(const scale of [1,2]) {
   const stem=backend.replace(" ","").toLowerCase()+"-"+theme+"-"+scale;
   const variants=["base","candidate"];
   if(backend==="WebGPU" && theme==="dark" && scale===1) variants.unshift("shadow");
   for (const variant of variants) {
     const dest=join(output,stem,variant);
     await mkdir(dest,{recursive:true});
     const page=await browser.newPage({viewport:{width:520,height:352},deviceScaleFactor:scale,colorScheme:theme});
     page.on("console",msg=>{if(msg.type()==="error") console.log(msg.text())});
     await page.route("**/*",route=>{
       const file=new URL(route.request().url()).pathname.slice(1);
       if(!file) return route.fulfill({body:html,contentType:"text/html"});
       if(!files.has(file)) return route.abort();
       const contentType=file.endsWith(".mjs")?"text/javascript":file.endsWith(".css")?"text/css":"text/plain";
       const path=variant==="candidate"&&file==="glass-glsl.mjs"?join(dir,"candidate.mjs"):join(root,file);
       return route.fulfill({path,contentType});
     });
     await page.goto("http://127.0.0.1/");
     await page.evaluate(mount,{backend,theme,scale,variant:{candidate:shaderVariant,shadow}[variant]});
     const images={};
     async function save(name) {
       const bytes=await page.screenshot({path:join(dest,name+".png")});
       images[name]=digest(bytes);
     }
     await save("curves");
     let i=0;
     for (const offset of [-40,-20,0,20,40,-40]) {
       await page.evaluate(x=>window.shift(x),offset);
       await save("shift-"+i++);
     }
     assert.deepEqual(await page.pageErrors(),[]);
     assert.equal(images["shift-0"],images["shift-5"]);
     report.cases.push({backend,theme,scale,variant,adapter,chromium:browser.version(),images});
     console.log(stem,variant);
     await page.close();
   }
   const [base,candidate]=report.cases.slice(-2);
   if(theme==="dark"&&scale===1) assert.notEqual(base.images.curves,candidate.images.curves);
   else assert.deepEqual(base.images,candidate.images);
 }
 } finally {await browser.close()}
}
await writeFile(join(output,"capture.json"),JSON.stringify(report,null,2)+"\n");
