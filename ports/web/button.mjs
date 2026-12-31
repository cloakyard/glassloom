import {bindActivation,bindContact,changedAttribute,claimTouch,indirectLinkClick,watchGesture,disabledRegion,preventReturnRepeat} from "./contact.mjs";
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
  const fingerTiming = {duration:450,bounce:.22,releaseDuration:380,
    releaseBounce:spring?.bounce ?? .48,...spring};
  const finger = controlLift(fingerTiming);
  // The tint responds immediately. Only the default touch geometry has
  // the measured loading curve. Explicit springs keep one shared clock.
  // SwiftUI navigation controls lift earlier than a freestanding plate.
  // Keep the tint, cancellation and release rules common to both.
  const optical = spring!==undefined || touchScale!==undefined ? null :
    navigation ? navigationLift() : buttonLift();
  let geometry, zoom = 0, fading;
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
  layer.needsFrame = () => !signal.aborted && frame!=null && !!geometry && !reduced.matches && !!timing.duration;
  const disabled = () => !button.isConnected || (link ? !button.hasAttribute("href") : button.matches(":disabled")) || disabledRegion(button);
  function paint(now) {
    frame = undefined;
    now = clock.frame(now);
    const still = reduced.matches || !timing.duration;
    // The default touch shape has its own curve. Its tint can sleep
    // through a saturated arc even while the face continues to scale.
    const p = still ? {lift:Number(held)} : response.sample(now,geometry!==response);
    const tail = !still && fading?.sample(now,fading!==geometry);
    let shape = p;
    if (!still && geometry && geometry!==response)
      shape = geometry===fading ? tail : geometry.sample(now);
    const nextScale = still ? 1 : Math.max(.01,1+zoom*shape.lift);
    const nextPressed = (direct ? tail?.lift : p.lift)>.01;
    if (!tail?.moving) fading = undefined;
    if (factor===1 && geometry && !shape.moving) {
      geometry = undefined;
      zoom = 0;
    }
    const redraw = nextScale!==scale || nextPressed!==pressed;
    // Keep a zero override distinct from an absent property. Switching
    // input can change the live glass tint without changing the fallback.
    // The outgoing tint can still be fading under a new contact.
    if (p.lift || tail?.lift) {
      const old = tail ? Math.max(0,Math.min(1,tail.lift)) : 0;
      const current = Math.max(0,Math.min(1,p.lift));
      const next = Math.max(current,old);
      const touch = direct ? current : old;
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
    if (p.moving || shape.moving || tail?.moving) frame = clock.request(paint);
    // Pressure tint is CSS. Only a changed optical face or shader state
    // needs another pass through the surface.
    if (redraw) invalidate();
  }
  function pressure(next,cancelled = false,stamp,type) {
    if (held===next) return;
    held = next;
    const now = clock.input(stamp);
    if (held) {
      if (type) grip(type,now);
      else if (factor!==1 && geometry!==response) geometry.press(now);
      response.press(now);
    } else {
      response.release(now,cancelled,undefined,direct && factor>1);
      if (factor!==1 && geometry!==response)
        geometry.release(now,cancelled,undefined,direct && factor>1);
    }
    if (frame==null) {
      frame = clock.request(paint);
      if (layer.needsFrame()) invalidate();
    }
  }
  // Native submit and reset happen after pointerup or Space, when an
  // app may already have rebound Save to a different form or command.
  let submission;
  function arm(keyboard) {
    submission?.clear();
    const form = button.form;
    if (!form && !button.hasAttribute("form")) return;
    let released = false, revoked = false;
    function check(records) {
      if (button.form===form && !records.some(changedAttribute)) return;
      revoked = true;
      if (!released) cancel();
    }
    const observer = new win.MutationObserver(check);
    observer.observe(button,{attributeOldValue:true,attributeFilter:["form","type","name","value",
      "formaction","formenctype","formmethod","formnovalidate","formtarget"]});
    if (form && button.type==="submit") observer.observe(form,{attributeOldValue:true,
      attributeFilter:["action","method","target","enctype","novalidate","id"]});
    function clear() {
      observer.disconnect();
      button.removeEventListener("click",activate,true);
      if (submission===attempt) submission = undefined;
    }
    function activate(event) {
      if (!released || !event.isTrusted || keyboard!==(event.detail===0)) return;
      check(observer.takeRecords());
      clear();
      if (revoked) {
        event.preventDefault();
        event.stopImmediatePropagation();
      }
    }
    const attempt = submission = {clear, lift() {
      released = true;
      // A drag outside need not produce a click. Stop watching at the end
      // of dispatch, retaining the verdict for a delayed compatibility click.
      win.setTimeout(()=>observer.disconnect(),0);
    }};
    button.addEventListener("click",activate,true);
  }
  function finish(cancelled = true,stamp) {
    if (cancelled) submission?.clear();
    else submission?.lift();
    tracking?.abort();
    tracking = undefined;
    pressure(false,cancelled,stamp);
  }
  function grip(type,now) {
    direct = type==="touch" || type==="pen";
    const next = direct ? finger : pointer;
    if (next!==response) {
      fading = frame!=null ? response : undefined;
      response = next;
    }
    // The three SwiftUI sizes gained about 16 pt on the long axis.
    // Read unscaled layout once so re-gripping never compounds the zoom.
    factor = direct ? touchScale ?? 1+16/Math.max(44,face.offsetWidth,face.offsetHeight) : pointerScale;
    // A flat pointer or key does not own the outgoing touch geometry.
    // Let its release finish, including any compression below rest.
    if (factor===1) {
      if (frame==null) {
        geometry = undefined;
        zoom = 0;
      }
      return;
    }
    const shape = type==="touch" && optical ? optical : response;
    const delta = factor-1;
    const handoff = frame!=null && geometry && (geometry!==shape || zoom!==delta);
    const point = handoff && geometry.motion(now);
    if (geometry===optical && geometry!==shape) geometry.reset();
    geometry = shape;
    // Only split a custom face from its tint when they actually diverge.
    // Transfer scale and speed in face coordinates across different gains.
    if (point) {
      if (geometry===response) geometry = controlLift(direct ? fingerTiming : timing);
      geometry.press(now,point.value*zoom/delta,point.velocity*zoom/delta);
    } else if (geometry!==response) geometry.press(now);
    zoom = delta;
  }
  function liftFace(event) {
    pressure(true,false,event?.timeStamp,event?.pointerType || "keyboard");
  }

  // A stale touch click can swallow a newer mouse or pen click before
  // the browser dispatches it. Consume only that finger's touchend on
  // takeover. Ordinary taps keep native focus, click and form submission.
  let tapGuard;
  const release = bindContact(button,{
    signal,capture:false,nativeClick:true,escapeOwner,
    begin(event,lifetime) {
      if (disabled()) return false;
      if (tracking) finish();
      if (!link) arm(false);
      tapGuard = claimTouch(event,lifetime,signal);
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
        true,event.timeStamp);
    },
    end(_,event) {
      tapGuard?.abort();
      finish(false,event.timeStamp);
    },
    cancel(stamp,cause) {
      if (cause?.pointerType!=="mouse" && cause?.pointerType!=="pen") tapGuard?.abort();
      finish(true,stamp ?? cause?.timeStamp);
    },
  });
  if (link) bindLinkPress(button,signal,release);
  button.addEventListener("keydown",preventReturnRepeat,{signal});
  // Space scrolls the page on a link. Keep its native keyboard semantics
  // while sharing Enter, pointer pressure and cancellation with buttons.
  const reset = stamp=>{
    release(stamp);
    if (tracking) finish();
  };
  const cancel = link ? reset : bindActivation(button,signal,reset,button,(down,cancelled,stamp)=>{
    if (down) {
      arm(true);
      pressure(true,false,stamp,"keyboard");
    } else finish(cancelled,stamp);
  },escapeOwner);

  // Return activates immediately. Only its visual feedback lasts until up.
  button.addEventListener("keydown",e=>{
    if (e.key!=="Enter" || e.repeat || e.isComposing || e.keyCode===229 ||
        e.defaultPrevented || disabled()) return;
    tracking = new AbortController();
    const opts = {capture:true,signal:tracking.signal};
    watchGesture(button,tracking.signal,finish);
    button.addEventListener("blur",finish,opts);
    win.addEventListener("keyup",event=>{ if (event.key==="Enter") finish(false,event.timeStamp); },opts);
    liftFace(e);
  },{signal});
  reduced.addEventListener("change",() => {
    clock.cancel(frame);
    pointer.reset();
    finger.reset();
    fading = undefined;
    geometry?.reset();
    const now = win.performance.now();
    if (held) {
      response.press(now);
      if (geometry && geometry!==response && factor!==1) geometry.press(now);
    }
    paint(now);
  },{signal});
  return {layer,get scale(){return scale;},cancel,destroy() {
    if (signal.aborted) return;
    events.abort();
    finish();
    clock.cancel(frame);
    button.classList.remove("gl-button");
    face.style.removeProperty("--gl-pressure");
    face.style.removeProperty("--gl-scale");
    face.style.removeProperty("--gl-touch-pressure");
    layer.destroy();
    invalidate();
  }};
}

