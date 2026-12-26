// In these straight 252 pt drags each moving SwiftUI binding reflects
// the preceding delivered contact. Infer the distance consumed before
// travel only when that relation holds throughout the moving segment.
export function sliderPickup(points) {
  const start = points[0], end = points.at(-1);
  if (start?.phase!=="down" || end?.phase!=="up" || start.bindings?.sliderEditing!==false ||
      !points.at(-2)?.bindings) return;
  const direction = Math.sign(end.x-start.x), initial = start.bindings.slider;
  if (!direction || !Number.isFinite(start.y)) return;
  let previous, first, low = Infinity, high = -Infinity, count = 0;
  for (const [i,p] of points.entries()) {
    if (!Number.isFinite(p.x) || p.y!==start.y || (i && direction*(p.x-points[i-1].x)<0)) return;
    if (i && p!==end && p.phase!=="move") return;
    // Intermediate coalesced samples have neither a receipt nor a
    // binding. Never silently skip a partially recorded packet.
    if (p.phase==="move" && !p.bindings && p.delivered==null) continue;
    const value = p.bindings?.slider;
    if (!Number.isFinite(p.delivered) || p.delivered<(previous?.delivered ?? 0) ||
        !Number.isFinite(value) || value<=0 || value>=1) return;
    if (p.phase==="move" && (first!=null || value!==initial)) {
      if (previous.phase!=="move" || direction*(value-previous.bindings.slider)<0) return;
      const distance = direction*(previous.x-start.x-252*(value-initial));
      low = Math.min(low,distance);
      high = Math.max(high,distance);
      first ??= i;
      count++;
    }
    previous = p;
  }
  // Require independent observations. The tolerance covers the native
  // Float binding's rounding to a fraction of a rail point.
  if (count>=2 && low>0 && high-low<.0001 && points[first].bindings.slider!==points.at(-2).bindings.slider)
    return {distance:(low+high)/2,first,count};
}
