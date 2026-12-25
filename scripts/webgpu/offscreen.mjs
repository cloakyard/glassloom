import {readFile} from "node:fs/promises";
import {createNodeDevice, describeNodeAdapter} from "@vgpu/adapter-node";
import {controlProfile} from "../../ports/web/dock-lens.mjs";
import {lensParameters} from "../../ports/web/glass.mjs";

const format = "rgba8unorm";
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

// Keep the pipeline and bind group alive for a complete set of frames.
// A new chart needs one upload. Fading the lens reuses the same pixels.
export async function withRenderer(run, shader = new URL("../../shaders/glass.wgsl", import.meta.url)) {
  const code = await readFile(shader, "utf8");
  const device = await createNodeDevice();
  const {gpu} = device;
  let input, output, uniform, group, previous;
  try {
    console.log(describeNodeAdapter(device.adapterInfo));
    const module = gpu.createShaderModule({code});
    const pipeline = await gpu.createRenderPipelineAsync({
      layout:"auto",
      vertex:{module, entryPoint:"vertex"},
      fragment:{module, entryPoint:"fragment", targets:[{format}]},
    });
    const sampler = gpu.createSampler({minFilter:"linear", magFilter:"linear", mipmapFilter:"linear"});
    await run(async (lens, size, pixels) => {
      const parameters = lensParameters(lens);
      uniform ??= device.createBuffer({size:parameters.byteLength, usage:["uniform", "copy_dst"]});
      if (input?.gpu.width !== size[0] || input.gpu.height !== size[1]) {
        input?.destroy();
        output?.destroy();
        input = device.createTexture({kind:"2d", format, size, usage:["copy_dst", "texture_binding"]});
        output = device.createTexture({kind:"2d", format, size, usage:["render_attachment", "copy_src"]});
        const entries = [input.view, sampler, {buffer:uniform.gpu}].map((resource, binding) => ({binding, resource}));
        group = gpu.createBindGroup({layout:pipeline.getBindGroupLayout(0), entries});
        previous = undefined;
      }
      if (previous !== pixels) {
        gpu.queue.writeTexture({texture:input.gpu}, pixels, {bytesPerRow:size[0] * 4}, size);
        previous = pixels;
      }
      uniform.write(parameters);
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
    });
  } finally {
    uniform?.destroy();
    output?.destroy();
    input?.destroy();
    device.dispose();
  }
}
