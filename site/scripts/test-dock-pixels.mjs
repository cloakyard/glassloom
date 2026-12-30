// Compare the three glass programs directly. A surface upgrade to the general
// program must not be able to hide a difference in the dock fragment.
import assert from "node:assert/strict";
import {readdir} from "node:fs/promises";
import {basename,join} from "node:path";
import {fileURLToPath} from "node:url";
import {launch} from "./inspect/adapter.mjs";

assert(process.argv.length<=3,"Usage: node site/scripts/test-dock-pixels.mjs [glassloom-hex-dir]");
const dir=process.argv[2] ?? fileURLToPath(new URL("../../ports/web/",import.meta.url));
const files=new Map((await readdir(dir)).filter(name=>name.endsWith(".mjs")).map(name=>["/"+name,join(dir,name)]));
const browser=await launch("software","webgl");
try {
  const page=await browser.newPage();
  await page.route("**/*",route=>{
    const {pathname}=new URL(route.request().url());
    if (pathname==="/") return route.fulfill({contentType:"text/html",body:"<!doctype html>"});
    if (!files.has(pathname)) return route.abort();
    return route.fulfill({path:files.get(pathname),contentType:"text/javascript"});
  });
  await page.goto("http://localhost/");
  const report=await page.evaluate(compare);
  assert.match(report.renderer,/SwiftShader/i);
  const {general,controls,dock}=report.bytes;
  assert(dock<controls && controls<general);
  assert.equal(report.cases,144);
  assert.equal(report.tabBevels,24);
  assert.equal(report.buttons,32);
  assert.deepEqual(report.matchedPixels,{general:4838400,controls:4838400});
  console.log(JSON.stringify({build:basename(dir),engine:"chromium",version:browser.version(),...report}));
} finally {
  await browser.close();
}

async function compare() {
  const {glassFragment}=await import("/glass-glsl.mjs");
  const {vertex}=await import("/webgl.mjs");
  const {lensParameters}=await import("/glass.mjs");
  const {GlassProfiles}=await import("/profiles.mjs");
  const canvas=document.createElement("canvas");
  const gl=canvas.getContext("webgl2",{alpha:true,antialias:false,depth:false,stencil:false});
  if (!gl) throw Error("WebGL 2 unavailable");
  const info=gl.getExtension("WEBGL_debug_renderer_info");
  const renderer=info && gl.getParameter(info.UNMASKED_RENDERER_WEBGL);
  const report={renderer,bytes:{},cases:0,tabBevels:0,buttons:0,matchedPixels:{general:0,controls:0}};
  function compile(type,code) {
    const shader=gl.createShader(type);
    gl.shaderSource(shader,code);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader,gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
    return shader;
  }
  const shared=compile(gl.VERTEX_SHADER,vertex);
  function link(name,variant) {
    const code=glassFragment(variant);
    report.bytes[name]=new TextEncoder().encode(code).length;
    const program=gl.createProgram();
    gl.attachShader(program,shared);
    gl.attachShader(program,compile(gl.FRAGMENT_SHADER,code));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error(name+" "+gl.getProgramInfoLog(program));
    const block=gl.getUniformBlockIndex(program,"GlassParameters");
    if (gl.getActiveUniformBlockParameter(program,block,gl.UNIFORM_BLOCK_DATA_SIZE)!==112)
      throw Error(name+" changed the material layout");
    gl.uniformBlockBinding(program,block,0);
    return {name,program,height:gl.getUniformLocation(program,"canvasHeight")};
  }
  const dock=link("dock","dock");
  const references=[link("general",false),link("controls","controls")];
  gl.disable(gl.DITHER);
  gl.bindBufferBase(gl.UNIFORM_BUFFER,0,gl.createBuffer());
  gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
  function draw({name,program,height},pixels) {
    gl.useProgram(program);
    gl.uniform1f(height,canvas.height);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.drawArrays(gl.TRIANGLES,0,3);
    gl.readPixels(0,0,canvas.width,canvas.height,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array(pixels.buffer));
    if (gl.isContextLost() || gl.getError()!==gl.NO_ERROR || !pixels[canvas.width*(canvas.height/2)+canvas.width/2])
      throw Error(name+" failed to draw the lens");
  }
  // With zero frost the lifted tab actually selects its bevel. High contrast
  // should switch back to the ordinary lens without changing the geometry.
  const profiles=new GlassProfiles();
  profiles.set("frost.active.clear",0);
  const lifted={role:"switch",strength:0,profiles};
  for (const scale of [1,2]) {
    const w=canvas.width=160*scale,h=canvas.height=84*scale;
    gl.viewport(0,0,w,h);
    // Sharp stripes cross two independent color ramps at both shoulders.
    const art=new Uint8Array(w*h*4);
    for (let y=0;y<h;y++) for (let x=0;x<w;x++)
      art.set([(x*17+y*7)%256,x%14<6?255:0,(y*3+x*5)%256,255],4*(y*w+x));
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,w,h,0,gl.RGBA,gl.UNSIGNED_BYTE,art);
    gl.generateMipmap(gl.TEXTURE_2D);
    const actual=new Uint32Array(w*h),expected=new Uint32Array(w*h);
    for (const [width,height] of [[130,54],[58,58]]) {
      const box={x:(160-width)/2,y:(84-height)/2,width,height,radius:height/2,scale};
      const finishes=[
        {role:"button",pressed:true},{role:"button",pressed:false},
        ...[0,.5,1].map(strength=>({strength})),
        {...lifted,bend:-.12,dispersion:.7,magnification:1.3},
        ...[-20,0,18].map(plateOffsetX=>({...lifted,controlBevel:"tab",bend:-12,
          magnification:1.28,dispersion:.8,plateHeight:height-3,plateWidth:width-7,plateOffsetX})),
      ];
      for (const dark of [false,true]) for (const contrast of [false,true]) for (const finish of finishes) {
        const lens={...box,dark,contrast,...finish};
        const values=lensParameters(lens);
        const flags=values[19];
        if ((flags===16)!==(finish.controlBevel==="tab" && !contrast) ||
            (flags===2)!==(finish.role==="button"))
          throw Error("Unexpected material flags "+flags+" for "+JSON.stringify(lens));
        if (flags===16) report.tabBevels++;
        if (flags===2) report.buttons++;
        gl.bufferData(gl.UNIFORM_BUFFER,values,gl.DYNAMIC_DRAW);
        draw(dock,actual);
        for (const reference of references) {
          draw(reference,expected);
          const i=actual.findIndex((pixel,i)=>pixel!==expected[i]);
          if (i>=0) {
            const rgba=pixels=>new Uint8Array(pixels.buffer,i*4,4).join(",");
            throw Error(`Dock [${rgba(actual)}] differs from ${reference.name} [${rgba(expected)}] `+
              `at (${i%w},${Math.floor(i/w)}) for ${JSON.stringify(lens)}`);
          }
          report.matchedPixels[reference.name]+=actual.length;
        }
        report.cases++;
      }
    }
  }
  return report;
}
