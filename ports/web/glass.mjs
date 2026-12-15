import {standardFinish} from "./material.mjs";

// Keep the 28 floats in shaders/glass.wgsl order. All caller geometry is in CSS pixels.
// A group joins equal circular members inside the supplied bounds, just like GlassToolbarGroup.
export function lensParameters({x, y, width, height, radius, scale = 1,
  strength = 0.5, dark = false, contrast = false, continuous = false, group, standard,
  bend = 45, brightness = 0, saturation = 1, rim = 1, highlight = 1, halo = 1}) {
  const {members = 2, vertical = false, spacing = 32, falloff = 0,
    filter = 0, diffusion = 0, shadow = 0} = group ?? {};
  const diameter = vertical ? width : height;
  const span = (vertical ? height : width) - diameter;
  if (group) {
    if (continuous || !Number.isSafeInteger(members) || members < 2 || span <= 0 || spacing < 0) {
      throw new RangeError("Invalid circular group");
    }
    radius = diameter / 2;
  }
  if (![x, y, width, height, radius, scale, strength, bend, brightness, saturation, rim, highlight, halo,
        spacing, falloff, filter, diffusion, shadow].every(Number.isFinite)
    || width <= 0 || height <= 0 || scale <= 0 || radius < 0) {
    throw new RangeError("Invalid glass geometry or finish");
  }
  // Zero members selects the flat background branch of the shared shader.
  if (standard !== undefined) {
    if (continuous || group) throw new RangeError("Standard materials use circular corners and no groups");
    const finish = standardFinish(standard, dark, contrast);
    return new Float32Array([
      (x + width / 2) * scale, (y + height / 2) * scale, width * scale / 2, height * scale / 2,
      Math.min(radius, width / 2, height / 2) * scale, scale, 0, finish.blur * scale,
      finish.tint, Number(dark), 0, Number(contrast), finish.tone, 0, 0, 0,
      0, 0, 0, 0, 0, 0, 0, 0, finish.saturation, 0, 0, 0,
    ]);
  }
  const s = Math.max(0, Math.min(1, strength));
  const frost = s < 0.5 ? 0.45 + s * 15.1 : 8 + (s - 0.5) * 44;
  // GPUI stores these four controls as normalized bytes.
  const edge = value => group ? Math.round(255 * Math.max(0, Math.min(1, value))) / 255 : 0;
  return new Float32Array([
    (x + width / 2) * scale, (y + height / 2) * scale, width * scale / 2, height * scale / 2,
    Math.min(radius, width / 2, height / 2) * scale, scale, bend * scale, frost * scale,
    s, Number(dark), 0, Number(contrast), brightness, group ? span * scale / 2 : 0,
    group ? spacing * scale : continuous ? -scale : 0, group ? members : 1,
    0, 0, 0, Number(vertical), edge(diffusion), rim, highlight, halo, saturation,
    edge(falloff), edge(filter), edge(shadow),
  ]);
}

const downsample = `
@group(0) @binding(0) var source: texture_2d<f32>;
@group(0) @binding(1) var linear: sampler;
@fragment fn mip(@builtin(position) p: vec4f) -> @location(0) vec4f {
  let size = max(textureDimensions(source) / 2u, vec2u(1u));
  return textureSampleLevel(source, linear, p.xy / vec2f(size), 0);
}`;

// Optional local artwork paints after its glass and before the next layer samples it.
const foreground = `
struct Box { center: vec2f, halfSize: vec2f }
@group(0) @binding(0) var source: texture_2d<f32>;
@group(0) @binding(1) var linear: sampler;
@group(0) @binding(2) var<uniform> box: Box;
@fragment fn paint(@builtin(position) p: vec4f) -> @location(0) vec4f {
  let uv = (p.xy - box.center) / (2.0 * box.halfSize) + 0.5;
  if any(uv < vec2f(0)) || any(uv >= vec2f(1)) { discard; }
  return textureSampleLevel(source, linear, uv, 0);
}`;

function render(encoder, target, pipeline, bindings, rect) {
  const pass = encoder.beginRenderPass({colorAttachments: [
    {view: target, loadOp: rect ? "load" : "clear", storeOp: "store", clearValue: [0, 0, 0, 0]},
  ]});
  if (rect) pass.setScissorRect(rect.x, rect.y, rect.width, rect.height);
  pass.setPipeline(pipeline);
  pass.setBindGroup(0, bindings);
  pass.draw(3);
  pass.end();
}

