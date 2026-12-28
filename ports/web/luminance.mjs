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
const darkLimit = .099, lightLimit = .103;
function brightness(pixels,i,linear) {
  return .2126*linear[pixels[i]] + .7152*linear[pixels[i+1]] + .0722*linear[pixels[i+2]];
}

function measure(pixels, frame, box) {
  if (!pixels) return;
  const x = Math.max(frame.left,box.left), y = Math.max(frame.top,box.top);
  const width = Math.min(frame.right,box.right)-x, height = Math.min(frame.bottom,box.bottom)-y;
  if (!(width>0 && height>0)) return;
  const linear = linearSRGB();
  let sum = 0, count = 0;
  // Stay inside the capsule shoulders and outside the refracting rim.
  for (let row = 0; row < 3; row++) {
    const v = Math.min(size-1, Math.floor(size*(y-frame.top+height*(row+.5)/3)/frame.height));
    for (let column = 0; column < 5; column++) {
      if (row!==1 && (column===0 || column===4)) continue;
      const u = Math.min(size-1, Math.floor(size*(x-frame.left+width*(column+.5)/5)/frame.width));
      const i = (v*size+u)*4;
      if (pixels[i+3]!==255) continue;
      sum += brightness(pixels,i,linear);
      count++;
    }
  }
  if (count) return sum/count;
}

export function trackMaterial(art) {
  const managed = new Map();
  let probe, pixels, sampled, read, generation = 0;
  function prepare(painting) {
    read = true;
    if (painting && painting===sampled) return;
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
    begin() { generation++; read = false; },
    restore,
    resolve(target, box, frame, painting, fallback) {
      if (!read) prepare(painting);
      const value = measure(pixels,frame,box);
      let item = managed.get(target);
      if (value===undefined) {
        if (item) restore(target,item);
        return fallback;
      }
      // Reverse only after crossing the band. Swap ink with the glass,
      // avoiding a gray-on-gray frame as a bright edge scrolls underneath.
      // These are source values. The glass itself lifts dark midtones.
      const threshold = item ? (item.dark ? lightLimit : darkLimit) : .101;
      const dark = value < threshold;
      if (!item) {
        item = {original:target.getAttribute("data-gl-tone")};
        managed.set(target,item);
      }
      item.generation = generation;
      if (item.dark!==dark) {
        item.dark = dark;
        item.tone = dark ? "dark" : "light";
        target.setAttribute("data-gl-tone",item.tone);
      }
      return dark;
    },
    dark(target, fallback) { return managed.get(target)?.dark ?? fallback; },
    // The plate can switch tone before a read of the finished glass returns.
    // Bridge that gap using the same artwork grid, restricted to this label.
    // If a cell crosses the opposite threshold, protect the text locally.
    preview(label, box, width, height) {
      const plate = managed.get(label.closest("[data-gl-tone]"));
      if (!plate) return;
      const x = Math.floor(box.x*size/width), y = Math.floor(box.y*size/height);
      const right = Math.ceil((box.x+box.width)*size/width);
      const bottom = Math.ceil((box.y+box.height)*size/height);
      const linear = linearSRGB(), color = plate.dark ? "white" : "black";
      for (let v = y; v < bottom; v++) for (let u = x; u < right; u++) {
        const i = (v*size+u)*4;
        const value = brightness(pixels,i,linear);
        if (pixels[i+3]!==255 || (plate.dark ? value >= lightLimit : value < darkLimit))
          return {color, face:plate.tone};
      }
      return {color, face:null};
    },
    finish() {
      for (const [target,item] of managed) if (item.generation!==generation) restore(target,item);
      return managed.size>0;
    },
    clear() {
      for (const [target,item] of managed) restore(target,item);
      if (probe) probe.canvas.width = 1;
      probe = pixels = sampled = undefined;
    },
  };
}
