import {bindActivation,bindContact,controlFocus,disabledRegion,exposedAt,preventReturnRepeat,sameBox,watchChoices} from "./contact.mjs";
import {menuTiming,sampleTiming,watchMenuAnchor} from "./menu-motion.mjs";

// A held SwiftUI row on 27.3 opens and closes with the same critically
// damped return. Share the sampled curve across the entire list.
const defaults = {duration:500,bounce:0};
const standard = menuTiming(defaults);
// After a hold, the first moving native frame trails the Web animation
// by about 33 ms. Ease in over four 60 Hz frames without delaying input.
const heldRamp = 1000/15;
const heldReturn = sampleTiming(defaults,heldRamp);
const pickupReturn = sampleTiming(defaults,1000/30);
const omega = 2000*Math.PI/defaults.duration;
// At k = 4 the split return meets the ordinary spring at 4ω/3.
// Keep quarter steps so rounding cannot skip a whole frame of carry.
const maxRate = Math.ceil(4*omega/3);
const launches = [standard];
function launch(rate) {
  const slot = Math.min(maxRate*4,Math.max(0,Math.round(rate*4)));
  return launches[slot] ??= sampleTiming(defaults,0,slot/4);
}

// A short tray can still be moving when the finger passes its stop.
// For a critical spring, velocity vanishes at t = v / (ω (v − ω Δ)).
// Split at that peak, then reuse the ordinary return from rest. This
// avoids dividing by a near-zero remaining distance and clipping the rim.
function excursion(from,to,velocity,width) {
  const gap = to-from;
  const k = velocity/(velocity-omega*gap);
  if (!(k>0 && k<4)) return;
  const peak = to+(velocity/omega-gap)*Math.exp(-k);
  const extra = Math.min(width*.05,18);
  const limit = Math.min(width,Math.max(Math.abs(from),Math.abs(to))+extra);
  const x = Math.min(limit,Math.max(-limit,peak));
  if (Math.abs(x-from)<.5 || Math.abs(x-to)<.5) return;
  const ms = 1000*k/omega;
  // Sample the same critical spring up to the apex. A cubic with a
  // capped slope slowed down abruptly when a pull just crossed the stop.
  // Normalize by the peak so a constrained edge still lands at rest.
  const span = k+Math.expm1(-k);
  const stops = Array.from({length:21},(_,i)=>{
    const t = k*i/20;
    return +((t+(1-k+t)*Math.expm1(-t))/span).toFixed(4);
  });
  return {x,ms,easing:"linear("+stops.join(",")+")"};
}
// In the 27.3 phone and tablet traces a 60 pt drag moves the row 35 pt,
// the reverse 56 pt drag moves it 31 pt and a 24 pt pull stays at rest.
const touchPickup = 25;
const widePickupMs = 150;
// SwiftUI List on 27.3 arms a 360 pt row at 189 pt of visible travel.
// The same edge starts resisting the drag. Explicit cutoffs and mouse
// or pen input keep the original one-to-one displacement.
const touchTrigger = .525;
// On both simulators excess travel follows a power curve, from
// 3.5 pt (2.4 pt stretch) to 64.5 pt (18.5 pt). Preserve a caught
// edge one for one while pulling it back into range.
function stretch(extra, held) {
  if (extra<=held) return extra;
  return Math.min(extra,Math.pow(extra-held+Math.pow(held,1/.7),.7));
}

function distanceAt(travel,limit,width,held=0,elastic=true) {
  if (elastic && travel>limit)
    return Math.min(width,limit+stretch(travel-limit,Math.max(0,held-limit)));
  return Math.min(travel,Math.max(limit,held));
}

// For a full swipe, the free stroke extends to the trigger, beyond the
// ordinary open stop. Carry velocity through that stop. Once the drag
// stretches, attenuate speed by the same exponent as the displacement.
// A committed row continues out briefly before reversing. Bound that
// extra launch by both the measured speed and the spring's return speed,
// so a stationary release never creates an outward impulse.
function fullVelocity(velocity,overpull,from,committed) {
  const carry = velocity*Math.pow(1+overpull,-.3);
  if (!committed || velocity*from<=0) return carry;
  const extra = Math.min(Math.abs(velocity),omega*Math.abs(from)/5);
  return carry+Math.sign(from)*extra;
}

