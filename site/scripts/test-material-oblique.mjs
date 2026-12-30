// Compare the published standard materials with the isolated deep-filter trial.
// Each draw has one fresh source and one material. Never reuse a neighboring
// material's blurred output as the next source.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {mkdir, readdir, readFile, writeFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {gzipSync} from "node:zlib";
import {launch, installAdapterProbe, verifyAdapter} from "./inspect/adapter.mjs";
import {filter, finish, planner} from "../../evidence/verification/material-deep/filter.mjs";

const [input, output, action] = process.argv.slice(2);
assert([undefined, "--time", "--read-often"].includes(action));
const timing = action !== undefined;
const readOften = action !== "--time";
assert(input && output, "Pass a built module parent and a fresh output folder");
const versions = (await readdir(input)).filter(f => /^glassloom-[a-f0-9]{16}$/.test(f));
assert.equal(versions.length, 1);
const dir = resolve(input, versions[0]);
const files = await readdir(dir);
const moduleText = name => readFile(join(dir, name), "utf8");
const glass = await moduleText("glass.mjs");
const material = await moduleText("material.mjs");
const shader = await moduleText(files.find(f => f.endsWith(".wgsl")));
const photos = ["coffee", "brick", "rocket"];
const hash = value => createHash("sha256").update(value).digest("hex");
const report = {
  version:versions[0],
  system:execFileSync("sw_vers", ["-productVersion"], {encoding:"utf8"}).trim(),
  build:execFileSync("sw_vers", ["-buildVersion"], {encoding:"utf8"}).trim(),
  photos:{}, runs:[]
};
await mkdir(output);
for (const photo of photos)
  report.photos[photo] = hash(await readFile("reference/groups/" + photo + ".png"));

async function mount({name, code, photos, readOften}) {
  const {openGlassRenderer, prepareLayers} = await import("/glass.mjs");
  const {thicknesses} = await import("/material.mjs");
  const canvas = document.querySelector("#glass");
  const source = document.createElement("canvas");
  const ctx = source.getContext("2d", readOften ? {willReadFrequently:true} : {});
  const capture = document.createElement("canvas");
  const read = capture.getContext("2d", {willReadFrequently:true});
  const images = {}, errors = [];
  for (const photo of photos) {
    const img = new Image();
    img.src = "/" + photo + ".png";
    await img.decode();
    images[photo] = img;
  }
  const webgl = name === "webgl";
  const result = webgl
    ? await (await import("/webgl.mjs")).openWebGLRenderer(canvas, code)
    : await openGlassRenderer(canvas, code, e => errors.push(String(e)));
  if (!result.renderer) throw result.error || Error(result.reason);
  const gl = webgl && canvas.getContext("webgl2");
  const device = !webgl && canvas.getContext("webgpu").getConfiguration().device;
  if (device) device.addEventListener("uncapturederror", e => errors.push(e.error.message));

  window.run = async ({scale, dark, small, width, slope, photo}) => {
    const w = source.width = 256 * scale, h = source.height = 192 * scale;
    const frames = photo ? 33 : 2 * width * scale + 1;
    const panel = small ? [56,32] : [160,80];
    const lenses = thicknesses.map(thickness => ({
      x:128 - panel[0]/2, y:96 - panel[1]/2, width:panel[0], height:panel[1],
      radius:small ? 8 : 16, scale, dark, standard:{thickness}
    }));
    const depths = lenses.map(lens => prepareLayers(lens, w, h).depth);
    // Retain 32 × 4 source pixels, plus the same patch from each panel.
    // Also record the same exposed corner before and after each draw.
    // Stamping the source could leak a synthetic signal into coarse mips.
    capture.width = 32 * 12;
    capture.height = 4 * frames;
    const x = w/2 - 16, y = h/2 - 2;
    for (let n = 0; n < frames; n++) {
      if (photo) {
        const image = images[photo], t = Math.min(n, 32 - n) - 8;
        ctx.drawImage(image, Math.floor((w - image.width*scale)/2) + 3*t,
          Math.floor((h - image.height*scale)/2) - 2*t,
          image.width*scale, image.height*scale);
      } else {
        const period = width*scale;
        const pixels = ctx.createImageData(w,h);
        const row = new Uint32Array(pixels.data.buffer);
        for (let j=0; j<h; j++) for (let i=0; i<w; i++) {
          row[j*w+i] = Math.floor((i + slope*j + n)/period) & 1 ? 0xffffffff : 0xff000000;
        }
        ctx.putImageData(pixels,0,0);
      }
      read.drawImage(source, x,y,32,4, 0,4*n,32,4);
      read.drawImage(source, 0,0,32,4, 6*32,4*n,32,4);
      for (const [i, lens] of lenses.entries()) {
        result.renderer.draw(source, lens);
        read.drawImage(canvas, x,y,32,4, (i+1)*32,4*n,32,4);
        read.drawImage(canvas, 0,0,32,4, (i+7)*32,4*n,32,4);
      }
    }
    if (device) await device.queue.onSubmittedWorkDone();
    if (errors.length) throw Error(errors.join(", "));
    const rgba = read.getImageData(0,0,capture.width,capture.height).data;
    let text = "";
    for (let i=0; i<rgba.length; i+=8192) text += String.fromCharCode(...rgba.subarray(i, i+8192));
    return {pixels:btoa(text), frames, depths};
  };
  // Time from renderer entry through GPU completion. Prepare a different
  // photo crop before each draw. Verify commands during warm-up only.
  window.time = async scale => {
    const w = source.width = 1024 * scale, h = source.height = 600 * scale;
    const layers = thicknesses.map(thickness => ({
      x:432, y:260, width:160, height:80, radius:16, scale, standard:{thickness}
    }));
    const operations = [];
    let counts;
    const draw = async i => {
      ctx.drawImage(images.rocket, (i-50)*scale, (i-60)*scale, w + scale*120, h + scale*120);
      const t = performance.now();
      result.renderer.draw(source,layers[i%5]);
      await device.queue.onSubmittedWorkDone();
      return Math.round((performance.now() - t)*1000);
    };
    for(let i=0; i<10; i++) await draw(i);
    function watch(prototype, key, record) {
      const previous = prototype[key];
      prototype[key] = function(...args) {
        record(...args);
        return previous.apply(this, args);
      };
      return () => {prototype[key] = previous;};
    }
    const restore = [
      watch(GPUQueue.prototype, "copyExternalImageToTexture", (src,dst,size) => {
        counts.upload.push(size.width*size.height);
      }),
      watch(GPUCommandEncoder.prototype, "copyTextureToTexture", (src,dst,size) => {
        counts.copy.push(size.width*size.height);
      }),
      watch(GPUCommandEncoder.prototype, "beginRenderPass", () => counts.passes++)
    ];
    try {
      for (let i=10; i<15; i++) {
        counts = {upload:[], copy:[], passes:0};
        await draw(i);
        operations.push(counts);
      }
    } finally {
      for (const reset of restore) reset();
    }
    const microseconds = [];
    for (let i=15; i<45; i++) microseconds.push(await draw(i));
    if (errors.length) throw Error(errors.join(", "));
    return {operations, microseconds};
  };
  const gpu = webgl ? gl.getParameter(gl.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL) : null;
  return {thicknesses,gpu};
}

