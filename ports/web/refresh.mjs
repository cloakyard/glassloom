import {anyContactPoint, auxiliaryPen, watchGesture} from "./contact.mjs";

// Share one gesture state between pointer capture and cancellable touch input.
// Leave native scrolling alone until a downward pull starts at the top edge.
export function mountRefreshable(target, {refresh, progress, threshold = 64, enabled = () => true}) {
  if (!Number.isFinite(threshold) || threshold <= 0) throw new RangeError("Invalid pull threshold");
  const events = new AbortController();
  const doc = target.ownerDocument, win = doc.defaultView;
  const listen = (node, type, fn, options) =>
    node.addEventListener(type, fn, {signal: events.signal, ...options});
  let drag = null;

  function cancel() {
    if (!drag) return;
    const {pointer, id, listeners} = drag;
    drag = null;
    listeners.abort();
    if (pointer && target.hasPointerCapture(id)) target.releasePointerCapture(id);
    progress(0);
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
    if (!enabled() || !atTop(node) ||
        node.closest("button,a,input,textarea,select,[contenteditable],[role=slider],[data-no-pull]")) return;
    const id = pointer ? contact.pointerId : contact.identifier;
    if (pointer) target.setPointerCapture(id);
    const listeners = new AbortController();
    const options = {signal:listeners.signal,capture:true};
    const checkRemoval = watchGesture(node,listeners.signal,cancel);
    drag = {id, pointer, node, listeners, checkRemoval, x:contact.clientX, y:contact.clientY, claimed:false};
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
    if (!enabled() || !target.isConnected || !atTop(drag.node) ||
        anyContactPoint(contact,rejectMove)) return cancel();
    if (!drag.claimed) return;
    if (event) {
      if (!event.cancelable) return cancel();
      event.preventDefault();
    }
    progress(Math.max(0, Math.min(1, (contact.clientY - drag.y) / threshold)));
  }
  function finish(contact) {
    // A release alone cannot claim a swipe that the browser already handled.
    drag.checkRemoval();
    if (!drag?.claimed) return cancel();
    move(contact);
    // progress() can synchronously replace the content or cancel the drag.
    drag?.checkRemoval();
    const armed = drag && contact.clientY - drag.y >= threshold;
    cancel();
    if (armed) refresh();
  }

  const touchEvents = "ontouchstart" in win;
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
