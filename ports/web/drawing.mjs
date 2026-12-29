// App-owned Canvas 2D backdrops. Layout is in CSS pixels, independently
// of the source asset's scale and the destination device pixel ratio.
export function drawBitmap(ctx, source, {x, y, width, height}, {
  mode = "original", scale = 1, anchor = [.5, .5], clip = true,
} = {}) {
  const w = source.naturalWidth ?? source.width, h = source.naturalHeight ?? source.height;
  if (![x, y, w, h, width, height, scale, ...anchor].every(Number.isFinite) ||
      Math.min(w, h, width, height, scale) <= 0 || anchor.length !== 2) {
    throw new RangeError("Invalid bitmap bounds");
  }
  let sx = width / w, sy = height / h;
  switch (mode) {
    case "original": sx = sy = 1 / scale; break;
    case "fit": sx = sy = Math.min(sx, sy); break;
    case "fill": sx = sy = Math.max(sx, sy); break;
    case "stretch": break;
    default: throw new RangeError("Invalid bitmap mode");
  }
  const target = {x: x + (width - w * sx) * anchor[0], y: y + (height - h * sy) * anchor[1],
    width: w * sx, height: h * sy};
  ctx.save();
  try {
    if (clip) {
      const path = new Path2D();
      path.rect(x, y, width, height);
      ctx.clip(path);
    }
    ctx.drawImage(source, target.x, target.y, target.width, target.height);
  } finally { ctx.restore(); }
  return target;
}

// Recolor the alpha mask once at the asset's resolution before scaling.
export function tintBitmap(source, color) {
  const canvas = document.createElement("canvas");
  canvas.width = source.naturalWidth ?? source.width;
  canvas.height = source.naturalHeight ?? source.height;
  const ctx = canvas.getContext("2d");
  ctx.drawImage(source, 0, 0);
  ctx.globalCompositeOperation = "source-in";
  ctx.fillStyle = color;
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.globalCompositeOperation = "source-over";
  return canvas;
}

// Mirror crates/glassloom/src/gradient.rs. Oklab's linear transform
// cancels during interpolation, so mix premultiplied cube-root LMS directly.
const clamp = t => Math.min(1, Math.max(0, t));
const linear = c => c <= .04045 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4;
const srgb = c => 255 * (c <= .0031308 ? c * 12.92 : 1.055 * c ** (1 / 2.4) - .055);
const steps = 2048;

function sample([offset, rgb, alpha = 1]) {
  if (!Number.isFinite(offset) || !Number.isInteger(rgb) || rgb < 0 || rgb > 0xffffff || !Number.isFinite(alpha)) {
    throw new RangeError("Expected [position, 0xRRGGBB, opacity]");
  }
  const [r, g, b] = [16, 8, 0].map(n => linear(((rgb >> n) & 255) / 255));
  const a = clamp(alpha);
  return {offset: clamp(offset), a,
    l: Math.cbrt(.41222146*r + .53633255*g + .051445995*b) * a,
    m: Math.cbrt(.2119035*r + .6806995*g + .10739696*b) * a,
    s: Math.cbrt(.08830246*r + .28171885*g + .6299787*b) * a};
}

function mix(out, i, first, last, t) {
  const a = first.a + (last.a - first.a) * t;
  if (a <= 0) return;
  const l = ((first.l + (last.l - first.l) * t) / a) ** 3;
  const m = ((first.m + (last.m - first.m) * t) / a) ** 3;
  const s = ((first.s + (last.s - first.s) * t) / a) ** 3;
  out[i] = srgb(4.0767417*l - 3.3077116*m + .23096994*s);
  out[i+1] = srgb(-1.268438*l + 2.6097574*m - .3413194*s);
  out[i+2] = srgb(-.0041960863*l - .7034186*m + 1.7076147*s);
  out[i+3] = a * 255;
}

// Linear interpolation of atan on [0,1] in color-ramp units. With
// |atan''| <= 1 the error is at most steps/(2π * 8 * 256²) < .00063.
let octant;
function angleTable() {
  if (!octant) {
    octant = new Float64Array(257);
    for (let i = 0; i <= 256; i++) octant[i] = Math.atan(i / 256) * steps / (2 * Math.PI);
  }
  return octant;
}

