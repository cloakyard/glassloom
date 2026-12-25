// Offscreen optical regression test. Use the shipping WGSL and uniform
// resolver without a DOM, compositor, screenshot crop or browser flags.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {createNodeDevice, describeNodeAdapter} from "@vgpu/adapter-node";
import {controlProfile} from "../../ports/web/dock-lens.mjs";
import {lensParameters} from "../../ports/web/glass.mjs";

// See "Held touch controls" in docs/research.md. Preserve the native
// chart's stripe phase when cropping around each control. The tolerance
// is the measured simulator range rounded outwards to a tenth of a point.
const controls = [
  {name:"slider", width:57, height:37, zoom:1.08, dispersion:.2,
    center:66.25, left:50, right:80, row:9, range:[29.6, 30.3]},
  {name:"switch", width:58, height:38, zoom:1, dispersion:.32,
    center:69, left:60, right:80, row:4, range:[18.1, 18.6]},
  {name:"picker", width:104, height:44, zoom:1.025, dispersion:.6,
    center:56, left:40, right:80, row:9, range:[38.3, 38.9]},
];
const midpoint = 26;
const format = "rgba8unorm";

async function pipelineFor(gpu) {
  const code = await readFile(new URL("../../shaders/glass.wgsl", import.meta.url), "utf8");
  const module = gpu.createShaderModule({code});
  return gpu.createRenderPipelineAsync({
    layout:"auto",
    vertex:{module, entryPoint:"vertex"},
    fragment:{module, entryPoint:"fragment", targets:[{format}]},
  });
}

// Isolate the alternating ten-point stripes from labels and rail tint.
function chart(width, height, scale, dark) {
  const colors = dark ? [[29,65,93,255], [40,40,40,255]] : [[158,191,222,255], [210,210,210,255]];
  const data = new Uint8Array(4 * width * height);
  for (let x = 0; x < width; ++x) data.set(colors[Math.floor(x / (10 * scale)) % 2], 4 * x);
  for (let y = 1; y < height; ++y) data.copyWithin(y * width * 4, 0, width * 4);
  return data;
}

// Centroid of the signed edge gradient, so a one-pixel change to the
// interpolation weights is measurable. Reject missing or reversed edges.
function edge(data, width, scale, dark, x, y) {
  const direction = (x % 20 ? 1 : -1) * (dark ? -1 : 1);
  const line = 4 * width * Math.floor(y * scale) + (dark ? 2 : 0);
  let weight = 0, moment = 0;
  for (let i = (x - 5) * scale + 1; i < (x + 5) * scale; ++i) {
    const p = line + i * 4;
    const slope = Math.max(0, direction * (data[p] - data[p - 4]));
    weight += slope;
    moment += slope * i;
  }
  assert.ok(weight > 10, `Missing stripe edge at (${x}, ${y})`);
  return moment / weight / scale;
}

function heldLens({name, width, height, center, zoom, dispersion}, scale, dark) {
  return {
    role:name === "picker" ? "switch" : name, profiles:controlProfile(name),
    controlBevel:name === "picker" ? "selection" : "track", strength:0, lift:1,
    magnification:zoom, dispersion, dark, scale, width, height, radius:height / 2,
    x:center - width / 2, y:midpoint - height / 2,
  };
}

async function check(device, pipeline, sampler, scale, dark) {
  const {gpu} = device;
  const size = [128 * scale, 2 * midpoint * scale];
  const pixels = chart(...size, scale, dark);
  const input = device.createTexture({kind:"2d", format, size, usage:["copy_dst", "texture_binding"]});
  const output = device.createTexture({kind:"2d", format, size, usage:["render_attachment", "copy_src"]});
  const bytes = lensParameters(heldLens(controls[0], scale, dark)).byteLength;
  const uniform = device.createBuffer({size:bytes, usage:["uniform", "copy_dst"]});
  try {
    gpu.queue.writeTexture({texture:input.gpu}, pixels, {bytesPerRow:size[0] * 4}, size);
    const entries = [input.view, sampler, {buffer:uniform.gpu}].map((resource, binding) => ({binding, resource}));
    const group = gpu.createBindGroup({layout:pipeline.getBindGroupLayout(0), entries});
    async function draw(lens) {
      uniform.write(lensParameters(lens));
      const encoder = gpu.createCommandEncoder();
      const pass = encoder.beginRenderPass({colorAttachments:[{
        view:output.view, loadOp:"clear", storeOp:"store",
      }]});
      pass.setPipeline(pipeline);
      pass.setBindGroup(0, group);
      pass.draw(3);
      pass.end();
      gpu.queue.submit([encoder.finish()]);
      return output.read({mipLevel:0, region:"all"});
    }
    for (const control of controls) {
      const {name, row, left, right, range:[min, max]} = control;
      const lens = heldLens(control, scale, dark);
      const held = await draw(lens);
      const label = `${name} ${dark ? "dark" : "light"} ${scale}×`;
      // The slider's spacing is near unity. A missing lens would pass
      // that check, so require a visible effect and a clean fade too.
      assert.ok(pixels.some((v, i) => Math.abs(v - held[i]) > 15), `${label} did not lift`);
      for (const y of [midpoint - row, midpoint + row]) {
        const position = x => edge(held, size[0], scale, dark, x, y);
        const measured = position(right) - position(left);
        console.log(`${label} y=${y}  ${measured.toFixed(2)} pt`);
        assert.ok(measured >= min && measured <= max,
          `${label} expected ${min}–${max} pt at y=${y}, got ${measured.toFixed(2)}`);
      }
      const fading = await draw({...lens, lensOpacity:.5});
      assert.ok(pixels.every((v, i) => Math.abs(fading[i] - (v + held[i]) / 2) <= 1),
        `${label} did not fade evenly across the face and rim`);
      const released = await draw({...lens, lensOpacity:0});
      assert.ok(pixels.every((value, i) => released[i] === value), `${label} left a visible lens after release`);
    }
  } finally {
    uniform.destroy();
    output.destroy();
    input.destroy();
  }
}

const device = await createNodeDevice();
try {
  console.log(describeNodeAdapter(device.adapterInfo));
  const pipeline = await pipelineFor(device.gpu);
  const sampler = device.gpu.createSampler({minFilter:"linear", magFilter:"linear", mipmapFilter:"linear"});
  for (const scale of [2, 3]) {
    for (const dark of [false, true]) await check(device, pipeline, sampler, scale, dark);
  }
} finally {
  device.dispose();
}
