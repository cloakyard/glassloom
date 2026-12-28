// Run with a directory made by ports/web/build.mjs. Keep one label read
// pending while sliding real glass buttons over contrasting artwork.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFile, readdir} from "node:fs/promises";
import {join} from "node:path";
import {chromium, webkit} from "playwright";
import sharp from "sharp";

const [folder,capturePath] = process.argv.slice(2);
assert(folder, "Usage: node site/scripts/measure-adaptive-motion.mjs <build> [first-frame.png] [--baseline]");
const baseline = process.argv.includes("--baseline");
const versions = (await readdir(folder)).filter(n=>/^glassloom-[a-f0-9]{16}$/.test(n));
assert.equal(versions.length,1);
const [version] = versions, files = new Map();
for (const file of await readdir(join(folder,version))) files.set("/"+file,await readFile(join(folder,version,file)));
files.set("/photo.png",await readFile(new URL("../../reference/groups/coffee.png", import.meta.url)));
const html = `<!doctype html><link rel="stylesheet" href="/layout.css">
<style>
body {margin:0;background:black;font:600 17px/21px system-ui}
canvas,main {position:absolute;inset:0;width:100%;height:100%}
main {display:flex;justify-content:space-around;align-items:center}
button.gl-button > span {width:160px;height:48px}
.bare i {opacity:0}
.mask canvas {opacity:0}
.mask button.gl-button > span,.mask i {background:none!important;box-shadow:none!important;color:white!important}
.negative {background:white}
.negative i {color:black!important}
i {font-style:normal}
</style><body><canvas></canvas><canvas hidden></canvas><main></main>`;

