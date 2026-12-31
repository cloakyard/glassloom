import {bindContact, changedAttribute, coveredRelease, disabledRegion, sameBox, watchGesture, afterFormReset} from "./contact.mjs";
import {createSpring,dragSpeed,motionFrame} from "./spring.mjs";
import {editorDefaults} from "./editor-space.mjs";

// BEGIN shared slider defaults
const PROJECTION_MS = 99;
const MIN_SPEED = 100;
const MAX_TRAVEL = 48;
const LAST_WEIGHT = 0.2;
const LIFT_WINDOW_MS = 1;
const LAUNCH = 0.25;
const RETURN_LAUNCH = 0.9;
const COMMIT_MS = 450;
const MIN_EXCURSION = 0.01;
// END shared slider defaults

const compactPickup = 10;
const tabletPickup = 12, crossingLimit = 15, fastestPickup = 21;
const nextMoveMs = 25; // slider_control/pickup.rs NEXT_MOVE
// Resolve the limit once per grip. Rotation and split-window changes
// can alter the next gesture, but never one already in progress.
function pickup(win,threshold) {
  if (typeof threshold==="number") return threshold;
  const {tablet,shortHeight} = editorDefaults.breakpoints;
  return win.innerWidth>=tablet && win.innerHeight>shortHeight ? tabletPickup : compactPickup;
}

// A continuous range can opt into the SwiftUI slider's moving binding.
// Keep this independent of the cap's stretch and the display refresh rate.
function momentum(settings) {
  if (settings===false) return;
  if (settings!==true && (!settings || typeof settings!=="object" || Array.isArray(settings)))
    throw new TypeError("Expected slider momentum settings or a boolean");
  const {projection=PROJECTION_MS,minSpeed=MIN_SPEED,maxTravel=MAX_TRAVEL,
    velocityWindow=32,duration=COMMIT_MS,
    sampling="smoothed",lastWeight=LAST_WEIGHT,liftWindow=LIFT_WINDOW_MS,lateInput="precise",
    launch=sampling==="delivered" ? LAUNCH : 1,
    // Omit the period for the shared smooth response. Custom delivered
    // edit clocks retain their proportional period unless overridden.
    response=sampling!=="delivered" ? duration : duration===COMMIT_MS ? undefined : .8*duration} = settings;
  if (!["smoothed","delivered"].includes(sampling) || lastWeight>1 || launch>1 ||
      (lateInput!=="precise" && !(lateInput==="settle" && sampling==="delivered")) ||
      (response!==undefined && (!Number.isFinite(response) || response<0 || response>duration || (duration && !response))) ||
      ![projection,minSpeed,maxTravel,velocityWindow,duration,lastWeight,liftWindow,launch].every(n=>Number.isFinite(n) && n>=0))
    throw new RangeError("Invalid slider momentum");
  if (!duration || !velocityWindow || !maxTravel) return;
  const curve = createSpring({duration});
  return {projection,minSpeed,maxTravel,velocityWindow,duration,curve,
    flight:response===duration ? curve : createSpring({duration:response}),
    delivered:sampling==="delivered",settle:lateInput==="settle",lastWeight,liftWindow,launch};
}

// Account for travel already applied to the binding before limiting
// the remaining throw. A capped throw must never rewind a quick move.
function projectionDistance(speed,projection,covered,limit) {
  return Math.min(limit,Math.max(0,Math.abs(speed)*projection/1000-covered));
}

// A move and lift can arrive together after the entire flight expired.
// Recover the same landing directly, without painting a stale preview.
function settledValue(active,glide,value,released) {
  const {kinetic:k,low,high,reversed,length} = active;
  const gap = released-k.time;
  if (k.pending==null || !k.advance || !active.scrubbing || gap<0 || gap>glide.liftWindow ||
      value<=low || value>=high || !glide.projection || Math.abs(k.speed)<glide.minSpeed)
    return value;
  const distance = projectionDistance(k.speed,glide.projection,k.advance,glide.maxTravel);
  const direction = Math.sign(k.speed)*(reversed ? -1 : 1);
  return Math.max(low,Math.min(high,value+direction*distance*(high-low)/length));
}

