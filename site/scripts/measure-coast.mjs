// Compare the packaged Coastline composition with its full-frame control.
// Count backdrop and WebGL ink transfers separately. Read back before presentation.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {launch,installAdapterProbe,verifyAdapter} from "./inspect/adapter.mjs";

// Change only the reported support. Keep the same calibration stripe
// under each shoulder so a left/right swap cannot pass by symmetry.
async function checkEnds(module) {
  const {mountSurface,loadShader,GlassProfiles}=await import("/"+module+"/index.mjs");
  const art=document.createElement("canvas"),canvas=document.createElement("canvas");
  const face=document.createElement("div");
  for (const el of [art,canvas,face]) {
    el.style.cssText="position:fixed;top:0;left:0;width:160px;height:80px";
    document.body.append(el);
  }
  Object.assign(face.style,{top:"20px",left:"30px",width:"100px",height:"40px"});
  const profiles=new GlassProfiles();
  profiles.set("frost.active.clear",0);
  const shader=await loadShader();
  const read=document.createElement("canvas").getContext("2d",{willReadFrequently:true});
  read.canvas.width=320;
  read.canvas.height=160;
  let offset=0,resolve,reject;
  const surface=mountSurface({art,canvas,shader,overlay:true,preferStandalone:true,pixelRatio:2,
    backdropKey:()=>1,
    layers:[{target:face,material:()=>({role:"switch",profiles,strength:0,radius:20,bend:-7,
      controlBevel:"tab",plateHeight:44,plateWidth:100,plateOffsetX:offset})}],
    paintBackdrop(el) {
      const ctx=el.getContext("2d");
      ctx.fillStyle="#222";
      ctx.fillRect(0,0,320,160);
      ctx.fillStyle="#ddd";
      ctx.fillRect(72,0,176,160);
    },
    onState(state) {
      if (!resolve) return;
      if (state.reason) return reject(Error(state.reason));
      if (!state.backend) return;
      read.drawImage(art,0,0);
      read.drawImage(canvas,0,0);
      const pixel=(x,y)=>read.getImageData(x,y,1,1).data[1];
      resolve([state.backend,pixel(74,80),pixel(245,80),pixel(160,43),pixel(160,80)]);
      resolve=null;
    }});
  const rows=[];
  try {
    for (offset of [0,6,-6,0]) rows.push(await new Promise((ok,fail)=>{
      const timeout=setTimeout(()=>fail(Error("Missing shoulder frame")),10000);
      resolve=row=>{clearTimeout(timeout);ok(row);};
      reject=fail;
      surface.invalidateLayout();
    }));
    return rows;
  } finally {
    surface.destroy();
    for (const el of [art,canvas,face]) el.remove();
  }
}

