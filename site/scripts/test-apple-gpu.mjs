// Run a shipped development ZIP through the default headed browser.
// Keep the adapter check on the actual device and context creation paths.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {once} from "node:events";
import {readFile, readdir, writeFile} from "node:fs/promises";
import {createServer} from "node:http";
import {join} from "node:path";
import {chromium,webkit} from "playwright";
import {installMeter} from "./measure-recovery.mjs";
import {checkBackdropReuse} from "./check-backdrop-reuse.mjs";
import {checkSurfaceBudget} from "./check-surface-scale.mjs";
import {checkStartupLoss,checkWebGLLoss} from "./test-gpu-fallbacks.mjs";
import {disableGlassAPIs} from "./opaque-rendering.mjs";
import {displayFader, gradeFader} from "./web-fader-display.mjs";
import {measureFrames} from "./measure-frames.mjs";

function track(engine) {
  const observed = window.observed = {devices:0,contexts:0,bad:[]};
  const request = GPUAdapter.prototype.requestDevice;
  GPUAdapter.prototype.requestDevice = function(...args) {
    const {vendor,architecture,isFallbackAdapter} = this.info;
    const expected = engine==="webkit" ? architecture==="apple" : architecture.startsWith("metal-");
    if (vendor !== "apple" || !expected || isFallbackAdapter !== false)
      observed.bad.push({vendor,architecture,isFallbackAdapter});
    observed.devices++;
    observed.adapter = {vendor,architecture,isFallbackAdapter};
    return request.apply(this,args);
  };
  const seen = new WeakSet();
  const context = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function(...args) {
    const gl = context.apply(this,args);
    if (args[0]==="webgl2" && gl && !seen.has(gl)) {
      const ext = gl.getExtension("WEBGL_debug_renderer_info");
      observed.renderer = ext && gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
      const expected = engine==="webkit" ? /^Apple GPU$/ : /ANGLE Metal Renderer: Apple M\d/;
      if (!expected.test(observed.renderer)) observed.bad.push(observed.renderer);
      seen.add(gl);
      observed.contexts++;
    }
    return gl;
  };
}

// The two top patches are solid at the sampled row. The bottom half
// leaves both refractive layers visible. Reverse them and clip the new
// top in place, then make sure the complete original frame returns.
async function order(page,src,backend) {
  return page.evaluate(async ({src,backend}) => {
    if (backend==="WebGL 2") Object.defineProperty(navigator,"gpu",{value:undefined});
    const {mountSurface,loadShader} = await import(src);
    document.body.innerHTML = "<canvas></canvas><canvas></canvas><div></div><div></div>";
    const [art,canvas,left,right] = document.body.children;
    art.style.cssText = "position:fixed;top:0;left:0;width:168px;height:96px";
    left.style.cssText = right.style.cssText = "position:fixed;top:16px;width:88px;height:64px";
    left.style.left = "16px";
    right.style.left = "64px";
    const read = document.createElement("canvas").getContext("2d",{willReadFrequently:true});
    let clip, pending;
    function layer(target,color,strength) {
      const foreground = document.createElement("canvas");
      const ctx = foreground.getContext("2d");
      ctx.fillStyle = color;
      ctx.fillRect(0,0,foreground.width,foreground.height/2);
      return {target,material:()=>({radius:16,strength,foreground,foregroundKey:1,clip:target===left ? clip : undefined})};
    }
    const a = layer(left,"red",.3), b = layer(right,"blue",.8);
    const surface = mountSurface({art,canvas,shader:loadShader,layers:[a,b],backdropKey:()=>1,
      paintBackdrop(el) {
        const ctx = el.getContext("2d");
        ctx.fillStyle = "#488";
        ctx.fillRect(0,0,el.width,el.height);
        ctx.fillStyle = "#deb";
        for (let x=0;x<el.width;x+=21) ctx.fillRect(x,0,9,el.height);
      },
      onState(state) {
        if (!pending || !state.backend && !state.reason) return;
        if (state.backend!==backend) return pending.fail(new Error(state.mode));
        read.canvas.width = canvas.width;
        read.canvas.height = canvas.height;
        read.drawImage(canvas,0,0);
        pending.ok(read.getImageData(0,0,canvas.width,canvas.height).data);
        pending = null;
      }});
    async function draw(pixelRatio,layers,expected) {
      const scale = pixelRatio ?? devicePixelRatio;
      const pixels = await new Promise((resolve,reject) => {
        const timer = setTimeout(()=>reject(new Error("Waiting for overlap paint")),10000);
        pending = {ok:buffer=>{ clearTimeout(timer); resolve(buffer); },fail:reject};
        surface.setLayout({pixelRatio,layers});
        surface.invalidate();
      });
      if (canvas.width!==168*scale || canvas.height!==96*scale) throw Error("Wrong device scale");
      const colors = [36,84,132].map(x => {
        const i = 4*(32*scale*canvas.width+x*scale);
        return { "255,0,0,255":"R", "0,0,255,255":"B" }[pixels.slice(i,i+4).join(",")] ?? "?";
      }).join("");
      if (colors!==expected) throw Error(backend+" "+scale+"× "+colors+" instead of "+expected);
      return pixels;
    }
    const cases = [];
    try {
      for (const ratio of [undefined,1,1.25,1.5,2,undefined]) {
        const initial = await draw(ratio,[a,b],"RBB");
        const reversed = await draw(ratio,[b,a],"RRB");
        clip = {x:16,y:16,width:48,height:64};
        await draw(ratio,[b,a],"RBB");
        clip = undefined;
        const restored = await draw(ratio,[a,b],"RBB");
        if (initial.some((v,i)=>v!==restored[i])) throw Error("Stale pixels after layer reversal");
        const first = canvas.width*canvas.height*2;
        let changed = 0;
        for (let i=first;i<initial.length;i+=4) {
          if (initial[i]!==reversed[i] || initial[i+1]!==reversed[i+1] || initial[i+2]!==reversed[i+2]) changed++;
        }
        if (changed<100) throw Error("No visible refraction change after layer reversal");
        cases.push({ratio:ratio??"auto",width:canvas.width,height:canvas.height,changed});
      }
      return {devicePixelRatio,cases};
    } finally { surface.destroy(); }
  },{src,backend});
}