// Angles live in unit coordinates, including on a non-square canvas.
// At low density the endpoint colors can meet inside one pixel. Average
// four premultiplied samples there. At 2x keep the native pixel centers.
function paintAngular(image, pixels, colors, center, start, sweep, scale) {
  const {width:w, height:h, data} = image;
  const output = new Uint32Array(data.buffer);
  if (!sweep) {
    output.fill(pixels[0]);
    return image;
  }
  const seam = 180 + sweep / 2, blend = 360 / 256;
  const full = sweep === 360 && Math.abs(start) <= 360;
  const table = full && angleTable();
  const offset = steps * 2 - start * steps / 360;
  const axis = (start % 360 + seam) * Math.PI / 180;
  const nx = Math.cos(axis), ny = Math.sin(axis);
  const radius = .25 * clamp(2 - scale);
  const du = radius / w, dv = radius / h;
  const extent = Math.abs(ny) * du + Math.abs(nx) * dv;
  const slope = Math.tan(blend * Math.PI / 360);
  // The gap opposite a partial sweep holds the two endpoint colors.
  // Test its inner wedge by projection, leaving a blend-width margin
  // at both ends. Keep the original wrap for large starting angles.
  const plateau = Math.abs(start) <= 360 && sweep < 360
    ? Math.tan((Math.min(180, 360 - sweep) - blend) * Math.PI / 360) : 0;
  const taps = new Uint8ClampedArray(16);
  const packed = new Uint32Array(taps.buffer);

  function sampleAt(u, v, i) {
    // Avoid remainders on ordinary turns. Keep the order of additions
    // before rounding so the full-density seam and ramp stay byte exact.
    const degrees = Math.atan2(v, u) * 180 / Math.PI - start;
    const turn = (Math.abs(degrees) < 360 ? degrees : degrees % 360) + 360;
    const angle = turn >= 360 ? turn - 360 : turn;
    const delta = angle - seam + 540;
    const distance = (delta >= 360 ? delta - 360 : delta) - 180;
    if (Math.abs(distance) >= blend / 2) {
      if (angle >= seam) return pixels[0];
      if (angle >= sweep) return pixels[steps];
      return pixels[Math.round(angle / sweep * steps)];
    }
    packed[i] = 0;
    mix(taps, 4*i, colors[colors.length-1], colors[0], .5 + distance / blend);
    return packed[i];
  }

  // Reuse the horizontal projection without changing rounding at the seam.
  const columns = new Float64Array(w);
  for (let x = 0; x < w; x++) columns[x] = (x + .5) / w - center[0];
  for (let y = 0, i = 0; y < h; y++) {
    const v = (y + .5) / h - center[1];
    for (let x = 0; x < w; x++, i++) {
      const u = columns[x];
      // Project onto the seam ray and its normal. Include the blend wedge,
      // the tap offsets and the singularity at the gradient center.
      const along = nx*u + ny*v;
      const across = nx*v - ny*u;
      const nearSeam = along >= 0 && Math.abs(across) <= extent + (along + du + dv) * slope;
      const nearCenter = Math.abs(u) <= 4*du && Math.abs(v) <= 4*dv;
      if (!radius || !(nearSeam || nearCenter)) {
        if (full && !nearSeam && !nearCenter) {
          // Fold into the first octant, then restore the quadrant. Keep
          // exact atan2 at the pole, around the seam and at any ramp
          // boundary close enough for interpolation to affect rounding.
          const a = Math.abs(u), b = Math.abs(v);
          const t = (a > b ? b / a : a / b) * 256;
          const j = Math.min(t | 0, 255);
          let unit = table[j] + (t - j) * (table[j+1] - table[j]);
          if (b > a) unit = steps / 4 - unit;
          if (u < 0) unit = steps / 2 - unit;
          const angle = (v < 0 ? -unit : unit) + offset;
          const index = (angle + .5) | 0;
          const slot = index & (steps - 1);
          // Each half of the blend covers four ramp slots.
          if (slot > 4 && slot < steps - 4 && Math.abs(angle - index) < .499) {
            output[i] = pixels[slot];
            continue;
          }
        }
        if (plateau > 0 && !nearSeam && along > 0 && Math.abs(across) < along * plateau) {
          output[i] = across < 0 ? pixels[steps] : pixels[0];
        } else {
          output[i] = sampleAt(u, v, 0);
        }
        continue;
      }
      packed[0] = sampleAt(u-du, v-dv, 0);
      packed[1] = sampleAt(u+du, v-dv, 1);
      packed[2] = sampleAt(u-du, v+dv, 2);
      packed[3] = sampleAt(u+du, v+dv, 3);
      const a = taps[3], b = taps[7], c = taps[11], d = taps[15];
      const total = a+b+c+d;
      if (!total) continue;
      data[4*i+3] = total/4;
      for (let k = 0; k < 3; k++) {
        data[4*i+k] = (a*taps[k] + b*taps[k+4] + c*taps[k+8] + d*taps[k+12]) / total;
      }
    }
  }
  return image;
}

