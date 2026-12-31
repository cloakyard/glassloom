// One moving painter, one GPU texture. Mirror the texture below the labels so
// the text and the unpainted pixel beneath it come from the same compositor frame.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readdir,readFile,writeFile} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {installAdapterProbe,launch,verifyAdapter} from "./inspect/adapter.mjs";

const apple=process.argv.includes("--apple-gpu");
const mode=apple?"hardware":"software";

const folder=resolve(process.env.GLASSLOOM_WEB_PACKAGE);
const option=process.argv.find(arg=>arg.startsWith("--factorial="));
const trial=option?.slice("--factorial=".length);
const challenge=process.argv.includes("--quarter");
const reversal=process.argv.includes("--reversal");
if (challenge) assert(option || reversal);
if (reversal) assert(!option,"Reversals must use the shipping package");
if (option) assert(apple && ["base","sampling","finish","deep","cap","center"].includes(trial));
const paths=process.argv.slice(2).filter(arg=>arg!=="--apple-gpu" && arg!=="--quarter" && arg!=="--reversal" && !arg.startsWith("--factorial="));
assert(paths.length<=1, "Pass an output directory and optionally --apple-gpu");
const output=resolve(paths[0] || (apple?"target/material-motion-apple":"target/material-motion"));
const versions=(await readdir(folder)).filter(name=>/^glassloom-[a-f0-9]{16}$/.test(name));
assert.equal(versions.length,1);
const root=join(folder,versions[0]);
const files=new Set(await readdir(root));
const middle=trial||reversal?"brick":"camera";
const first=challenge?"astronaut":"coffee";
const photos=[first,middle,"rocket","chelsea"];
const html=`<!doctype html><link rel="stylesheet" href="/layout.css"><style>
body {margin:0;background:black;font:600 15px/20px system-ui}
#art,canvas,main {position:absolute;inset:0;width:800px;height:80px}
#pair {top:80px;transform:scaleY(-1)}
main {display:flex;align-items:center;justify-content:space-around}
section {width:144px;height:64px;border-radius:16px;display:grid;align-content:center;text-align:center;position:relative}
.gl-material-secondary {font:500 13px/20px system-ui}
/* A solid fallback uses the same background color above and below. */
section::after {content:"";position:absolute;inset:0;transform:translateY(80px);background-color:inherit;border-radius:inherit}
.mask #art {visibility:hidden}
.mask .gl-material {background:transparent!important}
.mask span {color:white!important}
.reverse {background:white}
.reverse span {color:black!important}
</style><body><div id="art"><canvas></canvas><canvas id="glass" hidden></canvas></div><canvas id="pair" width="1600" height="160"></canvas><main></main>`;

