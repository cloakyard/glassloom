// Track the app's own artwork, never the screen, DOM text or finished glass.
// A decision belongs to one control. Two bars in a document can disagree.
const defaults = new WeakMap();

export function setAdaptiveMaterial(enabled, doc = document) {
  if (typeof enabled !== "boolean") throw new TypeError("Expected a boolean adaptive material setting");
  const state = preferences(doc);
  if (state.enabled === enabled) return;
  state.enabled = enabled;
  for (const invalidate of state.views) invalidate();
}

function preferences(doc) {
  let state = defaults.get(doc);
  if (!state) defaults.set(doc,state = {enabled:false,views:new Set()});
  return state;
}

export function watchMaterial(doc, invalidate, signal) {
  const state = preferences(doc);
  if (signal.aborted) return state;
  state.views.add(invalidate);
  signal.addEventListener("abort",()=>state.views.delete(invalidate),{once:true});
  return state;
}

let linear;
export function linearSRGB() {
  return linear ??= Float64Array.from({length:256}, (_, byte) => {
    const v = byte/255;
    return v <= .04045 ? v/12.92 : ((v+.055)/1.055)**2.4;
  });
}

// At most one 16 KiB read per new painting. Geometry-only updates can
// move a control across the cached grid without reading the canvas again.
const size = 64;
// BEGIN shared material defaults
const DARK_LIMIT = 0.099;
const INITIAL_LIMIT = 0.101;
const LIGHT_LIMIT = 0.103;
// END shared material defaults
function brightness(pixels,i,linear) {
  return .2126*linear[pixels[i]] + .7152*linear[pixels[i+1]] + .0722*linear[pixels[i+2]];
}

function measure(pixels, frame, x, y, width, height) {
  const linear = linearSRGB();
  let sum = 0;
  // Stay inside the capsule shoulders and outside the refracting rim.
  for (let row = 0; row < 3; row++) {
    const v = Math.min(size-1, Math.floor(size*(y+height*(row+.5)/3)/frame.height));
    for (let column = 0; column < 5; column++) {
      if (row!==1 && (column===0 || column===4)) continue;
      const u = Math.min(size-1, Math.floor(size*(x+width*(column+.5)/5)/frame.width));
      const i = (v*size+u)*4;
      // Unknown compositing behind even one point makes this equal-area
      // sample incomplete. Match GlassMaterialHistory's host fallback.
      if (pixels[i+3]!==255) return;
      sum += brightness(pixels,i,linear);
    }
  }
  if (Number.isFinite(sum)) return sum/11;
}

const white = {color:"white", face:null}, black = {color:"black", face:null};
const onDark = {color:"white", face:"dark"}, onLight = {color:"black", face:"light"};
function estimate(pixels, dark, x, y, right, bottom) {
  const linear = linearSRGB();
  let low = 1, high = 0;
  for (let v = y; v < bottom; v++) for (let u = x; u < right; u++) {
    const i = (v*size+u)*4;
    const value = brightness(pixels,i,linear);
    if (pixels[i+3]!==255 || (dark ? value >= LIGHT_LIMIT : value < DARK_LIMIT))
      return dark ? onDark : onLight;
    // A narrow highlight can fall between grid samples even when every
    // sampled cell agrees on tone. Treat a stop of local luminance range
    // as uncertain until the full-resolution read arrives. Ignore noise
    // within the existing hysteresis band, particularly near black.
    low = Math.min(low,value);
    high = Math.max(high,value);
    if (high >= 2*low && high-low > LIGHT_LIMIT-DARK_LIMIT)
      return dark ? onDark : onLight;
  }
  return dark ? white : black;
}

