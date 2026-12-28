// Installed only in the paired WKWebView diagnostic. Clock commands as
// they return to JS. Never flush, wait for a fence, or read back pixels.
function observeSubmission(root, edges, observeCompletion) {
  const canvas = root.querySelector("canvas+canvas");
  let next = 0, cycle, queue;
  function issued(backend, blit = false) {
    const now = performance.now();
    if (!cycle) {
      cycle = {backend, frame:document.timeline.currentTime, first:now, last:now, calls:0, blits:0, leadingBlits:0};
      // The renderer issues the whole pass synchronously. Include every
      // layer and the optional final framebuffer copy in this callback.
      queueMicrotask(()=>{
        // A copy alone cannot confirm that the new lens was drawn.
        if (cycle.calls) {
          const end = edges.length;
          cycle.contacts = end-next;
          while (next<end) edges[next++].submission = cycle;
          observeCompletion?.(cycle, queue ?? canvas.getContext("webgl2"));
        }
        cycle = queue = undefined;
      });
    }
    cycle.last = now;
    // A retained lower bar can be restored before the first lens draw.
    // Keep first on that draw and last on the final draw or copy.
    if (blit) {
      cycle.blits++;
      if (!cycle.calls) cycle.leadingBlits++;
    } else {
      if (!cycle.calls) cycle.first = now;
      cycle.calls++;
    }
  }
  const gl = window.WebGL2RenderingContext?.prototype;
  if (gl) {
    const {drawArrays,blitFramebuffer} = gl;
    gl.drawArrays = function() {
      const result = drawArrays.apply(this,arguments);
      if (next<edges.length && this.canvas===canvas) issued("WebGL 2");
      return result;
    };
    gl.blitFramebuffer = function() {
      const result = blitFramebuffer.apply(this,arguments);
      if (next<edges.length && this.canvas===canvas) issued("WebGL 2",true);
      return result;
    };
  }
  const gpu = window.GPUCanvasContext?.prototype;
  const queues = window.GPUQueue?.prototype;
  if (gpu && queues) {
    const {getCurrentTexture} = gpu, {submit} = queues;
    gpu.getCurrentTexture = function() {
      const texture = getCurrentTexture.apply(this,arguments);
      if (next<edges.length && this.canvas===canvas) queue = this.getConfiguration().device.queue;
      return texture;
    };
    queues.submit = function() {
      const result = submit.apply(this,arguments);
      if (this===queue) issued("WebGPU");
      return result;
    };
  }
}