function region(left, top, right, bottom, width, height) {
  const x = Math.max(0, Math.floor(left)), y = Math.max(0, Math.floor(top));
  return {x, y, width: Math.min(width, Math.ceil(right)) - x, height: Math.min(height, Math.ceil(bottom)) - y};
}

function layer(lens, width, height) {
  const values = lensParameters(lens);
  const {x, y, scale = 1, clip, group} = lens;
  // Include the keyline, join and optional ten-point exterior shadow.
  const pad = group ? Math.max(1 + values[14] / scale / 4, values[27] ? 10 : 0) : 1;
  let left = x - pad, top = y - pad, right = x + lens.width + pad, bottom = y + lens.height + pad;
  if (clip) {
    if (![clip.x, clip.y, clip.width, clip.height].every(Number.isFinite) || clip.width < 0 || clip.height < 0) {
      throw new RangeError("Invalid glass clip");
    }
    left = Math.max(left, clip.x);
    top = Math.max(top, clip.y);
    right = Math.min(right, clip.x + clip.width);
    bottom = Math.min(bottom, clip.y + clip.height);
  }
  // A clip only limits writes. Round clip edges to pixel centers, including zero-width clips.
  const rect = region(Math.round(left * scale), Math.round(top * scale),
    Math.round(right * scale), Math.round(bottom * scale), width, height);
  return {rect, values, image: lens.foreground};
}

// Both backends use the same material bytes, clipping and layer ordering.
export function prepareLayers(lenses, width, height) {
  return (Array.isArray(lenses) ? lenses : [lenses]).map(l => layer(l, width, height))
    .filter(({rect}) => rect.width > 0 && rect.height > 0);
}

// Accept the unmodified text of shaders/glass.wgsl or a lazy loader.
export async function createGlassRenderer(canvas, shader, onError = console.error) {
  const result = await openGlassRenderer(canvas, shader, onError);
  if ("error" in result) throw result.error;
  return result.renderer ?? null;
}

// Keep the original null/exception contract for direct callers. The surface
// also needs the failed stage, without inspecting localized browser errors.
export async function openGlassRenderer(canvas, shader, onError) {
  if (!globalThis.isSecureContext) return {reason: "insecure-context"};
  if (!navigator.gpu) return {reason: "missing-api"};
  let reason = "adapter-request";
  try {
    let adapter = await navigator.gpu.requestAdapter();
    const compatibility = !adapter;
    if (compatibility) {
      // Some Android GPUs only expose the WebGPU compatibility feature level.
      // Do not retry rejected requests or a failed device/renderer.
      adapter = await navigator.gpu.requestAdapter({featureLevel: "compatibility"});
    }
    if (!adapter) return {reason: "no-adapter"};
    reason = "canvas";
    const context = canvas.getContext("webgpu");
    if (!context) return {reason};
    reason = "shader-load";
    const code = typeof shader === "function" ? await shader() : shader;
    reason = "device-request";
    const device = await adapter.requestDevice();
    reason = "pipeline";
    const renderer = await initialize(canvas, context, code, adapter, device, onError);
    return {renderer, compatibility};
  } catch (error) {
    return {reason, error};
  }
}