// Action zero is the outside action on either edge. An opened row can
// slide shut without arming an action on the opposite edge.
export function mountSwipeActions(root, {button, leading = [], trailing = [], activate,
  actionWidth, fullThreshold, onReveal = () => {}, spring} = {}) {
  let leadingWidth = actionWidth === undefined ? 88 : actionWidth?.leading ?? actionWidth;
  let trailingWidth = actionWidth === undefined ? 88 : actionWidth?.trailing ?? actionWidth;
  if (!(leadingWidth > 0 && Number.isFinite(leadingWidth) &&
        trailingWidth > 0 && Number.isFinite(trailingWidth) &&
        (fullThreshold === undefined || (fullThreshold > 0 && fullThreshold <= 1)))) {
    throw new RangeError("Invalid swipe dimensions");
  }
  const events = new AbortController();
  const {signal} = events;
  const focusSource = controlFocus(button,signal);
  const win = root.ownerDocument.defaultView;
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  const timing = spring ? menuTiming({...defaults,...spring}) : standard;
  const area = document.createElement("div");
  area.className = "gl-swipe-actions";
  root.append(area);
  const original = button.getAttribute("aria-expanded");
  let drag, flight, opened = 0, offset = 0, armed = false, rtl = false;
  let trayLength, slotWidth, trayState, preview, previewRun, primary, guardTray;
  const isLeading = sign => (sign > 0) !== rtl;
  const actions = sign => isLeading(sign) ? leading : trailing;
  // Leave room for enlarged action labels and their painted insets. Sample
  // the root font at pickup, reveal or resize, never in a moving frame.
  function measureSlots() {
    if (actionWidth !== undefined) return;
    const rem = parseFloat(win.getComputedStyle(root.ownerDocument.documentElement).fontSize) || 16;
    leadingWidth = trailingWidth = Math.max(88, 3.75 * rem);
  }
  const span = (sign,width = root.clientWidth) => Math.min(width * .8,
    isLeading(sign) ? leading.length * leadingWidth : trailing.length * trailingWidth);
  const threshold = (size,width,touch) =>
    Math.max(size,width*(fullThreshold ?? (touch ? touchTrigger : .65)));
  const mirrored = () => getComputedStyle(root).direction === "rtl";
  const available = () => !signal.aborted && root.isConnected && root.contains(button) &&
    !button.matches(":disabled") && !disabledRegion(button,true);
  function perform(action,release,choices,index,pointerType) {
    const run = action.run;
    settle(0,release);
    if (!available()) return;
    button.focus({preventScroll:true,focusVisible:!pointerType});
    // Focus handlers can refresh a list before the command runs.
    if (!available() || button.getRootNode().activeElement !== button) return;
    if (pointerType) focusSource(pointerType);
    if (choices[index]===action && action.run===run) action.run();
  }
  function draw(x, {from = 0, edge = 0, elastic = false, touch = false, width = root.clientWidth,
                    intent,committed = false} = {}) {
    const sign = Math.sign(x);
    // A pull through the closed stop can stretch the face but must
    // never reveal or arm actions on the opposite edge.
    const pastRest = edge*x<0;
    const choices = actions(sign), size = pastRest ? 0 : span(sign,width);
    const full = !opened && choices[0]?.fullSwipe;
    const travel = Math.abs(x), held = Math.max(0,sign*from);
    const trigger = full && size ? threshold(size,width,touch) : 0;
    const limit = trigger ? (touch && fullThreshold===undefined ? trigger : width) : size;
    const distance = distanceAt(travel,limit,width,held,elastic);
    const length = size ? distance : 0;
    const next = sign * (pastRest ? distance : length);
    if (next!==offset || trayLength==null) button.style.transform = "translateX(" + next + "px)";
    offset = next;
    armed = !!trigger && (committed || (intent ?? x)*sign>=trigger);
    if (length!==trayLength) {
      trayLength = length;
      area.style.width = length + "px";
    }
    // Resizing an exposed row must not destroy a focused action button.
    // Keep the steady-state drag off the DOM attribute path. The
    // data-state string changes only when buttons or eligibility change.
    const state = length ? (sign>0 ? 1 : 2) | (rtl ? 4 : 0) | (armed ? 8 : 0) | (opened ? 16 : 0) : 0;
    if (length) {
      const slot = armed ? "100%" : size / choices.length;
      if (slot!==slotWidth) {
        slotWidth = slot;
        area.style.setProperty("--gl-action-width",armed ? slot : slot+"px");
      }
    }
    if (state===trayState) return;
    trayState = state;
    preview = armed ? choices[0] : undefined;
    previewRun = preview?.run;
    primary = undefined;
    area.dataset.state = length ? [sign,rtl,armed,!!opened].join("/") : "";
    area.replaceChildren();
    area.hidden = !length;
    area.inert = !length || !opened;
    if (!length) return;
    area.style.left = sign > 0 ? "0" : "auto";
    area.style.right = sign > 0 ? "auto" : "0";
    area.style.flexDirection = sign > 0 ? "row" : "row-reverse";
    area.dataset.edge = sign > 0 ? "left" : "right";
    for (const [index,action] of (armed ? choices.slice(0,1) : choices).entries()) {
      const item = document.createElement("button");
      item.type = "button";
      item.dir = "auto";
      item.textContent = typeof action.label === "function" ? action.label() : action.label;
      item.style.setProperty("--gl-action-color",action.color);
      // Keep the full hit slots. On overpull the buttons share the extra
      // space instead of exposing a rectangular patch beside a rounded face.
      item.style.flex = "1 0 var(--gl-action-width)";
      // A key on the row and a click on a button must target the same
      // command that was shown, even after the host recycles its data.
      const run = action.run;
      item.onclick = event => {
        if (!opened || area.children[index]!==item || !available() || mirrored()!==rtl) return;
        if (choices[index]!==action || action.run!==run) return close();
        if (disabledRegion(item) || item.matches(":disabled") || !item.getClientRects().length ||
            win.getComputedStyle(item).visibility!=="visible") return;
        // Keyboard activation has no click count, including the direct
        // primary() call from the focused row.
        perform(action,undefined,choices,index,event?.detail ? event.pointerType || "mouse" : undefined);
      };
      if (!index) primary = item.onclick;
      area.append(item);
    }
  }
  function stop() {
    if (!flight) return;
    const {face,tray} = flight;
    flight = undefined;
    reduced.removeEventListener("change",land);
    face.onfinish = face.oncancel = tray.oncancel = null;
    face.cancel();
    tray.cancel();
  }
  function land() {
    stop();
    draw(opened*span(opened));
  }
  function slide(to,{from,held,rest=0,velocity,blend,pickup=0,width,committed,full,edge = Math.sign(from)}) {
    if (!timing.duration || reduced.matches || !button.animate) return draw(to);
    let curve = held && !spring ? heldReturn : timing, turn, rate = 0;
    if (pickup===1) curve = pickupReturn;
    else if (velocity) {
      const gap = to-from;
      let v = velocity;
      if (!full) {
        const toward = Math.sign(gap);
        const speed = toward*Math.min(12*Math.abs(gap),Math.max(0,toward*velocity-1.7*Math.abs(gap)));
        // Fade from free travel to edge resistance across the stop.
        const free = Math.min(1,Math.max(0,.5+3*omega*gap/velocity));
        const carry = velocity*(.5+.73*free);
        v = speed+(carry-speed)*blend;
      }
      v *= (1-rest)*(1-pickup);
      if (v) turn = excursion(from,to,v,width);
      if (!turn && gap) rate = v/gap;
    }
    // Ease from the moving spring to the held return. A hard switch at
    // 100 ms kept the same launch point but could skip 27 pt by frame five.
    if (!turn && (rest || (pickup>0 && pickup<1))) {
      const ramp = (rest+pickup*(1-rest)/2)*heldRamp;
      curve = sampleTiming(defaults,ramp,Math.min(maxRate,Math.max(0,rate)));
    } else if (rate) curve = launch(rate);
    if (!turn && Math.abs(to-from)<.5) return draw(to);
    // Commit focus and actions immediately. During a return the last
    // visible part of the tray is inert, even before the spring lands.
    // Lay the buttons out once. Animate the clipping edge together with
    // the row so the browser need not resize the flex container per frame.
    let wide = Math.abs(from)>Math.abs(to) ? from : to;
    if (turn && edge*turn.x>edge*wide) wide = turn.x;
    width ??= root.clientWidth;
    draw(wide,{from:wide,edge,touch:committed,committed,width});
    const clip = x => {
      const inset = Math.abs(wide)-Math.sign(wide)*x;
      return wide>0 ? "inset(0px "+inset+"px 0px 0px)" : "inset(0px 0px 0px "+inset+"px)";
    };
    const linear = win.CSS.supports("animation-timing-function",curve.easing);
    const easing = linear ? curve.easing : "cubic-bezier(.2,.8,.25,1)";
    const duration = turn ? Math.min(670,turn.ms+curve.duration) : curve.duration;
    const options = {duration,easing:turn ? "linear" : easing,fill:"both"};
    const frames = (key,format) => turn ? [
      {[key]:format(from),easing:linear ? turn.easing : easing},
      {[key]:format(turn.x),offset:turn.ms/duration,easing},
      {[key]:format(to)}
    ] : {[key]:[format(from),format(to)]};
    const face = button.animate(frames("transform",x=>"translateX("+x+"px)"),options);
    const tray = area.animate(frames("clipPath",clip),options);
    flight = {face,tray,edge,committed,width,to};
    reduced.addEventListener("change",land);
    face.onfinish = face.oncancel = tray.oncancel = land;
  }
  function reveal(side, release) {
    if (signal.aborted) return;
    // An explicit reveal or close supersedes the current pull, including
    // when another row opens or the host resets the list.
    cancel();
    stop();
    rtl = mirrored();
    const sign = side === "leading" ? (rtl ? -1 : 1) : side === "trailing" ? (rtl ? 1 : -1) : 0;
    if (sign && !release) measureSlots();
    opened = sign && (release || available()) && span(sign) ? sign : 0;
    button.setAttribute("aria-expanded",String(!!opened));
    const to = opened*span(opened);
    if (release) slide(to,release);
    else draw(to);
    if (opened) {
      guardTray ??= bindTray();
      onReveal(side);
    }
  }
  function ownsFocus() {
    return area.contains(area.getRootNode().activeElement);
  }
  function restoreFocus() {
    // Removing the focused action can drop focus to the document. Keep
    // any new destination chosen by the host during the same update.
    const doc = root.ownerDocument;
    if (doc.activeElement===doc.body) button.focus({preventScroll:true});
  }
  function show(side) {
    const focused = opened && ownsFocus();
    reveal(side);
    if (focused && available()) restoreFocus();
  }
  function close() { show(null); }
  function settle(sign, release) {
    reveal(sign ? (sign > 0) !== rtl ? "leading" : "trailing" : null,release);
  }
  function run() {
    if (opened && rtl !== mirrored()) close();
    else if (opened) primary?.();
    else activate();
  }
  function valid(box) {
    return drag && available() && rtl === mirrored() && sameBox(box,drag.box);
  }
  function checkPosition() {
    if (drag && !valid(root.getBoundingClientRect())) cancel();
  }
  function stopTracking() {
    if (drag?.frame!=null) win.cancelAnimationFrame(drag.frame);
    drag = null;
  }
  function reset() {
    stopTracking();
    draw(opened*span(opened));
  }
  // Integrate from the last contact sample, independently of frame rate.
  // Render once per frame even when multiple moves arrive in a packet.
  // Solve two critically damped springs in series with one exponential.
  // Small trays give more weight to the second stage during pickup.
  // Use input time until a frame has already shown a newer position.
  function sample(track,time,advance=false) {
    const {target,rate,blend} = track;
    const dt = Math.max(0,time-track.time)/1000;
    const u = rate*dt, decay = Math.exp(-u);
    const a = track.primary-target, b = track.speed+rate*a;
    const p = a+b*dt;
    const primary = target+decay*p, speed = decay*(b-rate*p);
    if (advance) {
      track.primary = primary;
      track.speed = speed;
      track.time = time;
    }
    if (!blend) return advance ? undefined : pickup(track,time,primary,speed);
    const c = track.secondary-target, d = track.tail+rate*c;
    const q = c+d*dt+u*u*(a/2+b*dt/6);
    const secondary = target+decay*q, tail = decay*(d+rate*u*(a+b*dt/2)-rate*q);
    if (advance) {
      track.secondary = secondary;
      track.tail = tail;
      return;
    }
    const x = primary+blend*(secondary-primary);
    const v = speed+blend*(tail-speed);
    return pickup(track,time,x,v);
  }
  function pickup(track,time,x,v) {
    if (track.moving==null || time>=track.moving+widePickupMs) return {value:x,velocity:v};
    // Short trays catch up in five 60 Hz frames. Spread the same pickup
    // over nine frames on longer pulls to avoid a sharp mid-drag jump.
    // Both curves reach the spring with zero additional slope.
    const age = Math.max(0,time-track.moving);
    const f = Math.min(1,age/84), g = age/widePickupMs;
    const short = track.shortPickup*(1-f**4*(5-4*f));
    const wide = track.widePickup*(1-g*g*(3-2*g));
    const lag = (x-track.start)*(short+wide);
    // At release the edge is also catching up to the spring. Its
    // additional speed follows the derivative of the wide pickup.
    const catchup = (x-track.start)*track.widePickup*6*g*(1-g)*(1000/widePickupMs);
    return {value:x-lag,velocity:v,catchup};
  }
  function paint(time) {
    const track = drag?.track;
    if (!track) return;
    const {value,velocity} = sample(track,time);
    track.paintedAt = time;
    drag.frame = undefined;
    if (reduced.matches || (Math.abs(track.target-value)<.1 && Math.abs(velocity)<4))
      return draw(track.target,drag);
    draw(value,drag);
    if (drag?.track===track) drag.frame = win.requestAnimationFrame(paint);
  }
  function follow(x,time,direction) {
    const track = drag.track;
    if (!track) {
      const length = span(drag.edge || direction,drag.width);
      // The 27.3 references span 75.5–140.75 pt. Interpolate continuously
      // by available travel, including when the row caps a wide tray.
      const blend = Math.min(1,Math.max(0,(140.75-length)/65.25));
      const rate = (1-blend)*(2000*Math.PI/150)+blend*(4000/68);
      drag.track = {start:x,primary:x,speed:0,secondary:x,tail:0,target:x,time,paintedAt:time,rate,blend,length};
      return draw(x,drag);
    }
    if (x===track.target) return;
    if (track.moving==null) {
      track.moving = time;
      // A short pull trails the finger even on a wide tray. Ease that
      // pickup out as the first step approaches a whole tray, so a fast
      // packet across the stop still has visible travel before release.
      const step = track.length ? (x-track.start)/track.length : 1;
      track.shortPickup = Math.min(1,track.blend*2);
      track.widePickup = (1-track.shortPickup)*Math.max(0,1-step*step);
    }
    sample(track,time,true);
    track.target = x;
    drag.frame ??= win.requestAnimationFrame(paint);
  }
  // A tray command belongs to one opening of an enabled row. A host can
  // suspend the face, row or command and restore it before the same lift.
  // Bind once on first reveal. Rows that never open need no listeners.
  function bindTray() {
    let pressed;
    const release = bindContact(area,{
      signal,capture:false,nativeClick:true,
      unavailable:event=>!available() || event.target.matches(":disabled") || disabledRegion(event.target,true),
      begin() { pressed = watchChoices(root,release); },
      move(){},
      end() {
        const stale = pressed.changed();
        pressed.disconnect();
        return !stale;
      },
      cancel() { pressed.disconnect(); },
    });
    return bindActivation(area,signal,release,button);
  }
  // Establish touch focus on the actual action before WebKit synthesizes
  // its compatibility mouse events. Leave activation to the native click
  // so a pan, cancellation or a second finger cannot commit on press.
  area.addEventListener("pointerdown",event => {
    if (!opened || event.pointerType!=="touch" || !event.isPrimary ||
        event.button!==0 || event.defaultPrevented || !available()) return;
    const action = event.target.closest("button");
    if (action && action.parentElement===area && !disabledRegion(action))
      action.focus({preventScroll:true,focusVisible:false});
  },{signal});
  // On macOS WebKit the native mouse press can move focus to an
  // ancestor after pointerdown, cancelling the pull or closing the tray.
  root.addEventListener("mousedown",event => {
    if (event.button !== 0 || event.defaultPrevented) return;
    if (button.contains(event.target)) {
      // WebKit can also deliver the compatibility mousedown after a tap
      // has ended. Preserve focus only while this row still owns it.
      if (drag || (button.dataset.glFocus==="direct" && button.getRootNode().activeElement===button))
        event.preventDefault();
    } else if (opened && area.contains(event.target)) {
      const action = event.target.closest("button");
      if (action) {
        event.preventDefault();
        action.focus({preventScroll:true});
      }
    }
  },{signal});
  function moveTo(dx,touch,time,up=false) {
    // A second press has already caught a moving edge. Let it follow
    // immediately instead of starting a second pickup distance.
    if (touch && (drag.dx==null || Math.abs(dx-drag.dx)>=1)) {
      drag.dx = dx;
      drag.lastMove = time;
    }
    const delta = touch && !drag.caught ? Math.sign(dx)*Math.max(0,Math.abs(dx)-touchPickup) : dx;
    drag.touch = touch;
    drag.elastic = touch && !reduced.matches && timing.duration>0;
    const x = drag.from+delta;
    // A re-grip already owns the visible row and follows the finger directly.
    if (!up && drag.elastic && !drag.caught && !spring) {
      const sign = Math.sign(x);
      const full = !opened && actions(sign)[0]?.fullSwipe;
      if (!full || fullThreshold===undefined) {
        // SwiftUI commits at the finger threshold even while the moving
        // face trails the finger. Update the outside command selection
        // synchronously so a lift never arms a previously unseen command.
        const trigger = full && threshold(span(sign,drag.width),drag.width,true);
        const crossing = trigger && Math.abs(x)>=trigger;
        drag.intent = x;
        // A delayed packet cannot change the target of a frame already
        // shown. Retarget and sample the pickup ramp on the same clock,
        // including when an action arms or disarms within that packet.
        if (drag.track) time = Math.max(time,drag.track.paintedAt,drag.track.time);
        follow(x,time,Math.sign(dx));
        if (crossing && (!armed || sign*offset<=0)) {
          const {value} = sample(drag.track,time);
          if (sign*value>0) draw(value,drag);
          else {
            // A single packet can jump from rest across the entire tray.
            // Show that command immediately, without a jump back at lift.
            if (drag.frame!=null) win.cancelAnimationFrame(drag.frame);
            drag.frame = drag.track = undefined;
            follow(x,time,sign);
          }
        } else if (armed && !crossing) draw(sample(drag.track,time).value,drag);
        return;
      }
    }
    if (!up && drag.track) {
      if (drag.frame!=null) win.cancelAnimationFrame(drag.frame);
      drag.frame = drag.track = undefined;
    }
    // Only the action already exposed by a move can run on lift.
    if (up && armed) {
      drag.preview = preview;
      drag.previewRun = previewRun;
      drag.previewEdge = Math.sign(offset);
    }
    drag.intent = x;
    draw(x,drag);
    if (drag.committed) {
      // The returning face may already be beyond the trigger. Count only
      // the new contact's own travel, both on the last move and at lift.
      const trigger = threshold(span(drag.edge,drag.width),drag.width,touch);
      const fresh = drag.edge*dx >= trigger+(touch ? touchPickup : 0);
      drag.retry = fresh && (!up || drag.retry);
    }
  }
  const releaseContact = bindContact(button, {
    signal, coalesced:true,
    onLayout(records) {
      // The spring translates the face on every frame. Only the row and
      // its ancestors can change the coordinate system for this grip.
      if (records.some(record=>record.target!==button)) checkPosition();
    },
    begin(event,lifetime) {
      if (!available()) return false;
      // A list can reuse a row before the finger crosses the full-swipe
      // threshold. The preview at that point may already be a new command.
      const lead = leading[0], trail = trailing[0];
      const leadRun = lead?.run, trailRun = trail?.run;
      button.focus({preventScroll:true,focusVisible:false});
      if (!available() || button.getRootNode().activeElement !== button) return false;
      focusSource(event.pointerType);
      if (opened && rtl !== mirrored()) close();
      rtl = mirrored();
      measureSlots();
      const caught = !!flight, committed = flight?.committed;
      const edge = flight?.edge ?? opened;
      if (caught) {
        const x = new win.DOMMatrixReadOnly(win.getComputedStyle(button).transform).m41;
        stop();
        draw(x,{from:x,edge,committed});
      }
      const box = root.getBoundingClientRect(), width = root.offsetWidth;
      // Input is in viewport pixels. Keep the pickup, spring and command
      // threshold in row pixels, including coalesced samples and re-grips.
      const scale = box.width && width && Math.round(box.width)!==width ? width/box.width : 1;
      drag = {box,scale,from:offset,caught,edge,committed,lead,trail,leadRun,trailRun};
      watchMenuAnchor(root,lifetime,checkPosition);
    },
    move({axis,x,dx,touch},event,history) {
      if (axis !== "x") return;
      // end() validates the drop bounds on release.
      if (event.type !== "pointerup" && !valid(root.getBoundingClientRect())) return cancel();
      // Feed the follower the same timeline whether the browser sends
      // one pointermove per sample or coalesces them into a packet.
      drag.width ??= root.clientWidth;
      if (history && touch && !drag.caught && !spring && !reduced.matches) {
        for (const point of history) moveTo((point.clientX-x)*drag.scale,true,point.timeStamp);
      }
      moveTo(dx*drag.scale,touch,event.timeStamp,event.type==="pointerup");
    },
    end({axis,touch}, event) {
      const box = root.getBoundingClientRect();
      const current = valid(box);
      const caught = drag?.caught;
      const pause = touch && !caught ? event.timeStamp-drag?.lastMove : 0;
      const held = pause>=100;
      // A tap or vertical pass can pause and restart the same return.
      // Keep the committed action visible and require a fresh full pull
      // on every catch, including when the face is still past its trigger.
      const release = {from:offset,held,edge:drag?.edge || Math.sign(offset),committed:drag?.committed};
      // The finger chooses the stop. Start the animation where the
      // follower is, even if the finger already crossed either stop.
      if (drag?.track && drag.elastic) {
        // A queued lift can arrive after a newer frame has painted. Keep
        // the input clock for hold and action decisions, but never wind
        // the visible spring back to an earlier position or velocity.
        const {value,velocity,catchup=0} = sample(drag.track,Math.max(event.timeStamp,drag.track.paintedAt));
        const edge = release.edge || Math.sign(value);
        const size = span(edge,drag.width);
        if (size) {
          const full = !opened && actions(edge)[0]?.fullSwipe;
          const limit = full ? threshold(size,drag.width,true) : size;
          release.edge = edge;
          const travel = edge*value;
          // A pull through rest can only stretch a closing face.
          release.from = travel>=0 ? edge*distanceAt(travel,limit,drag.width) :
            opened && edge*offset<=0 ? -edge*distanceAt(-travel,0,drag.width) : 0;
          // A pause changes the return timing, never the launch position.
          // After a burst the follower can still trail the finger at 100 ms.
          if (!held) {
            if (pause>=50) release.rest = (pause-50)/50;
            release.width = drag.width;
            release.blend = Math.min(1,drag.track.blend*2);
            const age = Math.max(0,event.timeStamp-(drag.track.moving ?? event.timeStamp));
            // Blend out the pickup ramp over the first 25 ms of a burst.
            // Keep a slow face near rest on the ramp until it visibly moves.
            const moved = Math.abs(value-drag.from);
            const pick = Math.min(1,moved/16);
            const resting = Math.max(0,1-moved/4);
            release.pickup = Math.max(resting*Math.max(0,Math.min(1,3-Math.abs(velocity)/45)),
              Math.max(0,1-age/25)*Math.max(0,1-Math.abs(drag.track.start-drag.from)/4));
            release.velocity = velocity*(offset-drag.from)>0 ? velocity*(1-release.blend*(1-pick)*.7) : 0;
            // Ease in the pickup speed without a velocity kink at 16 pt.
            // Give a trailing face extra carry until half the pull is visible.
            if (!full && catchup*release.velocity>0) {
              const pull = Math.abs(drag.track.target-drag.from);
              const lag = Math.max(0,.5-moved/Math.max(1,pull));
              release.velocity += catchup*pick**3*(4-3*pick)*(1+lag);
            }
            // A brief flick may release before the face has acquired the
            // spring's speed. Restore carry from 33 to 50 ms after pickup or
            // ease it back in as travel grows from 1/8 to 1/4 of the row.
            if (!full && drag.track.widePickup && release.velocity) {
              const reach = Math.abs(drag.track.target-drag.from)/drag.width;
              const early = Math.min(1,3-age*.06,2-8*reach);
              if (early>0) {
                // Restore carry sooner while the face is still at rest.
                // Once it has travelled 4 pt, a late event must not give
                // the already moving row that extra impulse.
                const slow = early**(1+6*resting)*drag.track.widePickup*(1-release.blend)**2;
                release.velocity *= 1-slow;
                // A damped face still needs the full pickup ramp at low
                // speed. Give it back continuously from 120 to 360 pt/s.
                const ramp = Math.min(1,2*slow)*Math.max(0,Math.min(1,1.5-Math.abs(release.velocity)/240));
                release.pickup = Math.max(release.pickup,ramp);
              }
            }
            if (full) {
              release.full = true;
              const pull = Math.max(0,Math.abs(drag.track.target)-limit);
              release.velocity = fullVelocity(release.velocity,pull,release.from,armed);
            }
          }
        }
      }
      const contact = drag;
      stopTracking();
      if (!current || event.clientX < box.left || event.clientX >= box.right ||
          event.clientY < box.top || event.clientY >= box.bottom) {
        close();
        return false;
      }
      if (axis !== "x") {
        if (!caught) return;
        if (axis) slide(opened*span(opened),release);
        else settle(0,release);
        return false;
      }
      const sign = Math.sign(offset);
      // A nudge on a returning face must not repeat its operation.
      if (contact.committed && !contact.retry) return settle(0,release);
      if (armed && contact.preview) {
        const action = actions(sign)[0];
        const leadingEdge = isLeading(sign);
        // Pointer capture still delivers a lift through an overlay.
        if (!exposedAt(root,event.clientX,event.clientY) ||
            contact.previewEdge!==sign || contact.preview!==action || contact.previewRun!==action.run ||
            action!==(leadingEdge ? contact.lead : contact.trail) ||
            action.run!==(leadingEdge ? contact.leadRun : contact.trailRun))
          return close();
        return perform(action,touch ? {...release,committed:true} : undefined,actions(sign),0,event.pointerType);
      }
      // A stationary touch already commits one point past pickup.
      // Keep the proportional threshold on a catch or a pointer drag.
      const keep = touch && !caught
        ? (opened ? Math.abs(offset)>=span(opened) : !!sign)
        : Math.abs(offset)>=span(sign)*.4;
      settle(keep && release.edge*offset>0 ? sign : 0,release);
    },
    cancel:reset,
  });
  const cancel = bindActivation(button,signal,releaseContact);
  // Leaving a fully swiped row must never invoke its action on a late lift.
  button.addEventListener("blur",cancel,{signal});
  area.addEventListener("focusin",() => { if (flight) land(); },{signal});
  button.addEventListener("click",() => opened ? close() : run(),{signal});
  root.addEventListener("keydown",event => {
    // A command can return focus before Return lifts. Its repeats must
    // never open the message underneath the dismissed tray.
    if (event.target===button || area.contains(event.target)) preventReturnRepeat(event);
    if (event.defaultPrevented || event.isComposing || event.keyCode===229 || event.altKey || event.ctrlKey || event.metaKey) return;
    const key = event.key;
    if (key === "Escape" && opened) {
      close();
    } else if (event.target !== button || !available()) return;
    else if (key === "ArrowLeft" || key === "ArrowRight") {
      rtl = mirrored();
      settle(key === "ArrowLeft" ? 1 : -1);
    } else if (opened && (key === "Enter" || key === " ")) {
      if (!event.repeat) run();
    } else return;
    event.preventDefault();
    event.stopPropagation();
  },{signal});
  root.addEventListener("focusout",event => {
    if (opened && event.relatedTarget && !root.contains(event.relatedTarget)) close();
  },{signal});
  const observer = new ResizeObserver(() => {
    checkPosition();
    if (!drag && opened) measureSlots();
    // The first delivery and height-only changes can arrive mid-release.
    // Keep both animations when their horizontal geometry is unchanged.
    if (flight && root.clientWidth===flight.width && available() && rtl===mirrored() &&
        (!opened || opened*span(opened,flight.width)===flight.to)) return;
    if (flight) land();
    if (!drag && opened) {
      if (!available() || !span(opened) || rtl !== mirrored()) close();
      else draw(opened*span(opened));
    }
  });
  observer.observe(root);
  close();
  return {reveal:show,close, get open() { return !!opened; }, destroy() {
    const focused = ownsFocus() && available();
    observer.disconnect();
    stop();
    cancel();
    events.abort();
    opened = 0;
    area.remove();
    button.style.removeProperty("transform");
    if (original == null) button.removeAttribute("aria-expanded");
    else button.setAttribute("aria-expanded",original);
    if (focused) restoreFocus();
  }};
}
