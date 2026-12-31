import {createSpring, motionClock} from "./spring.mjs";
import {editorDefaults} from "./editor-space.mjs";
import {verticalScale} from "./editing-viewport.mjs";
import {anyContactPoint, auxiliaryPen, disabledRegion, watchGesture} from "./contact.mjs";

// BEGIN shared refresh defaults
const PICKUP = 10;
const TABLET_PICKUP = 15;
const PICKUP_CEILING = 24;
const TRIGGER_TRAVEL = 86.5;
const DIRECT_TRAVEL = 60;
const RESISTANCE = 0.55;
const RETURN_MS = 575;
const RETURN_RATE = 10.65;
const REST = 0.25;
// END shared refresh defaults

// The scroll view follows the first 60 pt of recognized travel directly.
// Resistance beyond that depends on the pane height. Use local CSS units.
const returnSpring = createSpring({duration:RETURN_MS});
function displacement(pull, height) {
  if (pull <= DIRECT_TRAVEL) return pull;
  const extra = (pull - DIRECT_TRAVEL) * RESISTANCE;
  return DIRECT_TRAVEL + extra / (1 + extra / height);
}

// Match refresh/motion.rs. Blend out the loading inset around twice
// the direct travel without moving backward as the finger moves down.
function loadingTravel(pull, trigger) {
  if (trigger === undefined || trigger < DIRECT_TRAVEL) return pull;
  const after = pull - trigger;
  const span = 2 * (2 * DIRECT_TRAVEL - trigger);
  if (after <= 0 || after >= span) return pull;
  const remaining = 1 - after / span;
  return pull + 3 * after * remaining * remaining;
}

