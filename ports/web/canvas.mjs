// Coordinates and corner radii are in the caller's drawing space. Use the
// nearest enclosing frame for a nested child, just like GlassContainerShape.
function frame({x, y, width, height}) {
  if (![x, y, width, height].every(Number.isFinite) || width < 0 || height < 0) {
    throw new RangeError("Invalid drawing frame");
  }
  return {x, y, width, height};
}

export function createContainerShape(bounds, radius) {
  const parent = frame(bounds);
  if (!Number.isFinite(radius)) throw new RangeError("Invalid corner radius");
  const limit = Math.min(radius, parent.width / 2, parent.height / 2);
  function radiusIn(child) {
    const {x, y, width, height} = frame(child);
    const gap = Math.max(0, Math.min(x - parent.x, y - parent.y,
      parent.x + parent.width - x - width, parent.y + parent.height - y - height));
    return Math.max(0, Math.min(limit - gap, width / 2, height / 2));
  }
  function relative(child) {
    const path = new Path2D();
    path.roundRect(child.x, child.y, child.width, child.height, radiusIn(child));
    return path;
  }
  function concentric(child) {
    const r = radiusIn(child);
    if (!r) return relative(child);
    // Same three cubic segments per shoulder as shape.rs. Compress the
    // shoulders independently when two corners approach on a short edge.
    const half = [child.width/2, child.height/2];
    const room = half.map(h => Math.min(.528665, h/r - 1));
    const path = new Path2D();
    for (let i = 0; i < 4; i++) {
      const u = i % 2, v = 1-u;
      function point(x, y) {
        const a = half[u] - r + r*x, b = half[v] - r + r*y;
        const dx = [a, b, -a, -b][i], dy = [-b, a, b, -a][i];
        return [child.x + half[0] + dx, child.y + half[1] + dy];
      }
      if (i === 0) path.moveTo(...point(-room[u], 1));
      else path.lineTo(...point(-room[u], 1));
      path.bezierCurveTo(...point(.04 - .24307*room[u], 1), ...point(.18 - .09154*room[u], 1), ...point(.368506, .925089));
      path.bezierCurveTo(...point(.627176, .83094), ...point(.83094, .627176), ...point(.925089, .368506));
      path.bezierCurveTo(...point(1, .18 - .09154*room[v]), ...point(1, .04 - .24307*room[v]), ...point(1, -room[v]));
    }
    path.closePath();
    return path;
  }
  return {radiusIn, relative, concentric};
}

// Register hit regions while painting. A region retains the transform, fill
// rule and complete clip stack from its own draw, even after a later restore.
export function mountCanvas(canvas, {width, height, draw, minRasterScale = 1}) {
  if (![width, height].every(v => Number.isFinite(v) && v > 0)) throw new RangeError("Invalid canvas size");
  if (![1,2,4].includes(minRasterScale)) throw new RangeError("Expected a 1×, 2× or 4× sample grid");
  const raster = minRasterScale === 1 ? canvas : document.createElement("canvas");
  const ctx = raster.getContext("2d");
  const clips = [], regions = [];
  let disposed = false;
  function contour(path, rule) {
    const fixed = new Path2D();
    fixed.addPath(path, ctx.getTransform());
    return {path: fixed, rule};
  }
  function scoped(change, paint) {
    ctx.save();
    const depth = clips.length;
    try { change(); paint(drawing); }
    finally { clips.length = depth; ctx.restore(); }
  }
  const drawing = {
    context: ctx,
    fill(path, color, {rule = "nonzero", id} = {}) {
      ctx.fillStyle = color;
      ctx.fill(path, rule);
      if (id !== undefined) regions.push({id, shapes: [...clips, contour(path, rule)]});
    },
    stroke(path, color, thickness) {
      ctx.lineWidth = thickness;
      ctx.strokeStyle = color;
      ctx.stroke(path);
    },
    clipped(path, paint, rule = "nonzero") {
      scoped(() => {
        ctx.clip(path, rule);
        clips.push(contour(path, rule));
      }, paint);
    },
    translated(x, y, paint) { scoped(() => ctx.translate(x, y), paint); },
  };
  function redraw() {
    if (disposed) return;
    const bounds = canvas.getBoundingClientRect();
    regions.length = 0;
    if (!bounds.width || !bounds.height) return;
    // Match the shared surface's backing size. Supersampling changes only
    // the intermediate raster, including after zoom or a display change.
    const scale = Math.min(devicePixelRatio, 3);
    const w = Math.max(1, Math.round(bounds.width * scale));
    const h = Math.max(1, Math.round(bounds.height * scale));
    if (w !== canvas.width) canvas.width = w;
    if (h !== canvas.height) canvas.height = h;
    if (raster !== canvas) {
      const rw = Math.max(w, Math.round(bounds.width * minRasterScale));
      const rh = Math.max(h, Math.round(bounds.height * minRasterScale));
      if (raster.width !== rw) raster.width = rw;
      if (raster.height !== rh) raster.height = rh;
    }
    ctx.clearRect(0, 0, raster.width, raster.height);
    scoped(() => ctx.setTransform(raster.width/width, 0, 0, raster.height/height, 0, 0), draw);
    if (raster !== canvas) {
      const output = canvas.getContext("2d");
      output.clearRect(0, 0, w, h);
      output.imageSmoothingQuality = "high";
      output.drawImage(raster, 0, 0, w, h);
    }
  }
  function hitTest(clientX, clientY) {
    const bounds = canvas.getBoundingClientRect();
    if (!bounds.width || !bounds.height) return null;
    const x = (clientX - bounds.x) * raster.width / bounds.width;
    const y = (clientY - bounds.y) * raster.height / bounds.height;
    if (x < 0 || y < 0 || x >= raster.width || y >= raster.height) return null;
    for (let i = regions.length - 1; i >= 0; i--) {
      const {shapes, id} = regions[i];
      if (shapes.every(s => ctx.isPointInPath(s.path, x, y, s.rule))) return id;
    }
    return null;
  }
  const observer = new ResizeObserver(redraw);
  observer.observe(canvas);
  window.addEventListener("resize", redraw);
  redraw();
  return {redraw, hitTest, destroy() {
    disposed = true;
    regions.length = 0;
    window.removeEventListener("resize", redraw);
    observer.disconnect();
  }};
}
