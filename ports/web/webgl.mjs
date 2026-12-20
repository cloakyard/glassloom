// WebGL 2 uses the generated GLSL for the same material as WebGPU. Keep all
// intermediate rows top-first, including local artwork and layer snapshots.
import {planSnapshot, prepareLayers, resizeCanvas, sameForeground, sameMaterial, writeBounds} from "./glass.mjs";
import {fragment, sourceHash} from "./glass-glsl.mjs";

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

function program(gl, source) {
  const result = gl.createProgram();
  if (!result) throw new Error("Cannot allocate WebGL program");
  try {
    for (const [type, code] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, source]]) {
      const shader = gl.createShader(type);
      if (!shader) throw new Error("Cannot allocate WebGL shader");
      try {
        gl.shaderSource(shader, code);
        gl.compileShader(shader);
        if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
        gl.attachShader(result, shader);
      } finally {
        gl.deleteShader(shader); // Attached shaders live until their program is freed.
      }
    }
    gl.linkProgram(result);
    if (!gl.getProgramParameter(result, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(result));
    return result;
  } catch (error) {
    gl.deleteProgram(result);
    throw error;
  }
}

// Keep only the immutable string that matched the generated GLSL. A custom
// loader can return different bytes on any subsequent device or page restore.
let verifiedSource;
export async function openWebGLRenderer(canvas, shader, signal, overlay = false) {
  let reason = "webgl-context";
  try {
    const gl = canvas.getContext("webgl2", {alpha: overlay, antialias: false, depth: false, stencil: false});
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
    return {renderer: initialize(gl, canvas, overlay && gl.getContextAttributes().alpha)};
  } catch (error) {
    return {reason, error};
  }
}

