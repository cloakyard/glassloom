import {createGlassRenderer} from "./glass.mjs";

// Resolve the fallback's radius on each draw, after media queries and
// layout have run. The current shader takes one circular radius per lens.
export function shapeLayer(target, finish = () => ({})) {
  return {target, material(box, scale) {
    const css = getComputedStyle(target);
    const value = css.borderTopLeftRadius;
    if (![css.borderTopRightRadius, css.borderBottomLeftRadius, css.borderBottomRightRadius].every(r => r === value)
        || !/^[\d.]+px$/.test(value)) {
      throw new RangeError("A glass layer needs one uniform CSS length for all four corners");
    }
    const radius = Math.min(parseFloat(value), box.width / 2, box.height / 2);
    return {...finish(box, scale), radius};
  }};
}

// Both canvases share a CSS box. Anchors supply geometry in back-to-front order.
// The host owns the art and controls. Invalidate on content or position changes.
export function mountSurface({art, canvas, target, shader, paintBackdrop, material,
  layers = [{target, material}], scrollSource,
  opaque = () => false, onState = () => {}}) {
  const reduced = matchMedia("(prefers-reduced-transparency: reduce), (forced-colors: active)");
  const contrast = matchMedia("(prefers-contrast: more)");
  const dark = matchMedia("(prefers-color-scheme: dark)");
  let renderer = null;
  let pending = false, unavailable = false, frame = 0, paused = false;

  // Allow one replacement per page. A failing adapter must never start a retry loop.
  let attemptedRecovery = false;
  function fallback(error, reason) {
    console.warn("Glassloom switched to an opaque surface", error);
    const recover = reason === "device-lost" && renderer !== null && !attemptedRecovery;
    if (recover) attemptedRecovery = true;
    renderer?.destroy();
    renderer = null;
    canvas.hidden = true;
    unavailable = !recover;
    schedule();
  }
  async function prepare() {
    pending = true;
    try {
      const next = await createGlassRenderer(canvas, shader, fallback);
      if (paused) next?.destroy();
      else if (next) renderer = next;
      else unavailable = true;
    } catch (error) { fallback(error); }
    finally { pending = false; schedule(); }
  }
  function schedule() {
    if (!frame && !paused) frame = requestAnimationFrame(paint);
  }
  function paint() {
    frame = 0;
    const area = art.getBoundingClientRect();
    if (!area.width || !area.height) return;
    const scale = Math.min(devicePixelRatio, 3);
    const w = Math.round(area.width * scale), h = Math.round(area.height * scale);
    if (art.width !== w || art.height !== h) { art.width = w; art.height = h; }
    paintBackdrop(art, dark.matches);
    const solid = opaque() || reduced.matches;
    if (!solid && !renderer && !unavailable && !pending) void prepare();
    if (!solid && renderer) {
      try {
        const stack = [];
        for (const anchor of layers) {
          const box = anchor.target.getBoundingClientRect();
          if (!box.width || !box.height) continue;
          stack.push({...anchor.material(box, scale), x: box.left - area.left, y: box.top - area.top,
            width: box.width, height: box.height, scale, dark: dark.matches, contrast: contrast.matches});
        }
        renderer.draw(art, stack);
      } catch (error) { fallback(error); }
    }
    canvas.hidden = solid || !renderer;
    const mode = solid ? "Opaque" : unavailable ? "Opaque · WebGPU unavailable"
      : renderer ? "WebGPU · Shared glass shader" : "Checking WebGPU…";
    onState({mode, available: !reduced.matches && !unavailable});
  }
  const observer = new ResizeObserver(schedule);
  observer.observe(art);
  for (const anchor of layers) observer.observe(anchor.target);
  const events = new AbortController();
  const options = {signal: events.signal};
  for (const pref of [dark, contrast, reduced]) pref.addEventListener("change", schedule, options);
  window.addEventListener("resize", schedule, options);
  scrollSource?.addEventListener("scroll", schedule, {...options, passive: true});
  function suspend() {
    paused = true;
    cancelAnimationFrame(frame);
    frame = 0;
    renderer?.destroy();
    renderer = null;
    canvas.hidden = true;
  }
  window.addEventListener("pagehide", suspend, options);
  window.addEventListener("pageshow", () => { paused = false; schedule(); }, options);
  schedule();
  return {
    invalidate: schedule,
    destroy() {
      suspend();
      observer.disconnect();
      events.abort();
    },
  };
}