// A guide can keep its label and bounds while its destination changes.
// Cover primary and middle clicks through the browser's default action,
// including edits in pointerup after the pressed face has been released.
function bindLinkPress(anchor,signal,cancel) {
  const win = anchor.ownerDocument.defaultView;
  const options = {capture:true,signal};
  let press;
  function clear() {
    press?.events.abort();
    press?.observer.disconnect();
    press = undefined;
  }
  function revoke() {
    if (!press || press.revoked) return;
    press.revoked = true;
    press.observer.disconnect();
    cancel();
  }
  function check(records) {
    if (!press || press.revoked) return;
    if (!anchor.hasAttribute("href") || anchor.href!==press.url) return revoke();
    for (const {attributeName,oldValue} of records) {
      if (anchor.getAttribute(attributeName)===oldValue) continue;
      // A render may write the absolute form of the same relative URL.
      if (attributeName==="href" && oldValue!==null) {
        try { if (new URL(oldValue,anchor.baseURI).href===press.url) continue; }
        catch { /* A previous unresolvable URL cannot own this click. */ }
      }
      return revoke();
    }
  }
  anchor.addEventListener("pointerdown",event=>{
    if (!event.isPrimary || (event.button!==0 && event.button!==1)) return;
    clear();
    const events = new AbortController(), observer = new win.MutationObserver(check);
    const opts = {capture:true,signal:events.signal};
    const {pointerId,button} = event;
    const revoked = !anchor.hasAttribute("href") || (button===1 && disabledRegion(anchor));
    const owner = press = {events,observer,button,url:anchor.href,revoked};
    observer.observe(anchor,{attributeOldValue:true,attributeFilter:["href","target","download"]});
    win.addEventListener("pointercancel",e=>{if (e.pointerId===pointerId) clear();},opts);
    win.addEventListener("blur",clear,{signal:events.signal});
    win.addEventListener("pagehide",clear,{signal:events.signal});
    win.addEventListener("pointerup",e=>{
      if (e.pointerId!==pointerId) return;
      events.abort();
      // A release outside the link may never produce a click. Stop observing
      // after dispatch while retaining the verdict for a delayed touch click.
      win.setTimeout(()=>{if (owner===press) observer.disconnect();},0);
    },opts);
  },options);
  function activate(event) {
    if (!press) return;
    // Enter, assistive activation and explicit click() own their activation.
    // They must not also commit the held pointer.
    if (event.type==="click" && indirectLinkClick(event)) return revoke();
    if (event.button!==press.button) return;
    check(press.observer.takeRecords());
    if (press.revoked || (event.type==="auxclick" && disabledRegion(anchor))) {
      event.preventDefault();
      event.stopImmediatePropagation();
    }
    clear();
  }
  anchor.addEventListener("click",activate,options);
  anchor.addEventListener("auxclick",activate,options);
  signal.addEventListener("abort",clear,{once:true});
}
