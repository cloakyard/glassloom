// WebGL 2 uses the generated GLSL for the same material as WebGPU. Keep all
// intermediate rows top-first, including local artwork and layer snapshots.
import {getWebGLContext, intersects, materialPrefix, overlayCopies, planSnapshot, prepareArtwork, prepareLayers, resizeCanvas, sameForeground, writeBounds} from "./glass.mjs";
import {glassFragment, sourceHash} from "./glass-glsl.mjs";

export const vertex = `#version 300 es
void main() {
  gl_Position = vec4(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0, 0.0, 1.0);
}`;
const foreground = `#version 300 es
precision highp float;
uniform highp sampler2D artwork;
uniform vec4 box;
uniform float canvasHeight;
out vec4 color;
void main() {
  vec2 position = gl_FragCoord.xy;
  if (canvasHeight > 0.0) position.y = canvasHeight - position.y;
  vec2 uv = (position - box.xy) / (2.0 * box.zw) + 0.5;
  if (any(lessThan(uv, vec2(0))) || any(greaterThanEqual(uv, vec2(1)))) discard;
  color = textureLod(artwork, uv, 0.0);
}`;

// The snapshot uses top-first rows. Fetch the original texels, even when
// the previous frame left several blur levels available on this texture.
const backdrop = `#version 300 es
precision highp float;
uniform highp sampler2D source;
uniform highp ivec2 origin;
out vec4 color;
void main() {
  ivec2 p = ivec2(gl_FragCoord.xy) - origin;
  p.y = textureSize(source, 0).y - 1 - p.y;
  color = texelFetch(source, p, 0);
}`;

function compile(gl, type, code) {
  const shader = gl.createShader(type);
  if (!shader) throw new Error("Cannot allocate WebGL shader");
  try {
    gl.shaderSource(shader, code);
    gl.compileShader(shader);
    return shader;
  } catch (error) {
    gl.deleteShader(shader);
    throw error;
  }
}

function link(gl, sharedVertex, source) {
  const result = gl.createProgram();
  if (!result) throw new Error("Cannot allocate WebGL program");
  try {
    gl.attachShader(result, sharedVertex);
    const fragment = compile(gl, gl.FRAGMENT_SHADER, source);
    try {
      gl.attachShader(result, fragment);
    } finally {
      gl.deleteShader(fragment); // Attached stages live until their program is freed.
    }
    gl.linkProgram(result);
    return result;
  } catch (error) {
    gl.deleteProgram(result);
    throw error;
  }
}

// Querying COMPILE_STATUS after each shader serializes the driver work.
// A linked program already proves that both stages compiled successfully.
function checkLink(gl, program, stage) {
  if (gl.getProgramParameter(program, gl.LINK_STATUS)) return;
  if (gl.isContextLost()) throw new Error("WebGL context lost while linking " + stage);
  const errors = [gl.getProgramInfoLog(program)];
  for (const shader of gl.getAttachedShaders(program) ?? []) errors.push(gl.getShaderInfoLog(shader));
  throw new Error("Cannot link WebGL " + stage + " program. " + errors.filter(Boolean).join("\n"));
}

// Only COMPLETION_STATUS_KHR can tell us whether the link has finished
// without blocking. Elsewhere wait for the preceding commands to drain.
// A fence doesn't guarantee that the final LINK_STATUS query won't block.
async function waitForLink(gl, program, extension, signal) {
  const fence = extension ? null : gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0);
  const ready = () => extension ? gl.getProgramParameter(program, extension.COMPLETION_STATUS_KHR)
    : !fence || gl.clientWaitSync(fence, 0, 0) !== gl.TIMEOUT_EXPIRED;
  try {
    if (extension && ready()) return;
    gl.flush();
    await new Promise((resolve, reject) => {
      let frame, timer;
      function abort() {
        if (frame !== undefined) cancelAnimationFrame(frame);
        clearTimeout(timer);
        reject(signal.reason);
      }
      function poll() {
        try {
          if (!gl.isContextLost() && !ready()) {
            if (typeof requestAnimationFrame === "function") frame = requestAnimationFrame(poll);
            else timer = setTimeout(poll, 16);
            return;
          }
          resolve();
        } catch (error) { reject(error); }
        signal?.removeEventListener("abort", abort);
      }
      signal?.throwIfAborted();
      signal?.addEventListener("abort", abort, {once:true});
      // A warm link can finish before the next animation frame.
      timer = setTimeout(poll, 0);
    });
  } finally {
    if (fence) gl.deleteSync(fence);
  }
}

