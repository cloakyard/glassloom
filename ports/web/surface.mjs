import {createGlassRenderer} from "./glass.mjs";

// One lens, anchored to a DOM element. Both canvases share a CSS box.
// A host owns the art, finish and controls. Invalidate when any of them change.
export function mountSurface({art, canvas, target, shader, paintBackdrop, material,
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
    const box = target.getBoundingClientRect();
    const scale = Math.min(devicePixelRatio, 3);
    const w = Math.round(area.width * scale), h = Math.round(area.height * scale);
    if (art.width !== w || art.height !== h) { art.width = w; art.height = h; }
    paintBackdrop(art, dark.matches);
    const solid = opaque() || reduced.matches;
    if (!solid && !renderer && !unavailable && !pending) void prepare();
    if (!solid && renderer) {
      try {
        renderer.draw(art, {...material(), x: box.left - area.left, y: box.top - area.top, width: box.width,
          height: box.height, scale, dark: dark.matches,
          contrast: contrast.matches});
      } catch (error) { fallback(error); }
    }
    canvas.hidden = solid || !renderer;
    const mode = solid ? "Opaque" : unavailable ? "Opaque · WebGPU unavailable"
      : renderer ? "WebGPU · Shared glass shader" : "Checking WebGPU…";
    onState({mode, available: !reduced.matches && !unavailable});
  }
  const observer = new ResizeObserver(schedule);
  observer.observe(art);
  observer.observe(target);
  const events = new AbortController();
  const options = {signal: events.signal};
  for (const pref of [dark, contrast, reduced]) pref.addEventListener("change", schedule, options);
  window.addEventListener("resize", schedule, options);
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