// Reuse one ramp across multiple geometries, scales and frames.
export function createGradient(stops) {
  const colors = stops.map(sample).sort((a, b) => a.offset - b.offset);
  const ramp = new Uint8ClampedArray((steps + 1) * 4);
  const pixels = new Uint32Array(ramp.buffer);
  for (let i = 0, j = 0; colors.length && i <= steps; i++) {
    const t = i / steps;
    while (j + 1 < colors.length && colors[j+1].offset <= t) j++;
    const a = colors[j], b = colors[j+1] ?? a;
    mix(ramp, i * 4, a, b, b.offset > a.offset ? clamp((t - a.offset) / (b.offset - a.offset)) : 0);
  }
  return function rasterize(width, height, scale, geometry) {
    if (![width, height, scale].every(x => Number.isFinite(x) && x > 0)) throw new RangeError("Invalid gradient size");
    const {type, center = [.5, .5], from = [0, .5], to = [1, .5], inner = 0, outer,
      start = 0, sweep = 360} = geometry;
    if (![center, from, to].every(p => p.length === 2 && p.every(Number.isFinite))) throw new RangeError("Invalid point");
    if (type === "radial" && ![inner, outer].every(r => Number.isFinite(r) && r >= 0)) {
      throw new RangeError("Expected nonnegative radii");
    }
    if (type === "angular" && (!Number.isFinite(start) || !Number.isFinite(sweep) || sweep < 0 || sweep > 360)) {
      throw new RangeError("Expected an angle and a sweep between 0 and 360 degrees");
    }
    const w = Math.max(1, Math.round(width * scale)), h = Math.max(1, Math.round(height * scale));
    const image = new ImageData(w, h);
    if (!colors.length) return image;
    if (type === "angular") return paintAngular(image, pixels, colors, center, start, sweep, scale);
    const output = new Uint32Array(image.data.buffer);
    if (type === "linear") {
      const dx = (to[0] - from[0]) * width, dy = (to[1] - from[1]) * height;
      const denom = dx * dx + dy * dy || 1;
      // Axis-aligned gradients only need one projection per row or column.
      // Keep both terms when extreme coordinates overflow before multiplying by zero.
      if (dx === 0 && Number.isFinite((Math.abs(from[0]) + 1) * width)) {
        for (let y = 0; y < h; y++) {
          const t = (((y + .5) / h - from[1]) * height * dy) / denom;
          output.fill(pixels[Math.round(clamp(t) * steps)], y * w, (y + 1) * w);
        }
      } else if (dy === 0 && Number.isFinite((Math.abs(from[1]) + 1) * height)) {
        for (let x = 0; x < w; x++) {
          const t = (((x + .5) / w - from[0]) * width * dx) / denom;
          output[x] = pixels[Math.round(clamp(t) * steps)];
        }
        // Double the painted rows on each pass. copyWithin clips the last block.
        for (let n = w; n < output.length; n *= 2) output.copyWithin(n, 0, n);
      } else {
        const columns = new Float64Array(w);
        for (let x = 0; x < w; x++) columns[x] = ((x + .5) / w - from[0]) * width * dx;
        for (let y = 0, i = 0; y < h; y++) {
          const row = ((y + .5) / h - from[1]) * height * dy;
          for (let x = 0; x < w; x++, i++) {
            output[i] = pixels[Math.round(clamp((columns[x] + row) / denom) * steps)];
          }
        }
      }
    } else if (type === "radial") {
      // Rows beyond both radii have a single color, including reversed ramps.
      const limit = Math.max(inner, outer);
      const edge = outer < inner ? pixels[0] : pixels[steps];
      const columns = new Float64Array(w);
      for (let x = 0; x < w; x++) columns[x] = ((x + .5) / w - center[0]) * width;
      for (let y = 0; y < h; y++) {
        const row = ((y + .5) / h - center[1]) * height;
        if (Math.abs(row) >= limit) {
          output.fill(edge, y * w, (y + 1) * w);
          continue;
        }
        for (let x = 0, i = y * w; x < w; x++, i++) {
          const r = Math.hypot(columns[x], row);
          const t = outer === inner ? Number(r >= outer) : (r - inner) / (outer - inner);
          output[i] = pixels[Math.round(clamp(t) * steps)];
        }
      }
    } else throw new RangeError("Unknown gradient geometry");
    return image;
  };
}