// The native range retains labels, focus, keyboard and ordinary mouse handling.
// Finger and pen previews use its own range/step sanitization, including decimal steps.
export function mountTouchSlider(field, {inset = 8, gripRadius = inset, previewOnPress = false,
  thumbOnly = false, mouse = false, touchThreshold = 0, touchGripRadius = gripRadius,
  touchMomentum = false, onBegin, onEnd, onCancel, onReturn = onCancel, onOverrun, onSample, onLift, onRangeChange, onDirection} = {}) {
  if (field.tagName !== "INPUT" || field.type !== "range") throw new TypeError("Expected a range input");
  if (!Number.isFinite(inset) || inset < 0) throw new RangeError("Invalid thumb inset");
  if (![gripRadius,touchGripRadius].every(n=>Number.isFinite(n) && n>=0) ||
      (touchThreshold!=="auto" && touchThreshold!=="delivered" &&
        !(Number.isFinite(touchThreshold) && touchThreshold>=0)))
    throw new RangeError("Invalid slider grip or touch threshold");
  const glide = momentum(touchMomentum);
  const events = new AbortController(), {signal} = events;
  const original = field.style.touchAction, win = field.ownerDocument.defaultView;
  const reduced = glide && win.matchMedia("(prefers-reduced-motion: reduce)");
  const isVertical = mode => /^(vertical|sideways)-/.test(mode);
  let start, preview, track, finger, vertical, takingFocus = false;
  // Forget the throw for this grip, including a stationary hold. A
  // later preference change must not revive its sampled velocity.
  reduced?.addEventListener("change",()=>{
    if (reduced.matches && track) track.kinetic = null;
  },{signal});
  // A host can reuse a mounted range for another document or track,
  // even when that track happens to have the same numeric value.
  let owner = 0, blurs = 0;
  function syncAxis(style) {
    onDirection?.(style.direction);
    const next = isVertical(style.writingMode);
    if (vertical === next) return;
    vertical = next;
    field.style.touchAction = vertical ? "pan-x pinch-zoom" : "pan-y pinch-zoom";
  }
  const coordinate = event => vertical ? event.clientY : event.clientX;
  syncAxis(win.getComputedStyle(field));
  const notify = name => field.dispatchEvent(new win.Event(name, {bubbles:true}));
  function write(value) {
    const previous = field.value;
    const next = String(value);
    // Beyond the stops the rail still stretches, but the binding stays
    // put. Keep the first write (the browser marks the range dirty) and
    // let it sanitize every fractional or stepped request as usual.
    if (track?.edited && next===previous && previous===preview) return;
    field.value = next;
    preview = field.value;
    if (preview !== previous) {
      if (track) track.edited = true;
      notify("input");
    }
  }
  function measure(event) {
    const {min,max,step,form,valueAsNumber} = field;
    const low = min === "" ? 0 : Number(min);
    const high = max === "" ? 100 : Number(max);
    const style = win.getComputedStyle(field);
    const {direction,writingMode} = style;
    syncAxis(style);
    const box = field.getBoundingClientRect();
    const origin = vertical ? box.top : box.left;
    const length = vertical ? box.height : box.width;
    // Pointer travel is in viewport pixels. Resolve the thumb geometry
    // through a scaled ancestor once per grip, keeping fractional widths.
    let local = parseFloat(style.inlineSize);
    if (style.boxSizing==="content-box") local +=
      parseFloat(style.paddingInlineStart)+parseFloat(style.paddingInlineEnd)+
      parseFloat(style.borderInlineStartWidth)+parseFloat(style.borderInlineEndWidth);
    const scale = local>0 && Math.abs(length-local)>.001 ? length/local : 1;
    const pad = inset*scale, span = length - 2*pad;
    if (!(high > low) || span <= 0) return;
    const reversed = (direction === "rtl") !== (writingMode === "sideways-lr");
    const fraction = (valueAsNumber-low)/(high-low);
    const down = coordinate(event);
    const center = origin + pad + span*(reversed ? 1-fraction : fraction);
    const relative = finger && touchThreshold!==0 && step.toLowerCase()==="any";
    const grip = Math.abs(down-center) <= (relative ? touchGripRadius : gripRadius)*scale;
    // At a limit the outer half of the thumb is beyond the track. Counting
    // that overhang as travel shifts the entire return stroke by half a thumb.
    const overhang = (valueAsNumber === low || valueAsNumber === high) &&
      (down < origin+pad || down > origin+length-pad);
    const threshold = relative && grip ? Math.min(pickup(win,touchThreshold),span/2) : 0;
    return {min,max,step,form,low,high,direction,writingMode,box,origin,span,reversed,down,grip,
      length,fraction,scrubbing:false,threshold,inset:pad,scale,localSpan:span/scale,
      kinetic:glide && threshold && !reduced.matches ? {at:down,speed:0,rate:0,advance:0} : null,
      crossing:typeof touchThreshold==="string" && threshold>compactPickup ? 0 : null,
      offset:grip && !overhang ? down-center : 0};
  }
  function position(event,final=true,crossingPacket=false) {
    const {low,high,origin,span,reversed,grip,down,offset,inset} = track;
    const at = coordinate(event);
    if (track.threshold) {
      // A continuous finger drag starts at the binding, even on an
      // off-centre re-grip. Use the full rail for travel. The narrower
      // span still positions the visible thumb and determines stretch.
      const dx = at-down;
      // A rim grip can leave less room than the activation distance.
      // Reserve at least half of that space to reach the near limit,
      // without shortening the threshold on the return stroke.
      const direction = dx>0 ? 1 : -1;
      const room = direction>0 ? origin+track.length-down : down-origin;
      const distance = Math.abs(dx);
      // If the threshold crossing was inside the last packet, the first
      // delivered position was still pickup. Allow one more outward move
      // no larger than the hidden step. A jump, reversal, up or another
      // packet of intermediate contacts ends the allowance immediately.
      if (track.pickupStep) {
        const step = direction*track.pickupStep;
        track.pickupStep = 0;
        if (final && event.type==="pointermove" && distance<room/2 &&
            distance>track.threshold && distance-track.threshold<=step)
          track.threshold = Math.min(distance,span/2);
      }
      // Tablet pickup includes one outward sample after crossing 10 pt.
      // Require a preceding sample on that side for such a jump, so
      // a sparse drag directly to 12 pt retains the ordinary threshold.
      if (track.crossing!=null) {
        const previous = direction*track.crossing;
        // In delivered mode a fast return can cross both fixed limits
        // in short, consecutive moves. Keep following the grip while
        // each outward step fits inside the initial pickup distance.
        const close = touchThreshold==="delivered" && event.type==="pointermove" &&
          previous>0 && distance>=previous && distance-previous<=compactPickup;
        if (distance>=room/2) track.crossing = null;
        else if (previous>=compactPickup && distance>previous) {
          // A jump spanning twice the crossing is already free travel.
          // Never rewind an extended crossing or swallow the next jump.
          let limit = distance>=2*previous ? crossingLimit : fastestPickup;
          if (previous>crossingLimit) limit = previous;
          if (close && distance<2*previous) limit = distance;
          track.threshold = Math.min(distance,limit,span/2);
          if (crossingPacket && distance===track.threshold)
            track.pickupStep = direction*(distance-previous);
          track.crossing = null;
        } else if (distance<track.threshold) track.crossing = dx;
        else if ((previous>0 && distance<=crossingLimit) || close) {
          // Hold the value here. A fractional preview at the crossing
          // would move backwards when the next sample sets the origin.
          track.threshold = Math.min(distance,span/2);
          track.crossing = dx;
        } else track.crossing = null;
      }
      const threshold = Math.min(track.threshold,Math.max(0,room/2));
      // Once fully engaged, ease back through the original grip instead of
      // applying a second dead zone. The quadratic meets linear travel at
      // twice the pickup distance with the same value and slope.
      if (distance>=2*track.threshold) track.scrubbing = true;
      const travel = track.scrubbing && distance<2*threshold
        ? distance*distance/(4*threshold) : Math.max(0,distance-threshold);
      if (!travel) {
        if (final) track.overrun = 0;
        return start;
      }
      const sign = reversed ? -direction : direction;
      const remaining = (sign>0 ? 1-track.fraction : track.fraction)*track.length;
      // A field flush with the edge of the screen has no space outside
      // for continued travel. Close any remaining gap over the end cap.
      const edge = direction>0 ? origin+track.length-at : at-origin;
      const gap = Math.max(0,remaining-travel);
      const cap = Math.min(inset || threshold,room-threshold);
      const rest = edge<=0 ? 0 : edge<cap ? gap*edge/cap : gap;
      if (final) track.overrun = direction*Math.max(0,travel-remaining,-edge);
      if (!rest) return sign>0 ? high : low;
      return sign>0 ? high-rest/track.length*(high-low) : low+rest/track.length*(high-low);
    }
    // Preserve the exact value for a stationary thumb, even with step="any".
    const distance = at-offset-origin-inset;
    const clamped = Math.max(0,Math.min(span,distance));
    // Report physical pixels beyond the stop, even after the native
    // range stops emitting input. Keep the binding strictly in bounds.
    if (final && onOverrun) track.overrun = grip && at===down ? 0 : distance-clamped;
    if (grip && at === down) return start;
    const fraction = clamped/span;
    return low + (reversed ? 1-fraction : fraction)*(high-low);
  }
  function sampleSpeed(point,value) {
    const k = track.kinetic;
    if (!k) return;
    const at = coordinate(point), delta = at-k.at;
    if (glide.delivered) {
      // A stationary sample advances the input clock only. A bad clock,
      // even on lift, invalidates the previous throw. Start a new interval
      // from the next moving sample, just as the native tracker does.
      const time = point.timeStamp;
      const valid = time>0 && Number.isFinite(time);
      const reset = !valid || time<k.seen;
      k.seen = valid ? time : 0;
      if (reset) {
        k.at = at;
        k.time = k.pending = undefined;
        k.speed = k.rate = k.advance = 0;
        return;
      }
    }
    // A stationary up can arrive half a second after the last real
    // movement. SwiftUI retains the last moving velocity through that hold.
    if (!delta) return;
    const time = Math.max(k.time ?? 0,point.timeStamp);
    if (k.time!=null && glide.delivered) {
      // SwiftUI's observed projection weights the penultimate moving
      // interval more heavily than the deceleration just before lift.
      // Keep the actual rate, not a running average. A reversal or an
      // unresolvable interval must not throw in the old direction.
      const dt = time-k.time;
      const rate = dt>0 ? delta*1000/dt : 0;
      k.speed = k.rate*rate>0 ? k.rate+(rate-k.rate)*glide.lastWeight : rate;
      k.rate = rate;
      // Finger velocity determines the throw. Only subtract travel
      // already applied to the binding. During pickup, reversal and
      // near an end stop those distances can differ.
      const from = k.pending ?? field.valueAsNumber;
      k.advance = point.type==="pointermove"
        ? Math.abs(value-from)*track.length/(track.high-track.low) : 0;
    } else if (k.time!=null) {
      const speed = k.speed*delta<0 ? 0 : k.speed;
      k.speed = dragSpeed(speed,delta,time-k.time,glide.velocityWindow,true);
    }
    k.time = time;
    k.at = at;
  }
  function sampleFraction(point) {
    return (position(point,false)-track.low)/(track.high-track.low);
  }
  function ownsTrack(expected = track, value = preview) {
    if (!expected || signal.aborted || !field.isConnected || field.matches(":disabled") ||
        field.type !== "range" || field.value !== value || field.form !== expected.form ||
        field.min !== expected.min || field.max !== expected.max || field.step !== expected.step) return false;
    const style = win.getComputedStyle(field);
    if (style.direction !== expected.direction) {
      onDirection?.(style.direction);
      return false;
    }
    return style.writingMode === expected.writingMode &&
      sameBox(expected.box,field.getBoundingClientRect());
  }
  // Capture has ended by the time onEnd runs. A player can replace
  // the range or remount the same controls before change, rollback or
  // a keyboard step. Guard just this handoff, including the fallback
  // task for a key at a limit. An unchanged render keeps the edit.
  function watchRelease(form) {
    const events = new AbortController(), value = field.value;
    let reset, interrupted = false;
    const check = watchGesture(field,events.signal,()=>{ interrupted = true; });
    form?.addEventListener("reset",event=>{
      if (!reset || reset.defaultPrevented) reset = event;
    },{signal:events.signal,capture:true});
    return () => {
      check();
      events.abort();
      // A later listener can veto a reset to the same numeric value.
      return interrupted || field.value !== value || (!!reset && !reset.defaultPrevented);
    };
  }
  function replacedPreview() {
    // A host assignment to valueAsNumber doesn't send input. Keep
    // compatibility touch filtering and the glass thumb on that value.
    const changed = preview !== field.value;
    preview = field.value;
    if (changed && !signal.aborted && field.type === "range") onRangeChange?.();
  }
  function releaseTrack(released) {
    if (!track) return true;
    const before = owner;
    const coast = track.coast;
    if (coast) {
      coast.cancel();
      coast.events.abort();
    }
    track.form?.removeEventListener("reset",formReset);
    const replaced = onEnd || (!coast && onLift) ? watchRelease(track.form) : undefined;
    track = start = undefined;
    try {
      if (!coast) onLift?.(released);
      onEnd?.();
    } finally {
      if (replaced?.() && owner === before) {
        owner++;
        cancelContact();
        replacedPreview();
      }
    }
    return owner === before;
  }
  function commit(released) {
    const active = track, value = preview;
    const changed = value !== start;
    if (!releaseTrack(released)) return;
    if (changed && field.isConnected && field.form === active.form && field.type === "range" &&
        field.value === value && !field.matches(":disabled")) notify("change");
  }
  function coast(released) {
    const active = track, {kinetic,low,high,length,reversed} = active;
    if (!kinetic.speed || !active.scrubbing || reduced.matches) return false;
    // A stationary hold has a fresh up timestamp. A blocked event
    // queue can instead deliver that up after the entire release
    // would have elapsed. Never start a new throw from a stale lift.
    // A partially delayed lift has already spent part of its flight.
    // Keep the binding on the same input clock as the returning cap.
    const now = win.performance.now();
    const begin = Number.isFinite(released) && released>=0 ? Math.min(released,now) : now;
    if (now-begin>=glide.duration) return false;
    const from = field.valueAsNumber;
    if (from<=low || from>=high) return false;
    // Work in rail pixels. A slow release returns to the lift value.
    // Bound the initial velocity too, so a clamped throw cannot overshoot.
    const scale = (high-low)/length;
    const speed = kinetic.speed*(reversed ? -1 : 1);
    const room = (speed>0 ? high-from : from-low)/scale;
    const limit = Math.min(room,glide.maxTravel);
    const projected = Math.abs(speed)>=glide.minSpeed ? glide.projection : 0;
    // On a simultaneous move and lift SwiftUI projects from the
    // preceding position. Web has already shown the move. Subtract
    // that distance from the throw without rewinding the live edit.
    // The final move and up can have distinct sub-millisecond
    // timestamps (0.235 ms apart on iPhone, 0.070 ms on iPad).
    // Compare input times, independent of dispatch or frame rate.
    const gap = released-kinetic.time;
    const covered = glide.delivered && gap>=0 && gap<=glide.liftWindow ? kinetic.advance : 0;
    const distance = projectionDistance(speed,projected,covered,limit);
    const travel = Math.sign(speed)*distance;
    const bound = glide.delivered && projected ? distance : limit;
    // Keeping all the measured finger speed made the first 125 ms
    // run ahead of SwiftUI. Soften the launch without changing the
    // projected landing, the slow return or the commit deadline.
    const curve = projected ? glide.flight : glide.curve;
    const gain = projected ? glide.launch : glide.delivered ? RETURN_LAUNCH : 1;
    const initial = Math.abs(speed)*gain;
    const velocity = Math.sign(speed)*Math.min(initial,bound*curve.omega);
    if (!travel && Math.abs(velocity)/curve.omega<MIN_EXCURSION) return false;
    const target = Math.min(high,Math.max(low,from+travel*scale));
    const events = new AbortController();
    // The pointer capture has ended. Keep interruption handling only
    // for the remaining frames and release it with the edit.
    const check = watchGesture(field,events.signal,restore);
    const state = active.coast = {events,check};
    function advance(now) {
      if (track!==active) return;
      check();
      if (track!==active) return;
      if (!ownsTrack()) return restore();
      const elapsed = Math.max(0,now-begin);
      const done = !active.kinetic || reduced.matches || elapsed>=glide.duration;
      write(done ? target : from+scale*curve.sample(0,travel,velocity,elapsed).value);
      // An input listener can synchronously replace, reset or unmount us.
      if (track!==active) return;
      if (!done) state.cancel = motionFrame(win).request(advance);
      else {
        check();
        if (track===active) ownsTrack() ? commit() : restore();
      }
    }
    // A backdrop paint may already be queued. Sample the moving value
    // with the returning lens before that surface submits its frame.
    state.cancel = motionFrame(win).request(advance);
    onLift?.(released);
    return true;
  }
  function formReset(event) {
    if (event.defaultPrevented) return;
    // Reset can replace a preview with the same value without an input event.
    releaseTrack();
    cancelContact();
    // Native reset runs after dispatch. Keep any trailing native touch events
    // from restoring the old preview over the form's new value.
    afterFormReset(field,signal,event,() => { if (!track) preview = field.value; });
  }
  function restore() {
    if (start == null) return;
    const original = start;
    if (releaseTrack()) rollback(original);
  }
  function rollback(original) {
    const before = owner;
    if (field.type === "range" && field.value === preview && preview !== original) write(original);
    else preview = field.value;
    if (before === owner) onCancel?.();
  }
  // Native range controls can also move their thumb in response to the
  // Touch Events following pointerdown, even when pointerdown was cancelled.
  // Keep page panning enabled. While a real touch owns the range, publish
  // only the preview/commit above and discard the native duplicate.
  let touching = false, adjusting, release;
  function clearAdjustment() {
    if (!adjusting) return;
    win.clearTimeout(adjusting.timer);
    const replaced = adjusting.replaced?.();
    adjusting = undefined;
    return replaced;
  }
  function reset() {
    win.clearTimeout(release);
    clearAdjustment();
    touching = false;
  }
  field.addEventListener("touchstart", () => {
    win.clearTimeout(release);
    // An unavailable panel rejects pointerdown before a preview exists.
    // The range can still seek via Touch Events. Preserve the current
    // binding without cancelling the browser's scroll or pinch gesture.
    if (!track) preview = field.value;
    touching = true;
  },{signal,passive:true});
  for (const type of ["touchend","touchcancel"]) field.addEventListener(type,event => {
    if (!event.targetTouches.length) release = win.setTimeout(reset,0);
  },{signal,passive:true});
  for (const type of ["input","change"]) field.addEventListener(type,event => {
    if (!event.isTrusted || preview == null) return;
    if (adjusting) {
      // Keep the native range's keyboard result when a browser later sends
      // a compatibility event from the finger that's still on the screen.
      preview = field.value;
      if (type === "change") clearAdjustment();
      return;
    }
    if (!touching) return;
    event.stopImmediatePropagation();
    field.value = preview;
  },{signal,capture:true});
  // A plain range keeps the browser's native mouse drag. Disabling a
  // panel does not stop that drag. Let mouseup reach the native thumb
  // (otherwise it can follow hover), but discard edits after interruption.
  if (!mouse) field.addEventListener("mousedown",event=>{
    if (!event.isTrusted || event.button!==0 || event.defaultPrevented || touching) return;
    const guard = new AbortController();
    const options = {signal:AbortSignal.any([signal,guard.signal]),capture:true};
    const original = field.value, binding = owner;
    let value = original, last = original, stopped = false;
    function interrupt() {
      if (stopped) return;
      stopped = true;
      if (owner===binding && field.type==="range" && field.value===last && last!==original) {
        field.value = original;
        value = field.value;
        notify("input");
      }
    }
    const check = watchGesture(field,options.signal,interrupt);
    // The native thumb can commit before mouseup. Check the captured
    // lift before its default action, leaving ordinary drags native.
    win.addEventListener("pointerup",e=>{
      if (e.pointerType==="mouse" && e.button===0 && coveredRelease(field,e,field.getBoundingClientRect()))
        interrupt();
    },options);
    function sample() {
      // The host can replace the binding while the button is still down.
      value = field.value;
    }
    win.addEventListener("mousemove",sample,options);
    win.addEventListener("mouseup",e=>{
      if (e.button!==0) return;
      sample();
      // Firefox can seek once more in the default action of mouseup.
      win.setTimeout(()=>guard.abort(),0);
    },options);
    win.addEventListener("blur",()=>guard.abort(),{signal:options.signal});
    for (const type of ["pointerdown","pointercancel","pagehide"])
      win.addEventListener(type,()=>guard.abort(),options);
    for (const type of ["input","change"]) field.addEventListener(type,e=>{
      if (!e.isTrusted) return;
      check();
      if (!stopped && owner===binding) {
        last = field.value;
        if (type==="change") guard.abort();
        return;
      }
      e.stopImmediatePropagation();
      field.value = value;
    },options);
  },{signal});
  // onBegin can cancel before bindContact has installed the capture.
  function cancel() {
    cancelContact();
    restore();
  }
  // The thumb keeps an orthogonal drag immediately. A bare track
  // shares the same scroll delay as a switch or segmented picker.
  const retainPan = ({axis,afterHold,scroll}) => axis===(vertical ? "x" : "y") &&
    (track?.grip || (afterHold && scroll?.[axis]));
  const cancelContact = bindContact(field, {
    signal,coalesced:!!onSample || touchThreshold!==0,retainPan,onLayout:layout,
    begin(event,contact) {
      // On hybrid devices native pen dragging can stop at the down point.
      // Keep filtering compatibility events from a displaced finger until
      // it actually lifts, even if the new pointer has already finished.
      finger = event.pointerType === "touch";
      if (!finger && event.pointerType !== "pen" && !((touching || mouse) && event.pointerType === "mouse")) return false;
      if (!field.isConnected || field.type !== "range" || field.matches(":disabled")) return false;
      event.preventDefault();
      // A down that already expired must not steal focus, interrupt a
      // newer release or publish a seek on a track that was never held.
      if (finger && glide?.settle && touchThreshold!==0 && field.step.toLowerCase()==="any" &&
          !reduced.matches && win.performance.now()-event.timeStamp>=glide.duration) {
        if (!track) preview = field.value;
        return false;
      }
      // Catch the current presentation, never the old projected target.
      if (track?.coast) {
        track.coast.check();
        if (track) ownsTrack() ? commit() : restore();
        if (contact.aborted || signal.aborted || !field.isConnected || field.matches(":disabled")) return false;
      }
      const candidate = measure(event);
      if (!candidate) return false;
      // A direct touch on the bare rail can belong to a scrolling parent.
      // Suppress the native range's compatibility seek without taking focus,
      // lifting the lens or claiming a later move across the thumb.
      if (finger && thumbOnly && !candidate.grip) {
        preview = field.value;
        return false;
      }
      if (field.getRootNode().activeElement !== field) {
        // Focus can replace the selection or move the thumb before capture.
        const value = field.value;
        // An editor can pair the range with a text draft. Let its blur
        // handler distinguish this grip from ordinary keyboard navigation
        // before onBegin runs, even when relatedTarget is null.
        takingFocus = true;
        try { field.focus({preventScroll:true,focusVisible:false}); }
        finally { takingFocus = false; }
        if (contact.aborted || field.getRootNode().activeElement !== field || !ownsTrack(candidate,value)) {
          preview = field.value;
          return false;
        }
      }
      owner++;
      track = candidate;
      track.form?.addEventListener("reset",formReset);
      clearAdjustment();
      start = preview = field.value;
      onBegin?.(event.pointerType,event.timeStamp);
      // Give a media scrubber a reversible down preview. A second contact,
      // scroll or interruption still owns the rollback until pointerup.
      if (previewOnPress && track && !track.grip && ownsTrack()) write(position(event));
      if (!track) return false;
      // A track tap sets the initial position. Only travel after this
      // preview can stretch the thumb. Use the original input clock.
      onSample?.(event.timeStamp,track.localSpan);
    },
    move({axis},event,history) {
      if (!ownsTrack() || (event.type==="pointerup" && coveredRelease(field,event,track.box))) return cancel();
      // A tap can deliver its first preview on release. Process it while
      // the contact still observes interruptions, just like a drag.
      if (finger && !axis && (event.type !== "pointerup" || track.grip)) return;
      if (finger && axis && axis !== (vertical ? "y" : "x")) return;
      const active = track;
      const k = active.kinetic;
      const late = k && glide.settle && !reduced.matches &&
        win.performance.now()-event.timeStamp>=glide.duration;
      // A single packet may include both pickup and reversal. Integrate
      // each intermediate contact in order without exposing a transient
      // value. Stepped ranges keep the browser's own quantization.
      const path = history && active.step.toLowerCase()==="any";
      const crossingPacket = path && touchThreshold==="delivered" &&
        active.crossing!=null && Math.abs(active.crossing)<compactPickup;
      // A delivered crossing can absorb just one close, independent
      // outward move. A reversal, jump, held contact, packet or lift
      // ends the allowance. Keep exact duplicate samples harmless.
      if (touchThreshold==="delivered" && Math.abs(active.crossing)>=compactPickup) {
        const next = path ? history[0] : event;
        const crossing = active.crossing;
        const step = (coordinate(next)-active.down-crossing)*Math.sign(crossing);
        const gap = next.timeStamp-active.crossedAt;
        if (step || gap || event.type==="pointerup") {
          const room = crossing>0 ? active.origin+active.length-active.down : active.down-active.origin;
          const extend = !path && event.type==="pointermove" && step>0 && step<=compactPickup &&
            gap>=0 && gap<=nextMoveMs && Math.abs(crossing)+step<room/2;
          active.threshold = Math.min(Math.abs(crossing)+(extend ? step : 0),active.span/2);
          active.crossing = null;
        }
      }
      if (path) for (const point of history) {
        if (k && !glide.delivered) sampleSpeed(point);
        const fraction = sampleFraction(point);
        if (!late) onSample?.(point.timeStamp,active.localSpan,fraction);
        if (track!==active) return;
      }
      const value = position(event,true,crossingPacket);
      if (touchThreshold==="delivered" && Math.abs(active.crossing)>=compactPickup)
        active.crossedAt = event.timeStamp;
      if (k) sampleSpeed(event,value);
      if (late) {
        if (event.type==="pointermove") {
          // The next interval starts here even though the native field
          // still shows the last live sample. Zero is a valid position.
          k.pending = Number(value);
        } else {
          // Still inside bindContact's interruption guards. A synchronous
          // input handler can revoke this release before change is sent.
          write(value===start ? start : settledValue(active,glide,value,event.timeStamp));
        }
        return;
      }
      if (k?.pending!=null) k.pending = undefined;
      const previous = preview;
      write(value);
      if (track===active && (previous!==preview || path))
        onSample?.(event.timeStamp,active.localSpan);
      // The final coordinate may already be back inside the rail. Release
      // tension from there, in the same local pixels as the thumb.
      if (finger && axis && track===active) onOverrun?.(active.overrun/active.scale);
    },
    end(contact,event) {
      const {axis} = contact;
      // A held grip that never sought still gets its normal lift spring.
      // An explicit down preview must instead roll back on a cross drag.
      if (finger && retainPan(contact) && !track.edited && ownsTrack()) {
        releaseTrack(event.timeStamp);
        return false;
      }
      if ((finger && axis && axis !== (vertical ? "y" : "x")) || !ownsTrack()) {
        restore();
        return false;
      }
      // Returning to the original value still rolls back associated edits.
      // It is a real lift, so let a raised thumb follow its release curve.
      if (track.edited && field.value === start) {
        if (releaseTrack(event.timeStamp)) {
          preview = field.value;
          onReturn?.();
        }
        return false;
      }
      if (!track.kinetic || !coast(event.timeStamp)) commit(event.timeStamp);
      return false;
    },
    cancel:restore,
  });
  // Don't wait for another pointer sample. A busy layout can shrink a
  // held track and grow it back before release. A writing-mode change
  // can also swap the physical axes without changing the logical size.
  function layout() {
    if (signal.aborted) return;
    syncAxis(win.getComputedStyle(field));
    if (track && !ownsTrack()) cancel();
  }
  const size = new win.ResizeObserver(layout);
  size.observe(field);
  const rangeKeys = ["min","max","step","type","value"];
  const attributes = new win.MutationObserver(records=>{
    if (!records.some(changedAttribute)) return;
    layout();
    // Updating limits, step or a pristine default can move the native
    // thumb without sending input. Read the browser's sanitized value.
    if (!signal.aborted && field.type==="range" && onRangeChange &&
        records.some(r=>rangeKeys.includes(r.attributeName))) onRangeChange();
  });
  attributes.observe(field, {attributeOldValue:true, attributeFilter:[
    "class","style","dir","form","disabled",...rangeKeys,
  ]});
  win.addEventListener("resize",layout,{signal});
  signal.addEventListener("abort",() => {
    size.disconnect();
    attributes.disconnect();
  },{once:true});
  field.addEventListener("keydown",event => {
    if (track?.coast && event.key==="Escape" && !event.isComposing) {
      event.preventDefault();
      event.stopPropagation();
      return restore();
    }
    if (!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown","PageUp","PageDown","Home","End"].includes(event.key)) return;
    if (disabledRegion(field)) return event.preventDefault();
    if (!track) onDirection?.(win.getComputedStyle(field).direction);
    if ((start == null && !touching) || event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) return;
    track?.coast?.check();
    // A tray can move without resizing the field. Validate the pointer's
    // preview before the browser uses it as the base for a keyboard step.
    if (track && !ownsTrack()) {
      cancel();
      if (signal.aborted || field.getRootNode().activeElement !== field) return event.preventDefault();
    }
    // Native range commands operate on the live preview. End ownership
    // without rolling back or synthesizing a second input/change pair.
    const original = start, focus = blurs;
    const confirm = start != null && preview !== start && field.value === preview;
    if (!releaseTrack(event.timeStamp)) return event.preventDefault();
    cancel();
    // onEnd may focus another editor and even return focus synchronously.
    // The drag is already detached during that callback, so blur could
    // neither roll it back nor stop the key from seeking the old range.
    if (blurs !== focus) {
      event.preventDefault();
      if (original != null) rollback(original);
      return;
    }
    // A key at a limit may leave the thumb in place. If the browser
    // didn't emit change for this key, commit the touch preview once.
    clearAdjustment();
    adjusting = {event,replaced:confirm ? watchRelease(field.form) : undefined};
    adjusting.timer = win.setTimeout(() => {
      const {blurred} = adjusting;
      if (clearAdjustment()) replacedPreview();
      else if (blurred && original != null) rollback(original);
      else if (confirm && !signal.aborted && field.value === preview) notify("change");
    },0);
  },{signal});
  field.addEventListener("blur",()=>{
    blurs++;
    cancel();
    // A later keydown listener can also redirect focus before the
    // browser takes its step. Removal can blur the field before the
    // DOM changes, so check for replacement before rolling back.
    if (adjusting?.event.eventPhase) {
      adjusting.event.preventDefault();
      adjusting.blurred = true;
    }
  },{signal});
  function setValue(value) {
    if (signal.aborted) return;
    if (!Number.isFinite(value)) throw new TypeError("Expected a finite slider value");
    // An external commit revokes the gesture even if the displayed preview
    // already equals the new value. Never emit a rollback to the old owner.
    owner++;
    if (!releaseTrack()) return;
    cancel();
    clearAdjustment();
    field.valueAsNumber = value;
    preview = field.value;
  }
  return {cancel,setValue,get takingFocus() { return takingFocus; },destroy() {
    if (signal.aborted) return;
    owner++;
    // Destroying the slider inside change drops its native event filter.
    // Chromium can emit that same change again on blur during removal,
    // or on touchend. Keep only this value guarded for the current task.
    if (touching) {
      const value = field.value;
      function duplicate(event) {
        if (event.isTrusted && field.value===value) event.stopImmediatePropagation();
      }
      field.addEventListener("change",duplicate,true);
      win.setTimeout(()=>field.removeEventListener("change",duplicate,true),0);
    }
    reset();
    events.abort();
    restore();
    field.style.touchAction = original;
  }};
}