export function trackMaterial(art) {
  const managed = new Map();
  let probe, pixels, sampled, read, previews, retainGrid, generation = 0, revision = 0;
  function prepare(painting) {
    read = true;
    if (painting && painting===sampled) return;
    revision++;
    sampled = painting;
    pixels = undefined;
    try {
      if (!probe) {
        const canvas = art.ownerDocument.createElement("canvas");
        canvas.width = canvas.height = size;
        probe = canvas.getContext("2d",{willReadFrequently:true});
        if (!probe) return;
        probe.globalCompositeOperation = "copy";
      }
      probe.drawImage(art,0,0,size,size);
      pixels = probe.getImageData(0,0,size,size).data;
    } catch {
      // A protected source must not poison the next origin-clean painting.
      probe = undefined;
    }
  }
  function restore(target, item = managed.get(target)) {
    if (!item) return;
    if (target.getAttribute("data-gl-tone")===item.tone) {
      if (item.original===null) target.removeAttribute("data-gl-tone");
      else target.setAttribute("data-gl-tone",item.original);
    }
    managed.delete(target);
  }
  return {
    begin() { generation++; read = retainGrid = false; },
    restore,
    resolve(target, box, frame, painting, fallback) {
      if (!read) prepare(painting);
      let item = managed.get(target);
      const left = Math.max(frame.left,box.left), top = Math.max(frame.top,box.top);
      const w = Math.min(frame.right,box.right)-left, h = Math.min(frame.bottom,box.bottom)-top;
      const x = left-frame.left, y = top-frame.top;
      // Press and spring frames can change the lens without moving the
      // plate. Compare clipped numbers, never mutable DOMRect identities.
      if (item?.revision === revision && item.x===x && item.y===y && item.w===w && item.h===h &&
          item.width===frame.width && item.height===frame.height) {
        item.generation = generation;
        return item.dark;
      }
      const value = pixels && w>0 && h>0 ? measure(pixels,frame,x,y,w,h) : undefined;
      if (value===undefined) {
        // A visible plate over translucent art must retry after it moves.
        // Keep the keyed artwork grid without retaining any plate history.
        if (pixels && sampled && w>0 && h>0) retainGrid = true;
        if (item) restore(target,item);
        return fallback;
      }
      // Reverse only after crossing the band. Swap ink with the glass,
      // avoiding a gray-on-gray frame as a bright edge scrolls underneath.
      // These are source values. The glass itself lifts dark midtones.
      const threshold = item ? (item.dark ? LIGHT_LIMIT : DARK_LIMIT) : INITIAL_LIMIT;
      const dark = value < threshold;
      if (!item) {
        item = {original:target.getAttribute("data-gl-tone")};
        managed.set(target,item);
      }
      item.generation = generation;
      if (sampled) {
        item.revision = revision;
        item.x = x; item.y = y; item.w = w; item.h = h;
        item.width = frame.width; item.height = frame.height;
      }
      if (item.dark!==dark) {
        item.dark = dark;
        item.tone = dark ? "dark" : "light";
        target.setAttribute("data-gl-tone",item.tone);
      }
      return dark;
    },
    dark(target, fallback) {
      // A lifted lens can still be visible when its plate is skipped this
      // frame. Use the host appearance immediately, before finish() sweeps.
      const item = managed.get(target);
      return item?.generation === generation ? item.dark : fallback;
    },
    // The plate can switch tone before a read of the finished glass returns.
    // Bridge that gap using the same artwork grid, restricted to this label.
    // If a cell crosses the opposite threshold, protect the text locally.
    preview(label, box, width, height) {
      // Follow the rendered ancestry. closest() misses a shadow host and
      // can jump straight past a slot's plate to an opposite outer tone.
      let owner = label;
      while (owner && !owner.hasAttribute?.("data-gl-tone"))
        owner = owner.assignedSlot ?? owner.parentNode ?? (owner.nodeType===11 && owner.host);
      const plate = managed.get(owner);
      if (!plate || plate.generation!==generation || !pixels) return;
      const x = Math.floor(box.x*size/width), y = Math.floor(box.y*size/height);
      const right = Math.ceil((box.x+box.width)*size/width);
      const bottom = Math.ceil((box.y+box.height)*size/height);
      // The backing depends only on the grid cells and the plate's
      // current polarity. Moving video without a painting always resamples.
      if (!sampled) return estimate(pixels,plate.dark,x,y,right,bottom);
      previews ??= new WeakMap();
      let last = previews.get(label);
      if (!last) {
        previews.set(label, last = {});
      } else if (last.revision===revision && last.dark===plate.dark &&
          last.x===x && last.y===y && last.right===right && last.bottom===bottom) {
        return last.choice;
      }
      last.revision = revision; last.dark = plate.dark;
      last.x = x; last.y = y; last.right = right; last.bottom = bottom;
      return last.choice = estimate(pixels,plate.dark,x,y,right,bottom);
    },
    finish() {
      for (const [target,item] of managed) if (item.generation!==generation) restore(target,item);
      return managed.size>0 || retainGrid;
    },
    clear() {
      for (const [target,item] of managed) restore(target,item);
      if (probe) probe.canvas.width = 1;
      probe = pixels = sampled = previews = undefined;
      retainGrid = false;
    },
  };
}
