// Driven by scripts/verify-web-glass.py with the native fixture geometry.
import { chromium, firefox, webkit } from "playwright";
import { readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";

const dir = process.argv[2];
const motion = process.argv.includes("--motion");
const webgl = process.argv.includes("--webgl");
const apple = process.argv.includes("--apple-gpu");
const profile = process.argv.indexOf("--calibration");
const calibration = profile < 0 ? null : await readFile(process.argv[profile + 1], "utf8");
const batches = process.argv.includes("--batches");
const regions = process.argv.includes("--regions");
const materials = process.argv.includes("--materials");
const engine = process.argv.find(arg => arg.startsWith("--engine="))?.slice(9) ?? "chromium";
if (!["chromium","firefox","webkit"].includes(engine) || (!materials && engine !== "chromium"))
  throw Error("Use --materials with --engine=chromium, firefox or webkit");
const inputs = motion || batches || regions || materials ? [] : JSON.parse(await readFile(join(dir, "inputs.json")));
const buttons = inputs.length > 0 && inputs.every(({lens}) => lens.role === "button");
if (apple && (!(motion || buttons) || engine !== "chromium"))
  throw Error("Use --apple-gpu with Chromium motion or button fixtures");
const software = webgl ? ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] : [
  "--enable-unsafe-webgpu", "--use-angle=swiftshader", "--enable-features=Vulkan", "--use-vulkan=swiftshader",
];
const args = engine !== "chromium" ? [] : apple ? ["--enable-gpu"] : software;
const browser = await ({chromium,firefox,webkit})[engine].launch({args});
try {
  const page = await browser.newPage();
  page.on("console", msg => console.warn(msg.text().slice(0, 450)));
  const modules = new Map();
  for (const name of ["glass", "profiles", "parameters", "material", "webgl", "glass-glsl"]) {
    modules.set("/" + name + ".mjs", await readFile(new URL("../../ports/web/" + name + ".mjs", import.meta.url)));
  }
  const shader = await readFile(new URL("../../shaders/glass.wgsl", import.meta.url), "utf8");
  await page.route("http://localhost/**", route => {
    const body = modules.get(new URL(route.request().url()).pathname);
    return route.fulfill(body ? {contentType: "text/javascript", body}
      : {contentType: "text/html", body: "<canvas></canvas>"});
  });
  await page.goto("http://localhost/");
  const adapter = await page.evaluate(async ({code, webgl, calibration, materials}) => {
    if (calibration !== null) {
      const {GlassProfiles} = await import("/profiles.mjs");
      window.profiles = GlassProfiles.parse(calibration);
    }
    window.canvas = document.querySelector("canvas");
    if (webgl) {
      const {openWebGLRenderer} = await import("/webgl.mjs");
      const result = await openWebGLRenderer(canvas, code);
      if (!result.renderer) throw result.error ?? new Error(result.reason);
      window.glass = result.renderer;
      const gl = canvas.getContext("webgl2");
      const info = gl.getExtension("WEBGL_debug_renderer_info");
      return {api: "WebGL 2", renderer: gl.getParameter(info?.UNMASKED_RENDERER_WEBGL ?? gl.RENDERER)};
    }
    const {createGlassRenderer} = await import("/glass.mjs");
    if (materials) {
      const configure = GPUCanvasContext.prototype.configure;
      GPUCanvasContext.prototype.configure = function(settings) {
        window.outputDevice = settings.device;
        return configure.call(this, settings);
      };
    }
    window.glass = await createGlassRenderer(canvas, code, e => window.failure = e.message);
    if (!glass) throw new Error("No WebGPU adapter for the optical comparison");
    const {vendor, architecture, isFallbackAdapter} = glass.adapter;
    return {vendor, architecture, isFallbackAdapter};
  }, {code: shader, webgl, calibration, materials});
  console.log(browser.version(), adapter);
  if (apple && (webgl ? !/ANGLE Metal Renderer: Apple M\d/.test(adapter.renderer) :
    adapter.vendor !== "apple" || !adapter.architecture?.startsWith("metal-") || adapter.isFallbackAdapter !== false)) {
    throw Error("Motion requires an Apple GPU on the active Chromium renderer");
  }
  const info = {[engine]: browser.version(), adapter};
  await writeFile(join(dir, "browser.json"), JSON.stringify(info, null, 2) + "\n");
  // Standalone surfaces omit button shading. Compare buttons with the
  // controls pipeline, and ordinary capsules with both fast paths.
  const compare = inputs.length > 0;
  if (compare) await page.evaluate(async ({code,webgl,buttons}) => {
    window.variants = [];
    for (const mode of buttons ? ["controls"] : [true,"controls"]) {
      const output = document.createElement("canvas");
      const result = webgl
        ? await (await import("/webgl.mjs")).openWebGLRenderer(output,code,undefined,false,undefined,mode)
        : await (await import("/glass.mjs")).openGlassRenderer(output,code,e => window.failure = e.message,
            undefined,undefined,false,mode);
      if (!result.renderer?.useGeneral) throw result.error ?? new Error("Missing standalone pipeline");
      variants.push({mode,output,renderer:result.renderer});
    }
  }, {code:shader,webgl,buttons});
  for (const {id, lens, crop} of inputs) {
    const image = (await readFile(join(dir, id + "-source.png"))).toString("base64");
    const result = await page.evaluate(async ({id, image, lens, crop}) => {
      const source = new Image();
      source.src = "data:image/png;base64," + image;
      await source.decode();
      if (window.failure) throw new Error(window.failure);
      glass.draw(source, {...lens, profiles: window.profiles});
      // Read the drawing buffer before the next presentation.
      const tile = document.createElement("canvas");
      [tile.width, tile.height] = crop.slice(2);
      const ctx = tile.getContext("2d", {willReadFrequently: !!window.variants});
      ctx.drawImage(canvas, ...crop, 0, 0, tile.width, tile.height);
      const data = tile.toDataURL().split(",")[1];
      if (window.variants) {
        const read = () => ctx.getImageData(0, 0, tile.width, tile.height).data;
        const full = read();
        ctx.globalCompositeOperation = "copy";
        for (const {mode,output,renderer} of variants) {
          renderer.draw(source, {...lens, profiles: window.profiles});
          ctx.drawImage(output, ...crop, 0, 0, tile.width, tile.height);
          const offset = read().findIndex((value, i) => value !== full[i]);
          if (offset >= 0) throw new Error(id + " preferStandalone=" + mode + " mismatch at RGBA byte " + offset);
        }
      }
      if (window.failure) throw new Error(window.failure);
      return data;
    }, {id, image, lens, crop});
    await writeFile(join(dir, id + ".png"), Buffer.from(result, "base64"));
  }
  if (compare) {
    await page.evaluate(() => variants.forEach(({renderer}) => renderer.destroy()));
    console.log(inputs.length, buttons ? "controls" : "standalone and controls",
      webgl ? "WebGL 2" : "WebGPU","frames matched the full pipeline");
  }
  if (materials) {
    const report = await page.evaluate(checkMaterials, webgl);
    await writeFile(join(dir, "materials.json"), JSON.stringify({...info, ...report}, null, 2) + "\n");
  } else if (!motion && !calibration && !buttons) {
    if (!regions) console.log("Web glass batches", await page.evaluate(checkBatches, {webgl, batches}));
    const samples = await page.evaluate(checkSampling, {webgl, regions});
    console.log("First snapshot pixels", samples);
    if (regions) await writeFile(join(dir, "sample-regions.json"), JSON.stringify(samples, null, 2) + "\n");
  }
  if (motion) {
    const {captureMotion} = await import("./web-motion.mjs");
    await captureMotion(page, dir);
  }
  await page.evaluate(async () => {
    await new Promise(requestAnimationFrame);
    if (window.failure) throw new Error(window.failure);
    glass.destroy();
  });
} finally {
  await browser.close();
}