const browser = await launch("hardware");
try {
  report.browser = browser.version();
  report.adapter = (await (await browser.newBrowserCDPSession()).send("SystemInfo.getInfo")).gpu.devices[0].deviceString;
  const pages = {};
  for (const name of timing ? ["base","deep"] : ["base","deep","webgl"]) {
    const trial = name === "deep";
    const changed = {
      "glass.mjs": trial ? planner(glass) : glass,
      "material.mjs": trial ? finish(material,name) : material
    };
    const code = trial ? filter(shader,name) : shader;
    const page = await browser.newPage({viewport:{width:640,height:480}});
    if (name !== "webgl") await installAdapterProbe(page,"hardware");
    await page.route("**/*", route => {
      const file = new URL(route.request().url()).pathname.slice(1);
      if (file === "") return route.fulfill({contentType:"text/html",body:'<canvas id="glass"></canvas>'});
      if (photos.some(photo => photo + ".png" === file))
        return route.fulfill({path:join("reference/groups",file),contentType:"image/png"});
      if (!files.includes(file) || !file.endsWith(".mjs")) return route.abort();
      const src = Object.hasOwn(changed,file) ? {body:changed[file]} : {path:join(dir,file)};
      return route.fulfill({...src,contentType:"text/javascript"});
    });
    await page.goto("http://127.0.0.1/");
    const {thicknesses,gpu} = await page.evaluate(mount,{name,code,photos,readOften});
    const adapter = gpu ?? await verifyAdapter(page, "hardware");
    if (gpu) assert.match(adapter,/ANGLE Metal Renderer: Apple M/);
    else assert.equal(adapter.vendor,"apple");
    const info = {name,thicknesses,adapter,shader:hash(code),glass:hash(changed["glass.mjs"]),
      material:hash(changed["material.mjs"]), captures:[]};
    report.runs.push(info);
    if (timing) {
      pages[name] = page;
      continue;
    }
    for (const scale of [1,1.5,2]) for (const dark of [false,true]) {
      for (const small of [false,true]) {
        const scenes = [1,-1].flatMap(slope => [4,8,14,20].map(width => ({width,slope})));
        for (const pattern of [...scenes,...photos.map(photo => ({photo}))]) {
          const scene = {scale,dark,small,...pattern};
          const {pixels, ...data} = await page.evaluate(scene => window.run(scene), scene);
          const bytes = Buffer.from(pixels,"base64");
          const file = name + "-" + info.captures.length + ".rgba.gz";
          await writeFile(join(output,file),gzipSync(bytes,{level:9}));
          info.captures.push({...scene,...data,file,sha256:hash(bytes)});
        }
        console.error(name,scale,dark,small,info.captures.length);
      }
    }
    assert.deepEqual(await page.pageErrors(),[]);
    await page.close();
  }
  if (timing) {
    report.readOften = readOften;
    report.timing = [];
    for (const scale of [1,1.5,2]) for (let pair=0; pair<8; pair++) {
      for (const name of pair % 2 ? ["deep","base"] : ["base","deep"]) {
        const page = pages[name];
        const result = await page.evaluate(s => window.time(s), scale);
        assert.deepEqual(await page.pageErrors(),[]);
        report.timing.push({scale, pair, name,...result});
      }
    }
  }
  await writeFile(join(output, timing ? "timing.json" : "capture.json"),JSON.stringify(report,null,2)+"\n");
} finally {
  await browser.close();
}
