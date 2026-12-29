// Coordinates and corner radii are in the caller's drawing space. Use the
// nearest enclosing frame for a nested child, just like GlassContainerShape.
function frame({x, y, width, height}) {
  if (![x, y, width, height].every(Number.isFinite) || width < 0 || height < 0) {
    throw new RangeError("Invalid drawing frame");
  }
  return {x, y, width, height};
}

// Named radii follow the layout direction. Path2D takes physical corners in
// clockwise order from the top left. Snapshot the values before the next draw.
export function createContainerShape(bounds, radius, {direction = "ltr", style = "circular", shape = "rectangle"} = {}) {
  const parent = frame(bounds);
  if (!["ltr", "rtl"].includes(direction) || !["circular", "continuous"].includes(style)
      || !["rectangle", "circle", "capsule"].includes(shape)) throw new RangeError("Invalid container shape");
  const limit = Math.min(parent.width, parent.height) / 2;
  const uniform = shape !== "rectangle" || typeof radius === "number";
  const values = uniform ? Array(4).fill(shape === "rectangle" ? radius : limit)
    : [radius?.topLeading, radius?.topTrailing, radius?.bottomTrailing, radius?.bottomLeading];
  if (!values.every(Number.isFinite)) throw new RangeError("Invalid corner radius");
  const [tl, tr, br, bl] = values;
  const corners = direction === "rtl" ? [tr, tl, bl, br] : values;
  function radiiIn(child) {
    const {x, y, width, height} = frame(child);
    const gap = Math.max(0, Math.min(x - parent.x, y - parent.y,
      parent.x + parent.width - x - width, parent.y + parent.height - y - height));
    const max = Math.min(width, height) / 2;
    return corners.map(value => shape === "rectangle" ? Math.max(0, Math.min(Math.min(limit, value) - gap, max)) : max);
  }
  function radiusIn(child) {
    if (!uniform) throw new RangeError("Use radiiIn for uneven corners");
    return radiiIn(child)[0];
  }
  function relative(child) {
    if (style === "continuous" && shape !== "circle") return concentric(child);
    const path = new Path2D();
    const radii = radiiIn(child);
    if (shape === "circle") {
      path.arc(child.x + child.width/2, child.y + child.height/2, radii[0], 0, Math.PI * 2);
    } else {
      path.roundRect(child.x, child.y, child.width, child.height, radii);
    }
    return path;
  }
  function concentric(child) {
    const radii = radiiIn(child);
    // Same three cubic segments per shoulder as shape.rs. Compress the
    // shoulders independently when two corners approach on a short edge.
    const half = [child.width/2, child.height/2];
    const path = new Path2D();
    for (let i = 0; i < 4; i++) {
      const r = radii[(i+1)%4];
      const room = half.map(h => r ? Math.min(.528665, h/r - 1) : 0);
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
  return {radiusIn, radiiIn, relative, concentric};
}

// Register hit regions while painting. A region retains the transform, fill
// rule and complete clip stack from its own draw, even after a later restore.
export function mountCanvas(canvas, {width, height, draw, minRasterScale = 1}) {
  if (![width, height].every(v => Number.isFinite(v) && v > 0)) throw new RangeError("Invalid canvas size");
  if (![1,2,4].includes(minRasterScale)) throw new RangeError("Expected a 1×, 2× or 4× sample grid");
  const raster = minRasterScale === 1 ? canvas : document.createElement("canvas");
  const ctx = raster.getContext("2d");
  const clips = [], regions = [];
  let disposed = false, container;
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
  function lineStyle(style) {
    ctx.lineWidth = style.width;
    ctx.lineCap = style.cap;
    ctx.lineJoin = style.join;
    ctx.miterLimit = style.miterLimit;
    ctx.setLineDash(style.dash);
    ctx.lineDashOffset = style.dashPhase;
  }
  const drawing = {
    context: ctx,
    fill(path, color, {rule = "nonzero", id} = {}) {
      ctx.fillStyle = color;
      ctx.fill(path, rule);
      if (id !== undefined) regions.push({id, shapes: [...clips, contour(path, rule)]});
    },
    stroke(path, color, thickness, options) {
      // A plain stroke keeps the caller's context settings. No hit snapshot.
      if (options === undefined) {
        ctx.lineWidth = thickness;
        ctx.strokeStyle = color;
        ctx.stroke(path);
        return;
      }
      const {cap = "butt", join = "miter", miterLimit = 10, dash = [], dashPhase = 0, id} = options;
      if (!Number.isFinite(thickness) || thickness <= 0 || !Number.isFinite(miterLimit) || miterLimit <= 0
          || !Number.isFinite(dashPhase) || !["butt", "square", "round"].includes(cap)
          || !["miter", "bevel", "round"].includes(join) || !dash.every(v => Number.isFinite(v) && v >= 0)) {
        throw new RangeError("Invalid stroke style");
      }
      const style = {width: thickness, cap, join, miterLimit, dash: [...dash], dashPhase};
      scoped(() => lineStyle(style), () => {
        ctx.strokeStyle = color;
        ctx.stroke(path);
        // Transforming a centerline loses the nonuniform scale of its pen.
        // Keep the untransformed path and replay the original stroke instead.
        if (id !== undefined) regions.push({id, shapes: clips.slice(),
          stroke: {path: new Path2D(path), matrix: ctx.getTransform(), style}});
      });
    },
    container(shape, paint) {
      const previous = container;
      container = shape;
      try { paint(drawing); }
      finally { container = previous; }
    },
    relative(child) {
      if (!container) throw new Error("Missing container shape");
      return container.relative(child);
    },
    clipped(path, paint, rule = "nonzero") {
      scoped(() => {
        ctx.clip(path, rule);
        clips.push(contour(path, rule));
      }, paint);
    },
    transformed(matrix, paint) {
      if (matrix.length !== 6 || !matrix.every(Number.isFinite)) throw new RangeError("Invalid drawing transform");
      scoped(() => ctx.transform(...matrix), paint);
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
    if (!(x >= 0 && y >= 0 && x < raster.width && y < raster.height)) return null;
    for (let i = regions.length - 1; i >= 0; i--) {
      const {shapes, id, stroke} = regions[i];
      if (!shapes.every(s => ctx.isPointInPath(s.path, x, y, s.rule))) continue;
      if (!stroke) return id;
      ctx.save();
      try {
        ctx.setTransform(stroke.matrix);
        lineStyle(stroke.style);
        if (ctx.isPointInStroke(stroke.path, x, y)) return id;
      } finally { ctx.restore(); }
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
