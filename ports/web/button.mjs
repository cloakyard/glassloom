import {watchGesture,auxiliaryPen} from "./contact.mjs";
import {controlLift} from "./spring.mjs";
import {editorLayer} from "./surface.mjs";

// The native button owns activation, focus, implicit capture and scrolling.
// Only its inner face grows. A raised face cannot steal an adjacent tap.
export function mountGlassButton(button,{invalidate = () => {},touchScale = 1.13,
  pointerScale = 1,spring,profiles} = {}) {
  const face = button.firstElementChild;
  if (button.tagName !== "BUTTON" || button.childElementCount !== 1 || face.tagName !== "SPAN" ||
      button.classList.contains("gl-button"))
    throw new TypeError("Expected a button with one span around its content");
  if (![touchScale,pointerScale].every(n => Number.isFinite(n) && n>0))
    throw new RangeError("Invalid button scale");
  const timing = {duration:230,bounce:.2,releaseDuration:270,...spring};
  const response = controlLift(timing);
  const win = button.ownerDocument.defaultView;
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  const events = new AbortController(), {signal} = events;
  let tracking, direct, frame, held = false, lift = 0, scale = 1, pressed = false;
  button.classList.add("gl-button");
  const layer = editorLayer(face,() => ({role:"button",pressed,
    ...(profiles && {profiles})}));
  layer.enabled = () => !signal.aborted;
  const disabled = () => button.matches(":disabled,[aria-disabled=true]") || !button.isConnected;
  function paint(now) {
    frame = undefined;
    const still = reduced.matches || !timing.duration;
    const factor = direct ? touchScale : pointerScale;
    // Tint saturates at full pressure. Only a scaling face can show
    // overshoot, so a stationary pointer can sleep through a hidden arc.
    const p = still ? {lift:Number(held)} : response.sample(now,factor===1);
    const nextScale = still ? 1 : Math.max(.01,1+(factor-1)*p.lift);
    const nextPressed = !direct && p.lift>.01;
    const redraw = nextScale!==scale || nextPressed!==pressed;
    if (p.lift) {
      face.style.setProperty("--gl-pressure",Math.min(1,p.lift));
      face.style.setProperty("--gl-touch-pressure",direct ? Math.min(1,p.lift) : 0);
      if (nextScale!==scale) face.style.setProperty("--gl-scale",nextScale);
    } else if (lift) {
      face.style.removeProperty("--gl-pressure");
      face.style.removeProperty("--gl-scale");
      face.style.removeProperty("--gl-touch-pressure");
    }
    lift = p.lift;
    scale = nextScale;
    pressed = nextPressed;
    if (p.moving) frame = win.requestAnimationFrame(paint);
    // Pressure tint is CSS. Only a changed optical face or shader state
    // needs another pass through the surface.
    if (redraw) invalidate();
  }
  function pressure(next,cancelled = false) {
    if (held===next) return;
    held = next;
    const now = win.performance.now();
    if (held) response.press(now);
    else response.release(now,cancelled);
    if (frame==null) frame = win.requestAnimationFrame(paint);
  }
  function finish(cancelled = true) {
    tracking?.abort();
    tracking = undefined;
    pressure(false,cancelled);
  }
  function begin(touch) {
    direct = touch;
    tracking = new AbortController();
    const opts = {capture:true,signal:tracking.signal};
    watchGesture(button,tracking.signal,finish);
    pressure(true);
    return opts;
  }
  button.addEventListener("pointerdown",e => {
    if (tracking || !e.isPrimary || e.button!==0 || auxiliaryPen(e) || disabled()) return;
    const opts = begin(e.pointerType==="touch" || e.pointerType==="pen");
    const owns = event => event.pointerId===e.pointerId;
    win.addEventListener("pointermove",event => {
      if (!owns(event)) return;
      if (disabled() || auxiliaryPen(event) || (!direct && !(event.buttons&1))) return finish();
      const b = button.getBoundingClientRect();
      pressure(event.clientX>=b.left && event.clientX<b.right &&
        event.clientY>=b.top && event.clientY<b.bottom,true);
    },opts);
    win.addEventListener("pointerup",event => { if (owns(event)) finish(false); },opts);
    for (const type of ["pointercancel","lostpointercapture"])
      win.addEventListener(type,event => { if (owns(event)) finish(); },opts);
    win.addEventListener("pointerdown",finish,opts);
  },{signal});
  button.addEventListener("keydown",e => {
    if (tracking || e.repeat || e.isComposing || e.defaultPrevented || disabled() ||
        (e.key!==" " && e.key!=="Enter")) return;
    const opts = begin(false);
    button.addEventListener("blur",finish,opts);
    win.addEventListener("keyup",event => { if (event.key===e.key) finish(false); },opts);
  },{signal});
  reduced.addEventListener("change",() => {
    win.cancelAnimationFrame(frame);
    response.reset();
    const now = win.performance.now();
    if (held) response.press(now);
    paint(now);
  },{signal});
  return {layer,cancel:finish,destroy() {
    if (signal.aborted) return;
    events.abort();
    finish();
    win.cancelAnimationFrame(frame);
    button.classList.remove("gl-button");
    face.style.removeProperty("--gl-pressure");
    face.style.removeProperty("--gl-scale");
    face.style.removeProperty("--gl-touch-pressure");
    layer.destroy();
    invalidate();
  }};
}
