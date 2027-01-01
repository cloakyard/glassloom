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
    // A circular arc can exceed half a side if the adjacent corner
    // leaves room. Colliding radii instead clamp independently, unlike
    // CSS which rescales the entire set when one sum exceeds a side.
    if (!uniform && style === "circular" && corners.some(value => value > max)) {
      const expanded = corners.map(value => Math.max(0, value - gap));
      const [tl, tr, br, bl] = expanded;
      if (tl + tr <= width && bl + br <= width && tl + bl <= height && tr + br <= height) {
        return expanded;
      }
    }
    return corners.map(value => shape === "rectangle" ? Math.max(0, Math.min(Math.min(limit, value) - gap, max)) : max);
  }
  function radiusIn(child) {
    if (!uniform) throw new RangeError("Use radiiIn for uneven corners");
    return radiiIn(child)[0];
  }
  function relative(child) {
    if (style === "continuous" && shape !== "circle") return continuousPath(child, radiiIn(child));
    const path = new Path2D();
    const radii = radiiIn(child);
    if (shape === "circle") {
      path.arc(child.x + child.width/2, child.y + child.height/2, radii[0], 0, Math.PI * 2);
    } else {
      path.roundRect(child.x, child.y, child.width, child.height, radii);
    }
    return path;
  }
  function concentricRadiiIn(child, minimum = 0) {
    if (shape === "rectangle") return concentricRadii(parent, corners, direction === "rtl", frame(child), minimum);
    if (!Number.isFinite(minimum) || minimum < 0) throw new RangeError("Invalid minimum corner radius");
    return radiiIn(child);
  }
  function concentric(child, minimum = 0) {
    return continuousPath(child, concentricRadiiIn(child, minimum));
  }
  function continuousPath(child, radii) {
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
  return {radiusIn, radiiIn, relative, concentric, concentricRadiiIn};
}

// Match ConcentricRectangle in both the canvas and the live DOM layer.
// Each physical corner uses the larger of its two logical edge gaps.
// ContainerRelativeShape instead uses the smallest gap across all sides.
function concentricRadii(parent, corners, rtl, child, minimum) {
  if (!Number.isFinite(minimum) || minimum < 0) throw new RangeError("Invalid minimum corner radius");
  const limit = Math.min(parent.width, parent.height) / 2;
  const max = Math.min(child.width, child.height) / 2;
  const left = child.x - parent.x, right = parent.x + parent.width - child.x - child.width;
  const top = child.y - parent.y, bottom = parent.y + parent.height - child.y - child.height;
  const leading = rtl ? right : left, trailing = rtl ? left : right;
  const radius = (i, x, y) => Math.min(max,
    Math.max(minimum, Math.min(limit, corners[i]) - Math.max(0, x, y)));
  return [radius(0, leading, top), radius(1, trailing, top),
    radius(2, trailing, bottom), radius(3, leading, bottom)];
}

// Border radii are local CSS lengths. The measured border box also
// includes zoom and transforms on ancestors. Compare both axes so an
// intentional horizontal stretch (e.g. a tab lens) keeps circular ends.
export function uniformScale(box, css) {
  let w = parseFloat(css.width), h = parseFloat(css.height);
  if (css.boxSizing === "content-box") {
    w += parseFloat(css.paddingLeft) + parseFloat(css.paddingRight) +
      parseFloat(css.borderLeftWidth) + parseFloat(css.borderRightWidth);
    h += parseFloat(css.paddingTop) + parseFloat(css.paddingBottom) +
      parseFloat(css.borderTopWidth) + parseFloat(css.borderBottomWidth);
  }
  if (!(w > 0 && h > 0 && box.width > 0 && box.height > 0)) return 1;
  // Use the longer axis to minimize fractional layout rounding error.
  const scale = w >= h ? box.width / w : box.height / h;
  const error = w >= h ? box.height - h * scale : box.width - w * scale;
  return Math.abs(error) < .05 && Math.abs(scale - 1) > 1e-5 ? scale : 1;
}

// CSS transitions expose property names in kebab case, keyframes in
// camel case. A color or opacity animation needs no geometry sampling.
export function movesGeometry(animation) {
  return animation.effect?.getKeyframes().some(key => Object.keys(key).some(prop =>
    /^(--|border.*(radius|width)|top|right|bottom|left|inset|width|height|margin|padding|transform|translate|scale)/i.test(prop)));
}

const enclosing = node => node.assignedSlot || node.parentElement || node.getRootNode().host;
const physicalCorners = ["border-top-left-radius", "border-top-right-radius",
  "border-bottom-right-radius", "border-bottom-left-radius"];

