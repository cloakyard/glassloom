// Read pixels from a real browser compositor using only the packaged API.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,readdir,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {chromium,webkit} from "playwright";

const [folder,out,engine="chromium"] = process.argv.slice(2);
assert(folder && out,"Usage: node site/scripts/test-luminance.mjs glassloom-web output-directory [chromium|webkit] [--cadence | --history]");
const versions = (await readdir(folder)).filter(n=>/^glassloom-[a-f0-9]{16}$/.test(n));
assert.equal(versions.length,1);
const [version] = versions;
const files = new Map();
for (const n of await readdir(join(folder,version))) files.set("/"+n,await readFile(join(folder,version,n)));
files.set("/photo.png",await readFile(new URL("../../reference/groups/coffee.png",import.meta.url)));
await mkdir(out,{recursive:true});
const fields = ["000000","404040","808080","BFBFBF","FFFFFF","1264DE","FFD84D",
  "000000-FFFFFF","FFFFFF-000000","stripes","photo","photo-split","757575","767676","detail"];
const viewport = {width:384,height:fields.length*96};
const scale = 2;

async function mount({fields,backend,theme}) {
  const {mountSurface,shapeLayer,loadShader} = await import("/index.mjs");
  const photo = new Image();
  photo.src = "/photo.png";
  await photo.decode();
  const stage = document.querySelector("main");
  const [art,canvas] = document.querySelectorAll("canvas");
  const panels = [], labels = [], layers = [];
  for (const [row,field] of fields.entries()) for (const col of [0,1]) {
    const panel = stage.appendChild(document.createElement("div"));
    panel.style.cssText = "left:"+(col*192+16)+"px;top:"+(row*96+24)+"px;color:rgb(95,62,164)!important";
    panel.innerHTML = '<span class="gl-legible"><span>Glass</span></span>';
    panels.push(panel);
    labels.push(panel.firstChild);
    layers.push(shapeLayer(panel,()=>({strength:col*.5})));
  }
  let offset = 0, state, frames = 0, reads = 0, adapter;
  const webgl = backend==="WebGL 2";
  // Observe the actual transfer without changing the sampled bytes.
  if (webgl) {
    const proto = WebGL2RenderingContext.prototype, get = proto.getBufferSubData;
    proto.getBufferSubData = function(...args) {
      const result = get.apply(this,args);
      if (args[0]===this.PIXEL_PACK_BUFFER) reads++;
      return result;
    };
  } else {
    const request = GPUAdapter.prototype.requestDevice;
    GPUAdapter.prototype.requestDevice = function(...args) {
      const {vendor,architecture,isFallbackAdapter} = this.info;
      adapter = {vendor,architecture,isFallbackAdapter};
      return request.apply(this,args);
    };
    const map = GPUBuffer.prototype.mapAsync;
    GPUBuffer.prototype.mapAsync = function(...args) {
      const result = map.apply(this,args);
      if (args[0]===GPUMapMode.READ) result.then(()=>reads++,()=>{});
      return result;
    };
  }
  function paintBackdrop(el) {
    const c = el.getContext("2d");
    c.setTransform(el.width/384,0,0,el.height/innerHeight,0,0);
    for (const [row,name] of fields.entries()) for (const col of [0,1]) {
      const x = col*192, y = row*96;
      if (name.startsWith("photo")) {
        c.drawImage(photo,x,y,192,96);
        if (name==="photo-split") {
          c.fillStyle = "#000a"; c.fillRect(x,y,96,96);
          c.fillStyle = "#fffa"; c.fillRect(x+96,y,96,96);
        }
      } else if (name==="detail") {
        c.fillStyle = "#000"; c.fillRect(x,y,192,96);
        c.fillStyle = "#fff"; c.fillRect(x+101,y,3,96);
      } else if (name==="stripes") {
        for (let i=0;i<24;i++) {
          c.fillStyle = i%2 ? "#fff" : "#000";
          c.fillRect(x+8*i,y,8,96);
        }
      } else {
        const [left,right] = name.split("-");
        c.fillStyle = "#"+left;
        c.fillRect(x,y,192,96);
        if (right) {
          const boundary = 96+(name==="000000-FFFFFF" ? offset : 0);
          c.fillStyle = "#"+right;
          c.fillRect(x+boundary,y,192-boundary,96);
        }
      }
    }
  }
  const tick = () => new Promise(requestAnimationFrame);
  async function until(test) {
    const start = performance.now();
    while (!test()) {
      if (state?.reason || performance.now()-start>15000)
        throw Error(JSON.stringify({mode:state?.mode,frames,reads,offset}));
      await tick();
    }
    await tick();
  }
  const surface = mountSurface({art,canvas,layers,shader:loadShader,webgpu:!webgl,
    appearance:()=>theme,backdropKey:()=>offset,paintBackdrop,
    onState:s=>{state=s;if(s.backend) frames++;}});
  await until(()=>frames);
  if (state.backend!==backend) throw Error(state.mode);
  if (webgl) {
    const gl = canvas.getContext("webgl2");
    const info = gl.getExtension("WEBGL_debug_renderer_info");
    adapter = gl.getParameter(info.UNMASKED_RENDERER_WEBGL);
  }
  function box(el) {
    const {x,y,width,height} = el.getBoundingClientRect();
    return {x,y,width,height};
  }
  function snapshot(targets) {
    return targets.map((el,i)=>({field:fields[i>>1],material:i%2?"regular":"clear",
      box:box(el),label:box(labels[i]),ink:el.style.color,
      backing:el.getAttribute("data-gl-contrast-backing")}));
  }
  function original() {
    return panels.every((p,i)=>p.style.color==="rgb(95, 62, 164)" &&
      p.style.getPropertyPriority("color")==="important" && !labels[i].style.color &&
      ![p,labels[i]].some(el=>el.hasAttribute("data-gl-contrast-backing")));
  }
  window.mode = async name=>{
    const n=reads, f=frames;
    surface.setLayout({adaptiveForeground:name==="target"?true:name==="label"?labels:false});
    await until(()=>frames>f && (name==="off" ? original() : reads>n));
    return {reads:reads-n,cases:snapshot(name==="target"?panels:labels)};
  };
  const index = 2*fields.indexOf("000000-FFFFFF");
  const values = () => labels.slice(index,index+2).map(el=>[el.style.color,el.dataset.glContrastBacking??null]);
  window.move = async x=>{
    const n=reads;
    offset=x;surface.invalidate();
    await until(()=>reads>n);
    return {x,values:values()};
  };
  window.burst = async () => {
    // Rapid movement changes the backdrop before the previous read can finish.
    for (const x of [32,-24,0,-40,40]) {
      offset=x; surface.invalidate(); await tick();
    }
    await until(()=>labels.slice(index,index+2).every(el=>el.style.color==="white" && !el.dataset.glContrastBacking));
    const f=frames,n=reads;
    for (let i=0;i<8;i++) await tick();
    const idle = {frames:frames-f,reads:reads-n};
    const end = values();
    await window.move(0);
    return {idle,end};
  };
  // Observe the DOM at frame callbacks without slowing down reads with
  // screenshots. This does not measure the compositor or presentation time.
  window.cadence = async (period,positions,mode) => {
    // Repeat the same positions with and without a history of measurements.
    // For the warm replay, visit each key once and allow its read to finish.
    const cached = mode==="warm" || mode==="cold";
    surface.setLayout({foregroundHistory:cached});
    if (mode==="warm") {
      for (const x of new Set(positions)) if (x!==-40) await window.move(x);
    }
    await window.move(-40);
    const initialReads = reads;
    const log = [];
    for (const x of positions) {
      offset = x;
      const before = frames;
      surface.invalidate();
      for (let i=0; i<period; i++) {
        await tick();
        if (frames===before) throw Error("Missed scheduled draw");
        log.push({x,values:values()});
      }
    }
    let delay = 0;
    while (!values().every(([ink,face])=>ink==="white" && face===null)) {
      if (++delay>120) throw Error("No recovery after motion");
      await tick();
    }
    const idle = reads;
    for (let i=0;i<8;i++) await tick();
    const extra = reads-idle;
    const transfers = reads-initialReads;
    if (cached) surface.setLayout({foregroundHistory:false});
    await window.move(0);
    return {log,delay,extra,transfers};
  };
  window.teardown = ()=>{surface.destroy();return original();};
  return {adapter,width:art.width,height:art.height,reads,original:original()};
}