// Keep only the immutable string that matched the generated GLSL. A custom
// loader can return different bytes on any subsequent device or page restore.
let verifiedSource;
class UnsupportedPass extends Error {}
class UnsupportedLayerCopy extends UnsupportedPass {}

export async function openWebGLRenderer(canvas, shader, signal, overlay = false, context, standalone = false, options = {}) {
  let reason = "webgl-context";
  try {
    signal?.throwIfAborted();
    const gl = context ?? getWebGLContext(canvas,overlay);
    if (!gl) return {reason};
    // Never substitute the stock material for a custom or stale shader.
    reason = "shader-load";
    const code = typeof shader === "function" ? await shader() : shader;
    signal?.throwIfAborted();
    if (typeof code !== "string") return {reason: "webgl-source"};
    if (code !== verifiedSource) {
      const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(code));
      signal?.throwIfAborted();
      const hash = Array.from(new Uint8Array(digest), n => n.toString(16).padStart(2, "0")).join("");
      if (hash !== sourceHash) return {reason: "webgl-source"};
      verifiedSource = code;
    }
    reason = "webgl-pipeline";
    const alpha = overlay && gl.getContextAttributes().alpha;
    try {
      return {renderer: await initialize(gl, canvas, alpha, signal, standalone, options)};
    } catch (error) {
      // On iOS a resize during context loss can leave INVALID_VALUE
      // pending even before the first call on the restored context.
      // initialize has disposed the failed programs. Relink once on
      // this context, before any textures, and verify the new setup.
      if (!options.restored || !(error instanceof UnsupportedPass) ||
          error.code !== gl.INVALID_VALUE || signal?.aborted || gl.isContextLost()) throw error;
      console.warn("Glassloom rebuilding restored WebGL pipeline", "webgl-pipeline", error);
      return {renderer: await initialize(gl, canvas, alpha, signal, standalone, options)};
    }
  } catch (error) {
    return {reason, error};
  }
}