// A window or a marked frame owns its corners through wrappers and shadow
// slots. Without a marked ancestor use the direct parent. Resolve both
// rectangles in viewport coordinates so a shared scroll cancels out.
export function concentricLayer(target, finish = () => ({}), options = {}) {
  const win = target.ownerDocument.defaultView;
  let host, chain, motion, connected, events, changes, resize, invalidate, animations;
  let original, applied, generated, previous, pending, localScale;
  if (!Number.isFinite(options.minimum ?? 0) || options.minimum < 0) {
    throw new RangeError("Invalid minimum corner radius");
  }

  function follow(event) {
    if (event.target !== event.currentTarget) return;
    animations = undefined;
    invalidate();
  }
  function disconnect() {
    events?.abort();
    changes?.disconnect();
    resize?.disconnect();
  }
  function bind() {
    const path = [target];
    let parent = target.parentElement ?? enclosing(target);
    for (let node = enclosing(target); node; node = enclosing(node)) {
      path.push(node);
      if (node.matches("[data-gl-container], .gl-window")) {
        parent = node;
        break;
      }
    }
    connected = target.isConnected;
    animations = undefined;
    // Changing a CSS class or adding a sibling need not rearm every
    // observer. An initial resize notification would paint a second time.
    if (host === parent && chain?.length === path.length &&
        path.every((node,i) => node === chain[i])) return;
    disconnect();
    chain = path;
    host = parent;
    // The unmarked fallback still watches the outer chain for a new
    // container, but an animation above the direct parent moves both boxes.
    motion = path.at(-1) === host ? path : path.slice(0, path.indexOf(host) + 1);
    events = new win.AbortController();
    const {signal} = events;
    changes = new win.MutationObserver(records => {
      // Writing the hit target after a paint must not request another paint.
      if (records.every(r => r.target === target && r.attributeName === "style" &&
          applied === target.getAttribute("style"))) return;
      if (target.style.borderRadius !== generated) previous = undefined;
      if (records.some(r => r.type === "childList" || r.attributeName === "slot" ||
          (r.target !== target && ["class","data-gl-container"].includes(r.attributeName)))) bind();
      invalidate();
    });
    for (const node of chain) {
      // A shadow host does not see child mutations inside its shadow root.
      if (node.parentNode instanceof win.ShadowRoot) changes.observe(node.parentNode, {childList:true});
      changes.observe(node, {childList: node !== target, attributeFilter:
        ["class","dir","style","hidden","slot","data-gl-container"]});
      node.addEventListener("scroll", invalidate, {passive:true, signal});
      if (node.localName === "slot") node.addEventListener("slotchange", () => { bind(); invalidate(); }, {signal});
    }
    if (!host) return;
    resize = new win.ResizeObserver(invalidate);
    resize.observe(host, {box:"border-box"});
    // Moving a wrapper also moves the target relative to its host.
    for (const node of motion) {
      for (const event of ["transitionrun","transitionend","transitioncancel","animationstart","animationend","animationcancel"]) {
        node.addEventListener(event, follow, {signal});
      }
    }
  }
  function resolve(box) {
    // Detached targets have no parent to notify us of their reinsertion.
    // The surface watches the target's size and wakes when it returns.
    if (invalidate && connected !== target.isConnected) bind();
    const parent = host ?? enclosing(target);
    localScale = uniformScale(box, win.getComputedStyle(target));
    if (!parent) return [0, 0, 0, 0];
    const outer = parent.getBoundingClientRect();
    const css = win.getComputedStyle(parent);
    const zoom = uniformScale(outer, css);
    const length = (v, axis) => (parseFloat(v) || 0) * (v.endsWith("%") ? axis/100 : zoom);
    const corners = physicalCorners.map(key => {
      const value = css.getPropertyValue(key);
      if (value.endsWith("px") && !value.includes(" ")) return parseFloat(value) * zoom;
      // The continuous child has one radius per corner. Fit both axes.
      const [x,y=x] = value.split(" ");
      return Math.min(length(x, outer.width), length(y, outer.height));
    });
    const minimum = options.minimum ?? 0;
    return concentricRadii(outer, corners, css.direction === "rtl", box,
      Number.isFinite(minimum) ? minimum * localScale : NaN);
  }
  return {target,
    observeGeometry(schedule) {
      if (invalidate === schedule) return;
      original = physicalCorners.map(key => [key, target.style.getPropertyValue(key),
        target.style.getPropertyPriority(key)]);
      invalidate = schedule;
      bind();
    },
    material(box, scale, dark) {
      pending = resolve(box);
      return {...finish(box, scale, dark), radii: pending, continuous: true};
    },
    present() {
      // The solid path skips material(). Keep the same target there and
      // wait until after the shader's layout reads to write the CSS.
      const visual = pending ?? resolve(target.getBoundingClientRect());
      const radii = localScale === 1 ? visual : visual.map(r => r / localScale);
      pending = undefined;
      if (!previous || radii.some((r,i) => r !== previous[i])) {
        target.style.borderRadius = radii.map(r => r+"px").join(" ");
        generated = target.style.borderRadius;
        applied = target.getAttribute("style");
        previous = radii;
      }
      if (host) {
        // Query animations once per change. A repeating opacity or color
        // effect must not leave an otherwise stationary surface repainting.
        animations ??= motion.flatMap(node => node.getAnimations()).filter(movesGeometry);
        if (animations.some(a => a.playState === "running")) invalidate();
      }
    },
    destroy() {
      disconnect();
      for (const args of original ?? []) target.style.setProperty(...args);
      original = applied = generated = pending = previous = undefined;
      events = changes = resize = invalidate = animations = host = chain = motion = connected = undefined;
    },
  };
}