async function mount({backend,photos,shader,challenge,reversal}) {
  const {mountSurface,materialLayer,loadShader,thicknesses}=await import("/index.mjs");
  const [art,canvas]=document.querySelectorAll("canvas");
  const mirror=document.querySelector("#pair").getContext("2d");
  const images={};
  for (const photo of photos) {
    const img=new Image();
    img.src="/"+photo+".png";
    await img.decode();
    images[photo]=img;
  }
  const layers=thicknesses.map(thickness=>{
    const el=document.querySelector("main").appendChild(document.createElement("section"));
    el.className="gl-material";
    el.innerHTML='<span>Day trip</span><span class="gl-material-secondary">Today</span>';
    const layer=materialLayer(el,thickness);
    layer.protectText=true;
    return layer;
  });
  const dark=matchMedia("(prefers-color-scheme: dark)");
  const high=matchMedia("(prefers-contrast: more)");
  const solid=matchMedia("(prefers-reduced-transparency: reduce)");
  const draws=[];
  let n=0,scene=photos[0],frame,state,position,onSwitch,stamp;
  function paintBackdrop(el) {
    const ctx=el.getContext("2d");
    ctx.setTransform(2,0,0,2,0,0);
    const img=images[scene];
    n++;
    const t=position ?? n;
    const phase=(1-Math.cos(t*Math.PI/45))/2;
    // At hardware speed eight captures can fit inside a single extreme of
    // the pan. Keep the split inside the 64 px label crop throughout.
    const x=img?Math.round((img.width-160)*phase):Math.round(80+30*Math.sin(t*2*Math.PI/41));
    const y=img ? Math.floor(img.height/(challenge?4:2))-40 : 0;
    for (let i=0;i<5;i++) {
      if (img) {
        ctx.drawImage(img,x,y,160,80,i*160,0,160,80);
      } else {
        ctx.fillStyle="white";
        ctx.fillRect(i*160,0,160,80);
        ctx.fillStyle="black";
        ctx.fillRect(i*160,0,x,80);
      }
    }
    // Stamp the source itself, outside all five rounded material bounds.
    for (let bit=0;bit<16;bit++) {
      ctx.fillStyle=(stamp ?? n) & (1<<bit)?"white":"black";
      ctx.fillRect(bit*4,0,4,4);
    }
    frame={n,scene,x,...(challenge||reversal?{y}:{}),dark:dark.matches,high:high.matches,solid:solid.matches};
    if (reversal) frame.protectText=layers[0].protectText;
  }
  const surface=mountSurface({art,canvas,layers,paintBackdrop,shader:shader ?? loadShader,
    pixelRatio:2,webgpu:backend==="WebGPU",webgl:backend==="WebGL 2",
    onState:s=>{
      state=s;
      mirror.drawImage(art,0,0);
      if (!canvas.hidden) mirror.drawImage(canvas,0,0);
      draws.push({...frame,mode:s.mode});
      onSwitch?.();
    }});

  const start=performance.now();
  while (state?.backend!==backend) {
    if (state?.reason || performance.now()-start>10000) throw Error(JSON.stringify(state));
    await new Promise(requestAnimationFrame);
  }
  window.play=()=>{
    document.body.className="";
    if (shader || reversal) return;
    function tick() {
      surface.invalidate();
      requestAnimationFrame(tick);
    }
    tick();
  };
  // Replay the same eight positions on all four variants. The short brick
  // reversal exposed a loss of detail during the first free-running test.
  function move(index,protectText) {
    // Replay the two smallest steps in reverse. The split follows a
    // different curve so it stays under the labels throughout.
    if (reversal) {
      for (const layer of layers) layer.protectText=protectText;
      const step=index<=5 ? index : 10-index;
      position=scene==="split" ? 2*step : 75+3*step;
    } else position=scene==="brick" ? 75+3*index : 2+6*index;
  }
  window.sample=async (index,protectText=true)=>{
    move(index,protectText);
    surface.invalidate();
    await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
  };
  // Arm the next pan position without invalidating. Only the browser's
  // appearance notification should produce the first paint at this position.
  const ink=()=>Array.from(document.querySelectorAll("main span"),el=>getComputedStyle(el).color);
  const faces=()=>mirror.getImageData(0,0,art.width,art.height).data;
  window.armSwitch=({index,protect,night})=>{
    const previous=ink();
    // The changing source stamp can bleed through the upper left rim.
    // Give the two paints identical input, keeping their draw IDs separate.
    stamp=n+1;
    move(index,protect);
    let first;
    onSwitch=()=>{
      onSwitch=null;
      first={...frame,backend:state.backend,ink:ink(),faces:faces()};
    };
    window.checkSwitch=async ()=>{
      const start=performance.now();
      while (!first && performance.now()-start<3000) await new Promise(requestAnimationFrame);
      if (!first || first.backend!==backend || first.dark!==night || first.high || first.solid ||
          first.protectText!==protect || first.ink.length!==2*thicknesses.length ||
          first.ink.some((value,i)=>value===previous[i]))
        throw Error("Appearance did not switch with both ink roles on the first paint");
      await window.sample(index,protect);
      stamp=undefined;
      if (frame.n===first.n || frame.x!==first.x || frame.dark!==night ||
          first.ink.join()!==ink().join() || faces().some((value,i)=>value!==first.faces[i]))
        throw Error("First appearance paint differs from the settled material at "+scene+" "+index);
    };
  };
  window.choose=photo=>{scene=photo};
  window.historyOfDraws=()=>draws;
  return thicknesses;
}

