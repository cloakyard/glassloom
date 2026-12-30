// node site/scripts/test-menu-diffusion.mjs [--apple-gpu] [--swiftui <live 2× textures directory>]
// Isolate the menu material. No commands, shadow or pointer interaction.
// Compare a surface with the same tint and refraction, in the same package.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {parseArgs} from "node:util";
import sharp from "sharp";
import {installAdapterProbe,launch,verifyAdapter} from "./inspect/adapter.mjs";
import {build,sources} from "./inspect/package.mjs";

const {values}=parseArgs({options:{"apple-gpu":{type:"boolean"},swiftui:{type:"string"}}});
const adapter=values["apple-gpu"]?"hardware":"software";
const root=fileURLToPath(new URL("../../",import.meta.url));
const {version,files}=await build(await sources(root));
const scenes=["stripes","shift","coffee","text"];
const html=`<!doctype html><style>body{margin:0}canvas{position:absolute;inset:0;width:100%;height:100%}
#panel{position:absolute;left:41px;top:2px;width:157px;height:165px;border-radius:13px}
</style><canvas></canvas><canvas id="glass" hidden></canvas><div id="panel" role="menu"></div>`;

// Same crops and unobstructed 12 × 114 pt face as scripts/verify-menu-textures.py.
async function artwork(theme) {
  const images=new Map();
  for (const scene of scenes) {
    const name=scene==="shift"?"stripes":scene==="text"?"page-"+theme:scene;
    const source=sharp(join(root,"reference/groups",name+".png"),{ignoreIcc:true});
    const {width,height}=await source.metadata();
    const left=Math.floor(width/2)-240+(scene==="shift"?14:0),top=Math.floor(height/2)-180;
    images.set(scene,await source.extract({left,top,width:480,height:360}).png().toBuffer());
  }
  return images;
}

async function face(bytes,native=false) {
  return sharp(bytes,{ignoreIcc:true}).removeAlpha().extract({
    left:2*((native?52:0)+41+117),top:2*((native?103:0)+2+9),width:24,height:228,
  }).raw().toBuffer();
}
async function reference(theme) {
  if (!values.swiftui) return;
  const folder=join(values.swiftui,theme,"swiftui");
  const receipt=JSON.parse(await readFile(join(folder,"events.json")));
  assert(receipt.sweep==="menu-textures" && receipt.scale===2 && receipt.dark===(theme==="dark") &&
    receipt.reduceTransparency===false && receipt.increaseContrast===false && receipt.reduceMotion===false,
    "Expected a live 2× SwiftUI menu sweep");
  const result={os:receipt.os};
  for (const scene of scenes) result[scene]=await face(join(folder,"open-"+scene+".png"),true);
  return result;
}

async function mount({backend,scenes}) {
  const {editorLayer,glassParameters:p,loadShader,mountSurface}=await import("/index.mjs");
  const [art,canvas]=document.querySelectorAll("canvas");
  const images={};
  for (const scene of scenes) {
    const img=new Image();
    img.src="/"+scene+".png";
    await img.decode();
    images[scene]=img;
  }
  let state,pose={role:"surface",name:"stripes"},drawn;
  const layer=editorLayer(document.querySelector("#panel"),(_box,_scale,dark)=>{
    const {role,name}=pose;
    const strength=({clear:0,frosted:1,deep:.75})[name]??.5;
    if (role==="menu") return {role,strength};
    const tint=p[dark?"menu.dark.brightness":"menu.light.brightness"].initial;
    return {role,strength,refracts:name!=="inactive",
      brightness:(p.brightness.initial+tint)/255};
  });
  const surface=mountSurface({art,canvas,layers:[layer],shader:loadShader,pixelRatio:2,
    webgpu:backend==="WebGPU",webgl:backend==="WebGL 2",active:()=>pose.name!=="inactive",
    paintBackdrop(el){el.getContext("2d").drawImage(images[pose.name]??images.stripes,0,0)},
    onState(s){state=s;drawn=pose}});
  window.select=async next=>{
    pose=next;
    surface.invalidate();
    const start=performance.now();
    while (state?.backend!==backend || drawn!==pose) {
      if (state?.reason || performance.now()-start>10000) throw Error(JSON.stringify({state,pose}));
      await new Promise(requestAnimationFrame);
    }
    await new Promise(requestAnimationFrame);
    if (canvas.hidden || canvas.width!==480 || canvas.height!==360) throw Error("Missing 2× glass");
  };
}