async function mount({backend,keyed}) {
  const {mountSurface,mountGlassButton,setAdaptiveMaterial,loadShader} = await import("/index.mjs");
  const [art,canvas] = document.querySelectorAll("canvas");
  const photo = new Image();
  photo.src = "/photo.png";
  await photo.decode();
  let x = 72, moving = false, blocked = false, resume, frames = 0, reads = 0, probes = 0, paints = 0;
  let surface, state, device, clicks = 0;
  const buttons = [0,.5,1].map(strength=>{
    const node = document.querySelector("main").appendChild(document.createElement("button"));
    node.innerHTML = '<span><span class="gl-legible"><i>Glass</i></span></span>';
    node.onclick = ()=>clicks++;
    const button = mountGlassButton(node,{invalidate:()=>surface.invalidateLayout()});
    const original = button.layer.material;
    button.layer.material = (...args)=>({...original(...args),strength});
    return button;
  });
  const labels = [...document.querySelectorAll(".gl-legible")];
  const gl = backend==="WebGL 2";
  const reader = gl ? WebGL2RenderingContext.prototype : GPUBuffer.prototype;
  const method = gl ? "clientWaitSync" : "mapAsync";
  const read = reader[method];
  reader[method] = function(...args) {
    if (gl && blocked) {
      if (args[2]!==0) throw Error("Blocking WebGL wait");
      return this.TIMEOUT_EXPIRED;
    }
    const ready = read.apply(this,args);
    if (gl) {
      if (ready!==this.TIMEOUT_EXPIRED) reads++;
      return ready;
    }
    if (args[0]!==GPUMapMode.READ) return ready;
    return (blocked ? Promise.all([ready,new Promise(done=>resume=done)]) : ready).then(()=>{ reads++; });
  };
  if (!gl) {
    const request = GPUAdapter.prototype.requestDevice;
    GPUAdapter.prototype.requestDevice = function(...args) {
      device = this.info.vendor;
      return request.apply(this,args);
    };
  }
  const sample = CanvasRenderingContext2D.prototype.getImageData;
  CanvasRenderingContext2D.prototype.getImageData = function(...args) {
    probes++;
    return sample.apply(this,args);
  };
  function paintBackdrop(el) {
    paints++;
    const c = el.getContext("2d");
    c.setTransform(2,0,0,2,0,0);
    for (let start = 0; start<576; start+=192) {
      const bound = 96+x;
      c.drawImage(photo,start,0,192,96);
      c.fillStyle = moving ? "#000e" : "black";
      c.fillRect(start,0,bound,96);
      c.fillStyle = moving ? "#fffe" : "white";
      c.fillRect(start+bound,0,192-bound,96);
    }
  }
  const tick = () => new Promise(requestAnimationFrame);
  async function wait(predicate) {
    const end = performance.now()+10000;
    while (!predicate()) {
      if (state?.reason || performance.now()>end) throw Error(JSON.stringify({state,x,frames,reads}));
      await tick();
    }
  }
  setAdaptiveMaterial(true);
  surface = mountSurface({art,canvas,layers:buttons.map(b=>b.layer),shader:loadShader,webgpu:!gl,webgl:gl,
    backdropKey:keyed ? ()=>x : undefined,paintBackdrop,adaptiveForeground:labels,foregroundTimeoutMs:30000,
    onState:s=>{state=s; if(s.backend)frames++;}});
  await wait(()=>reads && labels.every(l=>l.style.color==="white"));
  if (state.backend!==backend) throw Error(state.mode);
  if (gl) {
    const context = canvas.getContext("webgl2");
    device = context.getParameter(context.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL);
  }
  function describe(label) {
    const {x,y,width,height} = label.getBoundingClientRect();
    return [x,y,width,height];
  }
  const layout = labels.map(describe);
  function colors() {
    return labels.map(l=>[l.parentElement.dataset.glTone,l.style.color,l.dataset.glContrastBacking ?? null]);
  }
  paints = probes = 0;
  window.slide = async offset=>{
    const prior = frames;
    blocked = moving = true;
    x=offset;surface.invalidate();
    await wait(()=>frames>prior);
    return {layout:labels.map(describe),colors:colors()};
  };
  window.finish = async ()=>{
    const heldReads = reads;
    blocked = false;
    resume?.();
    await wait(()=>reads>=heldReads+2 && labels.every(l=>l.style.color==="black" && !l.dataset.glContrastBacking));
    const idle = reads;
    for(let i=0;i<5;i++) await tick();
    return {heldReads,needed:reads-heldReads,extra:reads-idle,probes,paints};
  };
  // Repeat the direction changes at normal speed. Check DOM state at
  // submission. Screenshots here would change the cadence of GPU reads.
  window.cadence = async offsets=>{
    const events = [];
    for (const offset of offsets) {
      const prior = frames;
      x=offset; surface.invalidate();
      await tick();
      if (frames===prior) throw Error("No draw during motion");
      events.push(colors());
    }
    return events;
  };
  window.teardown = ()=>{
    surface.destroy();
    buttons.forEach(b=>b.destroy());
    if (labels.some(l=>l.style.color || l.dataset.glContrastBacking || l.parentElement.dataset.glTone))
      throw Error("Leaked foreground or tone after destroy");
    return clicks;
  };
  return {layout,device};
}

const luminance = pixel=>pixel.reduce((y,v,i)=>y+[.2126,.7152,.0722][i]*
  (v<=10 ? v/3294.6 : ((v/255+.055)/1.055)**2.4),0);
