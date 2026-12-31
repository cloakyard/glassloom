import {intersects, sameLayer} from "./glass.mjs";
import {linearSRGB} from "./luminance.mjs";

// Sample the finished glass under the label, before the DOM paints its text.
// Ordinary color hints need five pixels. A gl-legible span can also
// acquire a backing, so inspect its entire text box when it fits.
const offsets = [[.5,.5],[.2,.3],[.8,.3],[.2,.7],[.8,.7]];

const backing = "data-gl-contrast-backing";

function ink(data, sample, bgra, packed) {
  const linear = linearSRGB();
  let low = 1, high = 0, total = 0, count = 0;
  if (sample.width) {
    // WebGL packs rows contiguously and upside down. Order is irrelevant
    // for extrema. WebGPU rows include padding that must never be sampled.
    const red = bgra ? 16 : 0, blue = bgra ? 0 : 16;
    const bytes = sample.width*4;
    const stride = packed ? bytes : sample.stride;
    for (let row = 0; row < sample.height; row++) {
      const start = sample.offset + row*stride;
      for (let i = start; i < start+bytes; i+=4) {
        // Explicit little-endian reads put alpha in the high byte for
        // both formats, including on hosts with a different byte order.
        const pixel = data.getUint32(i, true);
        if (pixel >>> 24 !== 255) continue;
        const y = .2126 * linear[pixel >>> red & 255] + .7152 * linear[pixel >>> 8 & 255] +
          .0722 * linear[pixel >>> blue & 255];
        low = Math.min(low, y);
        high = Math.max(high, y);
        total += y;
        count++;
      }
    }
  } else {
    for (const i of sample) {
      if (data[i+3] !== 255) continue;
      const y = .2126 * linear[data[i + (bgra ? 2 : 0)]] + .7152 * linear[data[i+1]] +
        .0722 * linear[data[i + (bgra ? 0 : 2)]];
      low = Math.min(low, y);
      high = Math.max(high, y);
      total += y;
      count++;
    }
  }
  if (!count) return;
  // Maximize the weakest contrast. Keep a legible choice through the
  // narrow overlap around middle gray so a noisy pixel cannot flash text.
  const black = (low + .05) / .05, white = 1.05 / (high + .05);
  const dark = black === white ? total / count + .05 > Math.sqrt(.0525) : black > white;
  return {color:dark ? "black" : "white", either:Math.min(black, white) >= 4.5,
    face:Math.max(black, white) < 4.5 ? (dark ? "light" : "dark") : null};
}

function contains(rect, x, y) {
  return x >= rect.x && x < rect.x + rect.width && y >= rect.y && y < rect.y + rect.height;
}

// Keep the exact pixel coordinates while a label stays in place. A pending
// transfer may still reference the old list, so never update it in place.
function samplePoints(box, area, width, height, layers, prior, legible) {
  const left = box.left - area.left, top = box.top - area.top;
  if (legible) {
    const sx = width / area.width, sy = height / area.height;
    const cx = Math.floor((left + box.width/2)*sx), cy = Math.floor((top + box.height/2)*sy);
    if (!layers.some(({rect}) => contains(rect,cx,cy))) return;
    const x = Math.max(0, Math.floor(left*sx)), y = Math.max(0, Math.floor(top*sy));
    const w = Math.min(width, Math.ceil((left+box.width)*sx))-x;
    const h = Math.min(height, Math.ceil((top+box.height)*sy))-y;
    // Bound the cost for oversized labels, including 256-byte WebGPU
    // alignment. Never turn a panel-sized target into a full-frame read.
    const stride = Math.ceil(w/64)*256;
    if (w > 0 && h > 0 && stride*h <= 65536) {
      if (prior?.x === x && prior.y === y && prior.width === w && prior.height === h) return prior;
      return {x,y,width:w,height:h,stride};
    }
  }
  if (prior?.width) prior = undefined;
  let pixels = prior, cx, cy;
  for (let i = 0; i < offsets.length; i++) {
    const [u,v] = offsets[i];
    let x = Math.floor((left + u * box.width) * width / area.width);
    let y = Math.floor((top + v * box.height) * height / area.height);
    if (!i) {
      if (!layers.some(({rect}) => contains(rect,x,y))) return;
      cx = x;
      cy = y;
    } else if (x < 0 || x >= width || y < 0 || y >= height) {
      x = cx;
      y = cy;
    }
    if (prior && prior[i][0] === x && prior[i][1] === y) continue;
    if (pixels === prior) pixels = prior ? prior.slice() : [];
    pixels[i] = [x,y];
  }
  return pixels;
}

