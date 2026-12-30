// Compare every WebGPU pixel against the same draw with one enclosing
// snapshot. Count submitted work, without treating it as a timing result.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {chromium, webkit} from "playwright";

const engine = process.argv.includes("--webkit") ? webkit : chromium;
const files = new Map();
for (const name of ["glass","profiles","parameters","material"]) {
  files.set("/"+name+".mjs",await readFile(new URL("../../ports/web/"+name+".mjs",import.meta.url)));
}
const shader = await readFile(new URL("../../shaders/glass.wgsl",import.meta.url),"utf8");
const flags = ["--enable-unsafe-webgpu","--use-angle=swiftshader","--enable-features=Vulkan","--use-vulkan=swiftshader"];
const browser = await engine.launch({headless:true,args:engine===chromium ? flags : []});
try {
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror",error=>errors.push(error.message));
  await page.route("**/*",route=>{
    const {pathname} = new URL(route.request().url());
    if (pathname==="/") return route.fulfill({contentType:"text/html",body:"<!doctype html><body></body>"});
    if (!files.has(pathname)) return route.abort();
    return route.fulfill({body:files.get(pathname),contentType:"text/javascript"});
  });
  await page.goto("http://127.0.0.1/");
  const {rows,adapter} = await page.evaluate(async shader=>{
    const {createGlassRenderer} = await import("/glass.mjs");
    let work;
    const mipViews = new WeakSet(), filters = new WeakSet();
    function trace(proto,method,record) {
      const original = proto[method];
      proto[method] = function(...args) {
        const result = original.apply(this,args);
        record.call(this,result,...args);
        return result;
      };
    }
    trace(GPUTexture.prototype,"createView",(view,desc)=>{
      if (desc?.baseMipLevel) mipViews.add(view);
    });
    trace(GPUCommandEncoder.prototype,"beginRenderPass",(pass,desc)=>{
      if (mipViews.has(desc.colorAttachments[0].view)) filters.add(pass);
    });
    trace(GPURenderPassEncoder.prototype,"setScissorRect",function(_,x,y,w,h) {
      if (filters.has(this)) work.filtered += w*h;
      else work.painted += w*h;
    });
    trace(GPUCommandEncoder.prototype,"copyTextureToTexture",(_,src,dst,{width,height})=>{
      work.copies.push(width*height);
    });
    trace(GPUQueue.prototype,"copyExternalImageToTexture",(_,src,dst,{width,height})=>{
      work.uploads.push(width*height);
    });
    const canvas = ()=>document.createElement("canvas");
    const art = canvas().getContext("2d",{willReadFrequently:true});
    const read = canvas().getContext("2d",{willReadFrequently:true});
    const ink = canvas().getContext("2d");
    ink.fillStyle = "#ffce2b";
    ink.fillRect(0,0,300,150);
    const reference = canvas(), live = canvas();
    const failures = [];
    const make = target=>createGlassRenderer(target,shader,error=>failures.push(error.message));
    const dense = await make(reference), current = await make(live);
    if (!dense || !current) throw new Error("WebGPU required");
    const {vendor,architecture} = current.adapter ?? {};
    const rows = [];
    let phase = 0;
    function draw(renderer,target,layers,key) {
      work = {uploads:[],copies:[],filtered:0,painted:0};
      renderer.draw(art.canvas,layers,key,batches=>{
        // The planner already computed dependencies, scissors and uniforms.
        // Widen one declared read so the reference cannot split on either axis.
        if (renderer===dense) batches[0].layers[0].read = batches[0].bounds;
      });
      read.globalCompositeOperation = "copy";
      read.drawImage(target,0,0);
      const pixels = read.getImageData(0,0,target.width,target.height).data;
      return {work,pixels:new Uint32Array(pixels.buffer)};
    }
    for (const scale of [1,1.5,2]) {
      const toolbar = {x:12,y:16,width:366,height:48,radius:24,strength:.5,scale};
      const dock = {x:90,y:670,width:210,height:50,radius:25,strength:.5,scale};
      const thumb = {...dock,x:130,y:673,width:44,height:44,radius:22};
      const rail = {...dock,x:100,y:680,width:60,height:12,radius:6,foregroundOnly:true,foreground:ink.canvas};
      const width = read.canvas.width = art.canvas.width = 390*scale;
      const height = read.canvas.height = art.canvas.height = 740*scale;
      async function check(name,layers,split,key) {
        // WebKit can expose the prior WebGPU image on two synchronous
        // canvas draws in one task. Start a fresh frame before each pair.
        await new Promise(requestAnimationFrame);
        const {width,height} = art.canvas;
        if (name!=="reuse") {
          // Repaint the same source object in place. Bright oblique stripes
          // expose both stale reads and edge taps on odd-sized mip levels.
          art.fillStyle = ++phase%2 ? "#246bbe" : "#dc4158";
          art.fillRect(0,0,width,height);
          art.save();
          art.transform(1,0,.37,1,phase*7%41,0);
          art.fillStyle = "#fbfadc";
          for (let x=-height;x<width;x+=41) art.fillRect(x,0,16,height);
          art.restore();
        }
        const a = draw(dense,reference,layers,key), b = draw(current,live,layers,key);
        for (let i=0;i<a.pixels.length;i++) {
          if (a.pixels[i]!==b.pixels[i]) throw new Error(name+" "+scale+"x mismatch at "+i%width+","+Math.floor(i/width));
        }
        // Two empty frames would also compare equal. Check the current art
        // outside the lenses and require actual glass inside the toolbar.
        const sample = (x,y,n)=>new Uint32Array(art.getImageData(x,y,n,1).data.buffer);
        if (sample(0,0,64).some((v,i)=>v!==b.pixels[i])) throw new Error(name+" stale backdrop");
        const p = 32*scale;
        if (sample(p,p,20).every((v,i)=>v===b.pixels[p*width+p+i])) throw new Error(name+" missing glass");
        rows.push({name,scale,area:width*height,split,dense:a.work,live:b.work});
      }
      await check("separated",[toolbar,dock],true);
      await check("approach",[toolbar,{...dock,y:458.5}],true);
      await check("near",[toolbar,{...dock,y:149}],false);
      await check("overlap",[toolbar,{...dock,y:48}],false);
      await check("middle",[toolbar,dock,{...dock,y:330}],false);
      await check("stack",[rail,toolbar,dock,thumb],true);
      await check("deeper",[{...toolbar,strength:0},{...dock,strength:0},{...thumb,standard:{thickness:"ultraThick"}}],true);
      await check("keyed",[toolbar,dock],false,scale);
      await check("reuse",[toolbar,dock],false,scale);
      await check("resume",[toolbar,dock],true);
      const rotate = ({x,y,width,height,...layer})=>({...layer,x:y,y:x,width:height,height:width});
      read.canvas.width = art.canvas.width = height;
      read.canvas.height = art.canvas.height = width;
      await check("horizontal",[toolbar,dock].map(rotate),true);
    }
    await new Promise(resolve=>setTimeout(resolve,0));
    dense.destroy();
    current.destroy();
    if (failures.length) throw new Error(failures.join(", "));
    return {rows,adapter:{vendor,architecture}};
  },shader);
  assert.deepEqual(errors,[]);
  console.log(engine.name(),browser.version(),adapter,rows.length,"pixel-identical frames");
  for (const {name,scale,area,split,dense,live} of rows) {
    const label = name+" "+scale+"x";
    assert.equal(live.painted,dense.painted,label);
    assert.deepEqual(live.uploads,dense.uploads,label);
    if (name==="reuse") {
      assert.deepEqual(live.uploads,[]);
      assert.equal(live.filtered,0);
    } else assert.equal(live.uploads[0],area,label);
    if (name==="keyed" || name==="reuse") assert.deepEqual(live.copies,[area],label);
    if (!split) {
      assert.deepEqual(live,dense,label);
      continue;
    }
    const copied = live.copies[0]+live.copies[1];
    assert(copied<=dense.copies[0]/2,label);
    assert.deepEqual(live.copies.slice(2),dense.copies.slice(1),label);
    assert(live.filtered>0 && live.filtered<dense.filtered/2,label);
    if (name==="stack") assert(live.copies.length>=4,label);
    if (name==="separated") console.log(label,"snapshot pixels",dense.copies[0],"→",copied,
      "mip scissors",dense.filtered,"→",live.filtered,"source upload",live.uploads[0]);
  }
} finally {
  await browser.close();
}
