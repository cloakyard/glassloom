import {bindActivation,bindContact,disabledRegion,sameBox} from "./contact.mjs";
import {menuTiming,sampleTiming} from "./menu-motion.mjs";

// A held SwiftUI row on 27.3 opens and closes with the same critically
// damped return. Share the sampled curve across the entire list.
const defaults = {duration:500,bounce:0};
const standard = menuTiming(defaults);
// After a hold, the first moving native frame trails the Web animation
// by about 33 ms. Ease in over four 60 Hz frames without delaying input.
const heldReturn = sampleTiming(defaults,1000/15);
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
  function draw(x, {from = 0, edge = 0, elastic = false} = {}) {
    const width = root.clientWidth, sign = Math.sign(x);
    // A pull through the closed stop can stretch the face but must
    // never reveal or arm actions on the opposite edge.
    const pastRest = edge*x<0;
    const choices = actions(sign), size = pastRest ? 0 : span(sign,width);
    const full = !opened && choices[0]?.fullSwipe;
    const travel = Math.abs(x), held = Math.max(0,sign*from);
    const limit = full && size ? width : size;
    const distance = elastic && travel>limit
      ? Math.min(width,limit+stretch(travel-limit,Math.max(0,held-limit)))
      : Math.min(travel,Math.max(limit,held));
    const length = size ? distance : 0;
    offset = sign * (pastRest ? distance : length);
    armed = !!full && length > 0 && length >= Math.max(size,width*fullThreshold);
    button.style.transform = "translateX(" + offset + "px)";
    area.style.width = length + "px";
    area.style.left = sign > 0 ? "0" : "auto";
    area.style.right = sign > 0 ? "auto" : "0";
    area.style.flexDirection = sign > 0 ? "row" : "row-reverse";
    // Resizing an exposed row must not destroy a focused action button.
    const key = !length ? "" : [sign,rtl,armed,!!opened].join("/");
    if (length) area.style.setProperty("--gl-action-width",armed ? "100%" : size / choices.length + "px");
    if (area.dataset.state === key) return;
    area.dataset.state = key;
    area.replaceChildren();
    area.hidden = !length;
    area.inert = !length || !opened;
    if (!length) return;
    area.style.backgroundColor = choices[0].color;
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
  function slide(to,{from,held,edge = Math.sign(from)}) {
    const curve = held && !spring ? heldReturn : timing;
    if (!timing.duration || reduced.matches || !button.animate || Math.abs(to-from)<.5) return draw(to);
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
  function reset() {
    drag = null;
    draw(opened*span(opened));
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
  const releaseContact = bindContact(button, {
    signal,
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
    move({axis,dx,touch},event) {
      if (axis !== "x") return;
      // end() validates the drop bounds on release.
      if (event.type !== "pointerup" && !valid(root.getBoundingClientRect())) return cancel();
      // A second press has already caught a moving edge. Let it follow
      // immediately instead of starting a second pickup distance.
      if (touch && (drag.dx==null || Math.abs(dx-drag.dx)>=1)) {
        drag.dx = dx;
        drag.lastMove = event.timeStamp;
      }
      const delta = touch && !drag.caught ? Math.sign(dx)*Math.max(0,Math.abs(dx)-touchPickup) : dx;
      drag.elastic = touch && !reduced.matches && timing.duration>0;
      draw(drag.from+delta,drag);
    },
    end({axis,touch}, event) {
      const box = root.getBoundingClientRect();
      const current = valid(box);
      const caught = drag?.caught;
      const held = touch && !caught && event.timeStamp-drag?.lastMove>=100;
      const release = {from:offset,held,edge:drag?.edge || Math.sign(offset)};
      drag = null;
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