// Compare writes in paint order. A moving lens exposes its old pixels as
// well as covering new ones. A later lens can carry either change farther
// through refraction, so use the renderer's complete sampling footprint.
function changedGlass(before, after) {
  const changes = [];
  for (let i = 0; i < Math.max(before.length, after.length); i++) {
    const old = before[i], layer = after[i];
    if (!old || !layer || !sameLayer(old, layer)) {
      if (old) changes.push(old.rect);
      if (layer) changes.push(layer.rect);
    } else if (changes.some(rect => intersects(rect, layer.read))) {
      changes.push(layer.rect);
    }
  }
  return changes;
}

function samePoints(a,b) {
  if (a === b) return true;
  if (a.width || b.width) return a.width === b.width && a.height === b.height && a.x === b.x && a.y === b.y;
  return a.every(([x,y],i) => x === b[i][0] && y === b[i][1]);
}

// Only a host that gives recurring artwork an immutable identity may
// opt in. Retain decisions and sample coordinates, never artwork, DOM
// nodes or GPU resources. A different glass stack starts a fresh history.
function historyFor(prior, painting, layers, width, height, count) {
  const key = painting?.key;
  if (count > 64 || layers.length > 64 || painting?.edges ||
      !(typeof key === "boolean" || Number.isFinite(key) || (typeof key === "string" && key.length <= 256)) ||
      layers.some(layer=>layer.image)) return;
  if (prior && prior.width === width && prior.height === height && prior.dark === painting.dark &&
      prior.layers.length === layers.length && layers.every((layer,i)=>sameLayer(prior.layers[i],layer))) return prior;
  return {layers, width, height, dark:painting.dark, entries:[]};
}

