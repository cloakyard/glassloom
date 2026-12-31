import {resolveLens} from "./profiles.mjs";
import {standardFinish} from "./material.mjs";

// Keep the 28 floats in shaders/glass.wgsl order. All caller geometry is in CSS pixels.
// A group joins equal circular members inside the supplied bounds, just like GlassToolbarGroup.
export function lensParameters(lens) {
  const {x, y, width, height, scale = 1, dark = false, active = true, contrast = false,
    continuous = lens.role === "pull-sheet", group, standard, profiles} = lens;
  let {radius} = lens;
  const {radii, ellipse = false} = lens;
  if (ellipse || radii !== undefined) {
    if (group || standard !== undefined || lens.controlBevel !== undefined || radius !== undefined ||
        (ellipse && (ellipse !== true || continuous || radii !== undefined))) {
      throw new RangeError("Choose one glass outline for an individual lens");
    }
    if (!ellipse && (!Array.isArray(radii) || radii.length !== 4 ||
        ![radii[0], radii[1], radii[2], radii[3]].every(r => Number.isFinite(r) && r >= 0))) {
      throw new RangeError("Expected four finite, nonnegative clockwise radii");
    }
    // Use one optical depth across all quadrants, including square corners.
    radius = ellipse ? Math.min(width, height) / 2 : Math.max(...radii);
  }
  const optics = resolveLens(lens);
  const {s, frost, button, sheetDepth} = optics;
  if (lens.role === "pull-sheet" && (standard !== undefined || lens.bend !== undefined)) {
    throw new RangeError("Pull sheets use the sheet depth and refraction profile");
  }
  const {brightness = optics.brightness, saturation = optics.saturation, rim = optics.rim,
    highlight = optics.highlight, halo = optics.halo} = lens;
  // A per-layer finish overrides the profile. Inactivity and the no-refraction
  // setting still win, including the radius limit on a small background lens.
  const bend = active && lens.refracts !== false ? lens.bend ?? optics.bend : optics.bend;
  const zoom = lens.magnification ?? 1;
  const dispersion = lens.dispersion ?? optics.dispersion;
  const opacity = lens.lensOpacity ?? 1;
  const standalone = !standard && !group && (lens.role === "slider" || lens.role === "switch");
  const bevel = lens.controlBevel;
  if (bevel !== undefined && (!standalone || (bevel !== "track" && bevel !== "selection" && bevel !== "tab"))) {
    throw new RangeError("A track, selection or tab bevel requires a standalone slider or switch");
  }
  const {plateHeight:plate,plateWidth,plateOffsetX} = lens;
  if (plateWidth !== undefined && (plate === undefined || !Number.isFinite(plateWidth) || plateWidth <= 0) ||
      plateOffsetX !== undefined && (plateWidth === undefined || !Number.isFinite(plateOffsetX))) {
    throw new RangeError("Tab plate width requires height and a finite horizontal offset");
  }
  if (plate !== undefined && (bevel !== "tab" || continuous || !Number.isFinite(plate) || plate <= 0)) {
    throw new RangeError("A supporting plate requires a positive height and a circular tab bevel");
  }
  if (!Number.isFinite(zoom) || zoom < 1 || (zoom !== 1 && !standalone)) {
    throw new RangeError("Magnification requires a standalone slider or switch and a scale of at least one");
  }
  if (!Number.isFinite(dispersion) || dispersion < 0 || dispersion > 1 || (dispersion && group)) {
    throw new RangeError("Dispersion requires a single lens and a value from zero to one");
  }
  if (!Number.isFinite(opacity) || opacity < 0 || opacity > 1 || (opacity !== 1 && !standalone)) {
    throw new RangeError("Lens opacity requires a standalone slider or switch and a value from zero to one");
  }
  const {members = 2, vertical = false, spacing = 32, falloff = optics.falloff,
    filter = optics.filter, diffusion = optics.diffusion, shadow = optics.shadow} = group ?? {};
  const diameter = vertical ? width : height;
  const span = (vertical ? height : width) - diameter;
  if (group) {
    if (continuous || !Number.isSafeInteger(members) || members < 2 || span <= 0 || spacing < 0) {
      throw new RangeError("Invalid circular group");
    }
    radius = diameter / 2;
  }
  if (![x, y, width, height, radius, scale, s, bend, brightness, saturation, rim, highlight, halo,
        spacing, falloff, filter, diffusion, shadow].every(Number.isFinite)
    || width <= 0 || height <= 0 || scale <= 0 || radius < 0) {
    throw new RangeError("Invalid glass geometry or finish");
  }
  // Populate one fresh uniform block directly. Retained layers from
  // earlier frames may still reference their own snapshots.
  const values = new Float32Array(28);
  values[0] = (x + width / 2) * scale;
  values[1] = (y + height / 2) * scale;
  values[2] = width * scale / 2;
  values[3] = height * scale / 2;
  values[4] = Math.min(radius, width / 2, height / 2) * scale;
  values[5] = scale;
  // Zero members selects the flat background branch of the shared shader.
  if (standard !== undefined) {
    if (continuous || group) throw new RangeError("Standard materials use circular corners and no groups");
    const profile = profiles?.forAppearance(dark);
    const finish = standardFinish(profile ? {
      blurScale: profile["material.blur.scale"], tintScale: profile["material.tint.scale"],
      brightness: profile["material.brightness"], saturation: profile["material.saturation"],
      ...standard,
    } : standard, dark, contrast);
    values[7] = Math.fround(finish.blur) * scale;
    values[8] = finish.tint;
    values[9] = Number(dark);
    values[11] = Number(contrast);
    values[12] = finish.tone;
    values[24] = finish.saturation;
    return values;
  }
  // GPUI stores these four controls as normalized bytes. A shadow can
  // survive disabled refraction, but only between the two end stops.
  const edge = (value, enabled = bend > 0) => group && active && enabled
    ? Math.round(Math.fround(255 * Math.max(0, Math.min(1, Math.fround(value))))) / 255 : 0;
  // Custom frost, solid and contrast profiles keep their own finish.
  const control = bevel && active && !contrast && bend<0 && !frost && !s
    ? (bevel==="tab" ? 16 : bevel==="selection" ? 8 : lens.role==="slider" ? 12 : 4) : 0;
  const split = sheetDepth ? (contrast ? 0 : dispersion * bend * scale)
    : active && !contrast && bend && (control || frost > 0 || (bend < 0 && zoom > 1)) ? dispersion * scale : 0;
  values[6] = bend * scale;
  values[7] = frost * scale;
  values[8] = s;
  values[9] = Number(dark);
  values[10] = Number(!active);
  values[11] = Number(contrast);
  values[12] = brightness;
  values[13] = group ? span * scale / 2 : 0;
  // A single menu has no join. Use the same positive spacing as the
  // Rust resolver, preserving the negative continuous-corner marker.
  const menuDiffusion = lens.role === "menu" && active
    ? Math.min(1, frost / 8) * Math.min(1, 2 - 2 * s) : 0;
  values[14] = group ? spacing * scale : continuous ? -scale : menuDiffusion * scale;
  // A lone circular tab has no join. Use its free spacing slot for the
  // fraction of the lip backed by the plate. Ease the fold in as each
  // edge clears the one-point rim and crosses the four-point halo.
  if (control === 16 && plate !== undefined) {
    const t = Math.max(0,Math.min(1,((height-plate)/2-1)/3));
    values[14] = 1-t*t*(3-2*t);
  }
  values[15] = group ? members : 1;
  values[16] = split;
  values[17] = 1 - opacity;
  values[18] = sheetDepth ? -sheetDepth * scale : bend < 0 ? 1 - 1/zoom : 0;
  values[19] = Number(vertical) | (button ? 2 : 0) | control;
  values[20] = edge(diffusion);
  values[21] = rim;
  values[22] = highlight;
  values[23] = halo;
  values[24] = saturation;
  values[25] = edge(falloff);
  values[26] = edge(filter);
  // Unused join fields on a single tab. Fade each end independently
  // over the first five CSS pixels outside the moving plate.
  if (control === 16 && plateWidth !== undefined && values[14]) {
    const half = (width-plateWidth)/2;
    const exposed = x => {
      const t = Math.max(0,Math.min(1,x/5));
      return t*t*(3-2*t);
    };
    values[25] = exposed(half+(plateOffsetX ?? 0));
    values[26] = exposed(half-(plateOffsetX ?? 0));
  }
  values[27] = edge(shadow, s > 0 && s < 1);
  // A single shaped lens never joins a group. Its four free join fields
  // carry physical corners clockwise from top left in device pixels.
  if (ellipse) values[19] |= 32;
  if (radii) {
    const [tl, tr, br, bl] = radii;
    const half = Math.min(width, height) / 2;
    // SwiftUI permits a circular corner across the middle of a side
    // when its neighbour leaves room. Clamp colliding arcs independently.
    const wide = !continuous && radius > half && tl + tr <= width && bl + br <= width &&
      tl + bl <= height && tr + br <= height;
    const limit = wide ? radius : half;
    values[19] |= wide ? 128 : 64;
    values[20] = Math.min(limit, tl) * scale;
    values[25] = Math.min(limit, tr) * scale;
    values[26] = Math.min(limit, br) * scale;
    values[27] = Math.min(limit, bl) * scale;
  }
  return values;
}

