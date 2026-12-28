import {readFile} from "node:fs/promises";
import {create, globals} from "webgpu";
import {controlProfile} from "../../ports/web/dock-lens.mjs";
import {lensParameters} from "../../ports/web/glass.mjs";

const format = "rgba8unorm";
const {GPUBufferUsage, GPUMapMode, GPUTextureUsage} = globals;
const geometry = {
  slider:{width:57, height:37, zoom:1.08, dispersion:.2},
  switch:{width:58, height:38, zoom:1, dispersion:.32},
  picker:{width:104, height:44, zoom:1.025, dispersion:.6},
};

export function heldLens(name, scale, dark, center, midpoint) {
  const {width, height, zoom, dispersion} = geometry[name];
  return {
    role:name === "picker" ? "switch" : name, profiles:controlProfile(name),
    controlBevel:name === "picker" ? "selection" : "track", strength:0, lift:1,
    magnification:zoom, dispersion, dark, scale, width, height, radius:height / 2,
    x:center - width / 2, y:midpoint - height / 2,
  };
}

export function chart(width, height, scale, dark) {
  const colors = dark ? [[29,65,93,255], [40,40,40,255]] : [[158,191,222,255], [210,210,210,255]];
  const data = new Uint8Array(4 * width * height);
  for (let x = 0; x < width; ++x) data.set(colors[Math.floor(x / (10 * scale)) % 2], 4 * x);
  for (let y = 1; y < height; ++y) data.copyWithin(y * width * 4, 0, width * 4);
  return data;
}

// Texture-to-buffer copies require a 256-byte pitch. Copy only the visible
// columns before unmapping so the next frame cannot detach the caller's data.
async function readPixels(buffer, width, height, pitch) {
  const length = pitch * height;
  await buffer.mapAsync(GPUMapMode.READ, 0, length);
  try {
    const mapped = new Uint8Array(buffer.getMappedRange(0, length));
    const row = width * 4;
    if (pitch === row) return mapped.slice();
    const result = new Uint8Array(row * height);
    for (let y = 0; y < height; ++y) {
      result.set(mapped.subarray(y * pitch, y * pitch + row), y * row);
    }
    return result;
  } finally {
    buffer.unmap();
  }
}

// Keep the pipeline and bind group alive for a complete set of frames.
// A new chart needs one upload. Fading the lens reuses the same pixels.
export async function withRenderer(run, shader = new URL("../../shaders/glass.wgsl", import.meta.url)) {
  const code = await readFile(shader, "utf8");
  // Use the packaged Dawn binary with the configured ICD on Linux. Keep
  // the instance local so Node can exit once the study finishes.
  const linux = process.platform === "linux";
  const gpu = create(linux ? ["backend=vulkan"] : []);
  const adapter = await gpu.requestAdapter(linux ? {featureLevel:"compatibility"} : {});
  if (!adapter) throw new Error(linux ? "No Vulkan WebGPU adapter. Check VK_DRIVER_FILES." : "No WebGPU adapter.");
  const device = await adapter.requestDevice();
  let input, output, view, uniform, group, previous, staging;
  try {
    console.log({name:adapter.info.description, vendor:adapter.info.vendor, fallback:adapter.info.isFallbackAdapter});
    device.pushErrorScope("validation");
    const module = device.createShaderModule({code});
    const pipeline = await device.createRenderPipelineAsync({
      layout:"auto",
      vertex:{module, entryPoint:"vertex"},
      fragment:{module, entryPoint:"fragment", targets:[{format}]},
    });
    const sampler = device.createSampler({minFilter:"linear", magFilter:"linear", mipmapFilter:"linear"});
    function render(lens, size, pixels) {
      const [width, height] = size;
      const pitch = Math.ceil(width * 4 / 256) * 256;
      const parameters = lensParameters(lens);
      uniform ??= device.createBuffer({size:parameters.byteLength, usage:GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST});
      if (input?.width !== width || input.height !== height) {
        input?.destroy();
        output?.destroy();
        input = device.createTexture({format, size, usage:GPUTextureUsage.COPY_DST | GPUTextureUsage.TEXTURE_BINDING});
        output = device.createTexture({format, size, usage:GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.COPY_SRC});
        view = output.createView();
        const entries = [input.createView(), sampler, {buffer:uniform}].map((resource, binding) => ({binding, resource}));
        group = device.createBindGroup({layout:pipeline.getBindGroupLayout(0), entries});
        if (!staging || staging.size < pitch * height) {
          staging?.destroy();
          staging = device.createBuffer({size:pitch * height, usage:GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ});
        }
        previous = undefined;
      }
      if (previous !== pixels) {
        device.queue.writeTexture({texture:input}, pixels, {bytesPerRow:width * 4}, size);
        previous = pixels;
      }
      device.queue.writeBuffer(uniform, 0, parameters);
      const encoder = device.createCommandEncoder();
      const pass = encoder.beginRenderPass({colorAttachments:[{view, loadOp:"clear", storeOp:"store"}]});
      pass.setPipeline(pipeline);
      pass.setBindGroup(0, group);
      pass.draw(3);
      pass.end();
      encoder.copyTextureToBuffer({texture:output}, {buffer:staging, bytesPerRow:pitch}, size);
      device.queue.submit([encoder.finish()]);
      return readPixels(staging, width, height, pitch);
    }
    // Keep one readback in flight even if the caller batches requests.
    // If the study throws, drain its queued reads before destroying the device.
    let ready = Promise.resolve();
    function enqueue(...args) {
      ready = ready.then(() => render(...args));
      return ready;
    }
    try {
      await run(enqueue, device);
    } finally {
      await ready;
    }
    const error = await device.popErrorScope();
    if (error) throw new Error(error.message);
  } finally {
    staging?.destroy();
    uniform?.destroy();
    output?.destroy();
    input?.destroy();
    device.destroy();
  }
}