async function initialize(gl, canvas, overlay, signal, standalone, {lowMemory = false, warmArtwork = false}) {
  const tex = gl.TEXTURE_2D, block = gl.UNIFORM_BUFFER;
  const limit = Math.min(gl.getParameter(gl.MAX_TEXTURE_SIZE), gl.getParameter(gl.MAX_RENDERBUFFER_SIZE),
    ...gl.getParameter(gl.MAX_VIEWPORT_DIMS));
  const alignment = gl.getParameter(gl.UNIFORM_BUFFER_OFFSET_ALIGNMENT);
  const bytes = 28 * Float32Array.BYTES_PER_ELEMENT;
  const stride = Math.ceil(bytes / alignment) * alignment;
  const materials = [];
  const images = new Map();
  const releaseImage = entry => gl.deleteTexture(entry.handle);
  let capacity = 0, bound = -1, pass = 0;
  let sharedVertex, glass, ink, copy, box, uniforms, frame, target, snapshot, artwork;
  let tile, tileSide, copyOrigin;
  let glassHeight, inkHeight, lastHeight = 0, lastInkHeight = 0;
  let snapshotFrame, retained, filteredDepth = 0, capacityLevels = 0, snapshotDepth;
  // Try the canvas and one snapshot first, even on a 1x retry. Reserve
  // a separate full-size target for devices that reject the flipped copy.
  let fullOverlay = false;
  let verifyRecovery = lowMemory;
  const damage = [];
  let width = 0, height = 0, disposed = false;
  let cancelConfirmation;
  // A successful submission can still lose the context while the driver
  // executes the first draw. Confirm that one frame asynchronously, without
  // a pixel transfer, gl.finish(), or another render of an idle surface.
  function confirmFrame(ready) {
    if (cancelConfirmation || disposed) return;
    const fence = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE,0);
    if (!fence) return;
    const deadline = performance.now()+15000;
    let tick = requestAnimationFrame(poll);
    cancelConfirmation = () => {
      cancelAnimationFrame(tick);
      gl.deleteSync(fence);
      cancelConfirmation = undefined;
    };
    function poll() {
      const status = gl.clientWaitSync(fence,0,0);
      if (status===gl.TIMEOUT_EXPIRED && performance.now()<deadline) {
        tick = requestAnimationFrame(poll);
        return;
      }
      cancelConfirmation();
      if (status===gl.ALREADY_SIGNALED || status===gl.CONDITION_SATISFIED) ready();
    }
  }
  function releaseTarget() {
    // A framebuffer keeps its attachment alive even after deleteTexture.
    gl.deleteFramebuffer(frame);
    gl.deleteTexture(target);
    frame = target = undefined;
  }
  function releaseMaterials() {
    if (uniforms) gl.deleteBuffer(uniforms);
    uniforms = undefined;
    capacity = materials.length = 0;
    bound = -1;
  }
  function releaseFrames() {
    cancelConfirmation?.();
    releaseTarget();
    releaseMaterials();
    gl.deleteFramebuffer(snapshotFrame);
    for (const entry of images.values()) releaseImage(entry);
    images.clear();
    retained = undefined;
    damage.length = 0;
    gl.deleteTexture(snapshot);
    gl.deleteTexture(tile);
    gl.deleteTexture(artwork?.handle);
    snapshotFrame = snapshot = tile = artwork = undefined;
    capacityLevels = filteredDepth = 0;
  }
  function destroy() {
    if (disposed) return;
    disposed = true;
    if (glassHeight) gl.useProgram(null);
    gl.deleteProgram(glass);
    gl.deleteProgram(ink);
    gl.deleteProgram(copy);
    if (sharedVertex) gl.deleteShader(sharedVertex);
    releaseFrames();
  }
  function check(stage = "glass pass", Unsupported = UnsupportedPass) {
    if (gl.isContextLost()) throw new Error("WebGL context lost");
    const code = gl.getError();
    if (code === gl.NO_ERROR) return;
    const message = "WebGL " + stage + " failed (0x" + code.toString(16) + ")";
    if (code === gl.OUT_OF_MEMORY) throw Object.assign(new Error(message), {webglOutOfMemory:true});
    if (code === gl.INVALID_OPERATION || code === gl.INVALID_FRAMEBUFFER_OPERATION || code === gl.INVALID_VALUE)
      throw Object.assign(new Unsupported(message), {code});
    throw new Error(message);
  }
  function texture(levels, w = width, h = height, format = gl.RGBA8) {
    const handle = gl.createTexture();
    if (!handle) throw new Error("Cannot allocate glass texture");
    gl.bindTexture(tex, handle);
    gl.texParameteri(tex, gl.TEXTURE_MIN_FILTER, levels > 1 ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR);
    gl.texParameteri(tex, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(tex, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(tex, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    if (levels) {
      gl.texParameteri(tex, gl.TEXTURE_MAX_LEVEL, levels - 1);
      gl.texStorage2D(tex, levels, format, w, h);
    }
    return handle;
  }
  // GL uploads and draws are ordered. A single scratch texture suffices
  // for live inputs, even across keyed symbols and multiple glass passes.
  function bindArtwork(image, content, entry, liveImage, early = false) {
    entry ??= artwork ??= {};
    if (entry.handle) gl.bindTexture(tex, entry.handle);
    else entry.handle = texture(0);
    if (content ? sameForeground(entry.content, content) : liveImage === image) return;
    // Canvas dimensions describe the actual pixel source. For other media,
    // the displayed dimensions can differ from the decoded frame.
    const canvas = typeof image.getContext === "function";
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
    try {
      if (canvas && entry.storageWidth === image.width && entry.storageHeight === image.height) {
        gl.texSubImage2D(tex, 0, 0, 0, gl.RGBA, gl.UNSIGNED_BYTE, image);
      } else {
        gl.texImage2D(tex, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
        entry.storageWidth = canvas ? image.width : undefined;
        entry.storageHeight = canvas ? image.height : undefined;
      }
      // The next batch may read the canvas back into the snapshot. Restore
      // both bindings after the browser's image transfer, before drawing ink.
      if (!early) gl.bindFramebuffer(gl.FRAMEBUFFER, frame ?? null);
      entry.content = content;
    } finally {
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    }
  }
  function bindSnapshot(binding = gl.READ_FRAMEBUFFER) {
    // The direct pass binds both sides to the canvas after each image
    // transfer. Keep its read side through the intervening layer copies.
    // Snapshot reads can also happen before the pass, during a resize.
    if (!snapshotFrame) {
      snapshotFrame = gl.createFramebuffer();
      if (!snapshotFrame) throw new Error("Cannot allocate backdrop framebuffer");
      gl.bindFramebuffer(binding, snapshotFrame);
      gl.framebufferTexture2D(binding, gl.COLOR_ATTACHMENT0, tex, snapshot, 0);
    } else gl.bindFramebuffer(binding, snapshotFrame);
    if (binding === gl.READ_FRAMEBUFFER) gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, frame ?? null);
  }
  function resize(w, h) {
    if (!w || !h || Math.max(w, h) > limit) throw new RangeError("Unsupported backdrop dimensions");
    width = w;
    height = h;
    resizeCanvas(canvas, w, h);
    if (gl.drawingBufferWidth !== w || gl.drawingBufferHeight !== h) throw new Error("WebGL canvas was clamped");
    gl.viewport(0, 0, w, h);
    gl.deleteFramebuffer(snapshotFrame);
    releaseTarget();
    gl.deleteTexture(snapshot);
    // Keep a useful transfer tile across neighbouring resize steps.
    if (tile && tileSide > 128 && 8*tileSide*tileSide > w*h) {
      gl.deleteTexture(tile);
      tile = undefined;
    }
    snapshotFrame = retained = snapshot = undefined;
    capacityLevels = 0;
  }
  function prepareTarget(direct) {
    if (direct) {
      if (frame) releaseTarget();
      return;
    }
    // Only joined contours need the original derivative direction.
    if (target) return;
    if (!frame) frame = gl.createFramebuffer();
    if (!frame) throw new Error("Cannot allocate glass framebuffer");
    gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
    target = texture(1);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, tex, target, 0);
    if (gl.checkFramebufferStatus(gl.FRAMEBUFFER) !== gl.FRAMEBUFFER_COMPLETE) {
      throw new Error("Incomplete glass framebuffer");
    }
  }
  function growSnapshot(levels, direct) {
    // A retained composite may include several lower panels. Copy its
    // base on the GPU and regenerate the deeper blur in the usual pass.
    const copy = retained?.reuse;
    if (copy) bindSnapshot();
    const previous = snapshot;
    snapshot = texture(levels);
    snapshotDepth = levels - 1;
    if (copy) {
      for (const rect of retained.parts ?? [retained.region ?? {x:0, y:0, width, height}]) {
        gl.copyTexSubImage2D(tex, 0, rect.x, rect.y, rect.x, rect.y, rect.width, rect.height);
      }
    }
    if (snapshotFrame) {
      gl.deleteFramebuffer(snapshotFrame);
      snapshotFrame = undefined;
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, direct ? null : frame);
    }
    gl.deleteTexture(previous);
    capacityLevels = levels;
    filteredDepth = 0;
  }
  function present({x, y, width:w, height:h}) {
    gl.blitFramebuffer(x, y, x+w, y+h, x, height-y, x+w, height-y-h, gl.COLOR_BUFFER_BIT, gl.NEAREST);
  }
  // A flipped canvas-to-snapshot blit can trigger Chromium's feedback
  // check even with separate bindings. Reuse one small texture and the
  // presentation shader. Never sample the attached snapshot while writing.
  function copyTiles(updates) {
    // Each tile switches from copying the canvas to drawing the snapshot.
    // Amortize that handoff for large overlapping panels at 2× and 3×.
    // Grow only on demand, never during a low-memory retry. Above the
    // 128 px minimum, cap scratch storage at 1/8 of the source and 1 MiB.
    let side = tile ? tileSide : 128;
    if (!lowMemory && side < 512) {
      for (const {width:w,height:h} of updates) {
        // A long, narrow strip alone doesn't justify a bigger texture.
        while (side < 512 && w*h > side*side && 8*(side*2)**2 <= width*height) side *= 2;
        if (side === 512) break;
      }
    }
    if (!tile || side !== tileSide) {
      gl.deleteTexture(tile);
      // An RGB default framebuffer cannot be copied into RGBA storage.
      tile = texture(1, side, side, gl.getContextAttributes()?.alpha === false ? gl.RGB8 : gl.RGBA8);
      tileSide = side;
    }
    gl.bindTexture(tex, tile);
    bindSnapshot(gl.DRAW_FRAMEBUFFER);
    gl.useProgram(copy);
    for (const rect of updates) {
      const right = rect.x + rect.width, bottom = rect.y + rect.height;
      for (let y = rect.y; y < bottom; y += side) {
        const h = Math.min(side, bottom - y);
        for (let x = rect.x; x < right; x += side) {
          const w = Math.min(side, right - x);
          // Align a partial tile with its top edge. Only these newly
          // copied texels can be reached inside the destination scissor.
          gl.copyTexSubImage2D(tex, 0, 0, side - h, x, height - y - h, w, h);
          gl.scissor(x, y, w, h);
          gl.uniform2i(copyOrigin, x, y);
          gl.drawArrays(gl.TRIANGLES, 0, 3);
        }
      }
    }
    gl.uniform2i(copyOrigin, 0, 0);
    gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, null);
    gl.bindTexture(tex, snapshot);
    gl.useProgram(glass);
  }
  function updateSnapshot(updates, direct) {
    if (!updates.length) return;
    if (direct && !overlay) {
      copyTiles(updates);
    } else if (direct) {
      // Canvas rows run bottom-first. Flip the previous batch's writes
      // back into the snapshot without allocating an intermediate frame.
      // A blit obeys the last draw scissor, which can belong to a sibling.
      gl.disable(gl.SCISSOR_TEST);
      bindSnapshot(gl.DRAW_FRAMEBUFFER);
      for (const {x, y, width:w, height:h} of updates) {
        gl.blitFramebuffer(x, height-y, x+w, height-y-h, x, y, x+w, y+h, gl.COLOR_BUFFER_BIT, gl.NEAREST);
      }
      gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, null);
      gl.enable(gl.SCISSOR_TEST);
    } else {
      for (const {x, y, width:w, height:h} of updates) {
        gl.copyTexSubImage2D(tex, 0, x, y, x, y, w, h);
      }
    }
    filteredDepth = 0;
  }
  // Pack all labels into a single asynchronous read. A zero-timeout fence
  // keeps slow frames off the input path, even on a software adapter.
  function readback(size) {
    const buffer = gl.createBuffer();
    if (!buffer) return;
    gl.bindBuffer(gl.PIXEL_PACK_BUFFER, buffer);
    gl.bufferData(gl.PIXEL_PACK_BUFFER, size, gl.STREAM_READ);
    return {buffer, bytes:new Uint8Array(size), release:() => gl.deleteBuffer(buffer)};
  }
  function sample(request) {
    const area = request.reserve(gl, readback);
    if (!area) return request.finish();
    const {buffer, bytes} = area;
    const pack = gl.PIXEL_PACK_BUFFER;
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, null);
    gl.bindBuffer(pack, buffer);
    for (const {x,y,width,height,offset} of request.copies) {
      gl.readPixels(x, canvas.height-y-height, width, height, gl.RGBA, gl.UNSIGNED_BYTE, offset);
    }
    gl.bindBuffer(pack, null);
    const fence = gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE, 0);
    gl.flush();
    let tick;
    request.cancel = () => {
      cancelAnimationFrame(tick);
      gl.deleteSync(fence);
    };
    function poll() {
      const status = fence && gl.clientWaitSync(fence, 0, 0);
      if (status === gl.TIMEOUT_EXPIRED) { tick = requestAnimationFrame(poll); return; }
      const ready = status && status !== gl.WAIT_FAILED;
      if (ready) {
        gl.bindBuffer(pack, buffer);
        gl.getBufferSubData(pack, 0, bytes, 0, request.size);
        gl.bindBuffer(pack, null);
      }
      request.cancel();
      request.finish(ready ? bytes : undefined, false, true);
    }
    tick = requestAnimationFrame(poll);
    request.submitted();
  }
  function bindInk() {
    checkLink(gl, ink, "foreground");
    box = gl.getUniformLocation(ink, "box");
    inkHeight = gl.getUniformLocation(ink, "canvasHeight");
  }
  function draw(source, lenses, painting, inspect, reuseOutput = false, current) {
    if (disposed) throw new Error("Glass renderer disposed");
    const plan = prepareLayers(lenses, source.width, source.height, overlay || painting !== undefined, inspect, current);
    if (!plan) return false;
    const {batches, depth, request} = plan;
    if (overlay && !batches.length) {
      releaseFrames();
      return false;
    }
    // Dynamic artwork and layers added after setup still work on demand.
    let count = 0;
    for (const {layers, lensCount} of batches) {
      count += lensCount;
      if (!ink && layers.some(layer => layer.image)) {
        ink = link(gl, sharedVertex, foreground);
        bindInk();
      }
    }
    if (!snapshot || source.width !== width || source.height !== height || (!batches.length && capacityLevels > 1)) {
      resize(source.width, source.height);
    }
    try {
      render(source, batches, depth, count, painting, reuseOutput, request);
    } catch (error) {
      // An artwork upload can throw between enabling the lens clip and
      // restoring the pass. A retry can reuse this exact canvas context.
      gl.disable(gl.SCISSOR_TEST);
      gl.disable(gl.BLEND);
      // A linked program doesn't guarantee that the driver supports
      // subrect canvas transfers and reading the default framebuffer.
      // Replay once on this context, before sampling labels or presenting.
      // Never retry a denied source, allocation failure or lost context.
      if (!overlay || fullOverlay || !(error instanceof UnsupportedPass) || gl.isContextLost()) throw error;
      // The first recovery draw checks each stage. Only a rejected
      // direct copy can benefit from adding an offscreen target here.
      if (verifyRecovery && !(error instanceof UnsupportedLayerCopy)) throw error;
      fullOverlay = true;
      if (error instanceof UnsupportedLayerCopy) {
        // The snapshot can contain a partial batch. Repaint it from
        // the source, retaining its storage, checked uniforms and ink.
        retained = undefined;
      } else releaseFrames();
      console.warn("Glassloom retrying a full WebGL overlay", error.message);
      render(source, batches, depth, count, painting, false, request);
    }
    if (request) sample(request);
  }
  function render(source, batches, depth, count, painting, reuseOutput, request) {
    // Split large canvas uploads only on the cropped WebGL path. Extra
    // external image copies cost more than they save on the WebGPU queue.
    const fullUpload = fullOverlay || lowMemory;
    const next = planSnapshot(batches, painting, retained, overlay && source, capacityLevels,
      reuseOutput && !request, !fullUpload);
    if (next && next === retained) return;
    retained = next;
    prepareArtwork(batches, images, releaseImage, !lowMemory);
    // Each glass lens gets an aligned range. Ink uses its own box uniform.
    // Keep a small existing buffer if a thumb briefly leaves its rail.
    if (!batches.length || (!count && capacity > 32)) {
      releaseMaterials();
    } else if (count > capacity || (capacity > 32 && count < capacity / 4)) {
      // The buffer belongs to the visible layers. Keep the linked
      // program through a pause, and rebind storage on the first draw.
      if (!uniforms) {
        uniforms = gl.createBuffer();
        if (!uniforms) throw new Error("Cannot allocate WebGL materials");
        gl.bindBuffer(block, uniforms);
      }
      capacity = 2 ** Math.ceil(Math.log2(count));
      gl.bufferData(block, capacity * stride, gl.DYNAMIC_DRAW);
      materials.length = 0;
      bound = -1;
    }
    materials.length = count;
    // Avoid staging multiple cropped transfers of the same canvas on retry.
    if (fullUpload && retained && !retained.reuse) {
      // A complete upload covers every subsequent filter footprint.
      // Keep the lower composite for drags and release it on source changes.
      retained.region = {x:0, y:0, width, height};
      retained.parts = retained.restores = undefined;
    }
    // Once the lower glass is cached, only the final batch needs to draw.
    const last = batches.at(-1);
    // Upload every changed range before the first draw reads this buffer.
    // Alternating writes and draws can make the driver preserve an earlier
    // version of the buffer for each lens. Keep retained slot numbers intact.
    const firstBatch = retained?.reuse && last ? batches.length - 1 : 0;
    let slot = firstBatch ? count - last.lensCount : 0;
    let write = slot;
    pass++;
    for (let i = firstBatch; i < batches.length; i++) {
      for (const {foregroundOnly, values, artwork: entry, content} of batches[i].layers) {
        // Upload each keyed image before opening the render pass. A
        // canvas transfer between the plate and its ink can force the
        // browser to interrupt drawing and restore the framebuffer.
        // Live images share scratch storage and still upload in order.
        if (entry && entry.pass !== pass && !verifyRecovery) {
          entry.pass = pass;
          if (!sameForeground(entry.content, content))
            bindArtwork(content.image, content, entry, undefined, true);
        }
        if (foregroundOnly) continue;
        const length = materialPrefix(materials[write], values);
        if (length) {
          gl.bufferSubData(block, write * stride, values, 0, length);
          materials[write] = values;
        }
        write++;
      }
    }
    // Joined circles need the original dFdy direction and pixel pairing.
    const direct = !fullOverlay && batches.every(batch =>
      (retained?.reuse && batch !== last) || batch.layers.every(layer => layer.values[15] <= 1));
    if (tile && (!direct || batches.length < 2)) {
      gl.deleteTexture(tile);
      tile = undefined;
    }
    const coldTarget = !target;
    prepareTarget(direct);
    if (depth + 1 > capacityLevels) growSnapshot(depth + 1, direct);
    const snapshotSource = direct || retained;
    // The upload and every following draw use the snapshot, except
    // when an unkeyed joined scene first uploads into its target.
    gl.bindTexture(tex, snapshotSource ? snapshot : target);
    if (!retained?.reuse || retained.patches) {
      damage.length = 0;
      if (!fullUpload && retained?.region) {
        try {
          for (const {x,y,width,height} of retained.patches ?? retained.parts ?? [retained.region]) {
            gl.pixelStorei(gl.UNPACK_SKIP_PIXELS, x);
            gl.pixelStorei(gl.UNPACK_SKIP_ROWS, y);
            gl.texSubImage2D(tex, 0, x, y, width, height, gl.RGBA, gl.UNSIGNED_BYTE, source);
          }
        } catch (error) {
          if (error.name !== "NotSupportedError" && !(error instanceof TypeError)) throw error;
          throw new UnsupportedPass("WebGL rejected the cropped backdrop", {cause:error});
        } finally {
          // Foreground canvases always start at their own origin.
          gl.pixelStorei(gl.UNPACK_SKIP_PIXELS, 0);
          gl.pixelStorei(gl.UNPACK_SKIP_ROWS, 0);
        }
      } else gl.texSubImage2D(tex, 0, 0, 0, gl.RGBA, gl.UNSIGNED_BYTE, source);
      if (!snapshotSource) gl.bindTexture(tex, snapshot);
      if (verifyRecovery) check("backdrop upload");
      filteredDepth = 0;
    }
    // Bind after canvas transfers. When the snapshot is selected for
    // reading below, its framebuffer must never also be the draw target.
    gl.bindFramebuffer(gl.FRAMEBUFFER, frame ?? null);
    if (overlay) {
      // Clear outside the new lenses, including on a move or reversal.
      gl.clear(gl.COLOR_BUFFER_BIT);
      const copies = overlayCopies(retained);
      if (copies) {
        bindSnapshot();
        for (const rect of copies) {
          if (direct) present(rect);
          else {
            const {x, y, width:w, height:h} = rect;
            gl.blitFramebuffer(x, y, x+w, y+h, x, y, x+w, y+h, gl.COLOR_BUFFER_BIT, gl.NEAREST);
          }
        }
        gl.bindFramebuffer(gl.READ_FRAMEBUFFER, direct ? null : frame);
      }
    } else if (direct) {
      // Chromium can reject a snapshot-to-default blit as feedback even
      // with distinct framebuffer bindings. Overwrite the whole canvas
      // in one triangle without binding the snapshot for reading.
      gl.useProgram(copy);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      damage.length = 0;
    } else if (retained) {
      bindSnapshot();
      if (coldTarget || !retained.reuse) damage.push({x:0,y:0,width,height});
      // The offscreen target survives presentation. Restore exactly the
      // previous scissors, including any old lens that moved or disappeared.
      for (const {x, y, width:w, height:h} of damage) {
        gl.blitFramebuffer(x, y, x+w, y+h, x, y, x+w, y+h, gl.COLOR_BUFFER_BIT, gl.NEAREST);
      }
      damage.length = 0;
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, frame);
    }
    gl.enable(gl.SCISSOR_TEST);
    gl.useProgram(glass);
    const outputHeight = direct ? height : 0;
    if (lastHeight !== outputHeight) {
      gl.uniform1f(glassHeight, outputHeight);
      lastHeight = outputHeight;
    }
    let liveImage;
    for (let i = firstBatch; i < batches.length; i++) {
      const batch = batches[i];
      const {updates, layers, depth} = batch;
      const store = retained && batch === last;
      if (snapshotDepth !== depth) {
        gl.texParameteri(tex, gl.TEXTURE_MAX_LEVEL, depth);
        snapshotDepth = depth;
      }
      const ready = filteredDepth;
      if ((!snapshotSource || batch !== batches[0]) && !retained?.reuse) {
        updateSnapshot(updates, direct);
        if (verifyRecovery) check("layer copy", direct && overlay ? UnsupportedLayerCopy : UnsupportedPass);
      }
      // A clear lens can read a freshly copied rail at level zero while
      // a distant frosted control still sees the original backdrop.
      // updateSnapshot resets filteredDepth. If this batch skips the
      // rebuild, the next filtered reader still sees zero ready levels.
      if (depth > filteredDepth && (depth > ready ||
          layers.some(layer => layer.level && updates.some(rect => intersects(rect, layer.read))))) {
        gl.generateMipmap(tex);
        if (verifyRecovery) check("backdrop filtering");
        filteredDepth = depth;
      }
      let paintingInk = false;
      for (let j = 0; j < layers.length; j++) {
        const {rect, values, image, content, artwork: entry, foregroundOnly} = layers[j];
        if (store && !direct && !overlay) damage.push(rect);
        gl.scissor(rect.x, direct ? height - rect.y - rect.height : rect.y, rect.width, rect.height);
        if (!foregroundOnly) {
          if (bound !== slot) {
            gl.bindBufferRange(block, 0, uniforms, slot * stride, bytes);
            bound = slot;
          }
          slot++;
          gl.drawArrays(gl.TRIANGLES, 0, 3);
          if (verifyRecovery) check("lens draw");
        }
        if (image) {
          if (!paintingInk) {
            gl.useProgram(ink);
            if (lastInkHeight !== outputHeight) {
              gl.uniform1f(inkHeight, outputHeight);
              lastInkHeight = outputHeight;
            }
            gl.enable(gl.BLEND);
          }
          gl.uniform4fv(box, values, 0, 4);
          bindArtwork(image, content, entry, liveImage);
          if (verifyRecovery) check("artwork upload");
          if (!content) liveImage = image;
          gl.drawArrays(gl.TRIANGLES, 0, 3);
          if (verifyRecovery) check("artwork draw");
          // Adjacent rails blend in order. Restore the snapshot and
          // lens state before a reader, including at a batch boundary.
          paintingInk = layers[j+1]?.foregroundOnly;
          if (paintingInk) continue;
          gl.disable(gl.BLEND);
          gl.bindTexture(tex, snapshot);
          gl.useProgram(glass);
        }
      }
    }
    // Do not pin the last video frame after a switch to static artwork.
    if (artwork && !liveImage) {
      gl.deleteTexture(artwork.handle);
      artwork = undefined;
    }
    gl.disable(gl.SCISSOR_TEST);
    if (!direct) {
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, frame);
      gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, null);
      if (overlay) gl.clear(gl.COLOR_BUFFER_BIT);
      present(overlay ? writeBounds(last.layers, retained.restore) : {x:0, y:0, width, height});
    }
    // Limit extra driver round trips to the first recovery frame.
    check(verifyRecovery ? "presentation" : "glass pass");
    verifyRecovery = false;
  }
  async function install(compact, request) {
    const extension = gl.getExtension("KHR_parallel_shader_compile");
    glass = link(gl, sharedVertex, glassFragment(compact));
    const warmCopy = !overlay && !copy;
    if (warmCopy) copy = link(gl, sharedVertex, backdrop);
    // Start known artwork alongside the glass. A synchronous LINK_STATUS
    // on first draw can otherwise stall input for hundreds of milliseconds.
    const warmInk = warmArtwork && !ink;
    if (warmInk) ink = link(gl, sharedVertex, foreground);
    await waitForLink(gl, glass, extension, request);
    if (warmCopy && extension) await waitForLink(gl, copy, extension, request);
    if (warmInk && extension) await waitForLink(gl, ink, extension, request);
    request?.throwIfAborted();
    checkLink(gl, glass, "glass");
    if (warmCopy) {
      checkLink(gl, copy, "backdrop");
      copyOrigin = gl.getUniformLocation(copy, "origin");
    }
    if (warmInk) bindInk();
    glassHeight = gl.getUniformLocation(glass, "canvasHeight");
    lastHeight = 0;
    const index = gl.getUniformBlockIndex(glass, "GlassParameters");
    if (gl.getActiveUniformBlockParameter(glass, index, gl.UNIFORM_BLOCK_DATA_SIZE) !== bytes) {
      throw new Error("Unexpected glass uniform layout");
    }
    gl.uniformBlockBinding(glass, index, 0);
  }
  try {
    // Every pass draws the same triangle. Keep one compiled vertex stage
    // per renderer for initial links, late artwork and material upgrades.
    sharedVertex = compile(gl, gl.VERTEX_SHADER, vertex);
    await install(standalone, signal);
    signal?.throwIfAborted();
    gl.disable(gl.DITHER);
    gl.disable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    check("pipeline setup");
    const renderer = {draw, destroy, releaseFrames, confirmFrame, maxDimension: limit};
    if (standalone) renderer.useGeneral = async request => {
      // Keep the bound context and artwork program. Drop the old lens and
      // its pixels before waiting, even if the next link never completes.
      request.addEventListener("abort", destroy, {once:true});
      try {
        releaseFrames();
        gl.useProgram(null);
        gl.deleteProgram(glass);
        glass = glassHeight = undefined;
        await install(false, request);
        request.throwIfAborted();
        check();
        delete renderer.useGeneral;
        return renderer;
      } catch (error) {
        destroy();
        throw error;
      } finally {
        request.removeEventListener("abort", destroy);
      }
    };
    return renderer;
  } catch (error) {
    destroy();
    throw error;
  }
}
