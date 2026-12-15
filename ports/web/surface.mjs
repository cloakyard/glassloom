import {readGeometry} from "./adaptive.mjs";
import {createGlassRenderer} from "./glass.mjs";
import {materialPaint} from "./material.mjs";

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

// Mix standard materials and refracting lenses in the same ordered stack.
// Read the active profile on every draw so theme edits stay independent.
export function materialLayer(target, thickness, profile = () => ({})) {
  const present = materialPaint(target, thickness);
  const layer = shapeLayer(target);
  return {target, present, material(box, scale, dark) {
    return {...layer.material(box, scale), standard: {...profile(dark), thickness}};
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

  function present(live) {
    canvas.hidden = !live;
    for (const anchor of layers) {
      anchor.present?.({live, dark: dark.matches, contrast: contrast.matches});
    }
  }

  // Allow one replacement per page. A failing adapter must never start a retry loop.
  let attemptedRecovery = false;
  function fallback(error, reason) {
    console.warn("Glassloom switched to an opaque surface", error);
    const recover = reason === "device-lost" && renderer !== null && !attemptedRecovery;
    if (recover) attemptedRecovery = true;
    renderer?.destroy();
    renderer = null;
    present(false);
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
    const backdrop = readGeometry(art);
    const area = backdrop.frame;
    if (!area.width || !area.height) return;
    const scale = Math.min(backdrop.scaleFactor, 3);
    const w = Math.round(area.width * scale), h = Math.round(area.height * scale);
    if (art.width !== w || art.height !== h) { art.width = w; art.height = h; }
    paintBackdrop(art, dark.matches);
    const solid = opaque() || reduced.matches;
    if (!solid && !renderer && !unavailable && !pending) void prepare();
    if (!solid && renderer) {
      try {
        const stack = [];
        for (const anchor of layers) {
          // Inactive fit choices stay measurable but must leave no glass behind.
          if (anchor.target.closest("[data-gl-fit] > [inert]")) continue;
          const anchorGeometry = readGeometry(anchor.target);
          const box = anchorGeometry.frame;
          if (!box.width || !box.height) continue;
          const {x, y} = anchorGeometry.relativeTo(backdrop);
          stack.push({...anchor.material(box, scale, dark.matches), x, y,
            width: box.width, height: box.height, scale, dark: dark.matches, contrast: contrast.matches});
        }
        renderer.draw(art, stack);
      } catch (error) { fallback(error); }
    }
    present(!solid && !!renderer);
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
    present(false);
  }
  window.addEventListener("pagehide", suspend, options);
  window.addEventListener("pageshow", () => { paused = false; schedule(); }, options);
  present(false);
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
