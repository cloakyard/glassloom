// One active surface over an app-owned bitmap. Foreground DOM stays outside the pass.
// Keep the 28 floats in shaders/glass.wgsl order. All caller geometry is in CSS pixels.
export function lensParameters({ x, y, width, height, radius, scale = 1,
  strength = 0.5, dark = false, contrast = false, continuous = false,
  bend = 45, brightness = 0, saturation = 1, rim = 1, highlight = 1, halo = 1 }) {
  if (![x, y, width, height, radius, scale, strength, bend, brightness, saturation, rim, highlight, halo].every(Number.isFinite)
    || width <= 0 || height <= 0 || scale <= 0 || radius < 0) {
    throw new RangeError("Invalid glass geometry or finish");
  }
  const s = Math.max(0, Math.min(1, strength));
  const frost = s < 0.5 ? 0.45 + s * 15.1 : 8 + (s - 0.5) * 44;
  return new Float32Array([
    (x + width / 2) * scale, (y + height / 2) * scale, width * scale / 2, height * scale / 2,
    Math.min(radius, width / 2, height / 2) * scale, scale, bend * scale, frost * scale,
    s, Number(dark), 0, Number(contrast), brightness, 0, continuous ? -scale : 0, 1,
    0, 0, 0, 0, 0, rim, highlight, halo, saturation, 0, 0, 0,
  ]);
}

// Generate the four lower-resolution backdrop levels sampled by the desktop pass.
const downsample = `
@group(0) @binding(0) var source: texture_2d<f32>;
@group(0) @binding(1) var linear: sampler;
@fragment fn mip(@builtin(position) p: vec4f) -> @location(0) vec4f {
  let size = max(textureDimensions(source) / 2u, vec2u(1u));
  return textureSampleLevel(source, linear, p.xy / vec2f(size), 0);
}`;

function render(encoder, target, pipeline, bindings) {
  const pass = encoder.beginRenderPass({colorAttachments: [
    {view: target, loadOp: "clear", storeOp: "store", clearValue: [0, 0, 0, 0]},
  ]});
  pass.setPipeline(pipeline);
  pass.setBindGroup(0, bindings);
  pass.draw(3);
  pass.end();
}

// Accept the unmodified text of shaders/glass.wgsl or a lazy loader.
// Only fetch a shader once the browser can use it.
// GPU and validation errors are surfaced to the host so it can restore opaque UI.
export async function createGlassRenderer(canvas, shader, onError = console.error) {
  const adapter = await navigator.gpu?.requestAdapter();
  if (!adapter) return null;
  const context = canvas.getContext("webgpu");
  if (!context) return null;
  const code = typeof shader === "function" ? await shader() : shader;
  const device = await adapter.requestDevice();
  let backdrop, glassGroup, levels, uniform, disposed = false;
  function destroy() {
    if (disposed) return;
    disposed = true;
    context.unconfigure();
    backdrop?.destroy();
    uniform?.destroy();
    device.destroy();
  }
  function failed(error, reason = "gpu-error") {
    if (disposed) return;
    destroy();
    onError(error, reason);
  }
  device.lost.then(info => failed(new Error(info.message || "WebGPU device lost"), "device-lost"));
  device.addEventListener("uncapturederror", event => failed(event.error));
  try {
    const format = navigator.gpu.getPreferredCanvasFormat();
    const module = device.createShaderModule({code});
    const make = (fragment, target) => device.createRenderPipelineAsync({
      layout: "auto", vertex: {module, entryPoint: "vertex"},
      fragment: {...fragment, targets: [{format: target}]},
    });
    const [glass, mip] = await Promise.all([
      make({module, entryPoint: "fragment", constants: {ordinary_surface: true}}, format),
      make({module: device.createShaderModule({code: downsample}), entryPoint: "mip"}, "rgba8unorm"),
    ]);
    if (disposed) throw new Error("Glass initialization interrupted");
    const sampler = device.createSampler({minFilter: "linear", magFilter: "linear", mipmapFilter: "linear"});
    uniform = device.createBuffer({size: 112, usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST});
    context.configure({device, format, alphaMode: "opaque"});

    function resize(width, height) {
      const size = {width, height};
      if (backdrop?.width === width && backdrop.height === height) return;
      if (!width || !height || Math.max(width, height) > device.limits.maxTextureDimension2D) {
        throw new RangeError("Unsupported backdrop dimensions");
      }
      backdrop?.destroy();
      canvas.width = width;
      canvas.height = height;
      const mipLevelCount = Math.min(5, 1 + Math.floor(Math.log2(Math.max(width, height))));
      backdrop = device.createTexture({size, format: "rgba8unorm", mipLevelCount,
        usage: GPUTextureUsage.COPY_DST | GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.RENDER_ATTACHMENT});
      const bind = (pipeline, ...resources) => device.createBindGroup({
        layout: pipeline.getBindGroupLayout(0),
        entries: resources.map((resource, binding) => ({binding, resource})),
      });
      const view = baseMipLevel => backdrop.createView({baseMipLevel, mipLevelCount: 1});
      levels = Array.from({length: mipLevelCount - 1}, (_, i) => ({
        target: view(i + 1), group: bind(mip, view(i), sampler),
      }));
      glassGroup = bind(glass, backdrop.createView(), sampler, {buffer: uniform});
    }

    function draw(source, lens) {
      if (disposed) throw new Error("Glass renderer disposed");
      const values = lensParameters(lens);
      const {width, height} = source;
      resize(width, height);
      device.queue.copyExternalImageToTexture({source}, {texture: backdrop}, {width, height});
      device.queue.writeBuffer(uniform, 0, values);
      const encoder = device.createCommandEncoder();
      for (const level of levels) render(encoder, level.target, mip, level.group);
      render(encoder, context.getCurrentTexture().createView(), glass, glassGroup);
      device.queue.submit([encoder.finish()]);
    }
    return {draw, destroy, adapter: adapter.info};
  } catch (error) {
    destroy();
    throw error;
  }
}