function sample(webgl) {
  const [art,canvas]=document.querySelectorAll("#coast > canvas");
  const {width,height}=art;
  if (width!==innerWidth*2 || height!==innerHeight*2) throw Error("Unexpected resolution");
  const gl=webgl && canvas.getContext("webgl2");
  const device=gl ? gl.getParameter(gl.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL) : null;
  let copies=0,pixels=0,draws=0;
  let atStart=0;
  const ink=webgl ? {uploads:0,afterDraw:0} : undefined;
  function count(proto,name,measure) {
    const call=proto[name];
    proto[name]=function(...args) {measure(...args);return call.apply(this,args);};
  }
  if (webgl) {
    for (const name of ["texImage2D","texSubImage2D"]) {
      count(WebGL2RenderingContext.prototype,name,(...args)=>{
        const image=args.at(-1);
        if (image===art || !(image instanceof HTMLCanvasElement)) return;
        ink.uploads++;
        if (draws!==atStart) ink.afterDraw++;
      });
    }
    count(WebGL2RenderingContext.prototype,"texSubImage2D",(...args)=>{
      if (args.at(-1)!==art) return;
      copies++;
      pixels+=args.length===9 ? args[4]*args[5] : width*height;
    });
    count(WebGL2RenderingContext.prototype,"drawArrays",()=>draws++);
  } else {
    count(GPUQueue.prototype,"copyExternalImageToTexture",({source},dest,size)=>{
      if (source!==art) return;
      copies++;
      pixels+=size.width*size.height;
    });
    count(GPURenderPassEncoder.prototype,"draw",()=>draws++);
  }
  const frames=new Map();
  let now=performance.now()+1000,id=0;
  Object.defineProperty(performance,"now",{value:()=>now});
  const timeline=document.timeline;
  Object.defineProperty(timeline,"currentTime",{get:()=>now});
  window.requestAnimationFrame=cb=>{frames.set(++id,cb);return id;};
  window.cancelAnimationFrame=n=>frames.delete(n);
  const merged=document.createElement("canvas");
  merged.width=width;merged.height=height;
  const ctx=merged.getContext("2d",{willReadFrequently:true});
  const tab=document.querySelector("#guide"),rect=tab.getBoundingClientRect();
  function contact(type) {
    const e=new PointerEvent(type,{pointerId:1,pointerType:"touch",isPrimary:true,bubbles:true,button:0,
      buttons:+(type==="pointerdown"),clientX:rect.x+rect.width/2,clientY:rect.y+rect.height/2});
    Object.defineProperty(e,"timeStamp",{value:now});
    tab.dispatchEvent(e);
  }
  // Use the same 20 pt strip and two six-row windows as the iPad
  // display comparison. Average each 2×2 block before differencing.
  const hashes=[],rim=[];
  function inspectRim(data,ms) {
    const left=Math.round(rect.x+rect.width/2)-10, middle=Math.round(rect.y+rect.height/2);
    if (Math.abs(left-295)>1 || middle!==54) throw Error("Guide moved outside the reference crop");
    function row(y) {
      let sum=0;
      for (let dy=0;dy<2;dy++) for (let dx=0;dx<40;dx++) {
        const i=4*((y*2+dy)*width+left*2+dx);
        sum+=.299*data[i]+.587*data[i+1]+.114*data[i+2];
      }
      return sum/80;
    }
    for (const offset of [-20,14]) {
      const samples=Array.from({length:6},(_,i)=>row(middle+offset+i));
      const jump=Math.max(...samples.slice(1).map((v,i)=>Math.abs(v-samples[i])));
      rim.push({ms,edge:offset<0?"top":"bottom",jump:+jump.toFixed(2)});
    }
  }
  function tick(dt,heldMs) {
    const before=atStart=draws;
    now+=dt;
    if (document.timeline!==timeline || timeline.currentTime!==now) throw Error("Lost Coastline timeline");
    for (const key of [...frames.keys()]) {
      const cb=frames.get(key);
      frames.delete(key);
      cb?.(now);
    }
    if (draws===before || canvas.hidden || (gl && (gl.isContextLost() || gl.getError()!==gl.NO_ERROR)))
      throw Error("Missing live glass at frame "+hashes.length);
    ctx.drawImage(art,0,0);
    ctx.drawImage(canvas,0,0);
    const data=ctx.getImageData(0,0,width,height).data;
    if (heldMs && innerWidth===820) inspectRim(data,heldMs);
    hashes.push(crypto.subtle.digest("SHA-256",data).then(buf=>
      Array.from(new Uint8Array(buf),n=>n.toString(16).padStart(2,"0")).join("")));
  }
  contact("pointerdown");
  for (const t of [16,16,32]) tick(t);
  tick(80,144);
  tick(420,564);
  contact("pointercancel");
  for (const t of [16,32,80,600]) tick(t);
  function click(selector) {
    const e=new MouseEvent("click",{bubbles:true});
    Object.defineProperty(e,"timeStamp",{value:now});
    document.querySelector(selector).dispatchEvent(e);
    const stage=document.querySelector(".bar").dataset.glTabSearch;
    if ((stage==="tabs")!==(selector==="[data-gl-search-back]")) throw Error("Missed Search reversal");
  }
  click('[aria-label="Search"]');
  for (const t of [16,32,64]) tick(t);
  click("[data-gl-search-back]");
  for (const t of [16,32,64]) tick(t);
  click('[aria-label="Search"]');
  for (const t of [16,32,64,120,480]) tick(t);
  if (document.querySelector(".bar").dataset.glTabSearch==="tabs") throw Error("Search never opened");
  click("[data-gl-search-back]");
  for (const t of [16,32,64,120,480]) tick(t);
  if (document.querySelector(".bar").dataset.glTabSearch!=="tabs") throw Error("Search did not close");
  return Promise.all(hashes).then(hashes=>({hashes,device,copies,pixels,draws,width,height,rim,ink}));
}