// Replace a sparse first snapshot with a full copy and shade every texel
// on first use of a mip. Direct WebGL starts with the full source already.
// Change the artwork between cases so stale pixels cannot pass by accident.
async function checkSampling({webgl, regions}) {
  const source = document.createElement("canvas"), output = document.createElement("canvas");
  const art = source.getContext("2d", {willReadFrequently: true});
  const result = output.getContext("2d", {willReadFrequently: true});
  const proto = webgl ? WebGL2RenderingContext.prototype : GPUCommandEncoder.prototype;
  const key = webgl ? "copyTexSubImage2D" : "copyTextureToTexture";
  const copy = proto[key], begin = proto.beginRenderPass;
  const report = {};
  function check(name, width, height, layers) {
    const direct = webgl && layers.every(layer => !layer.group);
    source.width = output.width = width;
    source.height = output.height = height;
    const phase = Object.keys(report).length;
    for (let x = 0; x < width; x += 7) {
      art.fillStyle = "hsl(" + (x * 13 + phase * 50) + " 80% 46%)";
      art.fillRect(x, 0, 7, height);
    }
    for (let y = phase; y < height; y += 13) {
      art.fillStyle = "rgba(0,0,0,0.7)";
      art.fillRect(0, y, width, 4);
    }
    function draw(full) {
      if (full && direct) {
        // Feed the complete preceding frame back as fresh artwork for
        // each lens. This bypasses all in-place, Y-flipped updates.
        result.drawImage(source, 0, 0);
        for (const lens of layers) {
          glass.draw(output, lens);
          result.drawImage(canvas, 0, 0);
        }
        return result.getImageData(0, 0, width, height).data;
      }
      let first = null;
      try {
        proto[key] = function(...args) {
          // Direct draws upload the source once. Subsequent tile copies
          // hold only intermediate layer writes, not the initial snapshot.
          if (!direct && first === null) {
            first = webgl ? args[6] * args[7] : args[2].width * args[2].height;
            if (full) args = webgl ? [args[0], 0, 0, 0, 0, 0, width, height]
              : [{texture: args[0].texture}, {texture: args[1].texture}, {width, height}];
          }
          return copy.apply(this, args);
        };
        if (full && !webgl) proto.beginRenderPass = function(desc) {
          const pass = begin.call(this, desc);
          if (desc.colorAttachments[0].loadOp === "clear") pass.setScissorRect = () => {};
          return pass;
        };
        glass.draw(source, layers);
      } finally {
        proto[key] = copy;
        if (!webgl) proto.beginRenderPass = begin;
      }
      if (!full) report[name] = {frame: width * height, copied: first ?? 0};
      result.drawImage(canvas, 0, 0);
      return result.getImageData(0, 0, width, height).data;
    }
    const cropped = draw(false), reference = draw(true);
    const mismatch = cropped.findIndex((v, i) => v !== reference[i]);
    if (mismatch >= 0) throw Error(name + " snapshot diverged at byte " + mismatch
      + " (" + cropped[mismatch] + " vs " + reference[mismatch] + ")");
    if (!layers.length) {
      const input = art.getImageData(0, 0, width, height).data;
      if (cropped.some((v, i) => v !== input[i])) throw Error("Empty stack must preserve the source");
    }
    const needsCopy = layers.length > 0 && !direct;
    if (needsCopy !== (report[name].copied > 0)) throw Error(name + " unexpected snapshot");
  }
  const lens = {x: 61.5, y: 57.25, width: 91, height: 38, radius: 19, continuous: true};
  // Actually present a nonempty frame before hiding all lenses. Two draws
  // in the same task miss Chromium's post-presentation buffer discard.
  art.fillRect(0, 0, source.width, source.height);
  glass.draw(source, lens);
  await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  check("empty", 905, 333, []);
  for (const scale of [1, 1.25, 1.5, 2]) {
    // Exercise the tighter footprints without a nearby wide lens hiding
    // a missing blur tap. The reference forces full copies and mip passes.
    check("capsule-" + scale, 905, 333, [{...lens, scale, strength:.5,
      continuous:scale < 1.5, bend:90, dark:scale > 1}]);
    check("thin-" + scale, 905, 333, [{...lens, x:243.25, scale, continuous:false,
      standard:{thickness:"thin", blurScale:1.5}}]);
    check("overlap-" + scale, 905, 333, [
      {...lens, scale, strength: 0},
      {...lens, scale, strength: 1, x: 132, bend: -42, clip: {x: 144, y: 44, width: 47, height: 72}},
      {...lens, scale, strength: 0.5, x: 182, y: 61.75},
      {...lens, scale, x: 300, y: 120, continuous: false, standard: {thickness: "regular"}},
    ]);
  }
  check("edge", 905, 333, [{...lens, x: -12, y: 306, strength: 1},
    {...lens, x: 503, y: 226, width: 188, continuous: false, group: {members: 3}}]);
  if (regions) for (const [index, name] of ["clear", "regular", "frosted"].entries()) {
    const pair = [375, 498].map(x => ({...lens, x, y: 251, scale: 2, strength: index / 2}));
    check(name, 1920, 1080, pair);
    if (report[name].copied >= report[name].frame / 2) throw Error(name + " full snapshot regression");
  }
  return report;
}

