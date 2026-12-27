// Compare two built Web module directories, e.g. the glassloom-* children
// of two previews. Read back every frame for exactness. Do not time these
// synchronous probes as though they were ordinary browser input.
import {chromium} from "playwright";
import {basename,join} from "node:path";
import {readdir} from "node:fs/promises";
import {execFileSync} from "node:child_process";
import {release} from "node:os";

const builds = process.argv.slice(2);
if (builds.length !== 2) throw Error("Usage: node site/scripts/measure-rail-work.mjs BEFORE AFTER");
const files = new Map();
for (const [i,dir] of builds.entries()) {
  for (const file of await readdir(dir))
    if (/\.(mjs|wgsl)$/.test(file)) files.set("/"+i+"/"+file,join(dir,file));
}
const os = process.platform === "darwin" ? "macOS "+execFileSync("sw_vers",["-productVersion"],{encoding:"utf8"}).trim()
  : process.platform+" "+release();
const browser = await chromium.launch({args:["--use-angle=swiftshader","--enable-unsafe-swiftshader"]});
try {
  const page = await browser.newPage();
  await page.route("**/*",route=>{
    const {pathname} = new URL(route.request().url());
    if (pathname === "/") return route.fulfill({contentType:"text/html",body:"<body></body>"});
    const path = files.get(pathname);
    return path ? route.fulfill({path,contentType:path.endsWith(".mjs") ? "text/javascript" : "text/plain"}) : route.abort();
  });
  await page.goto("http://localhost/");
  const frames = 12;
  const rows = await page.evaluate(async frames=>{
    const proto = WebGL2RenderingContext.prototype;
    let work;
    for (const name of ["drawArrays","bindBufferRange","bufferData","copyTexSubImage2D","blitFramebuffer"]) {
      const call = proto[name];
      proto[name] = function(...args) {
        if (name === "drawArrays") work.draws++;
        else if (name === "bindBufferRange") work.binds++;
        else if (name === "bufferData") {
          work.allocations++;
          work.peak = Math.max(work.peak,args[1]);
        } else {
          work.copies++;
          if (name === "blitFramebuffer") {
            if (!this.getContextAttributes().alpha) throw Error("Unexpected opaque blit");
            work.pixels += Math.abs((args[2]-args[0])*(args[3]-args[1]));
          } else work.pixels += args[6]*args[7];
        }
        return call.apply(this,args);
      };
    }
    async function open(i,overlay) {
      const {openWebGLRenderer} = await import("/"+i+"/webgl.mjs");
      const {loadShader} = await import("/"+i+"/shader.mjs");
      const canvas = document.createElement("canvas");
      const {renderer,error,reason} = await openWebGLRenderer(canvas,loadShader,undefined,overlay);
      if (!renderer) throw error ?? Error(reason);
      return {renderer,gl:canvas.getContext("webgl2")};
    }
    function canvas(w,h,start,end) {
      const image = document.createElement("canvas");
      image.width = w;
      image.height = h;
      const ctx = image.getContext("2d"), fill = ctx.createLinearGradient(0,0,w,h);
      fill.addColorStop(0,start);
      fill.addColorStop(1,end);
      ctx.fillStyle = fill;
      ctx.fillRect(0,0,w,h);
      return image;
    }
    const w = 419, h = 157, source = canvas(w,h,"#244299","#ffe57a");
    const panel = {x:34,y:12,width:352,height:135,radius:40,strength:.5};
    const rows = [];
    for (const overlay of [false,true]) {
      const pair = [await open(0,overlay),await open(1,overlay)];
      for (const name of ["rail","panel","cached","switch","clipped","reordered"]) {
        const foreground = canvas(288,16,"#1177ccad","#e6275bb9");
        const totals = pair.map(()=>({draws:0,binds:0,allocations:0,peak:0,copies:0,pixels:0}));
        for (let i=0; i<frames; i++) {
          const live = name !== "cached" && name !== "reordered";
          if (live) foreground.getContext("2d").clearRect(i*20,0,12,16);
          const rail = {x:65,y:69,width:288,height:16,radius:8,foregroundOnly:true,foreground,foregroundKey:live ? i : 0};
          const thumb = {x:80+14*i,y:59,width:54,height:36,radius:18,strength:.5};
          let layers = [panel,rail,thumb];
          if (name === "rail") layers = [rail,thumb];
          if (name === "switch") layers = [{...rail,width:61,height:28},{...thumb,x:68+2*i,width:38,height:34}];
          if (name === "clipped") layers[0] = {...panel,clip:{x:27,y:25,width:110,height:120}};
          if (name === "reordered") {
            if (i===2 || i===3) layers = [rail,thumb];
            if (i===4) layers = [rail];
            if (i===5 || i===6) layers = [{...rail,foregroundOnly:false},thumb];
            if (i===7) layers = [panel,thumb];
            if (i>=8) layers.push({...thumb,x:thumb.x+21,strength:1});
          }
          const [before,after] = pair.map(({renderer,gl},index)=>{
            work = totals[index];
            renderer.draw(source,layers,1);
            const pixels = new Uint8Array(w*h*4);
            gl.readPixels(0,0,w,h,gl.RGBA,gl.UNSIGNED_BYTE,pixels);
            if (gl.getError() || gl.isContextLost()) throw Error("Invalid rail readback");
            return pixels;
          });
          if (before.some((v,j)=>v!==after[j])) throw Error("Changed pixels in "+name+" frame "+i+", overlay="+overlay);
        }
        for (const {renderer} of pair) renderer.releaseFrames();
        rows.push([overlay ? "overlay" : "direct",name,...totals]);
      }
      for (const {renderer} of pair) renderer.destroy();
    }
    return rows;
  },frames);
  const report = {os,chromium:browser.version(),renderer:"WebGL 2 / SwiftShader",
    input:"Scripted rail revisions and thumb moves on a 419 × 157 canvas",builds:builds.map(dir=>basename(dir)),
    reproduce:"node site/scripts/measure-rail-work.mjs BEFORE_MODULE_DIR AFTER_MODULE_DIR",
    equalFrames:rows.length*frames,framesPerRow:frames,
    units:"Total draws, uniform range binds and buffer allocations, peak uniform bytes, GPU copies and copied pixels",
    limits:"Readback comparisons only. No hardware GPU, touch latency or frame rate measured.",
    columns:["path","scene","before","after"]};
  console.log(JSON.stringify(report,null,2).slice(0,-2)+',\n  "rows": [\n    '+rows.map(row=>JSON.stringify(row)).join(",\n    ")+"\n  ]\n}");
} finally { await browser.close(); }
