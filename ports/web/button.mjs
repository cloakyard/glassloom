import {bindActivation,bindContact,watchGesture,disabledRegion,preventReturnRepeat} from "./contact.mjs";
import {buttonLift,controlLift,motionClock,navigationLift} from "./spring.mjs";
import {editorLayer} from "./surface.mjs";

// The native control owns activation, focus, implicit capture and scrolling.
// Only its inner face grows. A raised face cannot steal an adjacent tap.
export function mountGlassButton(button,{invalidate = () => {},touchScale,
  pointerScale = 1,spring,profiles,navigation = false,escapeOwner} = {}) {
  const face = button.firstElementChild;
  const link = button.tagName === "A";
  if ((!link && button.tagName !== "BUTTON") || button.childElementCount !== 1 || face.tagName !== "SPAN" ||
      button.classList.contains("gl-button"))
    throw new TypeError("Expected a button or link with one span around its content");
  if (![touchScale===undefined ? 1 : touchScale,pointerScale].every(n => Number.isFinite(n) && n>0))
    throw new RangeError("Invalid button scale");
  const timing = {duration:230,bounce:.2,releaseDuration:270,...spring};
  const pointer = controlLift(timing);
  const finger = controlLift({duration:450,bounce:.22,releaseDuration:380,
    releaseBounce:spring?.bounce ?? .48,...spring});
  // The tint responds immediately. Only the default touch geometry has
  // the measured loading curve. Explicit springs keep one shared clock.
  // SwiftUI navigation controls lift earlier than a freestanding plate.
  // Keep the tint, cancellation and release rules common to both.
  const optical = spring!==undefined || touchScale!==undefined ? null :
    navigation ? navigationLift() : buttonLift();
  let geometry;
  let response = pointer, factor = pointerScale;
  const win = button.ownerDocument.defaultView;
  const clock = motionClock(win);
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  const events = new AbortController(), {signal} = events;
  let tracking, direct, frame, held = false, tint, touchTint, scale = 1, pressed = false;
  button.classList.add("gl-button");
  const layer = editorLayer(face,() => ({role:"button",pressed,
    ...(profiles && {profiles})}));
  layer.enabled = () => !signal.aborted;
  // The surface follows scaling geometry. A CSS tint without scaling
  // still only needs an optical update when the pressed state changes.
  layer.needsFrame = () => !signal.aborted && frame!=null && factor!==1 && !reduced.matches && !!timing.duration;
  const disabled = () => !button.isConnected || (link ? !button.hasAttribute("href") : button.matches(":disabled")) || disabledRegion(button);
  function paint(now) {
    frame = undefined;
    now = clock.frame(now);
    const still = reduced.matches || !timing.duration;
    // The default touch shape has its own curve. Its tint can sleep
    // through a saturated arc even while the face continues to scale.
    const p = still ? {lift:Number(held)} : response.sample(now,factor===1 || !!geometry);
    const shape = !still && geometry ? geometry.sample(now) : p;
    const nextScale = still ? 1 : Math.max(.01,1+(factor-1)*shape.lift);
    const nextPressed = !direct && p.lift>.01;
    const redraw = nextScale!==scale || nextPressed!==pressed;
    // Keep a zero override distinct from an absent property. Switching
    // input can change the live glass tint without changing the fallback.
    if (p.lift) {
      const next = Math.max(0,Math.min(1,p.lift));
      const touch = direct ? next : 0;
      if (next!==tint) face.style.setProperty("--gl-pressure",next);
      if (touch!==touchTint) face.style.setProperty("--gl-touch-pressure",touch);
      tint = next;
      touchTint = touch;
    } else if (tint!==undefined) {
      face.style.removeProperty("--gl-pressure");
      face.style.removeProperty("--gl-touch-pressure");
      tint = touchTint = undefined;
    }
    if (nextScale!==scale) {
      if (nextScale===1) face.style.removeProperty("--gl-scale");
      else face.style.setProperty("--gl-scale",nextScale);
    }
    scale = nextScale;
    pressed = nextPressed;
    if (p.moving || shape.moving) frame = win.requestAnimationFrame(paint);
    // Pressure tint is CSS. Only a changed optical face or shader state
    // needs another pass through the surface.
    if (redraw) invalidate();
  }
  function pressure(next,cancelled = false,stamp) {
    if (held===next) return;
    held = next;
    const now = clock.input(stamp);
    if (held) {
      response.press(now);
      geometry?.press(now);
    } else {
      response.release(now,cancelled,undefined,direct && factor>1);
      geometry?.release(now,cancelled,undefined,true);
    }
    if (frame==null) {
      frame = win.requestAnimationFrame(paint);
      if (layer.needsFrame()) invalidate();
    }
  }
  function finish(cancelled = true,stamp) {
    tracking?.abort();
    tracking = undefined;
    pressure(false,cancelled,stamp);
  }
  function liftFace(event) {
    direct = event?.pointerType==="touch" || event?.pointerType==="pen";
    const next = direct ? finger : pointer;
    if (next!==response) response.reset();
    response = next;
    const shape = event?.pointerType==="touch" ? optical : null;
    if (shape!==geometry) geometry?.reset();
    geometry = shape;
    // The three SwiftUI sizes gained about 16 pt on the long axis.
    // Read unscaled layout once so re-gripping never compounds the zoom.
    factor = direct ? touchScale ?? 1+16/Math.max(44,face.offsetWidth,face.offsetHeight) : pointerScale;
    pressure(true,false,event?.pointerType==="touch" ? event.timeStamp : undefined);
  }

  // Keep the native hit area, implicit capture, click and form submission.
  // The shared contact guard filters only a release whose owner was revoked.
  const release = bindContact(button,{
    signal,capture:false,nativeClick:true,escapeOwner,
    begin(event) {
      if (disabled()) return false;
      if (tracking) finish();
      liftFace(event);
    },
    move({touch},event) {
      if (event.type==="pointerup") return;
      if (disabled()) return release();
      // The simulator kept touch feedback 64 pt past either side.
      const b = button.getBoundingClientRect();
      const vertical = touch ? 60 : 0;
      const across = touch ? event.clientX>=b.left-64 && event.clientX<=b.right+64
        : event.clientX>=b.left && event.clientX<b.right;
      pressure(across && event.clientY>=b.top-vertical && event.clientY<b.bottom+vertical,
        true,touch ? event.timeStamp : undefined);
    },
    end({touch},event) { finish(false,touch ? event.timeStamp : undefined); },
    cancel(stamp) { finish(true,stamp); },
  });
  button.addEventListener("keydown",preventReturnRepeat,{signal});
  // Space scrolls the page on a link. Keep its native keyboard semantics
  // while sharing Enter, pointer pressure and cancellation with buttons.
  const reset = stamp=>{
    release(stamp);
    if (tracking) finish();
  };
  const cancel = link ? reset : bindActivation(button,signal,reset,button,(down,cancelled)=>{
    if (down) liftFace();
    else finish(cancelled);
  },escapeOwner);

  // Return activates immediately. Only its visual feedback lasts until up.
  button.addEventListener("keydown",e=>{
    if (e.key!=="Enter" || e.repeat || e.isComposing || e.keyCode===229 ||
        e.defaultPrevented || disabled()) return;
    tracking = new AbortController();
    const opts = {capture:true,signal:tracking.signal};
    watchGesture(button,tracking.signal,finish);
    button.addEventListener("blur",finish,opts);
    win.addEventListener("keyup",event=>{ if (event.key==="Enter") finish(false); },opts);
    liftFace();
  },{signal});
  reduced.addEventListener("change",() => {
    win.cancelAnimationFrame(frame);
    response.reset();
    geometry?.reset();
    const now = win.performance.now();
    if (held) {
      response.press(now);
      geometry?.press(now);
    }
    paint(now);
  },{signal});
  return {layer,get scale(){return scale;},cancel,destroy() {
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