const [path,option]=process.argv.slice(2);
assert(path && (!option || option==="--apple-gpu"),"Use measure-coast.mjs PACKAGE [--apple-gpu]");
const folder=resolve(path);
const adapter=option==="--apple-gpu" ? "hardware" : "software";
const browser=await launch(adapter);
try {
  const example=await readFile(join(folder,"explore.mjs"),"utf8");
  assert(example.includes("overlay:true"));
  const report={chromium:browser.version(),module:example.match(/glassloom-[\da-f]{16}/)[0],runs:[]};
  for (const webgl of [false,true]) for (const [width,height,colorScheme] of [
    [820,1180,"light"],[390,844,"light"],[820,1180,"dark"],[390,844,"dark"]
  ]) {
    const runs=[];
    const backend=webgl ? "WebGL 2" : "WebGPU";
    for (const overlay of [false,true]) {
      const page=await browser.newPage({viewport:{width,height},colorScheme,deviceScaleFactor:2,hasTouch:true,isMobile:true});
      await page.route("http://localhost/**",route=>{
        const path=new URL(route.request().url()).pathname;
        if (path==="/explore.mjs") return route.fulfill({contentType:"text/javascript",
          body:overlay ? example : example.replace("overlay:true","overlay:false")});
        return route.fulfill({path:join(folder,path)});
      });
      if (webgl) await page.addInitScript(()=>Object.defineProperty(navigator,"gpu",{value:null}));
      else await installAdapterProbe(page,adapter);
      await page.goto("http://localhost/explore.html");
      await page.waitForSelector('#coast[data-renderer="'+backend+'"]');
      await page.evaluate(async()=>{for (let i=0;i<5;i++) await new Promise(requestAnimationFrame);});
      const info=webgl ? undefined : await verifyAdapter(page,adapter);
      if (overlay && width===820) {
        const [flat,left,right,again]=await page.evaluate(checkEnds,report.module);
        // At 7 pt in from the rim the exposed ray reaches the dark
        // stripe. The supported end, top lip and center stay bright.
        assert.equal(flat[0],backend);
        assert(flat.slice(1).every(value=>value>175));
        assert(left[1]<65 && right[2]<65);
        assert.deepEqual(left,[backend,right[2],...flat.slice(2)]);
        assert.deepEqual(right,[backend,flat[1],left[1],...flat.slice(3)]);
        assert.deepEqual(again,flat);
        console.error(backend,colorScheme,"supported and exposed ends",flat[1],left[1]);
      }
      const r=await page.evaluate(sample,webgl);
      if (webgl && adapter==="hardware") assert.match(r.device,/Metal Renderer: Apple M\d/);
      runs.push({...r,device:info ?? r.device});
      assert.deepEqual(await page.pageErrors(),[]);
      await page.close();
    }
    const [{hashes,...full},{hashes:images,...overlay}]=runs;
    console.error(backend,width,colorScheme,full.pixels,overlay.pixels,images.filter((h,i)=>h===hashes[i]).length,"identical");
    assert(new Set(hashes).size>=10);
    assert.deepEqual(images,hashes);
    assert.equal(full.rim.length,width===820 ? 4 : 0);
    for (const {ms,edge,jump} of full.rim) {
      assert(jump<=32,`${backend} ${colorScheme} ${ms} ms ${edge} inner rim jumped ${jump}/255`);
    }
    assert(overlay.pixels>0 && overlay.pixels<full.pixels/2);
    // Bound transfers in units of one backing image across all 25 poses.
    // The phone also moves the entire lower rail away to reveal Search.
    assert(overlay.copies<=(width===820 ? 11 : 25),"Extra backdrop copies during motion");
    const limit=width===820 ? .24 : 1.16;
    assert(overlay.pixels<=limit*overlay.width*overlay.height,
      backend+" "+width+" "+colorScheme+" reuploaded "+overlay.pixels+" backdrop pixels");
    if (webgl) assert.equal(overlay.ink.afterDraw,0,"Uploaded artwork after drawing began");
    const digest=createHash("sha256").update(hashes.join("")).digest("hex");
    report.runs.push({backend,width,height,colorScheme,frames:hashes.length,digest,full,overlay});
  }
  console.log(JSON.stringify(report,null,2));
} finally {await browser.close();}