async function initialize(canvas, context, code, adapter, device, onError) {
  const slots = [];
  let backdrop, levels, disposed = false;
  function trim(count) {
    while (slots.length > count) {
      const slot = slots.pop();
      slot.uniform.destroy();
      slot.texture?.destroy();
    }
  }
  function destroy() {
    if (disposed) return;
    disposed = true;
    context.unconfigure();
    backdrop?.destroy();
    trim(0);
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
    const make = (fragment, blend) => device.createRenderPipelineAsync({
      layout: "auto", vertex: {module, entryPoint: "vertex"},
      fragment: {...fragment, targets: [{format, blend}]},
    });
    const over = {srcFactor: "one", dstFactor: "one-minus-src-alpha"};
    const [glass, mip, ink] = await Promise.all([
      make({module, entryPoint: "fragment"}),
      make({module: device.createShaderModule({code: downsample}), entryPoint: "mip"}),
      make({module: device.createShaderModule({code: foreground}), entryPoint: "paint"}, {color: over, alpha: over}),
    ]);
    if (disposed) throw new Error("Glass initialization interrupted");
    const sampler = device.createSampler({minFilter: "linear", magFilter: "linear", mipmapFilter: "linear"});
    const usage = GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.COPY_DST;
    context.configure({device, format, alphaMode: "opaque", usage: usage | GPUTextureUsage.COPY_SRC});
    const bind = (pipeline, ...resources) => device.createBindGroup({
      layout: pipeline.getBindGroupLayout(0),
      entries: resources.map((resource, binding) => ({binding, resource})),
    });

    function resize(width, height) {
      if (backdrop?.width === width && backdrop.height === height) return;
      if (!width || !height || Math.max(width, height) > device.limits.maxTextureDimension2D) {
        throw new RangeError("Unsupported backdrop dimensions");
      }
      trim(0);
      backdrop?.destroy();
      canvas.width = width;
      canvas.height = height;
      const mipLevelCount = Math.min(5, 1 + Math.floor(Math.log2(Math.max(width, height))));
      backdrop = device.createTexture({size: {width, height}, format, mipLevelCount,
        usage: usage | GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_SRC});
      const view = baseMipLevel => backdrop.createView({baseMipLevel, mipLevelCount: 1});
      levels = Array.from({length: mipLevelCount - 1}, (_, i) => ({
        target: view(i + 1), group: bind(mip, view(i), sampler),
      }));
    }

    // draw() submits once. Different layers must never alias the last uniform write.
    function prepare(index, values, image) {
      if (!slots[index]) {
        const uniform = device.createBuffer({size: values.byteLength, usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST});
        slots[index] = {uniform, glass: bind(glass, backdrop.createView(), sampler, {buffer: uniform})};
      }
      const slot = slots[index];
      device.queue.writeBuffer(slot.uniform, 0, values);
      if (!image) {
        slot.texture?.destroy();
        slot.texture = slot.ink = null;
      } else {
        const {width, height} = image;
        if (width !== slot.texture?.width || height !== slot.texture.height) {
          slot.texture?.destroy();
          slot.texture = device.createTexture({size: {width, height}, format, usage: usage | GPUTextureUsage.TEXTURE_BINDING});
          slot.ink = bind(ink, slot.texture.createView(), sampler, {buffer: slot.uniform});
        }
        device.queue.copyExternalImageToTexture({source: image}, {texture: slot.texture, premultipliedAlpha: true}, {width, height});
      }
      return slot;
    }

    function draw(source, lenses) {
      if (disposed) throw new Error("Glass renderer disposed");
      const {width, height} = source;
      const layers = prepareLayers(lenses, width, height);
      resize(width, height);
      trim(layers.length);
      device.queue.copyExternalImageToTexture({source}, {texture: backdrop}, {width, height});
      const encoder = device.createCommandEncoder();
      const frame = context.getCurrentTexture();
      const target = frame.createView();
      encoder.copyTextureToTexture({texture: backdrop}, {texture: frame}, {width, height});
      let changed;
      for (const [i, {rect, values, image}] of layers.entries()) {
        const slot = prepare(i, values, image);
        // The previous layer is the only difference between the frame and snapshot.
        if (changed) {
          const {x, y, width, height} = changed;
          encoder.copyTextureToTexture({texture: frame, origin: {x, y}},
            {texture: backdrop, origin: {x, y}}, {width, height});
        }
        let w = width, h = height;
        for (const level of levels) {
          const u = Math.max(1, w >> 1), v = Math.max(1, h >> 1);
          if (changed) {
            // The ratio need not be two on odd-sized levels. Include both linear taps.
            const {x, y, width, height} = changed;
            changed = region((x-1)*u/w, (y-1)*v/h, (x+width+1)*u/w, (y+height+1)*v/h, u, v);
          }
          render(encoder, level.target, mip, level.group, changed);
          w = u;
          h = v;
        }
        render(encoder, target, glass, slot.glass, rect);
        if (slot.ink) render(encoder, target, ink, slot.ink, rect);
        changed = rect;
      }
      device.queue.submit([encoder.finish()]);
    }
    return {draw, destroy, adapter: adapter.info};
  } catch (error) {
    destroy();
    throw error;
  }
}