// Compare the actual composited pixels to a fresh snapshot per layer.
// Count submitted work separately, so pixel parity alone cannot hide a regression.
async function checkBatches({webgl, batches}) {
  const bitmap = (width, height) => {
    const image = document.createElement("canvas");
    image.width = width;
    image.height = height;
    return image.getContext("2d", {willReadFrequently: true});
  };
  const w = 905, h = 173;
  const source = bitmap(w, h), result = bitmap(w, h), mark = bitmap(96, 50);
  source.fillStyle = "#aaa";
  source.fillRect(0, 0, w, h);
  for (let x = 70; x < w; x += 9) {
    source.fillStyle = "hsl(" + x + " 90% 50%)";
    source.fillRect(x, 0, 5, h);
  }
  mark.fillStyle = "#fff";
  mark.fillRect(18, 15, 60, 20);
  const row = strength => Array.from({length: 4}, (_, i) => ({
    x: 36.5 + i * 210, y: 51, width: 96, height: 50, radius: 25,
    strength, continuous: true, foreground: mark.canvas,
  }));
  const read = () => result.getImageData(0, 0, w, h).data;
  const submit = (input, lenses) => {
    glass.draw(input, lenses);
    result.drawImage(canvas, 0, 0);
  };
  const counters = {};
  function compare(label, lenses, expected) {
    const proto = webgl ? WebGL2RenderingContext.prototype : GPUCommandEncoder.prototype;
    // Direct WebGL frames present the whole canvas once, then flip
    // preceding writes into the snapshot in tiles no larger than 128 px.
    const methods = webgl ? ["copyTexSubImage2D", "generateMipmap", "drawArrays", "scissor", "blitFramebuffer"]
      : ["copyTextureToTexture", "beginRenderPass"];
    const original = methods.map(key => proto[key]);
    const counts = counters[label] = [0, 0];
    let tile;
    try {
      methods.forEach((key, i) => {
        proto[key] = function(...args) {
          if (key === "blitFramebuffer") throw Error(label + " unexpected framebuffer blit");
          if (key === "drawArrays") {
            if (!this.isEnabled(this.SCISSOR_TEST)) counts[0]++;
          } else if (key === "scissor") {
            if (tile && tile.join() !== args.join()) throw Error(label + " misaligned snapshot update");
            tile = undefined;
          } else {
            if (key === "copyTexSubImage2D") {
              const [,level,u,v,x,y,width,height] = args;
              if (tile || level || u || v !== 128-height || width > 128 || height > 128 || !counts[0])
                throw Error(label + " unexpected tile or missing presentation");
              tile = [x,h-y-height,width,height];
            }
            counts[i]++;
          }
          return original[i].apply(this, args);
        };
      });
      submit(source.canvas, lenses);
      if (tile) throw Error(label + " unused tile");
    } finally {
      methods.forEach((key, i) => proto[key] = original[i]);
    }
    if (expected && counts.join() !== expected.join()) throw Error(label + " work changed to " + counts);
    const batched = read();
    result.drawImage(source.canvas, 0, 0);
    for (const lens of lenses) submit(result.canvas, lens);
    const ordered = read();
    const mismatch = ordered.findIndex((v, i) => v !== batched[i]);
    if (mismatch >= 0) throw Error(label + " diverged from ordered draw at byte " + mismatch);
    return batched;
  }

  compare("clear", row(0), [1, webgl ? 0 : 1]);
  const regular = row(0.5);
  const edge = (76 * w + 35) * 4;
  const pixels = compare("regular", regular, [1, webgl ? 1 : 4]);
  if (pixels[edge] >= 170) throw Error("Missing fractional outer keyline");
  submit(source.canvas, {...regular[0], clip: {x: 36, y: 0, width: 96, height: h}});
  if (read()[edge] !== 170) throw Error("Keyline escaped the clip");
  // Sample across two earlier controls and their artwork, then through a
  // clipped, minifying lens. The last frame returns from deep mips to zero.
  compare("overlap", [...regular,
    {x: 34, y: 42, width: 315, height: 82, radius: 40, strength: 1},
    {x: 108, y: 34, width: 95, height: 77, radius: 38, bend: -30,
      clip: {x: 144.5, y: 42, width: 64, height: 90}},
  ]);
  // The panel can cover just the first pair or span the entire toolbar.
  // Keep a distant write alive when a third batch reads it through a lens
  // wide enough to also sample the panel. Test fractional positions on
  // odd-sized filter levels, with foreground pixels on every button.
  // The partial panel reads the first two buttons plus the filter margin
  // of the third, so only the fourth copy can be skipped.
  const panel = {x:34.5, y:42, width:315, height:82, radius:40, strength:1};
  compare("partialRow", [...regular, panel], [4, webgl ? 2 : 9]);
  compare("fullRow", [...regular, {...panel, width:730}], [5, webgl ? 2 : 9]);
  compare("lateReader", [...regular, panel,
    {...panel, x:245.25, width:530, clip:{x:272, y:54, width:472, height:60}}], webgl ? [8, 3] : [6, 14]);
  // Each lens reads prior ink. Only the middle one needs filtered pixels.
  const stack = strengths => strengths.map((strength, i) => ({
    ...row(strength)[0], x: 33.5 + 8 * i, y: 42.25 + 4 * i,
  }));
  compare("oneDeep", stack([0, 0, 1, 0, 0]), [5, webgl ? 1 : 9]);
  // Levels 1–3 must stay current across both Clear draws. The fourth
  // level is first built in the middle, and never needs a sparse update.
  compare("deepAgain", stack([0.5, 0, 1, 0, 0.5]), [5, webgl ? 3 : 21]);
  compare("clearAgain", row(0), [1, webgl ? 0 : 1]);
  // A distant Frosted neighbor forces the same snapshot to contain all
  // four lower levels without changing any pixel under the first lens.
  const {prepareLayers} = await import("/glass.mjs");
  const {GlassProfiles} = await import("/profiles.mjs");
  const profiles = new GlassProfiles();
  profiles.set("frost.scale", 0.1);
  const far = {x: 797, y: 51, width: 96, height: 50, radius: 25, strength: 1};
  for (const [name, depth, options] of [
    ["button", 3, {role: "button"}],
    ["clear button", 0, {role: "button", strength: 0}],
    ["clear button 2x", 0, {role: "button", strength: 0, scale: 2}],
    ["minimum blur", 1, {role: "button", strength: 0, scale: 2.5, profiles}],
    ["joined", 3, {group: {}, strength: .5, dark: true}],
    ["clear join", 0, {group: {}, strength: 0}],
    ["contrast join", 1, {group: {}, strength: .5, contrast: true, profiles}],
    ["inactive", 2, {role: "button", active: false, profiles}],
    ["inactive contrast", 3, {active: false, contrast: true, scale: 2, profiles}],
  ]) {
    const lens = {...far, x: 36.5, y: 28, strength: undefined, ...options};
    const pair = [lens, far];
    const full = prepareLayers(pair, w, h);
    if (prepareLayers(lens, w, h).depth !== depth || full.batches.length !== 1 || full.depth !== 4) {
      throw Error(name + " unexpected filter depth or split batch");
    }
    submit(source.canvas, pair);
    const reference = read();
    submit(source.canvas, lens);
    const mismatch = read().findIndex((v, i) => i % (4 * w) < 4 * 400 && v !== reference[i]);
    if (mismatch >= 0) throw Error(name + " differs from full-depth rendering at byte " + mismatch);
  }
  if (batches) {
    // Exhaust every four-layer ordering on demand. On this 1× fixture
    // Regular uses levels 1–3, Frosted uses 1–4 and Clear only the base.
    for (let n = 0; n < 3 ** 4; n++) {
      const strengths = Array.from({length: 4}, (_, i) => [0, 0.5, 1][Math.floor(n / 3 ** i) % 3]);
      const span = threshold => {
        const indices = strengths.flatMap((s, i) => s >= threshold ? [i] : []);
        return indices.length ? indices.at(-1) - indices[0] + 1 : 0;
      };
      // Each level requires one pass per draw from first to last use inclusive.
      const work = webgl ? strengths.filter(Boolean).length : 4 + 3 * span(0.5) + span(1);
      compare(strengths.join("-"), stack(strengths), [4, work]);
    }
  }
  // Keep the same controls while the background and foreground canvases
  // change in place. Only material changes can cause new uniform uploads.
  glass.releaseFrames();
  const live = row(0.5);
  const proto = webgl ? WebGL2RenderingContext.prototype : GPUQueue.prototype;
  const key = webgl ? "bufferSubData" : "writeBuffer";
  const write = proto[key];
  function redraw(expectedBytes) {
    let bytes = 0;
    try {
      proto[key] = function(...args) {
        bytes += (args[4] ?? args[2].length) * args[2].BYTES_PER_ELEMENT;
        return write.apply(this, args);
      };
      submit(source.canvas, live);
    } finally {
      proto[key] = write;
    }
    if (bytes !== expectedBytes) throw Error("Expected " + expectedBytes + " material bytes, saw " + bytes);
    return read();
  }
  const initial = redraw(4 * 112);
  source.fillStyle = "#142060";
  source.fillRect(0, 0, 150, h);
  const changed = redraw(0);
  const face = (76 * w + 48) * 4;
  if (initial[face] === changed[face]) throw Error("Glass lost the live backdrop");
  mark.fillStyle = "#080808";
  mark.fillRect(18, 15, 60, 20);
  const ink = (76 * w + 80) * 4;
  if (redraw(0)[ink] >= changed[ink]) throw Error("Glass lost the live foreground");
  live[2].x += 0.5;
  redraw(4);
  live[0].strength = 1;
  redraw(36);
  live.reverse();
  redraw(2 * 36 + 2 * 4);
  compare("reordered", live);
  return counters;
}