const sha = bytes=>createHash("sha256").update(bytes).digest("hex");
const html = `<!doctype html><link rel="stylesheet" href="/layout.css"><style>
body{margin:0;background:black}
canvas,main{position:fixed;inset:0;width:100%;height:100%}
main>div{position:absolute;width:160px;height:48px;border-radius:24px;display:grid;place-items:center;
 font:600 17px/21px system-ui;white-space:nowrap}
.glass main span,.under main span span,.mask canvas{opacity:0}
.mask main span{background:transparent!important;color:white!important;box-shadow:none!important}
.negative{background:white}
.negative main span{color:black!important}
</style><body><canvas></canvas><canvas></canvas><main></main>`;
const browser = await ({chromium,webkit})[engine].launch({headless:false});
try {
  let device;
  if (engine==="chromium") {
    const session = await browser.newBrowserCDPSession();
    const {gpu} = await session.send("SystemInfo.getInfo");
    assert.match(gpu.devices[0].deviceString,/ANGLE Metal Renderer: Apple M\d/);
    assert.equal(gpu.featureStatus.webgpu,"enabled");
    assert.equal(gpu.featureStatus.webgl,"enabled");
    device = gpu.devices[0];
  }
  const report = {version,engine,browser:browser.version(),device,scale,viewport,photo:sha(files.get("/photo.png")),runs:[]};
  for (const backend of ["WebGPU","WebGL 2"]) for (const theme of ["light","dark"]) {
    const page = await browser.newPage({viewport,deviceScaleFactor:scale,colorScheme:theme});
    await page.route("**/*",r=>{
      const path = new URL(r.request().url()).pathname;
      if (path==="/") return r.fulfill({contentType:"text/html",body:html});
      if (!files.has(path)) return r.abort();
      const contentType = path.endsWith(".mjs")?"text/javascript":path.endsWith(".css")?"text/css":
        path.endsWith(".png")?"image/png":"text/plain";
      return r.fulfill({body:files.get(path),contentType});
    });
    await page.goto("http://127.0.0.1/");
    const setup = await page.evaluate(mount,{fields,backend,theme});
    assert(setup.original && !setup.reads);
    assert.equal(setup.width,viewport.width*scale);
    assert.equal(setup.height,viewport.height*scale);
    if (backend==="WebGPU") {
      assert.equal(setup.adapter.vendor,"apple");
      assert.equal(setup.adapter.isFallbackAdapter,false);
    } else assert.match(setup.adapter,engine==="webkit"?/^Apple GPU$/:/ANGLE Metal Renderer: Apple M\d/);
    const stem = backend.replace(" ","").toLowerCase()+"-"+theme;
    async function capture(name,style="",clip) {
      await page.evaluate(style=>document.body.className=style,style);
      return page.screenshot({clip,path:join(out,stem+"-"+name+".png")});
    }
    const untouched=await capture("default");
    const target=await page.evaluate(()=>window.mode("target"));
    await capture("target");
    const label=await page.evaluate(()=>window.mode("label"));
    const text=await capture("text");
    await capture("under","under");
    await capture("mask","mask");
    await capture("negative","mask negative");
    await capture("glass","glass");
    await page.evaluate(()=>document.body.className="");
    const trace = [];
    const clip = {x:0,y:fields.indexOf("000000-FFFFFF")*96,width:384,height:96};
    for (const x of [-40,-16,-8,0,8,16,40,16,0,-16,-40]) {
      const point = await page.evaluate(x=>window.move(x),x);
      if (trace.some(p=>p.x===x)) assert.deepEqual(point,trace.find(p=>p.x===x));
      else {
        await capture("step"+x,"",clip);
        await capture("beneath"+x,"under",clip);
        await page.evaluate(()=>document.body.className="");
      }
      trace.push(point);
    }
    const motion = {...await page.evaluate(()=>window.burst()),trace};
    assert.deepEqual(motion.end,trace.find(p=>p.x===40).values);
    assert.deepEqual(motion.idle,{frames:0,reads:0});
    if (process.argv.includes("--cadence") || process.argv.includes("--history")) {
      const positions = [-16,-8,0,8,16,40,16,8,0,-8,-16,-40,-16,-8,0,8,16,40];
      const records = [];
      const modes=process.argv.includes("--history") ? ["off","cold","warm","off"] : ["off"];
      for (const mode of modes) for (const period of [1,4]) {
        const result = await page.evaluate(([p,xs,m])=>window.cadence(p,xs,m),[period,positions,mode]);
        const mismatches = Array(period).fill(0);
        for (const [i,{x,values}] of result.log.entries()) {
          const expected = trace.find(p=>p.x===x).values;
          for (const [col,[ink,face]] of values.entries()) {
            if (ink!==expected[col][0] || face!==expected[col][1]) mismatches[i%period]++;
          }
        }
        if (mode==="warm") {
          assert.equal(result.transfers,0,stem+" reread a measured state");
          assert(mismatches.every(n=>!n),stem+" incorrect cached label");
          assert.equal(result.delay,0);
        }
        records.push({...(modes.length>1 && {mode,transfers:result.transfers}),period,labelsPerCallback:positions.length*2,mismatches,
          callbacksToFinalInk:result.delay,extraReads:result.extra});
      }
      if (modes.length>1) {
        report.history ??= [];
        report.history.push({stem,records});
      }
      console.log(stem,JSON.stringify(records));
      await writeFile(join(out,stem+"-cadence.json"),JSON.stringify(records,null,2)+"\n");
    }
    const off=await page.evaluate(()=>window.mode("off"));
    const after=await capture("off");
    assert.equal(sha(untouched),sha(after),"Disabling automatic ink changed the original pixels");
    assert.equal(off.reads,0);
    await page.evaluate(()=>window.mode("label"));
    assert(await page.evaluate(()=>window.teardown()));
    assert.deepEqual((await page.pageErrors()).map(e=>e.message),[]);
    console.log(stem,setup.adapter,label.cases.map(r=>r.ink[0]+(r.backing?"!":"")).join(" "),motion.idle);
    report.runs.push({stem,backend,theme,setup,original:sha(untouched),text:sha(text),target,label,motion});
    await page.close();
  }
  await writeFile(join(out,"capture.json"),JSON.stringify(report,null,2)+"\n");
} finally { await browser.close(); }