if (trial || reversal) assert.equal(paths.length,1,"Choose a new output folder for each trial");
await mkdir(output,{recursive:!trial && !reversal});
const report={package:versions[0],runs:[]};
if (reversal) report.reversal={quarter:challenge};
// A browser-only WebGPU study. The extracted package and its shader remain intact.
const substitutions=new Map();
let shader;
if (trial) {
  const capped=trial==="cap" || trial==="center";
  const experiment=capped ? await import("../../evidence/verification/material-cap/filter.mjs")
    : await import("../../evidence/verification/material-deep/filter.mjs");
  const text=file=>readFile(join(root,file),"utf8");
  const sampling=trial==="sampling" || trial==="deep" || capped;
  const finish=trial==="finish" || trial==="deep";
  const planner=await text("glass.mjs"), palette=await text("material.mjs");
  const code=await text([...files].find(name=>name.endsWith(".wgsl")));
  shader=sampling ? experiment.filter(code,capped?trial:"deep") : code;
  substitutions.set("glass.mjs",sampling?experiment.planner(planner):planner);
  substitutions.set("material.mjs",finish?experiment.finish(palette,"deep"):palette);
  const hash=value=>createHash("sha256").update(value).digest("hex");
  report.trial={name:trial,shader:hash(shader),planner:hash(substitutions.get("glass.mjs")),
    finish:hash(substitutions.get("material.mjs")),photos:{}};
  for(const photo of photos)
    report.trial.photos[photo]=hash(await readFile(new URL("../../reference/groups/"+photo+".png",import.meta.url)));
}
for (const backend of trial?["WebGPU"]:["WebGPU","WebGL 2"]) {
  const browser=await launch(mode);
  try {
    report.browser=browser.version();
    const session=await browser.newBrowserCDPSession();
    const {gpu}=await session.send("SystemInfo.getInfo");
    const adapter=gpu.devices[0].deviceString;
    const stem=backend.replace(" ","").toLowerCase();
    const page=await browser.newPage({viewport:{width:800,height:160},deviceScaleFactor:2,colorScheme:"light"});
    if (backend==="WebGPU") await installAdapterProbe(page,mode);
    const client=await page.context().newCDPSession(page);
    await page.route("**/*",route=>{
      const file=new URL(route.request().url()).pathname.slice(1);
      if (!file) return route.fulfill({body:html,contentType:"text/html"});
      if (photos.some(name=>name+".png"===file))
        return route.fulfill({path:fileURLToPath(new URL("../../reference/groups/"+file,import.meta.url)),contentType:"image/png"});
      if (!files.has(file)) return route.abort();
      if (substitutions.has(file)) return route.fulfill({body:substitutions.get(file),contentType:"text/javascript"});
      const contentType=file.endsWith(".mjs")?"text/javascript":file.endsWith(".css")?"text/css":"text/plain";
      return route.fulfill({path:join(root,file),contentType});
    });
    await page.goto("http://127.0.0.1/");
    const thicknesses=await page.evaluate(mount,{backend,photos,shader,challenge,reversal});
    let renderer;
    if (apple) {
      if (backend==="WebGPU") {
        renderer=await verifyAdapter(page,mode);
        assert.equal(renderer.vendor,"apple");
      } else {
        renderer=await page.evaluate(()=>{
          const gl=document.querySelector("#glass").getContext("webgl2");
          return gl.getParameter(gl.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL);
        });
        assert.match(renderer,/ANGLE Metal Renderer: Apple M\d/);
      }
      console.log(backend,adapter,renderer);
    }
    const capture=id=>page.screenshot({path:join(output,stem+"-"+id+".png")});
    for (const mask of ["mask","reverse"]) {
      await page.evaluate(name=>document.body.className="mask "+name,mask);
      await capture(mask);
    }
    await page.evaluate(()=>window.play());
    let count=0;
    for (const theme of ["light","dark"]) {
      for (const [scene,setting] of [
        [first,"live"],["split","live"],[middle,"high"],[middle,"live"],
        ["rocket","solid"],["rocket","live"],["chelsea","both"],["chelsea","live"],
      ]) {
        await page.evaluate(value=>window.choose(value),scene);
        await client.send("Emulation.setEmulatedMedia",{features:[
          {name:"prefers-color-scheme",value:theme},
          {name:"prefers-contrast",value:["high","both"].includes(setting)?"more":"no-preference"},
          {name:"prefers-reduced-transparency",value:["solid","both"].includes(setting)?"reduce":"no-preference"},
        ]});
        for (let i=0;i<8;i++) {
          if (trial || reversal) await page.evaluate(index=>window.sample(index),i);
          // The SwiftUI chart reads the identical stamped backing image,
          // including the browser's own decoding and interpolation.
          if (reversal && apple && backend==="WebGPU" && setting==="live") {
            const png=await page.evaluate(()=>document.querySelector("#art canvas").toDataURL().split(",")[1]);
            await writeFile(join(output,"source-"+count+".png"),Buffer.from(png,"base64"));
          }
          await capture(count);
          if (reversal && apple && setting==="live") {
            // Measure the default material on the same pan position. Only
            // the protected capture above is scored for label contrast.
            await page.evaluate(index=>window.sample(index,false),i);
            await capture("default-"+count);
          }
          count++;
        }
      }
    }
    const draws=await page.evaluate(()=>window.historyOfDraws());
    assert.deepEqual(await page.pageErrors(),[]);
    report.runs.push({stem,backend,adapter,renderer,thicknesses,draws,count});
    console.log(stem,count,draws.length);
    if (reversal) {
      // Last steady sample is dark. Cross both directions on each photo
      // and the split, including the two small steps after reversal.
      for (const scene of [...photos,"split"]) {
        await page.evaluate(value=>window.choose(value),scene);
        for (let i=0;i<8;i++) {
          const night=i%2===1;
          await page.evaluate(value=>window.armSwitch(value),{index:i,protect:i%4<2,night});
          await client.send("Emulation.setEmulatedMedia",{features:[
            {name:"prefers-color-scheme",value:night?"dark":"light"}
          ]});
          await page.evaluate(()=>window.checkSwitch());
        }
      }
      assert.deepEqual(await page.pageErrors(),[]);
      console.log(stem,"40 first appearance paints matched settled faces and ink");
    }
    await page.close();
  } finally {await browser.close()}
}
await writeFile(join(output,"capture.json"),JSON.stringify(report)+"\n");
