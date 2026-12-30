// A controlled compiler experiment. No generated file in the checkout is rewritten.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash,randomInt} from "node:crypto";
import {copyFile,mkdtemp,readdir,rm,writeFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {glassFragment} from "../../../../../../ports/web/glass-glsl.mjs";
import {vertex} from "../../../../../../ports/web/webgl.mjs";
import {lensParameters} from "../../../../../../ports/web/glass.mjs";

const root=fileURLToPath(new URL("../../../../../../",import.meta.url));
const {chromium,webkit}=createRequire(join(root,"site/package.json"))("playwright");
const stock=glassFragment("dock");
let fixed=stock;
// The current dock guard excludes groups, inactive lenses, continuous
// corners and non-tab bevels. Keep the dynamic tab seat and both lips.
for (const [name,value] of Object.entries({members:1,inactive:0,center_offset:0,group_shadow:0})) {
  const field="_group_0_binding_2_fs."+name;
  assert(fixed.includes(field),field);
  fixed=fixed.replaceAll(field,value+".0");
}
for (const name of ["tab","selection","slider","vertical","trio","continuous","group"]) {
  const pattern=new RegExp("bool "+name+" = [^;]+;","g");
  assert.equal(fixed.match(pattern)?.length,1,name);
  fixed=fixed.replace(pattern,"const bool "+name+" = "+["tab","selection"].includes(name)+";");
}

async function pixelCheck() {
  const dir=await mkdtemp(join(tmpdir(),"dock-constants-"));
  try {
    const web=join(root,"ports/web");
    for (const name of await readdir(web)) if (name.endsWith(".mjs"))
      await copyFile(join(web,name),join(dir,name==="glass-glsl.mjs"?"stock.mjs":name));
    await writeFile(join(dir,"glass-glsl.mjs"),
      'import {glassFragment as stock,sourceHash} from "./stock.mjs"; export {sourceHash};\n'+
      'export const glassFragment=v=>v==="dock"?'+JSON.stringify(fixed)+':stock(v);');
    const text=execFileSync(process.execPath,[join(root,"site/scripts/test-dock-pixels.mjs"),dir]);
    const {build,...result}=JSON.parse(text);
    return result;
  } finally {await rm(dir,{recursive:true,force:true})}
}

function draw({vertex,source,material}) {
  const canvas=document.createElement("canvas");
  canvas.width=320;
  canvas.height=164;
  const gl=canvas.getContext("webgl2",{alpha:true,antialias:false,depth:false,stencil:false});
  const ext=gl?.getExtension("WEBGL_debug_renderer_info");
  if (!ext) throw Error("WebGL 2 device unconfirmed");
  const renderer=gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
  const program=gl.createProgram();
  const start=performance.now();
  for (const [kind,text] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,source]]) {
    const shader=gl.createShader(kind);
    gl.shaderSource(shader,text);
    gl.compileShader(shader);
    gl.attachShader(program,shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
  const link=performance.now()-start;
  gl.useProgram(program);
  gl.uniform1f(gl.getUniformLocation(program,"canvasHeight"),canvas.height);
  gl.uniformBlockBinding(program,gl.getUniformBlockIndex(program,"GlassParameters"),0);
  gl.bindBufferBase(gl.UNIFORM_BUFFER,0,gl.createBuffer());
  gl.bufferData(gl.UNIFORM_BUFFER,new Float32Array(material),gl.DYNAMIC_DRAW);
  gl.bindTexture(gl.TEXTURE_2D,gl.createTexture());
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,320,164,0,gl.RGBA,gl.UNSIGNED_BYTE,new Uint8Array(320*164*4).fill(143));
  gl.generateMipmap(gl.TEXTURE_2D);
  gl.disable(gl.DITHER);
  gl.drawArrays(gl.TRIANGLES,0,3);
  const pixel=new Uint8Array(4);
  gl.readPixels(220,81,1,1,gl.RGBA,gl.UNSIGNED_BYTE,pixel);
  const firstRead=performance.now()-start;
  if (gl.getError() || !pixel[3]) throw Error("Missing lens pixel");
  return {renderer,link,firstRead,pixel:[...pixel]};
}

const material=[...lensParameters({x:85,y:14,width:54,height:54,radius:27,scale:2,role:"button"})];
const salt=Number(process.argv[2]??randomInt(100000,900000));
assert(Number.isSafeInteger(salt) && salt>=100000 && salt<900000);
const describe=source=>({bytes:Buffer.byteLength(source),sha256:createHash("sha256").update(source).digest("hex")});
const report={salt,stock:describe(stock),fixed:describe(fixed),pixels:await pixelCheck(),engines:[]};
for (const engine of [webkit,chromium]) {
  const data={engine:engine.name(),samples:[]};
  report.engines.push(data);
  for (let pair=0;pair<8;pair++) {
    const nonce=salt+pair+100*report.engines.length;
    for (const variant of pair%2?["fixed","stock"]:["stock","fixed"]) {
      // Use the same extra expression in the pair. At nonnegative canvas
      // heights its contribution is exactly zero for every fragment.
      const code=variant==="fixed"?fixed:stock;
      const marker="vec4 position = gl_FragCoord;";
      assert(code.includes(marker));
      const source=code.replace(marker,marker+" position.x += min(0.0, canvasHeight + "+nonce+".0);");
      const browser=await engine.launch(engine===chromium?{args:["--enable-gpu"]}:{});
      try {
        data.version=browser.version();
        const page=await browser.newPage();
        const sample={pair,variant};
        for (const phase of ["first","repeat"]) {
          const {renderer,link,firstRead,pixel}=await page.evaluate(draw,{vertex,source,material});
          assert.match(renderer,engine===webkit?/^Apple GPU$/:/ANGLE Metal Renderer: Apple M/);
          data.renderer??=renderer;
          data.pixel??=pixel;
          assert.equal(renderer,data.renderer);
          assert.deepEqual(pixel,data.pixel);
          sample[phase]=[link,firstRead].map(value=>Math.round(value*10)/10);
        }
        data.samples.push(sample);
      } finally {await browser.close()}
    }
  }
}
console.log(JSON.stringify(report,null,2));
