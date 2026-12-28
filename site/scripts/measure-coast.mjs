// Compare the packaged Coastline composition with its full-frame control.
// Count backdrop transfers only. Read back before the browser presents.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {launch,installAdapterProbe,verifyAdapter} from "./inspect/adapter.mjs";

function sample(webgl) {
  const [art,canvas]=document.querySelectorAll("#coast > canvas");
  const {width,height}=art;
  if (width!==innerWidth*2 || height!==innerHeight*2) throw Error("Unexpected resolution");
  const gl=webgl && canvas.getContext("webgl2");
  const device=gl ? gl.getParameter(gl.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL) : null;
  let copies=0,pixels=0,draws=0;
  function count(proto,name,measure) {
    const call=proto[name];
    proto[name]=function(...args) {measure(...args);return call.apply(this,args);};
  }
  if (webgl) {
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
    const before=draws;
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
  return Promise.all(hashes).then(hashes=>({hashes,device,copies,pixels,draws,width,height,rim}));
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
    report.runs.push({backend,width,height,colorScheme,frames:hashes.length,full,overlay});
  }
  console.log(JSON.stringify(report,null,2));
} finally {await browser.close();}