function initialize(gl, canvas, overlay) {
  const tex = gl.TEXTURE_2D, block = gl.UNIFORM_BUFFER;
  const limit = Math.min(gl.getParameter(gl.MAX_TEXTURE_SIZE), gl.getParameter(gl.MAX_RENDERBUFFER_SIZE),
    ...gl.getParameter(gl.MAX_VIEWPORT_DIMS));
  const alignment = gl.getParameter(gl.UNIFORM_BUFFER_OFFSET_ALIGNMENT);
  const bytes = 28 * Float32Array.BYTES_PER_ELEMENT;
  const stride = Math.ceil(bytes / alignment) * alignment;
  const materials = [];
  const images = new Map();
  let capacity = 0, bound = -1;
  let glass, ink, box, uniforms, frame, target, snapshot, artwork;
  let glassHeight, inkHeight, lastHeight = 0;
  let snapshotFrame, retained, filteredDepth = 0, capacityLevels = 0;
  const damage = [];
  let width = 0, height = 0, disposed = false;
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
    releaseTarget();
    releaseMaterials();
    gl.deleteFramebuffer(snapshotFrame);
    for (const {handle} of images.values()) gl.deleteTexture(handle);
    images.clear();
    retained = undefined;
    damage.length = 0;
    gl.deleteTexture(snapshot);
    gl.deleteTexture(artwork);
    snapshotFrame = snapshot = artwork = undefined;
    capacityLevels = filteredDepth = 0;
  }
  function destroy() {
    if (disposed) return;
    disposed = true;
    gl.useProgram(null);
    gl.deleteProgram(glass);
    gl.deleteProgram(ink);
    releaseFrames();
  }
  function check() {
    if (gl.isContextLost() || gl.getError() !== gl.NO_ERROR) throw new Error("WebGL glass pass failed");
  }
  function texture(levels) {
    const handle = gl.createTexture();
    if (!handle) throw new Error("Cannot allocate glass texture");
    gl.bindTexture(tex, handle);
    gl.texParameteri(tex, gl.TEXTURE_MIN_FILTER, levels > 1 ? gl.LINEAR_MIPMAP_LINEAR : gl.LINEAR);
    gl.texParameteri(tex, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(tex, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(tex, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    if (levels) {
      gl.texParameteri(tex, gl.TEXTURE_MAX_LEVEL, levels - 1);
      gl.texStorage2D(tex, levels, gl.RGBA8, width, height);
    }
    return handle;
  }
  // Only keyed artwork needs a persistent texture per visible slot. Live
  // canvases still share one scratch texture and always upload their pixels.
  function bindArtwork(slot, image, content) {
    const previous = images.get(slot);
    if (sameForeground(previous?.content, content)) {
      gl.bindTexture(tex, previous.handle);
      return;
    }
    if (content) {
      const handle = previous?.handle ?? texture(0);
      images.set(slot, {handle, content});
      gl.bindTexture(tex, handle);
    } else {
      artwork ??= texture(0);
      gl.bindTexture(tex, artwork);
    }
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
    gl.texImage2D(tex, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, image);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
  }
  function bindSnapshot(binding = gl.READ_FRAMEBUFFER) {
    if (!snapshotFrame) {
      snapshotFrame = gl.createFramebuffer();
      if (!snapshotFrame) throw new Error("Cannot allocate backdrop framebuffer");
      gl.bindFramebuffer(binding, snapshotFrame);
      gl.framebufferTexture2D(binding, gl.COLOR_ATTACHMENT0, tex, snapshot, 0);
    } else gl.bindFramebuffer(binding, snapshotFrame);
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
    snapshotFrame = retained = snapshot = undefined;
    capacityLevels = 0;
  }
  function bindTarget(direct) {
    if (direct) return gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    // Only complete frames and joined contours need a second color texture.
    // Keep it across live material changes, until resize or suspension.
    if (!frame) frame = gl.createFramebuffer();
    if (!frame) throw new Error("Cannot allocate glass framebuffer");
    gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
    if (target) return;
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
  function updateSnapshot(updates, direct) {
    if (!updates.length) return;
    if (direct) {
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
  function draw(source, lenses, painting) {
    if (disposed) throw new Error("Glass renderer disposed");
    const {batches, depth} = prepareLayers(lenses, source.width, source.height, overlay);
    if (overlay && !batches.length) return false;
    // Each layer gets an aligned range so drawing an overlapping neighbor
    // cannot overwrite the parameters retained for the next frame.
    const count = batches.reduce((sum, batch) => sum + batch.layers.length, 0);
    if (!count) {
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
    let slot = 0;
    if (!snapshot || source.width !== width || source.height !== height) resize(source.width, source.height);
    retained = planSnapshot(batches, painting, retained, overlay && source, capacityLevels);
    // Once the lower glass is cached, only the final batch needs to draw.
    // Joined circles need the original dFdy direction and pixel pairing.
    const last = batches.at(-1);
    const direct = overlay && batches.every(batch =>
      (retained.reuse && batch !== last) || batch.layers.every(layer => layer.values[15] <= 1));
    bindTarget(direct);
    if (depth + 1 > capacityLevels) growSnapshot(depth + 1, direct);
    const base = retained && batches.length <= 1;
    if (!retained?.reuse || retained.patches) {
      damage.length = 0;
      if (base && !retained.region) damage.push({x:0, y:0, width, height});
      gl.bindTexture(tex, base || overlay ? snapshot : target);
      if (retained?.region) {
        try {
          for (const {x,y,width,height} of retained.patches ?? retained.parts ?? [retained.region]) {
            gl.pixelStorei(gl.UNPACK_SKIP_PIXELS, x);
            gl.pixelStorei(gl.UNPACK_SKIP_ROWS, y);
            gl.texSubImage2D(tex, 0, x, y, width, height, gl.RGBA, gl.UNSIGNED_BYTE, source);
          }
        } finally {
          // Foreground canvases always start at their own origin.
          gl.pixelStorei(gl.UNPACK_SKIP_PIXELS, 0);
          gl.pixelStorei(gl.UNPACK_SKIP_ROWS, 0);
        }
      } else gl.texSubImage2D(tex, 0, 0, 0, gl.RGBA, gl.UNSIGNED_BYTE, source);
      filteredDepth = 0;
    }
    if (overlay) {
      // Clear outside the new lenses, including on a move or reversal.
      gl.clear(gl.COLOR_BUFFER_BIT);
      if (retained.reuse && retained.restore) {
        bindSnapshot();
        for (const rect of retained.restores ?? [retained.restore]) {
          if (direct) present(rect);
          else {
            const {x, y, width:w, height:h} = rect;
            gl.blitFramebuffer(x, y, x+w, y+h, x, y, x+w, y+h, gl.COLOR_BUFFER_BIT, gl.NEAREST);
          }
        }
        gl.bindFramebuffer(gl.READ_FRAMEBUFFER, direct ? null : frame);
      }
    } else if (base || retained?.reuse) {
      bindSnapshot();
      // The offscreen target survives presentation. Restore exactly the
      // previous scissors, including any old lens that moved or disappeared.
      for (const {x, y, width:w, height:h} of damage) {
        gl.blitFramebuffer(x, y, x+w, y+h, x, y, x+w, y+h, gl.COLOR_BUFFER_BIT, gl.NEAREST);
      }
      damage.length = 0;
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, frame);
    }
    gl.enable(gl.SCISSOR_TEST);
    gl.bindTexture(tex, snapshot);
    gl.useProgram(glass);
    const outputHeight = direct ? height : 0;
    if (lastHeight !== outputHeight) {
      gl.uniform1f(glassHeight, outputHeight);
      lastHeight = outputHeight;
    }
    let previousDepth, usedScratch = false;
    for (const batch of batches) {
      const {updates, layers, depth} = batch;
      const store = retained?.store && batch === last;
      if (retained?.reuse && !store) {
        slot += layers.length;
        continue;
      }
      if (previousDepth !== depth) {
        gl.texParameteri(tex, gl.TEXTURE_MAX_LEVEL, depth);
        previousDepth = depth;
      }
      if (!store || retained.compose) updateSnapshot(updates, direct);
      else if (!base && !retained.reuse) {
        // A full composition may have culled some earlier writes.
        gl.copyTexSubImage2D(tex, 0, 0, 0, 0, 0, width, height);
        filteredDepth = 0;
      }
      // WebGL generates the entire level, including future lens positions.
      if (depth > filteredDepth) {
        gl.generateMipmap(tex);
        filteredDepth = depth;
      }
      for (const {rect, values, image, content} of layers) {
        if (store && !retained.region) damage.push(rect);
        gl.scissor(rect.x, direct ? height - rect.y - rect.height : rect.y, rect.width, rect.height);
        if (!sameMaterial(materials[slot], values)) {
          gl.bufferSubData(block, slot * stride, values);
          materials[slot] = values;
        }
        if (bound !== slot) {
          gl.bindBufferRange(block, 0, uniforms, slot * stride, bytes);
          bound = slot;
        }
        gl.drawArrays(gl.TRIANGLES, 0, 3);
        if (image) {
          if (!ink) {
            ink = program(gl, foreground);
            box = gl.getUniformLocation(ink, "box");
            inkHeight = gl.getUniformLocation(ink, "canvasHeight");
          }
          gl.useProgram(ink);
          if (overlay) gl.uniform1f(inkHeight, outputHeight);
          gl.uniform4fv(box, values.subarray(0, 4));
          if (!content) usedScratch = true;
          bindArtwork(slot, image, content);
          gl.enable(gl.BLEND);
          gl.drawArrays(gl.TRIANGLES, 0, 3);
          gl.disable(gl.BLEND);
          gl.bindTexture(tex, snapshot);
          gl.useProgram(glass);
        }
        if (!content && images.has(slot)) {
          gl.deleteTexture(images.get(slot).handle);
          images.delete(slot);
        }
        slot++;
      }
    }
    for (const [index, {handle}] of images) {
      if (index >= count) {
        gl.deleteTexture(handle);
        images.delete(index);
      }
    }
    // Do not pin the last video frame after a switch to static artwork.
    if (artwork && !usedScratch) {
      gl.deleteTexture(artwork);
      artwork = undefined;
    }
    gl.disable(gl.SCISSOR_TEST);
    if (direct) return check();
    gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, null);
    // Without a draw call Chromium can discard the first blit following
    // presentation. Initialize the visible buffer when the last lens hides.
    if (overlay || !count) gl.clear(gl.COLOR_BUFFER_BIT);
    present(overlay ? writeBounds(last.layers, retained.restore) : {x:0, y:0, width, height});
    check();
  }
  try {
    glass = program(gl, fragment);
    glassHeight = gl.getUniformLocation(glass, "canvasHeight");
    const index = gl.getUniformBlockIndex(glass, "GlassParameters");
    if (gl.getActiveUniformBlockParameter(glass, index, gl.UNIFORM_BLOCK_DATA_SIZE) !== bytes) {
      throw new Error("Unexpected glass uniform layout");
    }
    gl.uniformBlockBinding(glass, index, 0);
    gl.disable(gl.DITHER);
    gl.disable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
    check();
    return {draw, destroy, releaseFrames, maxDimension: limit};
  } catch (error) {
    destroy();
    throw error;
  }
}
