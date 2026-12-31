// Compare the adaptive copy tile with the 128 px recovery path. Reading
// whole drawing buffers is for correctness only, never for timing.
import assert from "node:assert/strict";
import {basename,join} from "node:path";
import {readdir} from "node:fs/promises";
import {chromium,webkit} from "playwright";

const dir = process.argv[2];
assert(dir, "Usage: node site/scripts/test-webgl-tiles.mjs <glassloom-hex-dir> [--apple]");
const apple = process.argv.includes("--apple");
const files = new Map((await readdir(dir)).filter(file=>/\.(mjs|wgsl)$/.test(file))
  .map(file=>["/"+file,join(dir,file)]));
for (const engine of apple ? [chromium,webkit] : [chromium]) {
  const browser = await engine.launch({args:apple ? (engine===chromium ? ["--enable-gpu"] : [])
    : ["--use-angle=swiftshader","--enable-unsafe-swiftshader"]});
  try {
    const page = await browser.newPage();
    await page.route("**/*",route=>{
      const path = new URL(route.request().url()).pathname;
      if (path==="/") return route.fulfill({contentType:"text/html",body:"<body></body>"});
      if (!files.has(path)) return route.abort();
      return route.fulfill({path:files.get(path),contentType:path.endsWith(".mjs") ? "text/javascript" : "text/plain"});
    });
    await page.goto("http://localhost/");
    const {rows,renderer} = await page.evaluate(compare);
    if (apple) assert.match(renderer,engine===webkit ? /^Apple GPU$/ : /ANGLE Metal Renderer: Apple M\d/);
    console.log(JSON.stringify({build:basename(dir),engine:engine.name(),version:browser.version(),renderer,rows}));
  } finally {
    await browser.close();
  }
}