// Sample only this browser's processes, outside the timed frame loop.
// Resident sets include shared pages. Keep both separate from tracked
// texture allocations, which are independent of the process RSS.
async function memory(session) {
  const {processInfo} = await session.send("SystemInfo.getProcessInfo");
  const pids = new Map(processInfo.filter(p=>p.type==="renderer" || p.type==="GPU").map(p=>[p.id,p.type]));
  const rows = execFileSync("/bin/ps",["-p",[...pids.keys()].join(","),"-o","pid=,rss="],{encoding:"utf8"});
  const bytes = {renderer:0,GPU:0};
  for (const line of rows.trim().split("\n")) {
    const [pid,kb] = line.trim().split(/\s+/).map(Number);
    bytes[pids.get(pid)] += kb*1024;
  }
  assert(bytes.GPU>0 && bytes.renderer>0);
  return {gpuProcessRssBytes:bytes.GPU,rendererRssBytes:bytes.renderer};
}

const [folder,name,phase,output,mode,extra] = process.argv.slice(2);
const engine = {chromium,chrome:chromium,webkit}[name];
const local = mode==="--build";
assert(folder && engine && (["validation","timing"].includes(phase) || (phase==="display" && process.env.GLASSLOOM_DISPLAY)) && output && (!mode || local) && !extra,
  "Usage: node site/scripts/test-apple-gpu.mjs glassloom-web chromium|chrome|webkit validation|timing|display result.json [--build]");
const modules = (await readdir(folder)).filter(name => /^glassloom-[0-9a-f]{16}$/.test(name));
assert.equal(modules.length,1);
const [version] = modules;
const files = new Map();
let checksums = "";
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
for (const name of (await readdir(folder,{recursive:true})).sort()) {
  if (name==="SHA256SUMS" || name===version) continue;
  const bytes = await readFile(join(folder,name));
  checksums += sha(bytes)+"  "+name+"\n";
  if (name==="index.html" || name==="app.mjs") files.set("/"+name,bytes);
  if (name.startsWith(version+"/")) {
    files.set("/"+name,bytes);
    files.set(name.slice(version.length),bytes);
  }
}
if (!local) assert.equal(checksums,await readFile(join(folder,"SHA256SUMS"),"utf8"));
files.set("/coffee.png",await readFile(new URL("../../reference/groups/coffee.png",import.meta.url)));
files.set("/",Buffer.from("<!doctype html><body></body>"));
const server = createServer((req,res) => {
  const path = new URL(req.url,"http://127.0.0.1/").pathname;
  const data = files.get(path);
  if (!data) return res.writeHead(404).end();
  res.writeHead(200,{"content-type":path.endsWith(".mjs") ? "text/javascript" : path.endsWith(".css") ? "text/css" :
    path.endsWith(".png") ? "image/png" : path.endsWith(".wgsl") ? "text/plain" : "text/html"});
  res.end(data);
});

const host = command => execFileSync(command[0],command.slice(1),{encoding:"utf8"}).trim();
const report = {version,...(local ? {input:"local-build"} : {}),checksumListSha256:sha(checksums),engine:name,phase,
  macOS:host(["sw_vers","-productVersion"]),build:host(["sw_vers","-buildVersion"]),
  processor:host(["sysctl","-n","machdep.cpu.brand_string"]),observed:[]};
