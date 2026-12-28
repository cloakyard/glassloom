// Measure JS commands separately from GPU timing. Both modules draw on
// independent canvases. Read a frame before allowing the next presentation.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readdir} from "node:fs/promises";
import {basename,join} from "node:path";
import {release} from "node:os";
import {chromium} from "playwright";

const args = process.argv.slice(2);
const apple = args.at(-1) === "--apple-gpu";
if (apple) args.pop();
const fresh = args.length===1;
assert(fresh || args.length===2,
  "Usage: node site/scripts/measure-render-state.mjs [BEFORE_MODULE_DIR] AFTER_MODULE_DIR [--apple-gpu]");
const [before,after=before] = args;
const files = new Map();
for (const [i,dir] of [before,after].entries()) {
  for (const file of await readdir(dir))
    if (/\.(mjs|wgsl)$/.test(file)) files.set("/"+i+"/"+file,join(dir,file));
}
const os = process.platform === "darwin" ? "macOS "+execFileSync("sw_vers",["-productVersion"],{encoding:"utf8"}).trim()
  : process.platform+" "+release();
const browser = await chromium.launch({args:apple ? ["--enable-gpu"] :
  ["--use-angle=swiftshader","--enable-unsafe-swiftshader","--enable-unsafe-webgpu","--enable-features=Vulkan","--use-vulkan=swiftshader"]});
try {
  const report = {os,chromium:browser.version(),fresh,builds:[basename(before),basename(after)],results:[]};
  for (const webgl of [false,true]) {
    const page = await browser.newPage();
    await page.route("**/*",route=>{
      const {pathname} = new URL(route.request().url());
      if (pathname === "/") return route.fulfill({contentType:"text/html",body:"<body></body>"});
      const path = files.get(pathname);
      return path ? route.fulfill({path,contentType:path.endsWith(".mjs") ? "text/javascript" : "text/plain"}) : route.abort();
    });
    await page.goto("http://localhost/");
    const result = await page.evaluate(study,{webgl,fresh});
    if (apple) {
      if (webgl) assert.match(result.renderer,/ANGLE Metal Renderer: Apple M\d/);
      else assert(result.renderer.vendor==="apple" && result.renderer.isFallbackAdapter===false);
    }
    report.results.push(result);
    await page.close();
  }
  console.log(JSON.stringify(report,null,2));
} finally { await browser.close(); }