async function compare() {
  const {openWebGLRenderer} = await import("/webgl.mjs");
  const {loadShader} = await import("/shader.mjs");
  const rows = [], devices = new Set();
  function check(ok,why) { if (!ok) throw Error(why); }
  // A live foreground can become unavailable after the lens sets its
  // scissor. The next owner must replace even pixels outside that lens.
  async function retryArtwork() {
    const canvas=document.createElement("canvas");
    const gl=canvas.getContext("webgl2",{alpha:false,antialias:false,depth:false,stencil:false});
    const open=async()=> (await openWebGLRenderer(canvas,loadShader,undefined,false,gl)).renderer;
    const lens={x:50,y:50,width:70,height:45,radius:10,strength:.5};
    const first=await open();
    ctx.fillStyle="red";
    ctx.fillRect(0,0,art.width,art.height);
    first.draw(art,[lens]);
    const fault=new Error("Artwork revoked");
    gl.texImage2D=()=>{throw fault;};
    try {
      first.draw(art,[{...lens,foreground:art}]);
      throw Error("Missing foreground upload");
    } catch (error) { if (error!==fault) throw error; }
    finally { delete gl.texImage2D; first.destroy(); }
    const next=await open();
    ctx.fillStyle="blue";
    ctx.fillRect(0,0,art.width,art.height);
    next.draw(art,[lens]);
    const pixel=new Uint8Array(4);
    gl.readPixels(3,3,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel);
    next.destroy();
    check(pixel[2]===255 && pixel[0]===0,"Stale first frame after rejected artwork");
  }
  async function open(alpha,lowMemory) {
    const canvas = document.createElement("canvas");
    const gl = canvas.getContext("webgl2",{alpha,antialias:false,depth:false,stencil:false});
    const ext = gl.getExtension("WEBGL_debug_renderer_info");
    devices.add(ext && gl.getParameter(ext.UNMASKED_RENDERER_WEBGL));
    const {renderer,error} = await openWebGLRenderer(canvas,loadShader,undefined,false,gl,false,{lowMemory});
    if (!renderer) throw error ?? Error("WebGL renderer unavailable");
    const tiles = new Map();
    let calls, bound;
    function watch(name,record) {
      const orig = gl[name];
      gl[name] = function(...args) {
        record(...args);
        return orig.apply(this,args);
      };
    }
    watch("bindTexture",(_,texture)=>{ bound=texture; });
    watch("texStorage2D",(_,levels,format,w,h)=>{
      if (levels===1 && w===h && [128,256,512].includes(w)) {
        check(format===(alpha ? gl.RGBA8 : gl.RGB8),"Unexpected copy format");
        tiles.set(bound,w);
        calls.allocations++;
        check(tiles.size===1,"Old tile retained on growth");
      }
    });
    watch("deleteTexture",t=>tiles.delete(t));
    watch("copyTexSubImage2D",(_,level,u,v,x,y,w,h)=>{
      const side = tiles.get(bound);
      check(!level && !u && v===side-h && w<=side && h<=side,"Invalid partial tile origin");
      calls.copies++;
      calls.pixels+=w*h;
    });
    watch("drawArrays",()=>calls.draws++);
    return {
      run(source,stack,key) {
        calls={copies:0,pixels:0,draws:0,allocations:0};
        renderer.draw(source,stack,key);
        const {width,height} = source;
        const bytes = new Uint32Array(width*height);
        gl.readPixels(0,0,width,height,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array(bytes.buffer));
        check(!gl.isContextLost() && gl.getError()===gl.NO_ERROR,"GL failure");
        return {bytes,...calls,side:[...tiles.values()][0] ?? 0};
      },
      release() { renderer.releaseFrames(); check(!tiles.size,"Tile retained on suspension"); },
      close() { renderer.destroy(); check(!tiles.size,"Tile retained on disposal"); },
    };
  }
  const art=document.createElement("canvas"), ctx=art.getContext("2d");
  await retryArtwork();
  for (const alpha of [false,true]) {
    const pair = [await open(alpha,true),await open(alpha,false)];
    // Odd dimensions, partial tiles on both axes, back-to-back growth in
    // the same viewport, a smaller viewport and a fresh frame after reset.
    for (const [w,h,side] of [[1025,2051,512],[793,673,256],[259,131,128]]) {
      art.width=w;
      art.height=h;
      const fill=ctx.createLinearGradient(0,0,w,h);
      fill.addColorStop(0,"#213e59");
      fill.addColorStop(1,"#f6b44f");
      ctx.fillStyle=fill;
      ctx.fillRect(0,0,w,h);
      ctx.fillStyle="#fc1509";
      for (let y=0;y<h;y+=19) ctx.fillRect(y%7,y,w,3);
      const key = {};
      for (const phase of ["tiny","strip","wide","cached","resize","clipped","single","resume"]) {
        if (phase==="resume") pair.forEach(r=>r.release());
        if (phase==="resize") {
          art.width=w-1;
          ctx.fillStyle=fill;
          ctx.fillRect(0,0,w,h);
        }
        const small=phase==="tiny" || phase==="strip", clipped=phase==="clipped";
        const panel={x:0,y:0,width:phase==="tiny"?96:w,height:small?72:Math.min(h,533),radius:26,strength:0,
          clip:phase==="strip" ? {x:0,y:22,width:w,height:1} : clipped ? {x:11,y:7,width:w-17,height:h-12} : undefined};
        const top={x:phase==="cached"?20:8,y:14,width:w-31,height:Math.min(h-26,510),radius:36,strength:.5};
        const stack = phase==="single" ? [panel] : [panel,top];
        const [a,b] = pair.map(r=>r.run(art,stack,key));
        const diff = a.bytes.findIndex((value,i)=>value!==b.bytes[i]);
        check(diff<0,phase+" diverged at pixel "+diff);
        const active = phase!=="single";
        if (phase==="resize") check(!a.allocations && !b.allocations,"Allocated on a one pixel resize");
        check(a.side===(active?128:0) && b.side===(small?128:active?side:0),phase+" incorrect storage");
        check(a.pixels===b.pixels && a.draws-a.copies===b.draws-b.copies,"Changed work outside copy");
        if (!active || phase==="cached") check(!a.copies && !b.copies,"Rebuilt a retained snapshot");
        else check(b.copies>0 && (side===128 || small ? b.copies===a.copies : b.copies<a.copies),"Copy count");
        rows.push({alpha,w:art.width,h,phase,side:b.side,before:a.copies,after:b.copies,copied:a.pixels,matched:a.bytes.length});
      }
    }
    pair.forEach(r=>r.close());
  }
  check(devices.size===1,"Changed WebGL renderer");
  return {rows,renderer:[...devices][0]};
}