// Keep signed stripe motion until after subtracting the reference motion.
function delta(a,b) {return Int16Array.from(a,(v,i)=>v-b[i])}
function mae(a,b) {return delta(a,b).reduce((n,v)=>n+Math.abs(v),0)/a.length}
const motion=f=>delta(f.stripes,f.shift);

async function check(browser,backend,theme,images,native,paired) {
  const page=await browser.newPage({viewport:{width:240,height:180},deviceScaleFactor:2,colorScheme:theme});
  await installAdapterProbe(page,adapter);
  await page.route("http://localhost/**",route=>{
    const path=new URL(route.request().url()).pathname.slice(1);
    if (!path) return route.fulfill({contentType:"text/html",body:html});
    if (path.endsWith(".png")) return route.fulfill({contentType:"image/png",body:images.get(path.slice(0,-4))});
    const body=files.get(version+"/"+path);
    return body?route.fulfill({contentType:path.endsWith(".mjs")?"text/javascript":"text/plain",body}):route.abort();
  });
  await page.goto("http://localhost/");
  await page.evaluate(mount,{backend,scenes});
  const result={backend,theme},response={},gap={},baseline={},unchanged=new Map();
  for (const role of ["surface","menu"]) {
    const frames={};
    let first;
    for (const name of [...scenes,"return","clear","frosted","inactive","deep"]) {
      await page.evaluate(pose=>window.select(pose),{role,name});
      const png=await page.screenshot(),key=role+"-"+name;
      const pixels=await sharp(png).removeAlpha().raw().toBuffer();
      if (backend==="WebGPU") paired.set(key,pixels);
      else {
        const other=paired.get(key);
        assert(pixels.every((x,i)=>Math.abs(x-other[i])<=1),key+" backend drift");
      }
      if (images.has(name)) {
        const source=await sharp(images.get(name)).removeAlpha().raw().toBuffer();
        assert(pixels.subarray(0,2*480*3).equals(source.subarray(0,2*480*3)),key+" wrong background");
      }
      if (["clear","frosted","inactive"].includes(name)) {
        if (role==="surface") unchanged.set(name,pixels);
        else assert(unchanged.get(name).equals(pixels),name+" changed");
      }
      if (name==="stripes") first=pixels;
      if (name==="return") assert(first.equals(pixels),role+" stale background");
      frames[name]=await face(png);
      if (role==="menu") gap[name]=mae(frames[name],baseline[name]);
    }
    if (role==="surface") Object.assign(baseline,frames);
    response[role]=mae(frames.stripes,frames.shift);
    if (native) {
      result[role]={signedError:mae(motion(frames),motion(native)),
        faceError:scenes.map(name=>mae(frames[name],native[name]))};
    }
  }
  if (backend==="WebGPU") result.device=await verifyAdapter(page,adapter);
  else if (adapter==="hardware") {
    result.device=await page.evaluate(()=>{
      const gl=document.querySelector("#glass").getContext("webgl2");
      return gl.getParameter(gl.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL);
    });
    assert.match(result.device,/Apple/);
  }
  assert.deepEqual(await page.pageErrors(),[]);
  await page.close();
  console.log(JSON.stringify({...result,response,gap},(_key,v)=>typeof v==="number"?+v.toFixed(4):v));
  assert(response.menu>.1 && response.menu<response.surface,"Missing live diffusion");
  assert(gap.deep>0 && gap.deep<gap.stripes,"Expected partial diffusion at 0.75");
  for (const name of scenes) assert(gap[name]>0,name+" missing menu response");
  if (native) {
    assert(result.menu.signedError<result.surface.signedError,"Stripe motion regressed");
    for (const [i,name] of scenes.entries())
      assert(result.menu.faceError[i]<result.surface.faceError[i],name+" menu face regressed");
  }
}

const browser=await launch(adapter);
try {
  console.log({version,adapter,chromium:browser.version()});
  for (const theme of ["light","dark"]) {
    const images=await artwork(theme),native=await reference(theme),paired=new Map();
    if (native) console.log({os:native.os,theme,response:mae(native.stripes,native.shift)});
    for (const backend of ["WebGPU","WebGL 2"]) await check(browser,backend,theme,images,native,paired);
  }
} finally {await browser.close()}