async function study({webgl,fresh}) {
  const failures = [], rows = [];
  let work, drawn, renderer;
  function track(proto,name,record) {
    const call = proto[name];
    proto[name] = function(...args) {
      if (work) record(...args);
      return call.apply(this,args);
    };
  }
  const pass = webgl ? WebGL2RenderingContext.prototype : GPURenderPassEncoder.prototype;
  track(pass,webgl ? "drawArrays" : "draw",()=>{ drawn = true; work.draws++; });
  track(pass,webgl ? "useProgram" : "setPipeline",()=>work.pipelines++);
  track(webgl ? pass : GPUQueue.prototype,webgl ? "bufferSubData" : "writeBuffer",(_buffer,_offset,data,_first,n)=>{
    work.uniformBytes += (n ?? data.length)*data.BYTES_PER_ELEMENT;
    if (webgl && drawn) work.lateWrites++;
  });
  if (webgl) track(pass,"enable",mode=>{ if (mode===pass.BLEND) work.blendRuns++; });
  else track(GPUDevice.prototype,"createBindGroup",()=>work.groups++);

  async function open(index,overlay) {
    const {loadShader} = await import("/"+index+"/shader.mjs");
    const canvas = document.createElement("canvas");
    const result = webgl
      ? await (await import("/"+index+"/webgl.mjs")).openWebGLRenderer(canvas,loadShader,undefined,overlay)
      : await (await import("/"+index+"/glass.mjs")).openGlassRenderer(canvas,loadShader,e=>failures.push(e.message),undefined,undefined,overlay);
    if (!result.renderer) throw result.error ?? Error(result.reason);
    const context = canvas.getContext(webgl ? "webgl2" : "webgpu");
    const {vendor,architecture,isFallbackAdapter} = result.renderer.adapter ?? {};
    const adapter = webgl ? context.getParameter(context.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL)
      : {vendor,architecture,isFallbackAdapter};
    if (renderer && JSON.stringify(renderer)!==JSON.stringify(adapter)) throw Error("Changed adapter");
    renderer = adapter;
    return {context,glass:result.renderer};
  }
  function image(w,h,start,end) {
    const source = document.createElement("canvas");
    source.width = w;
    source.height = h;
    const ctx = source.getContext("2d"), gradient = ctx.createLinearGradient(0,0,w,h);
    gradient.addColorStop(0,start);
    gradient.addColorStop(1,end);
    ctx.fillStyle = gradient;
    ctx.fillRect(0,0,w,h);
    return source;
  }
  const width = 512, height = 232, bytesPerRow = width*4;
  const source = image(width,height,"#423688","#fbe283");
  const symbols = [image(34,18,"#2dc2ab9a","#fff6"), image(13,13,"#222b","#ddd4")];
  async function read(context) {
    if (webgl) {
      const pixels = new Uint8Array(bytesPerRow*height);
      context.readPixels(0,0,width,height,context.RGBA,context.UNSIGNED_BYTE,pixels);
      if (context.getError() || context.isContextLost()) throw Error("Invalid WebGL readback");
      return pixels;
    }
    const {device} = context.getConfiguration();
    const buffer = device.createBuffer({size:bytesPerRow*height,usage:GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ});
    try {
      const encoder = device.createCommandEncoder();
      encoder.copyTextureToBuffer({texture:context.getCurrentTexture()},{buffer,bytesPerRow},{width,height});
      device.queue.submit([encoder.finish()]);
      await buffer.mapAsync(GPUMapMode.READ);
      return new Uint8Array(buffer.getMappedRange()).slice();
    } finally { buffer.destroy(); }
  }
  for (const overlay of [false,true]) {
    const pair = [await open(0,overlay),await open(1,overlay)];
    for (const scene of ["switches","lenses","rails","mixed"]) {
      const counts = pair.map(()=>({draws:0,pipelines:0,uniformBytes:0,...(webgl ? {lateWrites:0,blendRuns:0} : {groups:0})}));
      for (let n=0;n<12;n++) {
        const lenses = Array.from({length:24},(_,i)=>({x:10+(i%8)*64+n,y:14+Math.floor(i/8)*80,
          width:34,height:18,radius:9,strength:0}));
        const rails = lenses.map((lens,i)=>({...lens,foregroundOnly:true,foreground:symbols[i%2],foregroundKey:0}));
        // Switches fit one pass. The deeper sample reach of ordinary
        // lenses makes neighboring cells depend on earlier writes.
        let layers = scene==="switches" ? lenses.map(lens=>({...lens,role:"switch"}))
          : scene==="lenses" ? lenses : rails;
        if (scene==="mixed") {
          // Reuse an ink slot as glass with the exact same geometry.
          // Alternate direct and offscreen targets, then reuse a lower stack.
          const panel = {...rails[0],foregroundOnly:n===0,x:10,width:330,height:46,radius:23,strength:.5};
          if (n===3 || n===4) panel.group = {members:4};
          layers = [panel,...rails.slice(1,5),...lenses.slice(6,12)];
          if (n>=5) {
            layers = [panel,...rails.slice(1,5).map(layer=>({...layer,x:layer.x-n})),
              {...lenses[1],strength:.5},{...lenses[3],strength:.5}];
          }
          if (!overlay && n>=10) layers = [];
        }
        const output = [];
        for (const [index,{context,glass}] of pair.entries()) {
          // With only one build, compare every cached frame to a complete
          // redraw and keep the absolute command budgets on the cached run.
          if (fresh && !index) glass.releaseFrames();
          work = counts[index];
          drawn = false;
          glass.draw(source,layers,1);
          work = undefined;
          output.push(await read(context));
        }
        if (failures.length) throw Error(failures.join(", "));
        const mismatch = output[0].findIndex((v,i)=>v!==output[1][i]);
        if (mismatch>=0 || !output[0].some(Boolean)) throw Error(scene+" frame "+n+" byte "+mismatch+" overlay="+overlay);
      }
      const [before,after] = counts;
      if (after.draws>before.draws || after.uniformBytes>before.uniformBytes || after.lateWrites ||
          (scene==="rails" && (webgl ? after.blendRuns!==12 :
            after.groups!==24 || after.pipelines!==12 || after.uniformBytes!==24*(16+11*4))) ||
          (scene==="switches" && !webgl && after.pipelines!==12) ||
          (!fresh && (before.draws!==after.draws ||
            ((scene==="rails" || (scene==="lenses" && !webgl)) && after.pipelines>=before.pipelines))))
        throw Error(JSON.stringify({scene,counts}));
      rows.push({overlay,scene,equalFrames:12,before,after});
      for (const {glass} of pair) glass.releaseFrames();
    }
    for (const {glass} of pair) glass.destroy();
  }
  return {backend:webgl ? "WebGL 2" : "WebGPU",renderer,rows};
}
