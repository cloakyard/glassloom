import {bindActivation,bindContact,disabledRegion,sameBox} from "./contact.mjs";
import {menuTiming,sampleTiming} from "./menu-motion.mjs";
import {createSpring} from "./spring.mjs";

// A held SwiftUI row on 27.3 opens and closes with the same critically
// damped return. Share the sampled curve across the entire list.
const defaults = {duration:500,bounce:0};
const standard = menuTiming(defaults);
// After a hold, the first moving native frame trails the Web animation
// by about 33 ms. Ease in over four 60 Hz frames without delaying input.
const heldReturn = sampleTiming(defaults,1000/15);
// Moving releases in the two-action list retain speed. Limit the launch
// to the spring's critical rate so it cannot coast through the far stop.
// Share the normalized curves across all rows, sampling each at most once.
const follower = createSpring({duration:150});
const launches = [standard];
function launch(speed) {
  const rate = Math.min(12,Math.max(0,Math.round(speed-1.7)));
  return launches[rate] ??= sampleTiming(defaults,0,rate);
}
// In the 27.3 phone and tablet traces a 60 pt drag moves the row 35 pt,
// the reverse 56 pt drag moves it 31 pt and a 24 pt pull stays at rest.
const touchPickup = 25;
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

// Action zero is the outside action on either edge. An opened row can
// slide shut without arming an action on the opposite edge.
export function mountSwipeActions(root, {button, leading = [], trailing = [], activate,
  actionWidth = 88, fullThreshold = .65, onReveal = () => {}, spring} = {}) {
  if (!(actionWidth > 0 && Number.isFinite(actionWidth) && fullThreshold > 0 && fullThreshold <= 1)) {
    throw new RangeError("Invalid swipe dimensions");
  }
  const events = new AbortController();
  const {signal} = events;
  const win = root.ownerDocument.defaultView;
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  const timing = spring ? menuTiming({...defaults,...spring}) : standard;
  const area = document.createElement("div");
  area.className = "gl-swipe-actions";
  root.append(area);
  const original = button.getAttribute("aria-expanded");
  let drag, flight, opened = 0, offset = 0, armed = false, rtl = false;
  let trayLength, slotWidth;
  const actions = sign => (sign > 0) !== rtl ? leading : trailing;
  const span = (sign,width = root.clientWidth) => Math.min(width * .8, actions(sign).length * actionWidth);
  const mirrored = () => getComputedStyle(root).direction === "rtl";
  const available = () => !signal.aborted && root.isConnected && root.contains(button) &&
    !button.matches(":disabled") && !disabledRegion(button);
  function perform(action) {
    close();
    if (!available()) return;
    button.focus({preventScroll:true});
    if (available() && button.getRootNode().activeElement === button) action.run();
  }
  function draw(x, {from = 0, edge = 0, elastic = false, width = root.clientWidth} = {}) {
    const sign = Math.sign(x);
    // A pull through the closed stop can stretch the face but must
    // never reveal or arm actions on the opposite edge.
    const pastRest = edge*x<0;
    const choices = actions(sign), size = pastRest ? 0 : span(sign,width);
    const full = !opened && choices[0]?.fullSwipe;
    const travel = Math.abs(x), held = Math.max(0,sign*from);
    const limit = full && size ? width : size;
    const distance = distanceAt(travel,limit,width,held,elastic);
    const length = size ? distance : 0;
    const next = sign * (pastRest ? distance : length);
    if (next!==offset || trayLength==null) button.style.transform = "translateX(" + next + "px)";
    offset = next;
    armed = !!full && length > 0 && length >= Math.max(size,width*fullThreshold);
    if (length!==trayLength) {
      trayLength = length;
      area.style.width = length + "px";
    }
    // Resizing an exposed row must not destroy a focused action button.
    const key = !length ? "" : [sign,rtl,armed,!!opened].join("/");
    if (length) {
      const slot = armed ? "100%" : size / choices.length;
      if (slot!==slotWidth) {
        slotWidth = slot;
        area.style.setProperty("--gl-action-width",armed ? slot : slot+"px");
      }
    }
    if (area.dataset.state === key) return;
    area.dataset.state = key;
    area.replaceChildren();
    area.hidden = !length;
    area.inert = !length || !opened;
    if (!length) return;
    area.style.left = sign > 0 ? "0" : "auto";
    area.style.right = sign > 0 ? "auto" : "0";
    area.style.flexDirection = sign > 0 ? "row" : "row-reverse";
    // The innermost action touches the row. Continue its color across
    // elastic travel instead of revealing a strip of the opposite color.
    area.style.backgroundColor = (full ? choices[0] : choices.at(-1)).color;
    for (const action of armed ? choices.slice(0,1) : choices) {
      const item = document.createElement("button");
      item.type = "button";
      item.dir = "auto";
      item.textContent = typeof action.label === "function" ? action.label() : action.label;
      item.style.backgroundColor = action.color;
      item.style.flex = "0 0 var(--gl-action-width)";
      item.onclick = () => {
        if (opened && area.contains(item) && !area.inert && available() && mirrored()===rtl) perform(action);
      };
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
  function slide(to,{from,held,velocity,edge = Math.sign(from)}) {
    if (!timing.duration || reduced.matches || !button.animate || Math.abs(to-from)<.5) return draw(to);
    const curve = spring ? timing : held ? heldReturn : velocity ? launch(velocity/(to-from)) : timing;
    // Commit focus and actions immediately. During a return the last
    // visible part of the tray is inert, even before the spring lands.
    // Lay the buttons out once. Animate the clipping edge together with
    // the row so the browser need not resize the flex container per frame.
    const wide = Math.abs(from)>Math.abs(to) ? from : to;
    draw(wide,{from:wide,edge});
    const clip = x => {
      const inset = Math.abs(wide)-Math.abs(x);
      return wide>0 ? "inset(0px "+inset+"px 0px 0px)" : "inset(0px 0px 0px "+inset+"px)";
    };
    const easing = win.CSS.supports("animation-timing-function",curve.easing)
      ? curve.easing : "cubic-bezier(.2,.8,.25,1)";
    const options = {duration:curve.duration,easing,fill:"both"};
    const face = button.animate({transform:[from,to].map(x=>"translateX("+x+"px)")},options);
    const tray = area.animate({clipPath:[clip(from),clip(to)]},options);
    flight = {face,tray,edge};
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
    opened = sign && span(sign) ? sign : 0;
    button.setAttribute("aria-expanded",String(!!opened));
    const to = opened*span(opened);
    if (release) slide(to,release);
    else draw(to);
    if (opened) onReveal(side);
  }
  function close() { reveal(null); }
  function settle(sign, release) {
    reveal(sign ? (sign > 0) !== rtl ? "leading" : "trailing" : null,release);
  }
  function run() {
    if (opened && rtl !== mirrored()) close();
    else if (opened) perform(actions(opened)[0]);
    else activate();
  }
  function valid(box) {
    return drag && available() && rtl === mirrored() && sameBox(box,drag.box);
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
  function sample(track,time) {
    return follower.sample(track.value,track.target,track.velocity,Math.max(0,time-track.time));
  }
  function paint(time) {
    const track = drag?.track;
    if (!track) return;
    const {value,velocity} = sample(track,time);
    drag.frame = undefined;
    if (reduced.matches || (Math.abs(track.target-value)<.1 && Math.abs(velocity)<4))
      return draw(track.target,drag);
    draw(value,drag);
    if (drag?.track===track) drag.frame = win.requestAnimationFrame(paint);
  }
  function follow(x,time) {
    const track = drag.track;
    if (!track) {
      drag.track = {value:x,target:x,time,velocity:0};
      return draw(x,drag);
    }
    if (x===track.target) return;
    Object.assign(track,sample(track,time),{target:x,time});
    drag.frame ??= win.requestAnimationFrame(paint);
  }
  // On macOS WebKit the native mouse press can move focus to an
  // ancestor after pointerdown, cancelling the pull or closing the tray.
  root.addEventListener("mousedown",event => {
    if (event.button !== 0 || event.defaultPrevented) return;
    if (button.contains(event.target)) {
      if (drag) event.preventDefault();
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
    drag.elastic = touch && !reduced.matches && timing.duration>0;
    const x = drag.from+delta;
    // A full swipe must show the exact arming threshold. A re-grip
    // already owns the visible row and follows the finger directly.
    if (!up && drag.elastic && !drag.caught && !spring &&
        (opened || !actions(Math.sign(x))[0]?.fullSwipe)) return follow(x,time);
    if (!up && drag.track) {
      if (drag.frame!=null) win.cancelAnimationFrame(drag.frame);
      drag.frame = drag.track = undefined;
    }
    draw(x,drag);
  }
  const releaseContact = bindContact(button, {
    signal, coalesced:true,
    begin() {
      if (!available()) return false;
      button.focus({preventScroll:true});
      if (!available() || button.getRootNode().activeElement !== button) return false;
      if (opened && rtl !== mirrored()) close();
      rtl = mirrored();
      const caught = !!flight;
      const edge = flight?.edge ?? opened;
      if (caught) {
        const x = new win.DOMMatrixReadOnly(win.getComputedStyle(button).transform).m41;
        stop();
        draw(x,{from:x,edge});
      }
      drag = {box:root.getBoundingClientRect(),from:offset,caught,edge};
    },
    move({axis,x,dx,touch},event,history) {
      if (axis !== "x") return;
      // end() validates the drop bounds on release.
      if (event.type !== "pointerup" && !valid(root.getBoundingClientRect())) return cancel();
      // Feed the follower the same timeline whether the browser sends
      // one pointermove per sample or coalesces them into a packet.
      drag.width ??= root.clientWidth;
      if (history && touch && !drag.caught && !spring && !reduced.matches) {
        for (const point of history) moveTo(point.clientX-x,true,point.timeStamp);
      }
      moveTo(dx,touch,event.timeStamp,event.type==="pointerup");
    },
    end({axis,touch}, event) {
      const box = root.getBoundingClientRect();
      const current = valid(box);
      const caught = drag?.caught;
      const held = touch && !caught && event.timeStamp-drag?.lastMove>=100;
      const release = {from:offset,held,edge:drag?.edge || Math.sign(offset)};
      // The finger chooses the stop. Start the animation where the
      // follower is, even if the finger already crossed either stop.
      if (drag?.track && drag.elastic && !held && !armed) {
        const {value,velocity} = sample(drag.track,event.timeStamp);
        const edge = release.edge || Math.sign(value);
        const size = span(edge,drag.width);
        if (size && (opened || !actions(edge)[0]?.fullSwipe)) {
          release.edge = edge;
          const travel = edge*value;
          // A pull through rest can only stretch a closing face.
          release.from = travel>=0 ? edge*distanceAt(travel,size,drag.width) :
            opened && edge*offset<=0 ? -edge*distanceAt(-travel,0,drag.width) : 0;
          release.velocity = velocity;
        }
      }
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
      if (armed) return perform(actions(sign)[0]);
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
    if (event.defaultPrevented || event.isComposing || event.altKey || event.ctrlKey || event.metaKey) return;
    const key = event.key;
    if (key === "Escape" && opened) {
      close();
      button.focus();
    } else if (event.target !== button) return;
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
    if (drag && !valid(root.getBoundingClientRect())) cancel();
    if (flight) land();
    if (!drag && opened) {
      if (!available() || !span(opened) || rtl !== mirrored()) close();
      else draw(opened*span(opened));
    }
  });
  observer.observe(root);
  close();
  return {reveal:side=>reveal(side),close, get open() { return !!opened; }, destroy() {
    observer.disconnect();
    stop();
    cancel();
    events.abort();
    opened = 0;
    area.remove();
    button.style.removeProperty("transform");
    if (original == null) button.removeAttribute("aria-expanded");
    else button.setAttribute("aria-expanded",original);
  }};
}