const blends = new Set(["normal", "multiply", "screen", "overlay", "darken", "lighten",
  "color-dodge", "color-burn", "hard-light", "soft-light", "difference", "exclusion",
  "hue", "saturation", "color", "luminosity"]);

// Register hit regions while painting. A region retains the transform, fill
// rule and complete clip stack from its own draw, even after a later restore.
export function mountCanvas(canvas, {width, height, draw, minRasterScale = 1}) {
  if (![width, height].every(v => Number.isFinite(v) && v > 0)) throw new RangeError("Invalid canvas size");
  if (![1,2,4].includes(minRasterScale)) throw new RangeError("Expected a 1×, 2× or 4× sample grid");
  const doc = canvas.ownerDocument, win = doc.defaultView ?? window;
  const raster = minRasterScale === 1 ? canvas : doc.createElement("canvas");
  const ctx = raster.getContext("2d");
  const clips = [], regions = [];
  let disposed = false, container, painted = false, symbols = new WeakMap();
  // One isolated raster per live symbol per scene. Translation, reflection,
  // opacity and blend are properties of a stamp, not of the original art.
  function resolve(symbol) {
    const {width: w, height: h, paint, version} = symbol;
    const old = symbols.get(symbol);
    if (old && old.paint === paint && old.version === version && old.w === w && old.h === h
        && old.rasterWidth === raster.width && old.rasterHeight === raster.height) return old;
    const rw = Math.max(1, Math.round(w * raster.width / width));
    const rh = Math.max(1, Math.round(h * raster.height / height));
    if (![w, h].every(v => v > 0 && Number.isFinite(v)) || typeof paint !== "function"
        || !Number.isSafeInteger(rw) || !Number.isSafeInteger(rh)) throw new TypeError("Invalid canvas symbol");
    const image = doc.createElement("canvas");
    image.width = rw;
    image.height = rh;
    const layer = image.getContext("2d");
    layer.setTransform(rw / w, 0, 0, rh / h, 0, 0);
    paint(layer);
    const bounds = new Path2D();
    bounds.rect(0, 0, w, h);
    const entry = {image, bounds, paint, version, w, h, rasterWidth: raster.width, rasterHeight: raster.height};
    symbols.set(symbol, entry);
    return entry;
  }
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
    symbol(symbol, x, y, {opacity = 1, blendMode = "normal", id} = {}) {
      if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(opacity)
          || opacity < 0 || opacity > 1 || !blends.has(blendMode)) {
        throw new RangeError("Invalid symbol position, opacity or blend mode");
      }
      if (!opacity || !ctx.globalAlpha) return;
      const {image, bounds, w, h} = resolve(symbol);
      if (id === undefined && opacity === 1 && blendMode === "normal" && ctx.globalCompositeOperation === "source-over") {
        ctx.drawImage(image, x, y, w, h);
        return;
      }
      ctx.save();
      try {
        ctx.translate(x, y);
        ctx.globalAlpha *= opacity;
        ctx.globalCompositeOperation = blendMode === "normal" ? "source-over" : blendMode;
        ctx.drawImage(image, 0, 0, w, h);
        if (id !== undefined) {
          const shapes = [...clips, contour(bounds, "nonzero")];
          if (symbol.hitPath) shapes.push(contour(symbol.hitPath, "nonzero"));
          regions.push({id, shapes});
        }
      } finally { ctx.restore(); }
    },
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
  function render(resize) {
    if (disposed) return;
    const bounds = canvas.getBoundingClientRect();
    if (!bounds.width || !bounds.height) {
      regions.length = 0;
      painted = false;
      return;
    }
    // Match the shared surface's backing size. Supersampling changes only
    // the intermediate raster, including after zoom or a display change.
    const scale = Math.min(win.devicePixelRatio, 3);
    const w = Math.max(1, Math.round(bounds.width * scale));
    const h = Math.max(1, Math.round(bounds.height * scale));
    const rw = raster === canvas ? w : Math.max(w, Math.round(bounds.width * minRasterScale));
    const rh = raster === canvas ? h : Math.max(h, Math.round(bounds.height * minRasterScale));
    // The first observer delivery and a window resize can describe exactly
    // the frame already on screen. A caller's explicit redraw always paints.
    if (resize && painted && canvas.width === w && canvas.height === h
        && raster.width === rw && raster.height === rh) return;
    painted = false;
    regions.length = 0;
    if (w !== canvas.width) canvas.width = w;
    if (h !== canvas.height) canvas.height = h;
    if (raster !== canvas) {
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
    painted = true;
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
  const redraw = () => render(false);
  const resize = () => render(true);
  const observer = new win.ResizeObserver(resize);
  redraw();
  observer.observe(canvas);
  win.addEventListener("resize", resize);
  return {redraw, hitTest, destroy() {
    disposed = true;
    regions.length = 0;
    symbols = new WeakMap();
    win.removeEventListener("resize", resize);
    observer.disconnect();
  }};
}