assert.match(report.processor,/^Apple M\d/);
const browser = await engine.launch({headless:false,...(name==="chrome" ? {channel:"chrome"} : {}),
  args:engine===chromium && phase==="validation" ? ["--enable-precise-memory-info"] : []});
try {
  server.listen(0,"127.0.0.1");
  await once(server,"listening");
  const origin = "http://127.0.0.1:"+server.address().port+"/";
  const url = origin+"index.html", src = "/"+version+"/index.mjs";
  report.engineVersion = browser.version();
  const session = engine===chromium && await browser.newBrowserCDPSession();
  if (session) {
    const {gpu} = await session.send("SystemInfo.getInfo");
    const {webgpu,webgl} = gpu.featureStatus;
    assert.equal(webgpu,"enabled");
    assert.equal(webgl,"enabled");
    assert.match(gpu.devices[0].deviceString,/ANGLE Metal Renderer: Apple M\d/);
    Object.assign(report,{device:gpu.devices[0],webgpu,webgl});
  }

  // Inspect every page, including pages created by the consumer tests.
  // An unavailable or unidentifiable adapter cannot satisfy this check.
  function runner(stage,...expected) {
    return {async newPage(options) {
      const backend = expected.shift();
      const page = await browser.newPage(options);
      await page.addInitScript(track,name);
      const close = page.close.bind(page);
      page.close = async () => {
        try {
          const result = await page.evaluate(() => window.observed);
          assert.deepEqual(result.bad,[]);
          assert.equal(result.devices>0,backend==="WebGPU",stage+" WebGPU");
          assert.equal(result.contexts>0,backend==="WebGL 2",stage+" WebGL 2");
          assert.deepEqual((await page.pageErrors()).map(e=>e.message),[]);
          report.observed.push({stage,backend,...result});
        } finally { await close(); }
      };
      return page;
    }};
  }
  const hardware = ["WebGPU","WebGL 2"];
  if (phase==="validation") {
    report.orderTests = {};
    for (const backend of hardware) {
      const page = await runner("order",backend).newPage({viewport:null});
      await page.goto(origin);
      report.orderTests[backend] = await order(page,src,backend);
      await page.close();
    }
    const opaque = await runner("opaque","Solid").newPage();
    await opaque.addInitScript(disableGlassAPIs);
    await opaque.goto(url);
    await opaque.getByText("Opaque · WebGPU unavailable",{exact:true}).waitFor();
    await opaque.getByRole("slider",{name:"Volume"}).press("ArrowRight");
    report.opaque = await opaque.locator("output").innerText();
    assert.equal(report.opaque,"51%");
    assert(await opaque.locator("#lens").isHidden());
    await opaque.close();
    report.startup = await checkStartupLoss(runner("loss","WebGPU"),url);
    report.webglLoss = await checkWebGLLoss(runner("loss","WebGL 2"),url);
    report.scale = await checkSurfaceBudget(runner("budget",...hardware),url,src);
    console.log("Verified order, scale, opaque, startup and device replacement");
    if (session) report.memory = [];
    report.recovery = await checkBackdropReuse(runner("recovery",...hardware),url,src,100,session ? async (page,backend) => {
      await page.exposeFunction("recordMemory",async sample => {
        report.memory.push({backend,...sample,...await memory(session)});
      });
      await page.evaluate(installMeter,backend==="WebGL 2");
    } : undefined);
    if (session) assert.equal(report.memory.length,14);
  } else if (phase==="display") {
    report.samples = [];
    for (const backend of [...hardware,"Solid"]) {
      const page = await runner("display",backend).newPage({viewport:{width:720,height:480},
        deviceScaleFactor:2,colorScheme:"light"});
      await page.bringToFront();
      const data = await displayFader(page,url,backend,process.env.GLASSLOOM_DISPLAY);
      report.samples.push(data);
      console.log(backend,gradeFader(data));
      await page.close();
    }
  } else {
    report.study = {frames:60,scale:2,overlay:true};
    report.scenes = [];
    for (const backend of [...hardware,"Solid"]) {
      const page = await runner("timing",backend).newPage({deviceScaleFactor:2});
      await page.goto(origin);
      await measureFrames(page,{backend,overlay:true,frames:report.study.frames,requireBackend:true,
        reportScene:scene=>report.scenes.push(scene)});
      await page.close();
    }
    assert.equal(report.scenes.length,26);
  }
  await writeFile(output,JSON.stringify(report,null,2)+"\n",{flag:"wx"});
  console.log(version,name,phase,"passed");
} finally {
  server.close();
  await browser.close();
}