// Compare the complete output after each submission to the same sequence
// using full writes for every changed slot. Count the actual API arguments.
async function checkMaterials(webgl) {
  const proto = webgl ? WebGL2RenderingContext.prototype : GPUQueue.prototype;
  const method = webgl ? "bufferSubData" : "writeBuffer", write = proto[method];
  const reference = [], frames = [];
  const source = document.createElement("canvas"), output = document.createElement("canvas");
  const art = source.getContext("2d"), ctx = output.getContext("2d",{willReadFrequently:true});
  async function read() {
    const {width,height} = source;
    if (webgl) {
      ctx.drawImage(canvas,0,0);
      return ctx.getImageData(0,0,width,height).data;
    }
    // A synchronous 2D canvas read can return the prior frame in WebKit.
    // Read the texture in the submission's queue before presentation.
    const device = window.outputDevice;
    const buffer = device.createBuffer({size:width*height*4, usage:GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ});
    try {
      const encoder = device.createCommandEncoder();
      encoder.copyTextureToBuffer({texture:canvas.getContext("webgpu").getCurrentTexture()},
        {buffer,bytesPerRow:width*4}, {width,height});
      device.queue.submit([encoder.finish()]);
      await buffer.mapAsync(GPUMapMode.READ);
      return new Uint8Array(buffer.getMappedRange()).slice();
    } finally {
      buffer.destroy();
    }
  }
  for (const full of [true, false]) {
    glass.releaseFrames();
    function resize(width) {
      source.width = output.width = width;
      source.height = output.height = 127;
      for (let x = 0; x < width; x += 7) {
        art.fillStyle = "hsl(" + x * 11 + " 89% 50%)";
        art.fillRect(x, 0, 7, source.height);
      }
    }
    resize(768); // Whole 256-byte rows for the texture readback.
    const lenses = ["slider","switch","button","surface"].map((role,i) =>
      ({role, x:26.5 + 179*i, y:44, width:78, height:38, radius:19}));
    const total = writes => writes.reduce((a,b) => a+b,0);
    async function draw(name, expected) {
      const writes = [];
      try {
        proto[method] = function(buffer, offset, data, start=0, count=data.length) {
          if (start || data.byteLength !== 112) throw Error("Unexpected material layout");
          writes.push(full ? data.byteLength : count * data.BYTES_PER_ELEMENT);
          return full ? write.call(this,buffer,offset,data) : write.apply(this,arguments);
        };
        glass.draw(source,lenses);
      } finally {
        proto[method] = write;
      }
      const pixels = await read();
      if (full) {
        if (name === "horizontal" && !pixels.some((v,i) => v !== reference.at(-1).pixels[i]))
          throw Error("Moving all four controls left the canvas unchanged");
        reference.push({name,pixels,writes});
        return;
      }
      const ref = reference.shift();
      if (ref.name !== name || ref.writes.length !== writes.length || writes.join() !== expected.join())
        throw Error(name + " expected " + expected + " bytes, saw " + writes);
      if (pixels.length !== ref.pixels.length || pixels.some((v,i) => v !== ref.pixels[i]))
        throw Error(name + " changed pixels");
      frames.push({name, writes, fullBytes:total(ref.writes), bytes:total(writes)});
    }
    const all = [112,112,112,112];
    await draw("initial",all);
    await draw("unchanged",[]);
    for (const lens of lenses) lens.x += .5;
    await draw("horizontal",[4,4,4,4]);
    for (const lens of lenses) { lens.y -= .25; lens.x += .5; }
    await draw("diagonal",[8,8,8,8]);
    lenses[0].width += 3;
    lenses[1].height += 2;
    await draw("stretch",[12,16]);
    lenses[2].pressed = true;
    await draw("press",[52]);
    lenses[2].saturation = .6;
    await draw("finish",[100]);
    lenses[0].bend = 0;
    await draw("signed-zero",[28]);
    lenses[3].group = {members:2, shadow:1};
    await draw("join",[112]);
    lenses.reverse();
    await draw("reverse",[112,100,100,112]);
    resize(832);
    await draw("resize",[]);
    glass.releaseFrames();
    await draw("resume",all);
  }
  return {maxRGBAError:0, frames};
}