export function trackForeground(schedule, frameQueued) {
  const managed = new Map();
  let previous, pending, storage, timer, history, deferred;

  function setBacking(el, face) {
    if (face === null) el.removeAttribute(backing);
    else el.setAttribute(backing, face);
  }

  function ownsInk(style, saved) {
    return style.color === saved.ink && style.getPropertyPriority("color") === saved.priority;
  }
  // React or the host can change inline styles while a sample is pending
  // or while keyed glass stays still. Restore the latest host declaration.
  function applyInk(el, saved, color, face = saved.face) {
    // The host can replace a backing without invalidating the glass pixels.
    // Check protected labels even when the same ink is already in place.
    if (face || saved.face) {
      const current = el.getAttribute(backing);
      if (!saved.face) saved.original = current;
      const target = face ?? saved.original;
      if (current !== target) setBacking(el, target);
      saved.face = face;
    }
    const style = el.style;
    if (!ownsInk(style, saved)) {
      saved.color = style.color;
      saved.priority = style.getPropertyPriority("color");
    } else if (saved.ink === color) return;
    style.setProperty("color", color, saved.priority);
    saved.ink = color;
  }
  function applyChoice(el, choice, preview = false) {
    if (!choice) { restore(el); return; }
    const saved = managed.get(el);
    const state = saved ?? {face:null};
    const {color, face, either} = choice;
    applyInk(el, state, either && saved?.ink ? saved.ink : color, face);
    state.protectedPreview = preview && face !== null;
    state.deferred = undefined;
    managed.set(el, state);
  }
  function restore(el) {
    const saved = managed.get(el);
    if (saved && ownsInk(el.style, saved)) el.style.setProperty("color", saved.color, saved.priority);
    if (saved?.face && saved.face !== saved.original && el.getAttribute(backing) === saved.face) {
      setBacking(el, saved.original);
    }
    managed.delete(el);
  }
  function clear() {
    const request = pending;
    pending = previous = history = deferred = undefined;
    clearTimeout(timer);
    request?.cancel?.();
    storage?.release();
    storage = undefined;
    for (const el of managed.keys()) restore(el);
  }
  // Only one read can be in flight. Reuse its staging area until the
  // device changes or a smaller label set leaves most of it unused.
  function reserve(owner, size, allocate) {
    if (storage && (owner !== storage.owner || size > storage.capacity || size * 4 < storage.capacity)) {
      storage.release();
      storage = undefined;
    }
    if (!storage) {
      const capacity = 2 ** Math.ceil(Math.log2(size));
      const area = allocate(capacity);
      if (!area) return;
      storage = {owner, capacity, ...area};
    }
    return storage;
  }
  function inspect(targets, area, painting, boxes, timeout, remember, tones, webgl=false) {
    if (!targets) { clear(); return; }
    return (batches, width, height, current) => {
      const layers = batches.flatMap(batch => batch.layers);
      const labels = new Map();
      for (const el of targets) {
        // A lazy label provider can revoke the document during iteration.
        if (current && !current()) return;
        if (labels.has(el)) continue;
        const box = boxes?.get(el) ?? el.getBoundingClientRect();
        if (current && !current()) return;
        if (!el.isConnected || !box.width || !box.height) continue;
        const pixels = samplePoints(box, area, width, height, layers, previous?.labels.get(el),
          el.classList.contains("gl-legible"));
        if (pixels) labels.set(el, pixels);
      }
      if (!labels.size) { clear(); return; }
      // Retire the sample as well as the inline style, even if another
      // label is awaiting a transfer. Reordering needs no new read.
      if (previous) for (const el of previous.labels.keys()) {
        if (labels.has(el)) continue;
        previous.labels.delete(el);
        restore(el);
      }
      const changes = painting && previous?.painting === painting && changedGlass(previous.layers, layers);
      const sampled = [];
      for (const [el, pixels] of labels) {
        const prior = changes && previous.labels.get(el);
        if (pixels === prior && !pending?.previews?.has(el) && !changes.some(rect => pixels.width
          ? intersects(rect,pixels) : pixels.some(([x,y]) => contains(rect,x,y)))) {
          const saved = managed.get(el);
          if (saved?.deferred) applyChoice(el, saved.deferred);
          else if (saved) applyInk(el, saved, saved.ink);
          continue;
        }
        sampled.push(el);
      }
      if (remember) history = historyFor(history, painting, layers, width, height, labels.size);
      const entries = history?.entries;
      const points = entries && sampled.length === labels.size ? [...labels.values()] : undefined;
      if (points) {
        const hit = entries.find(item=>Object.is(item.key,painting.key) && item.points.length===points.length &&
          points.every((pixels,i)=>samePoints(pixels,item.points[i])));
        if (hit) {
          // A slower transfer must never overwrite a more recent hit.
          if (pending) { pending.obsolete = true; pending.dirty = false; }
          previous = {painting,labels,layers};
          sampled.forEach((el,i)=>applyChoice(el,hit.choices[i]));
          return;
        }
      }
      // Only opt-in text boxes on adaptive plates get provisional ink.
      // A hit above already has the exact answer. An older read must not
      // undo a newer preview, even on unkeyed video or a quick reversal.
      pending?.previews?.clear();
      if (tones || deferred) for (const el of sampled) {
        const box = labels.get(el);
        const choice = box.width && tones?.preview(el,box,width,height);
        if (!choice) {
          const saved = managed.get(el);
          if (saved?.deferred) applyChoice(el, saved.deferred);
          continue;
        }
        applyChoice(el,choice,true);
        if (pending) (pending.previews ??= new Set()).add(el);
      }
      deferred = false;
      // One transfer per surface at a time. Coalesce motion, including a
      // final invalidation that arrives before the previous read completes.
      if (pending) {
        pending.dirty = sampled.length > 0;
        // A changed key or moved label can invalidate a queued read before
        // it completes. Leave unaffected labels free to accept their result.
        // A live, unkeyed video still needs updates while frames keep moving.
        pending.stale = pending.dirty && new Set(painting ? sampled :
          sampled.filter(el => pending.previews?.has(el) || labels.get(el) !== previous.labels.get(el)));
        return;
      }
      previous = {painting, labels, layers:painting ? layers : undefined};
      if (!sampled.length) return;
      // One transfer per distinct point or label box. Stacked labels
      // share the same pixels and never alias another label's padding.
      const copies = [], positions = new Map();
      let size = 0;
      const indices = sampled.map(el => {
        const pixels = labels.get(el);
        if (pixels.width) {
          const {x,y,width:w,height:h,stride} = pixels;
          const key = [x,y,w,h].join(",");
          const match = positions.get(key);
          if (match) {
            match.shared = true;
            return match;
          }
          const copy = {...pixels,offset:size};
          size += (webgl ? 4*w : stride)*h;
          positions.set(key,copy);
          copies.push(copy);
          return copy;
        }
        return pixels.map(([x,y]) => {
          const key = y*width+x;
          if (!positions.has(key)) {
            positions.set(key,size);
            copies.push({x,y,width:1,height:1,offset:size});
            size += 4;
          }
          return positions.get(key);
        });
      });
      // WebGL writes each box tightly. WebGPU aligns rows to 256 bytes,
      // but offsets into RGBA8 buffers only need four-byte alignment.
      // Lay equal-height labels side by side and pad the whole row once.
      if (!webgl && copies.length>1 && copies.every(c=>c.stride && c.height===copies[0].height)) {
        const stride = Math.ceil(copies.reduce((sum,c)=>sum+c.width,0)/64)*256;
        if (stride*copies[0].height < size) {
          let offset = 0;
          for (const copy of copies) {
            copy.offset = offset;
            copy.stride = stride;
            offset += copy.width*4;
          }
          size = stride*copies[0].height;
        }
      }
      // Start the deadline after submission. The first draw itself can
      // spend time in the driver. Expiration stops fence polling and
      // restores host styles without scheduling a retry loop.
      function submitted() {
        if (timeout && pending === request) timer = setTimeout(() => {
          if (pending !== request) return;
          request.cancel?.();
          request.finish();
        }, timeout);
      }
      const request = {copies, size, submitted, reserve: (owner, allocate) => reserve(owner, size, allocate), finish(data, bgra = false, packed = false) {
        if (pending !== request) return;
        pending = undefined;
        clearTimeout(timer);
        // A timeout or device error retires the staging area too. Do
        // not restore host styles over a newer, already applied hit.
        if (!data) {
          if (!request.obsolete) { clear(); return; }
          storage?.release();
          storage = undefined;
        }
        if (request.dirty) schedule();
        if (request.obsolete) return;
        // Share a view of the transfer across all full text boxes.
        // Five-point hints alone don't need a new view.
        let pixels;
        const queued = tones && frameQueued?.();
        const choices = points && !request.dirty && entries === history?.entries ? [] : undefined;
        for (let i = 0; i < sampled.length; i++) {
          const el = sampled[i];
          if (!labels.has(el)) continue; // Retired during the transfer.
          if (!el.isConnected) { labels.delete(el); restore(el); continue; }
          if (request.stale && request.stale.has(el)) { labels.set(el, null); continue; }
          // Identical text boxes share a transfer. Scan its pixels once
          // too, including a fully transparent result. Each label still
          // applies its own ink history and restores its own host style.
          const sample = indices[i];
          if (sample.width) pixels ??= new DataView(data.buffer, data.byteOffset, data.byteLength);
          const choice = sample.shared && Object.hasOwn(sample,"choice")
            ? sample.choice : ink(sample.width ? pixels : data, sample, bgra, packed);
          if (sample.shared) sample.choice = choice;
          // Removing or inverting an opaque backing between motion
          // frames can flash the label twice. Only a protected preview
          // can wait for an already queued draw. An unchanged draw uses
          // the exact result above. The last read at rest always applies.
          const saved = queued && choice && managed.get(el);
          if (saved?.protectedPreview && ownsInk(el.style,saved) && el.getAttribute(backing)===saved.face) {
            saved.deferred = choice;
            deferred = true;
          } else applyChoice(el,choice);
          choices?.push(choice);
        }
        if (choices && choices.length === points.length) {
          if (entries.length === 16) entries.shift();
          entries.push({key:painting.key, points, choices});
        }
      }};
      pending = request;
      return request;
    };
  }
  return {inspect, clear};
}