export const downsample = `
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

// lensParameters creates a fresh packed array. Keep only this immutable
// snapshot, never a reference to a caller's mutable lens or foreground.
// Position and size lead the uniform block. Leave the unchanged suffix in
// this slot's buffer and pass an element count to either API without slicing.
// A fresh slot needs every field its shader reads, including all four
// coordinates when the only reader is the WebGPU foreground pass.
export function materialPrefix(previous, values, boxOnly = false) {
  let n = boxOnly ? 4 : values.length;
  if (!previous) return n;
  while (n && Object.is(previous[n - 1], values[n - 1])) n--;
  return n;
}

export function sameMaterial(previous, values) {
  return materialPrefix(previous, values) === 0;
}

function startPass(encoder, target, load) {
  return encoder.beginRenderPass({colorAttachments: [
    {view: target, loadOp: load ? "load" : "clear", storeOp: "store", clearValue: [0, 0, 0, 0]},
  ]});
}

function render(pass, active, pipeline, bindings, rect) {
  pass.setScissorRect(rect.x, rect.y, rect.width, rect.height);
  if (active !== pipeline) pass.setPipeline(pipeline);
  pass.setBindGroup(0, bindings);
  pass.draw(3);
  return pipeline;
}

function region(left, top, right, bottom, width, height) {
  const x = Math.max(0, Math.floor(left)), y = Math.max(0, Math.floor(top));
  return {x, y, width: Math.min(width, Math.ceil(right)) - x, height: Math.min(height, Math.ceil(bottom)) - y};
}

// Project from the original grid at every level. Odd dimensions round
// down on allocation, so dividing coordinates by two can miss a texel.
function project(bounds, width, height, w, h) {
  return region(bounds.x * w / width, bounds.y * h / height,
    (bounds.x + bounds.width) * w / width, (bounds.y + bounds.height) * h / height, w, h);
}

function layer(lens, width, height) {
  const values = lensParameters(lens);
  const {x, y, scale = 1, clip, group} = lens;
  // Round the shader footprint outwards. Even below 1×, the exterior
  // antialiasing ramp extends half a device pixel beyond the keyline.
  const pad = Math.max(0.5 + 0.55 * scale + (group ? values[14] / 4 : 0), values[27] ? 10 * scale : 0);
  let left = x * scale - pad, top = y * scale - pad;
  let right = (x + lens.width) * scale + pad, bottom = (y + lens.height) * scale + pad;
  if (clip) {
    if (![clip.x, clip.y, clip.width, clip.height].every(Number.isFinite) || clip.width < 0 || clip.height < 0) {
      throw new RangeError("Invalid glass clip");
    }
    // Only the explicit clip snaps to pixel centers, including zero-width clips.
    left = Math.max(left, Math.round(clip.x * scale));
    top = Math.max(top, Math.round(clip.y * scale));
    right = Math.min(right, Math.round((clip.x + clip.width) * scale));
    bottom = Math.min(bottom, Math.round((clip.y + clip.height) * scale));
  }
  const rect = region(left, top, right, bottom, width, height);
  const {foreground: image, foregroundKey: key, foregroundOnly = false} = lens;
  if (foregroundOnly && !image) throw new TypeError("A foreground-only layer needs artwork");
  // The same canvas can be resized or repainted in place. Keep its dimensions
  // at draw time, and only trust the caller about pixel edits with a key.
  const content = image && key !== undefined
    ? {image, key, width: image.width, height: image.height} : undefined;
  if (content && lens[alternateInkWidth]) content.alternate = lens[alternateInkWidth];
  return {rect, values, image, content, foregroundOnly};
}

export function sameForeground(before, after) {
  return !!before && !!after && before.image === after.image && Object.is(before.key, after.key)
    && before.width === after.width && before.height === after.height;
}

export function sameLayer(before, after) {
  if (before.foregroundOnly !== after.foregroundOnly) return false;
  if ((after.image && !after.content) || (before.image && !before.content)) return false;
  if ((before.content || after.content) && !sameForeground(before.content, after.content)) return false;
  return covers(before.rect, after.rect) && covers(after.rect, before.rect) && sameMaterial(before.values, after.values);
}

// An animated dock can specify the other exact grid it will need. This
// internal key also reserves just one spare texture per surface.
export const alternateInkWidth = Symbol("alternateInkWidth");

// Image identity survives reordering and repeated use by different lenses.
// Keep the visible keyed sources, including lower layers whose composite
// can be reused. Spare storage follows the same visibility and disposal
// rules, so settling, resizing or removing the dock retires it.
export function prepareArtwork(batches, images, release, allowSpare = true) {
  for (const batch of batches) {
    for (const layer of batch.layers) {
      const {content} = layer;
      if (!content) continue;
      const {image, width, height} = content;
      let entry = images.get(image);
      if (!entry || entry.width !== width || entry.height !== height) {
        const spare = images.get(alternateInkWidth);
        let replacement;
        if (spare?.owner === image && spare.width === width && spare.height === height) {
          replacement = spare;
          images.delete(alternateInkWidth);
        }
        // At most 256 KiB of extra RGBA storage, only while in motion.
        if (entry && allowSpare && content.alternate === entry.width && entry.height === height
            && entry.width * height <= 65536 && (!spare || replacement)) {
          entry.owner = image;
          entry.visible = true;
          images.set(alternateInkWidth, entry);
        } else if (entry) release(entry);
        entry = replacement ?? {width, height};
        images.set(image, entry);
      } else if (content.alternate) {
        const spare = images.get(alternateInkWidth);
        if (spare?.owner === image && spare.width === content.alternate && spare.height === height)
          spare.visible = true;
      }
      entry.visible = true;
      layer.artwork = entry;
    }
  }
  for (const [image, entry] of images) {
    if (entry.visible) entry.visible = false;
    else {
      release(entry);
      images.delete(image);
    }
  }
}

// Match Lens::sampled_mip in patches/glass_sampling.rs. Compare the
// largest tap span in texels, including the upper trilinear neighbor.
function sampleDepth(p) {
  if (!p[15] && p[8] === 1) return 0; // fully tinted standard material
  let span = p[7];
  if (p[15]) {
    const scale = p[5], button = p[19] & 2;
    if (p[10]) span = Math.max(span, 4 * scale); // inactive detail
    else if (p[8] > 0) {
      span = Math.max(span, 2); // LOD 0.5
      if (!p[11] && (button || (p[15] > 1 && p[8] < 1))) span = Math.max(span, 8 * scale, 4);
    } else if (!p[11] && button) span = Math.max(span, Math.fround(Math.fround(0.45) * scale)); // minimum face blur
  }
  return span <= 1 ? 0 : span <= 2 ? 1 : span <= 4 ? 2 : span <= 8 ? 3 : 4;
}

function sampleReach(p) {
  const scale = p[5], frost = p[7];
  // Standard materials have no bend. The outermost of the 4 × 4 taps
  // sits three quarter-steps away. Include the original edge pixels too.
  if (!p[15]) return Math.max(.5 + .55 * scale, p[8] === 1 ? 1 : 1 + .75 * frost);
  // Match Lens::inward_padding in patches/glass_sampling.rs. The active
  // Regular capsule caps its inward displacement at one radius, so the
  // center of a tap cannot cross the opposite edge. Keep the full blur.
  if (p[15] === 1 && !p[19] && !p[10] && !p[11] && p[8] === .5 &&
      p[6] > 0 && p[4] === Math.min(p[2], p[3])) {
    return Math.ceil(scale) + 1 + Math.max(frost, 4 * scale);
  }
  const bend = p[6] < 0 ? -1.5 * p[6] : p[6];
  return Math.max(1 + bend + Math.max(1.5 * frost, 4 * scale), 10 * scale);
}

// Project the outer sample into every usable mip. A bilinear read can
// reach the texel half a cell before it. Each level halves odd dimensions
// down, so include the full parent block from either edge. A one-pixel
// axis stays at one even when the other axis generates more levels.
function materialStart(edge, size, depth) {
  let start = edge;
  for (let block = 2; block <= 1 << depth; block *= 2) {
    const cells = Math.floor(size / block);
    if (cells <= 1) return 0;
    start = Math.min(start, block * Math.floor(edge * cells / size - .5));
  }
  return start;
}

// The first snapshot and the dependency test must cover the same samples.
function sampleRegion(p, depth, width, height) {
  if ((p[19] & 3) === 3) return {x: 0, y: 0, width, height}; // transposed button probes
  if (!p[15] && depth) {
    const reach = sampleReach(p);
    return region(materialStart(p[0] - p[2] - reach, width, depth),
      materialStart(p[1] - p[3] - reach, height, depth),
      width - materialStart(width - p[0] - p[2] - reach, width, depth),
      height - materialStart(height - p[1] - p[3] - reach, height, depth), width, height);
  }
  // Include both linear taps on odd-sized mip levels. A clip restricts
  // writes only. Probes can still reach the entire lens.
  const pad = sampleReach(p) + 3 * (1 << depth) + (p[15] > 1 ? p[14] / 4 : 0);
  const left = p[0] - p[2] - pad, top = p[1] - p[3] - pad;
  const right = p[0] + p[2] + pad, bottom = p[1] + p[3] + pad;
  return region(left, top, right, bottom, width, height);
}

// A batch shares one immutable backdrop. Foreground art participates in
// the same dependency test as the lens behind it.
export function intersects(a, b) {
  return a.x < b.x + b.width && a.y < b.y + b.height
    && a.x + a.width > b.x && a.y + a.height > b.y;
}

function covers(outer, inner) {
  return outer.x <= inner.x && outer.y <= inner.y
    && outer.x + outer.width >= inner.x + inner.width
    && outer.y + outer.height >= inner.y + inner.height;
}

// Look ahead on advancing edges. Keep up to the same distance behind the
// lens when those pixels are already valid. Otherwise slight reversals,
// or alternating horizontal and vertical steps, repeatedly lose an edge.
function margin(advance, limit) {
  return advance > 0 ? limit : Math.min(-advance, limit);
}

function extendFilter(previous, rect, width, height, panel) {
  const moving = previous && intersects(previous, rect);
  if (!moving && !panel) return rect;
  const old = moving ? previous : rect;
  const {x, y, width: w, height: h} = rect;
  const fullX = panel && width - w <= Math.min(32, width / 16);
  const fullY = panel && height - h <= Math.min(32, height / 16);
  const dx = Math.min(32, w / 8), dy = Math.min(32, h / 8);
  return region(fullX ? 0 : x - margin(old.x - x, dx),
    fullY ? 0 : y - margin(old.y - y, dy),
    fullX ? width : x + w + margin(x + w - old.x - old.width, dx),
    fullY ? height : y + h + margin(y + h - old.y - old.height, dy), width, height);
}

// The overlap already holds this artwork at exactly the same coordinates.
// Give the corners to the horizontal strips so no pixel is uploaded twice.
function exposedStrips(previous, rect) {
  const {x, y, width, height} = rect;
  const left = Math.max(x, previous.x), right = Math.min(x + width, previous.x + previous.width);
  const top = Math.max(y, previous.y), bottom = Math.min(y + height, previous.y + previous.height);
  if (left >= right || top >= bottom) return;
  const strips = [];
  if (y < top) strips.push({x, y, width, height: top - y});
  if (bottom < y + height) strips.push({x, y: bottom, width, height: y + height - bottom});
  if (x < left) strips.push({x, y: top, width: left - x, height: bottom - top});
  if (right < x + width) strips.push({x: right, y: top, width: x + width - right, height: bottom - top});
  // A second canvas upload must save at least half the area. Bound the
  // call count on large jumps and when a finish expands on all sides.
  if (strips.length === 1 || (strips.length === 2 && (right - left) * (bottom - top) >= width * height / 2)) {
    return strips;
  }
}

// Repainting the lower layers needs clean artwork under their old writes
// and along any newly exposed edge. Use at most one upload per footprint.
// Two exposed edges already span the full box, even for a diagonal move.
function repairArtwork(prior, dirty, next) {
  let patch;
  if (!covers(prior, next)) {
    const strips = exposedStrips(prior, next);
    if (strips?.length !== 1) return next;
    patch = strips[0];
  }
  if (!dirty || !intersects(dirty, next)) return patch;
  const x = Math.max(next.x, dirty.x), y = Math.max(next.y, dirty.y);
  const right = Math.min(next.x + next.width, dirty.x + dirty.width);
  const bottom = Math.min(next.y + next.height, dirty.y + dirty.height);
  if (!patch) return {x, y, width:right - x, height:bottom - y};
  const left = Math.min(x, patch.x), top = Math.min(y, patch.y);
  return {x:left, y:top, width:Math.max(right, patch.x + patch.width) - left,
    height:Math.max(bottom, patch.y + patch.height) - top};
}

// The base under a changing rail can span a toolbar, the content and a
// distant dock. With no exposed edge only the old writes need erasing.
// Keep nearby rows together and spend at most four uploads on a large
// repair, only when that saves at least half the transfer.
function repairRows(patch, lower) {
  const area = patch.width * patch.height;
  if (area < 65536 || lower.length < 2) return [patch];
  const rows = [];
  for (const layer of lower.slice().sort((a,b) => a.rect.y - b.rect.y)) {
    const row = rows.at(-1);
    if (row && layer.rect.y <= row.y + row.height + 32) {
      rows[rows.length-1] = writeBounds([layer],row);
    } else if (rows.length < 4) rows.push(layer.rect);
    else return [patch];
  }
  return rows.reduce((sum,r) => sum + r.width*r.height, 0) <= area/2 ? rows : [patch];
}

function boundsOf(layers, key, seed = layers[0][key]) {
  let left = seed.x, top = seed.y, right = left + seed.width, bottom = top + seed.height;
  for (const layer of layers) {
    const rect = layer[key];
    left = Math.min(left, rect.x);
    top = Math.min(top, rect.y);
    right = Math.max(right, rect.x + rect.width);
    bottom = Math.max(bottom, rect.y + rect.height);
  }
  return {x:left, y:top, width:right-left, height:bottom-top};
}

// The visible part of an overlay only includes the writes. The wider
// sampling bounds, including the blur and refraction, stay off screen.
export function writeBounds(layers, lower) {
  return boundsOf(layers, "rect", lower);
}

// A toolbar and a distant dock can span the whole window. Split only
// across an empty gap in the actual sample footprints, including blur.
// Keep one upload for nearby controls and for small savings.
function splitFootprint(batches, bounds) {
  const area = bounds.width * bounds.height;
  // Require at least 64 KiB of avoided RGBA traffic and halve the area.
  if (area < 32768 || (batches.length === 1 && batches[0].layers.length === 1)) return;
  function split(axis, size) {
    const middle = bounds[axis] + bounds[size] / 2;
    const low = [], high = [];
    for (const batch of batches) {
      for (const layer of batch.layers) {
        const {read} = layer;
        if (!covers(read, layer.rect)) return;
        if (read[axis] >= middle) high.push(layer);
        else if (read[axis] + read[size] <= middle) low.push(layer);
        else return;
      }
    }
    if (!low.length || !high.length) return;
    const a = boundsOf(low,"read"), b = boundsOf(high,"read");
    if (a.width * a.height + b.width * b.height <= area / 2) return [a,b];
  }
  return split("y","height") ?? split("x","width");
}

// A toolbar and a dock can move on the same frame. Keep each band's
// overlap and its leading margin without treating the gap as valid art.
// A fresh upload costs two calls. Spend at most that many on new strips.
function moveBands(previous, parts, width, height) {
  const next = [], patches = [];
  for (let i = 0; i < 2; i++) {
    const old = previous[i], part = parts[i];
    if (covers(old, part)) {
      next.push(old);
      continue;
    }
    const expanded = extendFilter(old, part, width, height, false);
    // A change of split axis can exchange bands. Never overwrite a
    // cached lower control in the opposite band with unmodified art.
    if (intersects(previous[1-i], expanded)) return;
    const strips = exposedStrips(old, expanded);
    if (!strips || patches.length + strips.length > 2) return;
    next.push(expanded);
    patches.push(...strips);
  }
  if (intersects(next[0],next[1])) return;
  // Compare simultaneous advances against the actual fresh rectangles,
  // before adding either margin. Rebuild for long jumps.
  if (next[0] !== previous[0] && next[1] !== previous[1]) {
    const area = r => r.width * r.height;
    if (2 * (area(patches[0]) + area(patches[1])) > area(parts[0]) + area(parts[1])) return;
  }
  parts[0] = next[0];
  parts[1] = next[1];
  return patches;
}

// The final batch reads one snapshot. Its lenses may move or change finish
// without changing the pixels under them. Compare packed materials and the
// actual write scissors in paint order. A canvas can change in place.
export function planSnapshot(batches, painting, previous, overlaySource, allocatedLevels = 0, reuseOutput = false,
  splitRepairs = false) {
  if (painting === undefined && !overlaySource) return;
  const lower = [];
  for (let i = 0; i < batches.length-1; i++) {
    for (const layer of batches[i].layers) {
      if (layer.image && !layer.content) {
        painting = undefined; // Live foreground pixels invalidate the whole composite.
      }
      lower.push(layer);
    }
  }
  const sameArt = painting !== undefined && previous?.painting === painting;
  const same = sameArt && lower.length === previous.lower.length &&
    lower.every((layer, i) => sameLayer(previous.lower[i], layer));
  // A scroll or resize can leave every lens fixed. The composed snapshot
  // already accounts for the lower layers. Keep the final batch as well
  // so both renderers can leave the presented canvas untouched in that case.
  // Never retain an unkeyed image, which can change between notifications.
  const last = batches.at(-1)?.layers;
  const top = painting !== undefined && last?.every(layer => !layer.image || layer.content) ? last : undefined;
  if (reuseOutput && same && top && previous.top?.length === top.length &&
      top.every((layer, i) => sameLayer(previous.top[i], layer))) return previous;
  if (overlaySource) {
    // Every lower scissor was copied back into the snapshot in paint order.
    // With unchanged lower layers, newly exposed strips contain only art.
    const bounds = batches[0].bounds;
    const priorParts = same && previous.parts;
    if (priorParts && batches.every(batch => batch.layers.every(({read}) =>
      covers(priorParts[0], read) || covers(priorParts[1], read)))) {
      return {...previous, top, reuse:true, patches:undefined, compose:false};
    }
    // The enclosing rectangle of two uploads is never evidence that
    // the pixels between them are valid.
    const prior = same && !priorParts ? previous.region : undefined;
    const covered = !!prior && covers(prior, bounds);
    const parts = covered ? undefined : splitFootprint(batches, bounds);
    const {width,height} = overlaySource;
    let region = covered ? prior : parts ? bounds : extendFilter(prior, bounds, width, height, false);
    let patches;
    if (!covered && batches[0].remainingDepth < allocatedLevels) {
      if (parts && priorParts) patches = moveBands(priorParts,parts,width,height);
      if (!parts && prior) patches = exposedStrips(prior,region);
    }
    const reuse = covered || !!patches;
    let base;
    // Recompose in paint order even if no artwork needs uploading. Keep
    // repair independent from reuse, which skips the lower draws entirely.
    if (!same && sameArt && batches[0].remainingDepth < allocatedLevels) {
      if (parts && previous.parts) {
        patches = [];
        for (let i = 0; i < parts.length; i++) {
          // Each band owns only its intersection with the old band. The
          // gap and the opposite band always need a fresh base on entry.
          const old = previous.parts[i];
          const dirty = previous.restores?.find(rect => intersects(rect, old));
          const patch = repairArtwork(old, dirty, parts[i]);
          if (patch) patches.push(patch);
        }
      } else if (!parts && !previous.parts) {
        const prior = previous.base ?? previous.region;
        const old = previous.restore;
        const ahead = extendFilter(prior, bounds, width, height, false);
        if (covers(prior, bounds)) {
          region = ahead;
          // A shrinking search field can reverse. Keep the clean base
          // outside the smaller blur footprint only if all previous writes
          // are erased. Never assume filtered levels extend this far.
          if (!old || covers(region, old)) base = prior;
        } else if (lower.length && ahead.width * ahead.height <= 1.125 * bounds.width * bounds.height) {
          region = ahead;
        }
        if (splitRepairs && old && covers(prior, region) && covers(region, old)) {
          patches = repairRows(old, previous.lower);
        } else {
          const patch = repairArtwork(prior, old, region);
          patches = patch ? [patch] : [];
        }
      }
    }
    const restore = same ? previous.restore : lower.length ? writeBounds(lower) : undefined;
    // Copy only painted lower glass. The space between bands may still
    // contain pixels from an earlier document revision.
    let restores;
    if (restore && parts) {
      restores = [];
      for (const part of parts) {
        const writes = lower.filter(layer => covers(part,layer.rect));
        if (writes.length) restores.push(writeBounds(writes));
      }
    }
    // A bare translucent rail blends over a cleared overlay. Before
    // copying that write back for a later lens, it needs the underlying
    // pixels, including the transparent padding around its rounded ends.
    // Seed only uncovered ink. A preceding panel already paints its
    // entire scissor, and the last batch never feeds another reader.
    let underlays;
    if (!reuse) {
      for (let i = 0; i < lower.length; i++) {
        const {foregroundOnly, rect} = lower[i];
        if (!foregroundOnly) continue;
        let j = i;
        while (j && !covers(lower[j-1].rect, rect)) j--;
        if (!j) (underlays ??= []).push(rect);
      }
    }
    // Never retain live image nodes. A new composite needs the intervening
    // writes through the final batch on both renderers, even on frame one.
    if (painting === undefined) lower.length = 0;
    return {painting, lower, top, region, base, parts, patches, restore, restores, underlays, reuse,
      compose:!reuse && batches.length > 1};
  }
  // A keyed full frame starts in the snapshot too. Every intervening
  // write is copied back, so the very first drag can reuse the composite.
  if (painting === undefined) lower.length = 0;
  return {painting, lower, top, reuse:same, compose:!same && batches.length > 1};
}

// Both backends copy from the uploaded snapshot before the first draw.
// A reuse already contains the composited rail, even if the thumb moved.
export function overlayCopies(plan) {
  if (!plan?.restore) return;
  return plan.reuse ? plan.restores ?? [plan.restore] : plan.underlays;
}

export function prepareLayers(lenses, width, height, snapshotSource = false, inspect, current) {
  const batches = [];
  const limit = Math.min(4, Math.floor(Math.log2(Math.max(width, height))));
  let writes = [];
  for (const lens of Array.isArray(lenses) ? lenses : [lenses]) {
    const item = layer(lens, width, height);
    // A custom appearance profile can revoke the source. Stop before
    // evaluating the next profile or touching either drawing buffer.
    if (current && !current()) return;
    if (item.rect.width <= 0 || item.rect.height <= 0) continue;
    // Ink on a panel blends in its existing pass. Only subsequent glass
    // needs the resulting pixels in a new snapshot.
    const level = item.foregroundOnly ? 0 : Math.min(limit, sampleDepth(item.values));
    const read = item.foregroundOnly ? item.rect : sampleRegion(item.values, level, width, height);
    item.read = read;
    item.level = level;
    if (!writes.length || (!item.foregroundOnly && writes.some(r => intersects(r, read)))) {
      batches.push({updates: writes, layers: [], depth: 0, lensCount: 0});
      writes = [];
    }
    const batch = batches.at(-1);
    batch.depth = Math.max(batch.depth, level);
    batch.layers.push(item);
    if (!item.foregroundOnly) batch.lensCount++;
    // Copy after the whole batch has drawn. A rail inside a panel is
    // already blended into that scissor. Keep its paint and cache key, but
    // avoid copying the same pixels twice. A protruding rail still writes.
    if (!item.foregroundOnly || !writes.some(rect => covers(rect, item.rect))) writes.push(item.rect);
  }
  // Walk backwards so each snapshot includes every remaining reader.
  // An intervening panel can miss a write that a later lens still needs.
  // Cull whole rectangles only. Never trim the filter taps at a boundary.
  let left = width, top = height, right = 0, bottom = 0, depth = 0;
  for (let i = batches.length - 1; i >= 0; i--) {
    const batch = batches[i];
    for (const {read} of batch.layers) {
      left = Math.min(left, read.x);
      top = Math.min(top, read.y);
      right = Math.max(right, read.x + read.width);
      bottom = Math.max(bottom, read.y + read.height);
    }
    // Keyed frames and overlays upload directly into the snapshot. Preserve
    // every lower write, even when only a future drag will sample it.
    if (i === 0) {
      batch.bounds = region(left, top, right, bottom, width, height);
      if (!snapshotSource) batch.updates.push(batch.bounds);
    } else if (!snapshotSource && batch.updates.length > 1) {
      const readers = {x: left, y: top, width: right - left, height: bottom - top};
      batch.updates = batch.updates.filter(rect => intersects(rect, readers));
    }
    // Sparse WebGPU updates must reach every level still needed later.
    // WebGL regenerates from the base each time and only needs batch.depth.
    depth = Math.max(depth, batch.depth);
    batch.remainingDepth = depth;
  }
  // Label discovery can run application code too. Finish it before
  // either backend allocates a target or uploads artwork.
  const plan = {batches, depth};
  if (inspect) {
    plan.request = inspect(batches, width, height, current);
    if (current && !current()) return;
  }
  return plan;
}

// Setting either dimension allocates a new backing store. Shrink before
// growing so rotating a tall canvas never creates an intermediate square.
export function resizeCanvas(canvas, width, height) {
  if (canvas.height > height) canvas.height = height;
  if (canvas.width !== width) canvas.width = width;
  if (canvas.height !== height) canvas.height = height;
}

// Probe only after WebGPU has declined the canvas. Keep context options
// identical for the direct renderer and the surface's lazy WebGL fallback.
export function getWebGLContext(canvas, overlay) {
  return canvas.getContext("webgl2", {alpha:overlay, antialias:false, depth:false, stencil:false});
}

// Accept the unmodified text of shaders/glass.wgsl or a lazy loader.
export async function createGlassRenderer(canvas, shader, onError = console.error) {
  const result = await openGlassRenderer(canvas, shader, onError);
  if ("error" in result) throw result.error;
  return result.renderer ?? null;
}

// Keep the original null/exception contract for direct callers. The surface
// also needs the failed stage, without inspecting localized browser errors.
export async function openGlassRenderer(canvas, shader, onError, signal, onBound, overlay = false, preferStandalone = false) {
  if (!globalThis.isSecureContext) return {reason: "insecure-context"};
  if (!navigator.gpu) return {reason: "missing-api"};
  let reason = "adapter-request";
  try {
    let adapter = await navigator.gpu.requestAdapter();
    signal?.throwIfAborted();
    const compatibility = !adapter;
    if (compatibility) {
      // Some Android GPUs only expose the WebGPU compatibility feature level.
      // Do not retry rejected requests or a failed device/renderer.
      adapter = await navigator.gpu.requestAdapter({featureLevel: "compatibility"});
      signal?.throwIfAborted();
    }
    if (!adapter) return {reason: "no-adapter"};
    reason = "shader-load";
    const code = typeof shader === "function" ? await shader() : shader;
    signal?.throwIfAborted();
    reason = "device-request";
    const device = await adapter.requestDevice();
    // getContext permanently selects the canvas API. A refused device must
    // leave the canvas available to the WebGL renderer.
    reason = "canvas";
    let context;
    try {
      signal?.throwIfAborted();
      context = canvas.getContext("webgpu");
      if (!context) return {reason};
    } finally {
      if (!context) device.destroy();
    }
    onBound?.();
    reason = "pipeline";
    // Use the same WGSL override as the Linux renderer. Custom shaders
    // without this override retain their original pipeline descriptor.
    const supportsTrim = typeof code === "string" && code.includes("override ordinary_surface: bool") &&
      (preferStandalone !== "controls" || code.includes("// @button-only"));
    const standalone = supportsTrim && preferStandalone;
    const renderer = await initialize(canvas, context, code, adapter, device, onError, signal, overlay, standalone);
    return {renderer, compatibility};
  } catch (error) {
    return {reason, error};
  }
}

// The override eliminates dead code only after WGSL parsing. Use the same
// block boundaries as scripts/ordinary_shader.py before creating the
// module. Unmarked or unbalanced custom sources go to the driver intact.
function standaloneSource(code, controls) {
  if (!code.includes("// @general-only")) return code;
  let from = 0, inside = false, result = "";
  for (const match of code.matchAll(/^[ \t]*\/\/ @(general-only|button-only|end-general)[ \t]*(?:\r?\n|$)/gm)) {
    const start = match[1] !== "end-general";
    if (!!inside === start) return code;
    if (start || (controls && inside === "button-only")) result += code.slice(from,match.index);
    from = match.index + match[0].length;
    inside = start ? match[1] : false;
  }
  return inside ? code : result + code.slice(from);
}

async function initialize(canvas, context, code, adapter, device, onError, signal, overlay, standalone) {
  const slots = [];
  const images = new Map();
  const releaseImage = entry => entry.texture?.destroy();
  let backdrop, backdropView, levels, retained, filtered;
  let disposed = false, configured = false;
  function trim(count) {
    while (slots.length > count) {
      const slot = slots.pop();
      slot.uniform.destroy();
      slot.scratch?.destroy();
    }
  }
  function releaseFrames() {
    backdrop?.destroy();
    backdrop = backdropView = levels = retained = filtered = undefined;
    for (const entry of images.values()) releaseImage(entry);
    images.clear();
    trim(0);
  }
  function destroy() {
    if (disposed) return;
    disposed = true;
    // A cancelled pipeline may finish after a new owner has configured this canvas.
    if (configured) context.unconfigure();
    releaseFrames();
    device.removeEventListener("uncapturederror", uncaptured);
    device.destroy();
  }
  function failed(error, reason = "gpu-error") {
    if (disposed) return;
    destroy();
    if (!signal?.aborted) onError(error, reason);
  }
  // A hidden view can stop receiving frames while compilation is still
  // pending. Do not wait for those promises to settle to free the device.
  signal?.addEventListener("abort", destroy, {once:true});
  device.lost.then(info => failed(new Error(info.message || "WebGPU device lost"), "device-lost"));
  function uncaptured(event) { failed(event.error); }
  device.addEventListener("uncapturederror", uncaptured);
  try {
    const format = navigator.gpu.getPreferredCanvasFormat();
    // The controls variant keeps the original button branch. Only the
    // plain standalone variant binds ordinary_surface to disable buttons.
    const controls = standalone === "controls";
    const source = standalone ? standaloneSource(code, controls) : code;
    const trimmed = source !== code;
    let module = device.createShaderModule({code:source});
    const make = (fragment, blend) => device.createRenderPipelineAsync({
      layout: "auto", vertex: {module, entryPoint: "vertex"},
      fragment: {...fragment, targets: [{format, blend}]},
    });
    const over = {srcFactor: "one", dstFactor: "one-minus-src-alpha"};
    const finish = {module, entryPoint: "fragment"};
    const [initial, mip, ink] = await Promise.all([
      make(standalone && !controls ? {...finish, constants:{ordinary_surface:1}} : finish),
      make({module: device.createShaderModule({code: downsample}), entryPoint: "mip"}),
      make({module: device.createShaderModule({code: foreground}), entryPoint: "paint"}, {color: over, alpha: over}),
    ]);
    let glass = initial;
    signal?.throwIfAborted();
    if (disposed) throw new Error("Glass initialization interrupted");
    const sampler = device.createSampler({minFilter: "linear", magFilter: "linear", mipmapFilter: "linear"});
    const usage = GPUTextureUsage.RENDER_ATTACHMENT | GPUTextureUsage.COPY_DST;
    context.configure({device, format, alphaMode: overlay ? "premultiplied" : "opaque", usage: usage | GPUTextureUsage.COPY_SRC});
    configured = true;
    const bind = (pipeline, ...resources) => device.createBindGroup({
      layout: pipeline.getBindGroupLayout(0),
      entries: resources.map((resource, binding) => ({binding, resource})),
    });

    function resize(width, height, mipLevelCount, previous) {
      // Only the glass binding points at the old backdrop. Keep each
      // layer's uniform and local artwork across a window resize.
      for (const slot of slots) slot.glass = null;
      if (!previous) backdrop?.destroy();
      resizeCanvas(canvas, width, height);
      backdrop = device.createTexture({size: {width, height}, format, mipLevelCount,
        usage: usage | GPUTextureUsage.TEXTURE_BINDING | GPUTextureUsage.COPY_SRC});
      backdropView = backdrop.createView();
      const views = Array.from({length:mipLevelCount}, (_, baseMipLevel) =>
        backdrop.createView({baseMipLevel, mipLevelCount:1}));
      levels = Array.from({length: mipLevelCount - 1}, (_, i) => ({
        target: views[i + 1], group: bind(mip, views[i], sampler),
      }));
    }

    // draw() submits once. Different layers must never alias the last uniform write.
    function prepare(index, {values, image, content, artwork, foregroundOnly}, liveImages) {
      if (!slots[index]) {
        const uniform = device.createBuffer({size: values.byteLength, usage: GPUBufferUsage.UNIFORM | GPUBufferUsage.COPY_DST});
        slots[index] = {uniform};
      }
      const slot = slots[index];
      if (!foregroundOnly) slot.glass ??= bind(glass, backdropView, sampler, {buffer: slot.uniform});
      // A bare rail only reads Box. After writing just its geometry we
      // cannot assume this slot contains the rest of a new lens material.
      // Once a slot has a complete block, keep comparing the full prefix
      // so alternating between glass and ink needs no forced rewrites.
      const boxOnly = foregroundOnly && (!slot.values || slot.boxOnly);
      const prior = slot.boxOnly && !boxOnly ? undefined : slot.values;
      const count = materialPrefix(prior, values, boxOnly);
      if (count) {
        device.queue.writeBuffer(slot.uniform, 0, values, 0, count);
        slot.values = values;
        slot.boxOnly = boxOnly;
      }
      const shared = image && !artwork && liveImages.get(image);
      if (slot.scratch && (!image || artwork || shared || image.width !== slot.scratch.width || image.height !== slot.scratch.height)) {
        slot.scratch.destroy();
        slot.scratch = null;
      }
      if (!image) {
        slot.image = slot.ink = null;
      } else {
        const {width, height} = image;
        // All uploads precede the pass. Different live sources need
        // independent storage, but repeated placements can share one copy.
        let texture = artwork ? artwork.texture : shared || slot.scratch;
        if (!texture) {
          texture = device.createTexture({size: {width, height}, format, usage: usage | GPUTextureUsage.TEXTURE_BINDING});
          if (artwork) artwork.texture = texture;
          else slot.scratch = texture;
        }
        if (slot.image !== texture) {
          slot.ink = bind(ink, texture.createView(), sampler, {buffer: slot.uniform});
          slot.image = texture;
        }
        if (!shared && !sameForeground(artwork?.content, content)) {
          device.queue.copyExternalImageToTexture({source: image}, {texture, premultipliedAlpha: true}, {width, height});
          if (artwork) artwork.content = content;
          else liveImages.set(image, texture);
        }
      }
      return slot;
    }

    function draw(source, lenses, painting, inspect, reuseOutput = false, current) {
      if (disposed) throw new Error("Glass renderer disposed");
      const {width, height} = source;
      if (!width || !height || Math.max(width, height) > device.limits.maxTextureDimension2D) {
        throw new RangeError("Unsupported backdrop dimensions");
      }
      const plan = prepareLayers(lenses, width, height, overlay || painting !== undefined, inspect, current);
      if (!plan) return false;
      const {batches, depth, request} = plan;
      if (!batches.length) {
        // No glass can sample a blur chain. A live source can go straight
        // to the canvas. Keep at most the base for a keyed source.
        if (overlay || painting === undefined || levels?.length) releaseFrames();
        if (overlay) return false;
        if (painting === undefined) {
          resizeCanvas(canvas, width, height);
          const frame = context.getCurrentTexture();
          device.queue.copyExternalImageToTexture({source}, {texture:frame}, {width, height});
          // A consumer copying the canvas before presentation can still
          // see the previous lens in Firefox. An empty submit is not
          // sufficient. Reference this frame without allocating a snapshot.
          const encoder = device.createCommandEncoder();
          startPass(encoder,frame.createView(),true).end();
          device.queue.submit([encoder.finish()]);
          return;
        }
      }
      const sameSize = backdrop?.width === width && backdrop.height === height;
      const next = planSnapshot(batches, painting, sameSize ? retained : undefined, overlay && source,
        sameSize ? levels.length + 1 : 0, reuseOutput && !request);
      if (next && next === retained) return;
      retained = next;
      prepareArtwork(batches, images, releaseImage);
      // A replacement is only needed when the footprint grows or the
      // window changes size. Keep the old image until its copy is submitted.
      if (sameSize && depth <= levels.length) return submit(source, batches, request);
      const previous = retained?.reuse ? backdrop : undefined;
      try {
        resize(width, height, depth + 1, previous);
        submit(source, batches, request, previous);
      } finally {
        previous?.destroy();
      }
    }

    function readback(size) {
      const buffer = device.createBuffer({size, usage:GPUBufferUsage.COPY_DST | GPUBufferUsage.MAP_READ});
      return {buffer, release:() => buffer.destroy()};
    }

    function submit(source, batches, request, previous) {
      const {width, height} = source;
      const encoder = device.createCommandEncoder();
      const frame = context.getCurrentTexture();
      const target = frame.createView();
      // Only the uploaded rectangle and its filtered levels are valid for
      // an overlay. A complete composition still needs the entire texture.
      if (previous) {
        const parts = retained.parts ?? [retained.region];
        for (let mipLevel = 0; mipLevel <= (filtered?.depth ?? 0); mipLevel++) {
          const w = Math.max(1, width >> mipLevel), h = Math.max(1, height >> mipLevel);
          for (const part of parts) {
            const rect = part ? project(part, width, height, w, h) : {x:0, y:0, width:w, height:h};
            const origin = {x:rect.x, y:rect.y};
            encoder.copyTextureToTexture({texture:previous, mipLevel, origin}, {texture:backdrop, mipLevel, origin},
              {width:rect.width, height:rect.height});
          }
        }
      }
      if (!retained?.reuse || retained.patches) {
        if (!retained?.reuse || !retained.patches) filtered = undefined;
        if (retained?.region) {
          for (const {x, y, width, height} of retained.patches ?? retained.parts ?? [retained.region]) {
            device.queue.copyExternalImageToTexture({source, origin:{x,y}}, {texture:backdrop, origin:{x,y}}, {width,height});
          }
        } else device.queue.copyExternalImageToTexture({source}, {texture: retained ? backdrop : frame}, {width, height});
      }
      const copies = overlayCopies(retained);
      if (copies) {
        startPass(encoder, target, false).end();
        for (const {x, y, width, height} of copies) {
          const origin = {x, y};
          encoder.copyTextureToTexture({texture:backdrop, origin}, {texture:frame, origin}, {width, height});
        }
      } else if (!overlay && retained) {
        encoder.copyTextureToTexture({texture: backdrop}, {texture: frame}, {width, height});
      }
      // Round nearly full panels out to the canvas edge on the first
      // composition. A small drag then needs no new filter passes.
      // An overlay must stay within the pixels it actually uploaded.
      const bounds = batches[0]?.bounds;
      // Live frames already contain the full artwork for presentation.
      // Seed and filter only the two read bands when they are far apart.
      // Later batches still copy their lower writes in paint order.
      const liveParts = !retained && bounds ? splitFootprint(batches, bounds) : undefined;
      const footprint = retained?.region ?? (retained?.compose
        ? extendFilter(undefined, bounds, width, height, true) : bounds);
      function filter(changes, first, end, bounds = footprint) {
        let w = Math.max(1, width >> first), h = Math.max(1, height >> first);
        const parts = changes ? undefined : retained?.parts ?? liveParts ?? [bounds];
        for (let n = first; n < end; n++) {
          const level = levels[n];
          const u = Math.max(1, w >> 1), v = Math.max(1, h >> 1);
          // Finish every patch of a parent level before sampling it.
          // Disjoint controls share a pass without shading the gaps.
          const pass = startPass(encoder, level.target, changes);
          pass.setPipeline(mip);
          pass.setBindGroup(0, level.group);
          if (changes) {
            // Both linear taps matter, especially on odd-sized levels.
            changes = changes.map(({x, y, width, height}) =>
              region((x-1)*u/w, (y-1)*v/h, (x+width+1)*u/w, (y+height+1)*v/h, u, v));
            for (const rect of changes) {
              pass.setScissorRect(rect.x, rect.y, rect.width, rect.height);
              pass.draw(3);
            }
          } else {
            // First use only needs the projected sampling footprint.
            for (const part of parts) {
              const rect = project(part, width, height, u, v);
              pass.setScissorRect(rect.x, rect.y, rect.width, rect.height);
              pass.draw(3);
            }
          }
          pass.end();
          w = u;
          h = v;
        }
      }
      // Never carry a live source or assume its pixels survive the next draw.
      let i = 0, ready = 0, liveImages;
      for (const batch of batches) {
        const {layers, depth, remainingDepth} = batch;
        const store = retained && batch === batches.at(-1);
        if (retained?.reuse && !store) {
          i += layers.length;
          continue;
        }
        // Before a level's first reader, only refresh its parents. Build
        // that level once, from all preceding writes. After its final reader
        // it can go stale for the rest of this frame.
        if (store && !retained.compose) {
          // Preserve the intersection at every valid blur level. Propagate
          // the strips through the same linear taps as overlapping layers.
          // Deeper levels left untouched by a shallower finish are stale.
          if (retained.patches && filtered) {
            const refresh = Math.min(filtered.depth, depth);
            filter(retained.patches, 0, refresh);
            filtered = {rect:footprint, depth:refresh};
          }
          if (depth) {
            const inside = filtered && covers(filtered.rect, footprint);
            const readyDepth = inside ? filtered.depth : 0;
            if (readyDepth < depth) {
              const rect = inside ? filtered.rect : extendFilter(filtered?.rect, footprint, width, height, batches.length > 1);
              filter(null, readyDepth, depth, rect);
              filtered = {rect, depth};
            }
          }
        } else {
          const refresh = Math.min(ready, remainingDepth);
          const updates = liveParts && batch === batches[0] ? liveParts : batch.updates;
          for (const {x, y, width, height} of updates) {
            encoder.copyTextureToTexture({texture: frame, origin: {x, y}},
              {texture: backdrop, origin: {x, y}}, {width, height});
          }
          if (refresh) filter(updates, 0, refresh);
          if (depth > refresh) filter(null, refresh, depth);
          ready = Math.max(refresh, depth);
          // The snapshot already includes every lower write.
          if (store) filtered = {rect:footprint, depth:ready};
        }
        const pass = startPass(encoder, target, !overlay || !!copies || batch !== batches[0]);
        // Consecutive lenses share the pass pipeline. The next batch
        // starts a new pass with no state, even if its first lens matches.
        let active;
        for (const layer of layers) {
          const {rect} = layer;
          if (layer.image && !layer.artwork) liveImages ??= new Map();
          const slot = prepare(i++, layer, liveImages);
          if (!layer.foregroundOnly) active = render(pass, active, glass, slot.glass, rect);
          if (slot.ink) active = render(pass, active, ink, slot.ink, rect);
        }
        pass.end();
      }
      trim(i);
      // Append tiny copies to the existing submission. Never map the frame
      // texture or block presentation waiting for the label colors.
      let buffer;
      if (request) {
        buffer = request.reserve(device, readback).buffer;
        for (const {x,y,width,height,offset,stride} of request.copies) {
          encoder.copyTextureToBuffer({texture:frame, origin:{x,y}},
            {buffer,offset,bytesPerRow:stride}, {width,height});
        }
      }
      device.queue.submit([encoder.finish()]);
      if (buffer) request.submitted();
      if (buffer) buffer.mapAsync(GPUMapMode.READ, 0, request.size).then(() => {
        if (buffer.mapState !== "mapped") return;
        try {
          request.finish(new Uint8Array(buffer.getMappedRange(0, request.size)), format === "bgra8unorm");
        } finally {
          buffer.unmap();
        }
      }, () => request.finish());
    }
    const renderer = {draw, destroy, releaseFrames, adapter: adapter.info, maxDimension: device.limits.maxTextureDimension2D};
    if (standalone) renderer.useGeneral = async request => {
      // Bind groups created with an automatic layout belong to that
      // pipeline. Drop them before switching, but reuse the device,
      // configured canvas, verified module, mip and artwork pipelines.
      request.addEventListener("abort", destroy, {once:true});
      try {
        releaseFrames();
        // A material change needs the complete fragment and vertex source.
        // Reuse this device, the two auxiliary pipelines and the verified
        // download, even if the page has since gone offline.
        if (trimmed) module = device.createShaderModule({code});
        glass = await make({module, entryPoint:"fragment"});
        request.throwIfAborted();
        if (disposed) throw new Error("Glass pipeline switch interrupted");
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
  } finally {
    signal?.removeEventListener("abort", destroy);
  }
}
