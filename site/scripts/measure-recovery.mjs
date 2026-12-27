import {readFile} from "node:fs/promises";
import {checkBackdropReuse} from "./check-backdrop-reuse.mjs";

// PSS apportions shared pages across processes. Only sample processes of
// this Playwright browser. The GPU process includes SwiftShader and its
// caches, so keep it separate from the frame storage requested below.
async function processMemory(session) {
  const totals = {rendererPssBytes:null, gpuProcessPssBytes:null};
  if (process.platform !== "linux") return totals;
  const {processInfo} = await session.send("SystemInfo.getProcessInfo");
  for (const {type,id} of processInfo) {
    const field = type === "renderer" ? "rendererPssBytes" : type === "GPU" ? "gpuProcessPssBytes" : null;
    if (!field) continue;
    try {
      const rollup = await readFile("/proc/" + id + "/smaps_rollup","utf8");
      const pss = rollup.match(/^Pss:\s+(\d+) kB/m);
      if (pss) totals[field] = (totals[field] ?? 0) + Number(pss[1]) * 1024;
    } catch (error) {
      if (!["ENOENT","EACCES","EPERM","ESRCH"].includes(error.code)) throw error;
    }
  }
  return totals;
}

// Single-sampled RGBA8 or BGRA8 images, plus RGB8 for an opaque WebGL
// copy tile. Count each mip. Exclude the swapchain and driver padding.
export function installMeter(gl) {
  function textureBytes(width,height,levels,channels = 4) {
    let bytes = 0;
    for (let level = 0; level < levels; level++) {
      bytes += channels * Math.max(1,width >> level) * Math.max(1,height >> level);
    }
    return bytes;
  }
  const sizes = new WeakMap();
  if (gl) {
    // WebGL handles don't expose their dimensions. Query bindings only
    // during allocations in this optional run, outside the timing tests.
    const proto = WebGL2RenderingContext.prototype;
    // Observe the renderer's own link checks. An extra status query can
    // make the driver wait for compilation and perturb the next draw.
    const setup = window.setupTimes = {};
    const get = proto.getProgramParameter;
    proto.getProgramParameter = function(program,parameter) {
      const result = get.call(this,program,parameter);
      if (parameter === this.LINK_STATUS && result) setup.linked = performance.now();
      return result;
    };
    function watch(name,binding,bytes) {
      const allocate = proto[name];
      proto[name] = function(...args) {
        const result = allocate.apply(this,args);
        sizes.set(this.getParameter(binding),bytes(...args));
        return result;
      };
    }
    watch("bufferData",proto.UNIFORM_BUFFER_BINDING,(_target,size) => size);
    watch("texStorage2D",proto.TEXTURE_BINDING_2D,(_target,levels,format,w,h) =>
      textureBytes(w,h,levels,format === proto.RGB8 ? 3 : 4));
    watch("texImage2D",proto.TEXTURE_BINDING_2D,(_target,_level,_internal,_format,_type,source) =>
      textureBytes(source.width,source.height,1));
  }
  // Count bytes as well as handles. Replacing one texture with a larger
  // allocation would otherwise look like a stable live resource count.
  function storage(live,phase) {
    let buffers = 0, textures = 0;
    for (const [resource,kind] of live) {
      if (kind === "Buffer") buffers += gl ? sizes.get(resource) : resource.size;
      if (kind === "Texture") textures += gl ? sizes.get(resource)
        : textureBytes(resource.width,resource.height,resource.mipLevelCount);
    }
    const cleared = phase === "suspended" || phase === "destroyed";
    if (![buffers,textures].every(size => Number.isSafeInteger(size) && (cleared ? size === 0 : size > 0))) {
      throw Error("Unexpected frame allocation in " + phase + " (" + buffers + " buffer bytes, " + textures + " texture bytes)");
    }
    return {bufferBytes:buffers,textureBytes:textures};
  }
  window.frameBudget = (live,orientation) => {
    const baseline = storage(live,orientation);
    return (phase) => {
      const current = storage(live,phase);
      if (current.bufferBytes !== baseline.bufferBytes || current.textureBytes !== baseline.textureBytes) {
        throw Error("Frame storage changed after " + phase + " (" + orientation + " " +
          JSON.stringify(baseline) + ", got " + JSON.stringify(current) + ")");
      }
    };
  };
  function summarize(phase,times) {
    const samples = times.length;
    const elapsed = t => t.end-t.start;
    times.sort((a,b) => elapsed(a)-elapsed(b));
    const ms = n => +n.toFixed(2);
    const percentile = p => ms(elapsed(times[Math.ceil(p*samples)-1]));
    const firstFrameMs = {samples,p50:percentile(.5),p95:percentile(.95),max:percentile(1)};
    // Report a single observed frame. Marginal percentiles from different
    // cycles cannot explain which stage held up that particular frame.
    const page = phase === "page-restored";
    for (const t of times) {
      const setup = !page ? [] : gl ? [t.linked] : [t.requestAdapter,t.requestDevice,t.createRenderPipelineAsync];
      const marks = [t.start,...setup,t.ready,t.copied,t.end];
      if (!marks.every((v,i) => Number.isFinite(v) && (!i || v >= marks[i-1])))
        throw Error("Missing or stale frame timings on " + t.phase);
    }
    function breakdown(t) {
      const result = {phase:t.phase};
      let at = t.start;
      if (page && gl) {
        result.throughLink = ms(t.linked-at);
        at = t.linked;
      } else if (page) {
        result.throughAdapter = ms(t.requestAdapter-at);
        result.device = ms(t.requestDevice-t.requestAdapter);
        result.pipelines = ms(t.createRenderPipelineAsync-t.requestDevice);
        at = t.createRenderPipelineAsync;
      }
      result.throughDraw = ms(t.ready-at);
      result.canvasCopy = ms(t.copied-t.ready);
      result.pixelRead = ms(t.end-t.copied);
      return result;
    }
    return {firstFrameMs,slowestFrameMs:breakdown(times.at(-1)),lateFramesMs:times.filter(t => t.late).map(breakdown)};
  }
  window.sampleFrameMemory = async (phase,live,times) => {
    await window.recordMemory({phase,...(times && summarize(phase,times)),...storage(live,phase),
      jsHeapBytes:performance.memory.usedJSHeapSize});
  };
}

export async function measureRecoveryMemory(browser,url,src,cycles) {
  const session = await browser.newBrowserCDPSession();
  try {
    console.log(JSON.stringify({chromium:browser.version(),renderer:"SwiftShader",cycles,src}));
    return await checkBackdropReuse(browser,url,src,cycles,async (page,backend) => {
      await page.exposeFunction("recordMemory",async sample => {
        console.log(JSON.stringify({backend,...sample,...await processMemory(session)}));
      });
      await page.evaluate(installMeter,backend === "WebGL 2");
    });
  } finally { await session.detach(); }
}
