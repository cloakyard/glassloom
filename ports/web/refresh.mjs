import {verticalScale} from "./editing-viewport.mjs";
import {anyContactPoint, auxiliaryPen, disabledRegion, watchGesture} from "./contact.mjs";

// The observed iOS scroll view starts tracking after 10 pt, then pulls
// directly for the first 60 pt. Resistance beyond that depends on the
// height of the pane. Keep travel in the same space as CSS translations.
function displacement(distance, height, threshold) {
  const pull = Math.max(0, distance - Math.min(10, threshold / 2));
  if (pull <= 60) return pull;
  const extra = (pull - 60) * 0.55;
  return 60 + extra / (1 + extra / height);
}

// Share one gesture state between pointer capture and cancellable touch input.
// Leave native scrolling alone until a downward pull starts at the top edge.
export function mountRefreshable(target, {refresh, progress, response = "release",
    threshold = response === "elastic" ? 96 : 64, enabled = () => true}) {
  const elastic = response === "elastic";
  if (!elastic && response !== "release") throw new RangeError("Unknown refresh response");
  if (!Number.isFinite(threshold) || threshold <= 0) throw new RangeError("Invalid pull threshold");
  const events = new AbortController();
  const doc = target.ownerDocument, win = doc.defaultView;
  const listen = (node, type, fn, options) =>
    node.addEventListener(type, fn, {signal: events.signal, ...options});
  let drag = null;
  const excluded = node => node.closest("button,a,input,textarea,select,[contenteditable],[role=slider],[data-no-pull]");

  const reset = () => elastic ? progress(0, 0) : progress(0);
  function cancel() {
    if (!drag) return;
    const {pointer, id, listeners, clearing} = drag;
    drag = null;
    listeners.abort();
    if (pointer && target.hasPointerCapture(id)) target.releasePointerCapture(id);
    if (!clearing) reset();
  }
  function atTop(node) {
    for (let current = node; current; current = current.parentElement) {
      if (current.scrollTop > 0) return false;
      if (current === target) return true;
    }
    return false;
  }
  function begin(node, contact, pointer) {
    if (drag) return cancel();
    if (!enabled() || events.signal.aborted || drag || !target.isConnected ||
        !atTop(node) || excluded(node) || disabledRegion(node)) return;
    const id = pointer ? contact.pointerId : contact.identifier;
    if (pointer) target.setPointerCapture(id);
    const listeners = new AbortController();
    const options = {signal:listeners.signal,capture:true};
    const checkRemoval = watchGesture(node,listeners.signal,cancel);
    // Read layout once per press, never for each move. A window resize
    // cancels this gesture through watchGesture.
    const scale = verticalScale(target, target.getBoundingClientRect());
    const height = elastic ? Math.max(1, target.clientHeight) : 0;
    drag = {id, pointer, node, listeners, checkRemoval, x:contact.clientX, y:contact.clientY,
      claimed:false, fired:false, scale, height};
    target.addEventListener("scroll",()=>{
      if (!atTop(node)) cancel();
    },options);
    doc.addEventListener("keydown",event => {
      if (event.key !== "Escape" || event.isComposing) return;
      if (drag.claimed) {
        event.preventDefault();
        event.stopPropagation();
      }
      cancel();
    },options);
  }
  // An upward start belongs to scrolling. A sideways exit can still
  // cancel after pickup. Publish progress only at the delivered position.
  function rejectMove(point) {
    if (auxiliaryPen(point)) return true;
    const dx = Math.abs(point.clientX - drag.x), dy = point.clientY - drag.y;
    if (!drag.claimed && Math.max(dx, Math.abs(dy)) < 6) return false;
    if (dx > 6 && dx > Math.abs(dy) || !drag.claimed && dy <= 0) return true;
    drag.claimed = true;
    return false;
  }
  function move(contact, event) {
    const active = drag;
    if (active.clearing) return;
    const ready = active.fired || enabled();
    if (drag!==active) return;
    if (!ready || !target.isConnected || !atTop(active.node) ||
        anyContactPoint(contact,rejectMove)) return cancel();
    if (!drag.claimed) return;
    if (event) {
      if (!event.cancelable) return cancel();
      event.preventDefault();
    }
    const distance = (contact.clientY - active.y) / active.scale;
    const fraction = Math.max(0, Math.min(1, distance / threshold));
    if (!elastic) return progress(fraction);
    progress(fraction, displacement(distance, active.height, threshold));
    // The native action starts while the finger is still down. Keep the
    // same contact through any retreat, even if loading finishes early.
    if (fraction === 1 && !active.fired) {
      if (!current(active)) {
        if (drag === active) cancel();
        return;
      }
      active.fired = true;
      refresh();
    }
  }
  // Both progress callbacks can scroll, replace or disable the content.
  // Even enabled() can synchronously cancel or unmount the controller.
  function current(active) {
    if (drag!==active) return false;
    const ready = enabled();
    if (!ready || drag!==active) return false;
    active.checkRemoval();
    return drag===active && target.isConnected && atTop(active.node) && !excluded(active.node);
  }
  function finish(contact) {
    // A release alone cannot claim a swipe that the browser already handled.
    const active = drag;
    if (active.ending) return;
    active.ending = true;
    try {
      active.checkRemoval();
      if (drag!==active || !active.claimed) return;
      move(contact);
      if (elastic || (contact.clientY - active.y) / active.scale < threshold || !current(active)) return;
      // Retain the original observer through the reset. A cancellation
      // from inside progress(0) must not publish a second reset.
      active.clearing = true;
      progress(0);
      if (!current(active)) return;
    } finally {
      if (drag===active) cancel();
    }
    refresh();
  }

  // Chromium can deliver Touch Events without exposing ontouchstart.
  // The pointer stream alone can be cancelled by native scrolling.
  const touchEvents = "ontouchstart" in win || (win.navigator.maxTouchPoints>0 && "TouchEvent" in win);
  const matches = e => drag?.pointer && drag.id === e.pointerId;
  listen(win, "pointerdown", e => {
    if (drag && !matches(e)) cancel();
  }, {capture: true});
  listen(target, "pointerdown", e => {
    if (e.pointerType === "touch" && touchEvents) return;
    if (e.isPrimary && e.button === 0 && !auxiliaryPen(e) && !e.defaultPrevented) begin(e.target, e, true);
  });
  listen(target, "pointermove", e => { if (matches(e)) move(e); });
  listen(target, "pointerup", e => { if (matches(e)) finish(e); });
  for (const type of ["pointercancel", "lostpointercapture"]) {
    listen(target, type, e => { if (matches(e)) cancel(); });
  }
  if (touchEvents) {
    // Unlike touch-action: none, this also preserves pinch zoom and normal
    // upward swipes on a scrollable region. Track contacts by identifier.
    const touch = e => drag && !drag.pointer &&
      Array.from(e.changedTouches).find(t => t.identifier === drag.id);
    listen(win, "touchstart", e => { if (e.touches.length > 1) cancel(); }, {capture: true, passive: true});
    listen(target, "touchstart", e => {
      if (!e.defaultPrevented && e.touches.length === 1) begin(e.target, e.touches[0], false);
    }, {passive: true});
    listen(target, "touchmove", e => {
      const contact = touch(e);
      if (contact) move(contact, e);
    }, {passive: false});
    listen(target, "touchend", e => {
      const contact = touch(e);
      if (contact) finish(contact);
    });
    listen(target, "touchcancel", cancel);
  }
  return {cancel, destroy() { events.abort(); cancel(); }};
}