// Row-major unit-square grid. The palette is stable while vertices move.
// Solve the inverse bilinear map per convex cell as in gradient/mesh.rs.
export function createMeshGradient(columns, rows, colors) {
  if (![columns, rows].every(n => Number.isInteger(n) && n >= 2) || colors.length !== columns * rows) {
    throw new RangeError("Invalid mesh dimensions");
  }
  const palette = colors.map(c => sample(Array.isArray(c) ? [0, ...c] : [0, c]));
  const cross = (ax, ay, bx, by) => ax*by - ay*bx;
  function between(result, a, b, t) {
    result.l = a.l + t*(b.l - a.l);
    result.m = a.m + t*(b.m - a.m);
    result.s = a.s + t*(b.s - a.s);
    result.a = a.a + t*(b.a - a.a);
  }
  return function rasterize(width, height, points) {
    if (![width, height].every(n => Number.isInteger(n) && n > 0) || points.length !== palette.length) {
      throw new RangeError("Invalid mesh size");
    }
    points.forEach(([x,y], i) => {
      const col = i % columns, row = Math.floor(i / columns);
      if (![x,y].every(t => Number.isFinite(t) && t >= 0 && t <= 1) ||
          (col === 0 && x !== 0) || (col === columns-1 && x !== 1) ||
          (row === 0 && y !== 0) || (row === rows-1 && y !== 1)) {
        throw new RangeError("Mesh boundary must follow the unit square");
      }
    });
    const image = new ImageData(width, height);
    const top = {}, bottom = {};
    for (let i = 0; i < points.length - columns; i++) {
      if (i % columns === columns-1) continue;
      const indices = [i, i+1, i+columns+1, i+columns];
      const corners = indices.map(index => points[index]);
      for (let j = 0; j < 4; j++) {
        const [x,y] = corners[j], [r,s] = corners[(j+1)%4], [t,u] = corners[(j+3)%4];
        if (cross(r-x, s-y, t-x, u-y) <= 1e-10) throw new RangeError("Folded mesh cell");
      }
      const [[x0,y0],[x1,y1],[x2,y2],[x3,y3]] = corners;
      const [tl,tr,br,bl] = indices.map(index => palette[index]);
      const bx = x1-x0, by = y1-y0, cx = x3-x0, cy = y3-y0;
      const dx = x2-x3-bx, dy = y2-y3-by;
      const a = cross(dx,dy,cx,cy), determinant = cross(bx,by,cx,cy);
      const left = Math.floor(Math.min(x0,x1,x2,x3)*width), right = Math.ceil(Math.max(x0,x1,x2,x3)*width);
      const first = Math.floor(Math.min(y0,y1,y2,y3)*height), last = Math.ceil(Math.max(y0,y1,y2,y3)*height);
      for (let y = first; y < last; y++) {
        const py = (y+.5)/height - y0;
        for (let x = left; x < right; x++) {
          const px = (x+.5)/width - x0;
          const k = determinant + cross(px,py,dx,dy), t = cross(px,py,bx,by);
          const disc = k*k - 4*a*t;
          if (disc <= 0) continue;
          const v = k >= 0 ? -2*t/(k + Math.sqrt(disc)) : (Math.sqrt(disc) - k)/(2*a);
          if (v < -1e-8 || v > 1+1e-8) continue;
          const ex = bx+dx*v, ey = by+dy*v;
          const u = Math.abs(ex) > Math.abs(ey) ? (px-cx*v)/ex : (py-cy*v)/ey;
          if (u < -1e-8 || u > 1+1e-8) continue;
          between(top, tl, tr, clamp(u));
          between(bottom, bl, br, clamp(u));
          mix(image.data, 4*(y*width+x), top, bottom, clamp(v));
        }
      }
    }
    return image;
  };
}