const results = [];
for (const engine of [chromium,webkit]) {
  const browser = await engine.launch({headless:false});
  try {
    for (const backend of ["WebGPU","WebGL 2"]) for (const keyed of [true,false]) {
      const page = await browser.newPage({viewport:{width:576,height:96},deviceScaleFactor:2,colorScheme:keyed?"light":"dark"});
      const errors = [];
      page.on("pageerror",e=>errors.push(e.message));
      await page.route("**/*",route=>{
        const path = new URL(route.request().url()).pathname;
        if (path==="/") return route.fulfill({contentType:"text/html",body:html});
        if (!files.has(path)) return route.abort();
        const type = path.endsWith(".mjs")?"text/javascript":path.endsWith(".css")?"text/css":path.endsWith(".png")?"image/png":"text/plain";
        return route.fulfill({body:files.get(path),contentType:type});
      });
      await page.goto("http://127.0.0.1/");
      const {layout,device} = await page.evaluate(mount,{backend,keyed});
      assert.match(device,/apple/i);
      async function capture(style,path) {
        await page.evaluate(v=>document.body.className=v,style);
        const pixels = await sharp(await page.screenshot({path})).removeAlpha().raw().toBuffer();
        assert.equal(pixels.length,576*96*12);
        return pixels;
      }
      const mask = await capture("mask"), negative = await capture("mask negative");
      await page.evaluate(()=>document.body.className="");
      const observations = [];
      for (const x of [0,16,40,64,-12,-64]) {
        const step = await page.evaluate(x=>slide(x),x);
        assert.deepEqual(step.layout,layout);
        const first = capturePath?.endsWith(".png") && !results.length && x===0;
        const text = await capture("",first ? capturePath : undefined), under = await capture("bare");
        await page.evaluate(()=>document.body.className="");
        const counts = step.colors.map(([tone,ink,backing],i)=>{
          let minimum = 21, failed = 0, samples = 0;
          for (let row=24;row<72;row+=.5) for(let col=48;col<144;col+=.5) {
            const j = ((2*row)*1152+2*(i*192+col))*3;
            if (mask[j]!==255 || mask[j+1]!==255 || mask[j+2]!==255) continue;
            if (negative[j] || negative[j+1] || negative[j+2]) continue;
            const a = luminance(text.subarray(j,j+3)), b = luminance(under.subarray(j,j+3));
            const ratio = (Math.max(a,b)+.05)/(Math.min(a,b)+.05);
            samples++;
            minimum=Math.min(minimum,ratio);
            if (ratio<4.5) failed++;
          }
          assert(samples>400);
          return {tone,ink,backing,samples,failed,minimum:+minimum.toFixed(3)};
        });
        observations.push({x,counts});
      }
      const stats = await page.evaluate(()=>finish());
      const offsets = [64,40,16,0,-12,-64,0,40,-64,64,-64,16,0,40,-64];
      const trace = await page.evaluate(seq=>cadence(seq),offsets);
      stats.moves = trace.length;
      stats.misses = trace.filter((colors,i)=>{
        // On Clear, a split through the word needs a backing. When the edge
        // passes the label each sample can read as bare white or black.
        const [tone,ink,face] = colors[0];
        if (Math.abs(offsets[i])<20) return !face || (ink==="white")!==(face==="dark");
        return (ink==="white")!==(offsets[i]>0) || !!face || (tone==="dark")!==(offsets[i]>0);
      }).length;
      if (!baseline) assert.equal(stats.misses,0,JSON.stringify({backend,keyed,trace}));
      await page.mouse.click(96,48);
      stats.clicks = await page.evaluate(()=>teardown());
      assert.equal(stats.clicks,1);
      assert.equal(stats.extra,0);
      assert.equal(stats.probes,stats.paints);
      assert.deepEqual(errors,[]);
      const failed = observations.flatMap(s=>s.counts).filter(c=>c.failed).length;
      if (!baseline) assert.equal(failed,0,JSON.stringify({backend,keyed,observations}));
      results.push({engine:engine.name(),version:browser.version(),backend,keyed,device,stats,observations});
      await page.close();
    }
  } finally { await browser.close(); }
}
const counts = results.flatMap(r=>r.observations.flatMap(s=>s.counts));
console.log(JSON.stringify({os:execFileSync("sw_vers",["-productVersion"],{encoding:"utf8"}).trim(),version,
  samples:counts.reduce((n,c)=>n+c.samples,0),failed:counts.reduce((n,c)=>n+c.failed,0),
  labels:counts.length,below:counts.filter(c=>c.failed).length,results},null,2));
