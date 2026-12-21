import {intersects, sameLayer} from "./glass.mjs";

// Sample the finished glass under the label, before the DOM paints its text.
// Five interior pixels cost 20 bytes. Ignore transparent parts of an overlay.
const offsets = [[.5,.5],[.2,.3],[.8,.3],[.2,.7],[.8,.7]];

function linear(byte) {
  const v = byte / 255;
  return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4;
}

function ink(data, start, bgra, previous) {
  let low = 1, high = 0, total = 0, count = 0;
  for (let i = start; i < start + offsets.length * 4; i += 4) {
    if (data[i+3] !== 255) continue;
    const y = .2126 * linear(data[i + (bgra ? 2 : 0)]) + .7152 * linear(data[i+1]) +
      .0722 * linear(data[i + (bgra ? 0 : 2)]);
    low = Math.min(low, y);
    high = Math.max(high, y);
    total += y;
    count++;
  }
  if (!count) return;
  // Maximize the weakest contrast. Keep a legible choice through the
  // narrow overlap around middle gray so a noisy pixel cannot flash text.
  const black = (low + .05) / .05, white = 1.05 / (high + .05);
  if (previous && Math.min(black, white) >= 4.5) return previous;
  if (black === white) return total / count + .05 > Math.sqrt(.0525) ? "black" : "white";
  return black > white ? "black" : "white";
}

function contains(rect, x, y) {
  return x >= rect.x && x < rect.x + rect.width && y >= rect.y && y < rect.y + rect.height;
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

export function trackForeground(schedule) {
  const managed = new Map();
  let previous, pending, dirty;

  function restore(el) {
    const saved = managed.get(el);
    if (saved && el.style.color === saved.ink) el.style.setProperty("color", saved.color, saved.priority);
    managed.delete(el);
  }
  function clear() {
    const request = pending;
    pending = previous = undefined;
    dirty = false;
    request?.cancel?.();
    for (const el of managed.keys()) restore(el);
  }
  function inspect(targets, area, painting) {
    if (!targets) { clear(); return; }
    return (batches, width, height) => {
      const layers = batches.flatMap(batch => batch.layers);
      const labels = new Map();
      for (const el of targets) {
        if (labels.has(el)) continue;
        const box = el.getBoundingClientRect();
        if (!box.width || !box.height) continue;
        const at = (x,y) => [
          Math.floor((box.left - area.left + x * box.width) * width / area.width),
          Math.floor((box.top - area.top + y * box.height) * height / area.height),
        ];
        const [cx,cy] = at(.5,.5);
        if (!layers.some(({rect}) => contains(rect,cx,cy))) continue;
        labels.set(el, offsets.map(([u,v]) => {
          const [x,y] = at(u,v);
          return x >= 0 && x < width && y >= 0 && y < height ? [x,y] : [cx,cy];
        }));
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
      const sampled = [], points = [];
      for (const [el, pixels] of labels) {
        const prior = changes && previous.labels.get(el);
        if (prior && pixels.every(([x,y], i) => x === prior[i][0] && y === prior[i][1] &&
          !changes.some(rect => contains(rect,x,y)))) continue;
        sampled.push(el);
        points.push(...pixels);
      }
      // One transfer per surface at a time. Coalesce motion, including a
      // final invalidation that arrives before the previous read completes.
      if (pending) { dirty = sampled.length > 0; return; }
      previous = {painting, labels, layers:painting ? layers : undefined};
      if (!sampled.length) return;
      const request = {points, finish(data, bgra = false) {
        if (pending !== request) return;
        pending = undefined;
        if (!data) { clear(); return; }
        if (dirty) { dirty = false; schedule(); }
        for (let i = 0; i < sampled.length; i++) {
          const el = sampled[i];
          if (!labels.has(el)) continue; // Retired during the transfer.
          if (!el.isConnected) { labels.delete(el); restore(el); continue; }
          const saved = managed.get(el);
          const color = ink(data, i * offsets.length * 4, bgra, saved?.ink);
          if (!color) { restore(el); continue; }
          if (saved?.ink === color) continue;
          const state = saved ?? {color:el.style.color, priority:el.style.getPropertyPriority("color")};
          state.ink = color;
          managed.set(el, state);
          el.style.setProperty("color", color, state.priority);
        }
      }};
      pending = request;
      return request;
    };
  }
  return {inspect, clear};
}