// Share one gesture state between pointer capture and cancellable touch input.
// Leave native scrolling alone until a downward pull starts at the top edge.
export function mountRefreshable(target, {refresh, progress, response = "release",
    threshold, pickup, animateReturn = true, enabled = () => true}) {
  const elastic = response === "elastic";
  if (!elastic && response !== "release") throw new RangeError("Unknown refresh response");
  if (threshold !== undefined && (!Number.isFinite(threshold) || threshold <= 0))
    throw new RangeError("Invalid pull threshold");
  if (pickup !== undefined && (!Number.isFinite(pickup) || pickup < 0))
    throw new RangeError("Invalid pull pickup");
  const events = new AbortController();
  const doc = target.ownerDocument, win = doc.defaultView;
  const listen = (node, type, fn, options) =>
    node.addEventListener(type, fn, {signal: events.signal, ...options});
  const reduced = elastic && animateReturn && win.matchMedia("(prefers-reduced-motion: reduce)");
  const clock = elastic && motionClock(win);
  let drag = null, returning;
  const excluded = node => node.closest("button,a,input,textarea,select,[contenteditable],[role=slider],[data-no-pull]");

  const reset = () => elastic ? progress(0, 0) : progress(0);
  function stopReturn() {
    if (!returning) return 0;
    const {frame, distance} = returning;
    returning = undefined;
    win.cancelAnimationFrame(frame);
    return distance;
  }
  function settle(active) {
    const from = active.distance;
    if (!from || !reduced || reduced.matches || !target.isConnected) return reset();
    // Preserve the last stroke's speed, including a hold before lift.
    // Clamp the launch velocity so the content never jumps outward,
    // crosses rest or overshoots when callbacks arrive in a burst.
    const speed = active.elapsed > 0 ? 1000 * active.stroke / active.elapsed : 0;
    const velocity = Math.max(-returnSpring.omega * from, Math.min(0, speed - RETURN_RATE * from));
    const run = returning = {distance:from};
    function step(now) {
      if (returning !== run) return;
      if (run.start === undefined) {
        run.start = now;
        run.frame = win.requestAnimationFrame(step);
        return;
      }
      const {value} = returnSpring.sample(from, 0, velocity, Math.max(0, now - run.start));
      if (value < REST || reduced.matches || !target.isConnected) {
        returning = undefined;
        return reset();
      }
      run.distance = value;
      run.frame = win.requestAnimationFrame(step);
      progress(0, value);
    }
    run.frame = win.requestAnimationFrame(step);
    progress(0, from);
  }
  function cancel() {
    if (stopReturn()) return reset();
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
    // Wider touch layouts showed a longer pickup before native scrolling.
    // Use the existing layout breakpoint and leave an explicit override
    // for split panes. Pointer input keeps the compact distance.
    const spacious = elastic && !pointer && Math.min(win.innerWidth, win.innerHeight) >= editorDefaults.breakpoints.tablet;
    const deadZone = pickup ?? (spacious ? TABLET_PICKUP : PICKUP);
    const limit = threshold ?? (elastic ? deadZone + TRIGGER_TRAVEL : 64);
    // Re-grip in the same resistance curve. Adding raw offsets would
    // let repeated short lifts stack up beyond its height limit.
    const held = stopReturn();
    const extra = Math.min(held - DIRECT_TRAVEL, height - .01);
    const carry = held <= DIRECT_TRAVEL ? held : DIRECT_TRAVEL + extra / (RESISTANCE * (1 - extra / height));
    if (elastic) clock.reset();
    drag = {id, pointer, node, listeners, checkRemoval, x:contact.clientX, y:contact.clientY,
      claimed:false, trigger:undefined, scale, height, limit, pickup:Math.min(deadZone, limit / 2),
      measuring:spacious && pickup === undefined && threshold === undefined,
      carry, distance:held, elapsed:0, stroke:0};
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
  function move(contact, event = contact) {
    const active = drag;
    if (active.clearing) return;
    const ready = active.trigger !== undefined || enabled();
    if (drag!==active) return;
    if (!ready || !target.isConnected || !atTop(active.node) ||
        anyContactPoint(contact,rejectMove)) return cancel();
    if (!drag.claimed) return;
    if (event.type === "touchmove") {
      if (!event.cancelable) return cancel();
      event.preventDefault();
    }
    const distance = (contact.clientY - active.y) / active.scale;
    // On the tablet the scroll pan begins at zero on the first sample
    // after crossing the recognition distance. Faster strokes can cross
    // more ground there. If events coalesce past that band, keep the
    // nominal pickup instead of consuming the whole first movement.
    if (active.measuring && distance >= PICKUP) {
      if (distance > PICKUP_CEILING) active.measuring = false;
      else if (active.crossed) {
        active.measuring = false;
        active.pickup = distance;
        active.limit = distance + TRIGGER_TRAVEL;
      } else {
        active.crossed = true;
        active.pickup = distance;
      }
    }
    const fraction = Math.max(0, Math.min(1, distance / active.limit));
    if (!elastic) return progress(fraction);
    // Start a new stroke at a reversal. Repeated coordinates on a hold or
    // touchend must not erase the measured speed. An interrupted return
    // carries only visual displacement, never credit toward another load.
    const travel = Math.max(0, distance - active.pickup);
    const delta = travel - active.last;
    if (active.last === undefined || delta !== 0) {
      // A busy frame can deliver a whole stroke in one task. Measure
      // launch speed on the input clock, including the final lift.
      const time = clock.input(event.timeStamp);
      if (active.last === undefined || delta * active.stroke < 0) {
        active.origin = travel;
        active.start = time;
      }
      active.last = travel;
      active.stroke = travel - active.origin;
      active.elapsed = time - active.start;
    }
    const pull = active.carry + travel;
    active.distance = Math.min(pull, displacement(loadingTravel(pull, active.trigger), active.height));
    progress(fraction, active.distance);
    // The native action starts while the finger is still down. Keep the
    // same contact through any retreat, even if loading finishes early.
    if (fraction === 1 && active.trigger === undefined) {
      if (!current(active)) {
        if (drag === active) cancel();
        return;
      }
      active.trigger = pull;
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
  function finish(contact, event) {
    // A release alone cannot claim a swipe that the browser already handled.
    const active = drag;
    if (active.ending) return;
    active.ending = true;
    try {
      active.checkRemoval();
      if (drag!==active || !active.claimed) return;
      move(contact, event);
      if (elastic) {
        if (drag === active && active.distance && !events.signal.aborted) {
          active.clearing = true;
          cancel();
          settle(active);
        }
        return;
      }
      if ((contact.clientY - active.y) / active.scale < active.limit || !current(active)) return;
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
      if (contact) finish(contact, e);
    });
    listen(target, "touchcancel", cancel);
  }
  if (reduced) {
    const interrupt = () => { if (returning) cancel(); };
    listen(reduced, "change", interrupt);
    for (const name of ["blur","pagehide","resize"]) listen(win, name, interrupt);
    for (const name of ["visibilitychange","freeze"]) listen(doc, name, interrupt);
  }
  return {cancel, destroy() { events.abort(); cancel(); }};
}
