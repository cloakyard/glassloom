import {bindActivation,bindBackdropTap,bindContact,claimTouch,dialogNavigation,dialogTabTarget,disabledRegion,preventReturnRepeat,trackComposition,watchGesture} from "./contact.mjs";
import {menuTiming} from "./menu-motion.mjs";
import {availableArea} from "./editing-viewport.mjs";

const standard = menuTiming();

// A modal close can return focus synchronously, before it queues "close".
// Only override that native return or recover lost focus. A host redirect
// may stay inside the same closed shadow root or leave it entirely.
export function modalFocusReturn(dialog) {
  const doc = dialog.ownerDocument, scope = dialog.getRootNode();
  const before = scope.activeElement, outer = doc.activeElement;
  return target=>{
    if (!target?.isConnected || dialog.open) return;
    const active = scope.activeElement;
    if (!doc.activeElement || doc.activeElement === doc.body || dialog.contains(active) ||
        (active === before && doc.activeElement === outer)) target.focus({preventScroll:true});
  };
}

// Only the visible presentation animates. Modal focus, dismissal and
// keyboard handling never wait for the spring. Stop our own effect only,
// including when a native form closes and reopens in the same task.
export function presentationMotion(dialog,signal,spring) {
  const win = dialog.ownerDocument.defaultView;
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  const timing = spring ? menuTiming(spring) : standard;
  let running;
  function stop() {
    if (!running) return;
    running.onfinish = running.oncancel = null;
    running.cancel();
    running = undefined;
    reduced.removeEventListener("change",stop);
  }
  signal.addEventListener("abort",stop,{once:true});
  const enabled = () => !signal.aborted && dialog.open && timing.duration && !reduced.matches && dialog.animate;
  function play(frames) {
    stop();
    if (!enabled()) return;
    const easing = win.CSS.supports("animation-timing-function",timing.easing)
      ? timing.easing : "cubic-bezier(.2,.8,.25,1)";
    running = dialog.animate(frames,{duration:timing.duration,easing});
    reduced.addEventListener("change",stop);
    running.onfinish = running.oncancel = stop;
  }
  function slide(offset,from) {
    if (from) return play([from,{}]);
    if (Math.abs(offset)<.5) return stop();
    play([{translate:"0 "+offset+"px"},{translate:"0 0"}]);
  }
  function enter(fromBottom = false,scale = .94) {
    if (!enabled()) return;
    // Include the space below a floating tablet sheet in the first frame.
    if (fromBottom) slide(win.innerHeight-dialog.getBoundingClientRect().top);
    else play([{scale:String(scale),opacity:0},{scale:"1",opacity:1}]);
  }
  function catchSlide() {
    if (!running) return 0;
    const before = dialog.getBoundingClientRect().top;
    stop();
    return before-dialog.getBoundingClientRect().top;
  }
  return {enter,stop,slide,catchSlide,enabled};
}

// Let a native scroll finish before offering the *next* outward swipe
// to the sheet. Don't replace the browser's pan, zoom or momentum.
function bindSheetScroll(scroller,dialog,grip,signal,{pickup,move,release,restore,composing}) {
  const doc = dialog.ownerDocument, win = doc.defaultView;
  let active;
  function cancel() {
    if (!active) return;
    const {events,claimed} = active;
    active = null;
    events.abort();
    if (claimed) restore();
  }
  signal.addEventListener("abort",cancel,{once:true});
  scroller.addEventListener("touchstart",event=>{
    if (active) return cancel();
    const node = event.target;
    if (!dialog.open || event.defaultPrevented || event.touches.length!==1 ||
        node.closest("dialog")!==dialog || disabledRegion(node) || disabledRegion(grip) ||
        node.closest("a,button,input,textarea,select,[contenteditable],[role=button],[role=slider],[data-no-pull]")) return;
    const top = scroller.scrollTop<=0;
    const bottom = atBottom(scroller);
    if ((!top && !bottom) || innerScroll(node,scroller)) return;
    const point = event.touches[0];
    const events = new AbortController();
    const options = {signal:events.signal,capture:true};
    const checkTarget = watchGesture(node,events.signal,cancel);
    // The handle may be replaced while the scrollable body stays mounted.
    const checkGrip = watchGesture(grip,events.signal,cancel);
    active = {point,events,top,bottom,check() { checkTarget(); checkGrip(); }};
    win.addEventListener("touchstart",cancel,options);
    win.addEventListener("pointerdown",cancel,options);
    doc.addEventListener("keydown",e=>{
      if (composing(e)) return;
      if (e.key==="Escape" && active.claimed) {
        e.preventDefault();
        e.stopPropagation();
      }
      cancel();
    },options);
    // Only a pull starting on an edge needs a non-passive listener.
    scroller.addEventListener("touchmove",track,{signal:events.signal,passive:false});
    scroller.addEventListener("touchcancel",cancel,options);
    scroller.addEventListener("touchend",event=>{
      const drag = active;
      drag.check();
      if (active!==drag || !drag.claimed || event.defaultPrevented || event.touches.length ||
          disabledRegion(grip) || event.changedTouches[0]?.identifier!==point.identifier) return cancel();
      active = null;
      events.abort();
      if (event.cancelable) event.preventDefault();
      move(event.changedTouches[0].clientY-point.clientY);
      release();
    },{signal:events.signal,passive:false});
  },{signal,passive:true});
  function track(event) {
    if (!active) return;
    active.check();
    if (!active) return;
    const {point,top,bottom} = active;
    const next = event.touches[0];
    if (!event.cancelable || event.defaultPrevented || event.touches.length!==1 ||
        next.identifier!==point.identifier) return cancel();
    const dy = next.clientY-point.clientY;
    if (!active.claimed) {
      const dx = Math.abs(next.clientX-point.clientX);
      if (Math.max(dx,Math.abs(dy))<6) return;
      if (dx>=Math.abs(dy) || disabledRegion(grip) ||
          (dy>0 ? !top || scroller.scrollTop>0 : !bottom || !atBottom(scroller))) return cancel();
      active.claimed = true;
      pickup();
    }
    event.preventDefault();
    move(dy);
  }
  return cancel;
}

const atBottom = el => el.scrollTop + el.clientHeight >= el.scrollHeight - 1;

function innerScroll(node,scroller) {
  for (let el=node;el && el!==scroller;el=el.parentElement) {
    if (el.clientHeight && el.scrollHeight>el.clientHeight &&
        ["auto","scroll"].includes(getComputedStyle(el).overflowY)) return true;
  }
  return false;
}

/**
 * Native modal dialogs handle background inertness and nesting. A grip
 * changes the visible height without moving focus out of the sheet.
 * @param {HTMLDialogElement} dialog
 * @param {object} options
 * @param {HTMLElement} options.initial
 * @param {HTMLElement} options.closeButton
 * @param {HTMLElement} [options.grip]
 * @param {HTMLElement} [options.scroller] Native scroll body. A fresh outward
 *   swipe at either edge adjusts the detent. Exclude content with data-no-pull.
 * @param {number[]} [options.detents] Visible heights in CSS pixels.
 * @param {{duration?: number, bounce?: number}} [options.spring]
 * @param {number} [options.margin=8]
 * @param {number} [options.pullLimit=112]
 * @param {boolean} [options.expandToEdges=false] Remove the compact sheet's
 *   side and bottom margins at the tallest unclipped detent.
 * @param {(height: number) => void} [options.onChange]
 * @param {() => void} [options.onDismiss]
 * @param {boolean} [options.dismissOutside=true]
 */
export function mountPresentation(dialog, {initial, closeButton, grip, scroller, detents = [], spring,
  margin = 8, pullLimit = 112, expandToEdges = false, onChange = () => {}, onDismiss = () => {}, dismissOutside = true}) {
  const heights = [...new Set(detents)].sort((a,b) => a-b);
  if (grip && (!heights.length || heights.some(h => !Number.isFinite(h) || h <= 0))) {
    throw new RangeError("Supply positive sheet heights");
  }
  if (![margin,pullLimit].every(n => Number.isFinite(n) && n>=0))
    throw new RangeError("Expected nonnegative sheet margin and pull limit");
  if (typeof expandToEdges !== "boolean") throw new TypeError("Expected a boolean expandToEdges");
  const win = dialog.ownerDocument.defaultView;
  const events = new AbortController();
  const {signal} = events;
  const motion = presentationMotion(dialog,signal,spring);
  const composing = trackComposition(dialog,signal);
  let opener, presented, selected = 0, dragHeight;
  let pull = 0, preview = 0, caught = 0;
  let dragMin, dragMax, dragExpanded;
  const sheet = grip && dialog.classList.contains("gl-sheet");
  const compact = sheet && expandToEdges && win.matchMedia("(width < 700px)");
  const last = heights.at(-1), start = heights.at(-2) ?? 0;
  let expand = false;
  // Heights describe the whole sheet. The grip travels one margin less
  // than that on the final interval because the bottom also moves.
  const expansion = height => expand && height>start ? (height-start)/(last-start) : 0;
  const edge = height => height - margin*expansion(height);
  const heightAt = distance => expand && distance>start
    ? distance + margin*(distance-start)/(last-start-margin) : distance;
  function translate(offset) {
    if (pull===offset) return;
    pull = offset;
    if (offset) dialog.style.setProperty("--gl-sheet-pull",offset+"px");
    else dialog.style.removeProperty("--gl-sheet-pull");
  }
  const stops = () => {
    // A fixed dialog is anchored to the layout viewport. Shrinking its
    // height alone leaves the grip behind an overlay keyboard. Follow
    // the exposed area in layout coordinates, but never chase pinch zoom.
    const view = win.visualViewport;
    const area = sheet && (!view || view.scale===1) ? availableArea(win) : null;
    const gap = area ? win.innerHeight-area.bottom : 0;
    let limit;
    if (area && (gap>1 || area.top>1)) {
      // Keep the grip clear of the status bar even at the tallest stop.
      const safe = parseFloat(win.getComputedStyle(dialog).getPropertyValue("--gl-sheet-safe-top")) || 0;
      limit = area.bottom - margin - Math.max(area.top+margin,safe);
      dialog.style.setProperty("--gl-sheet-keyboard-bottom",Math.max(0,gap)+margin+"px");
    } else {
      if (sheet) dialog.style.removeProperty("--gl-sheet-keyboard-bottom");
      limit = (view?.height ?? win.innerHeight) - 2*margin;
    }
    limit = Math.max(1,limit);
    // A stop clipped by the keyboard is still a floating sheet. Read
    // viewport geometry only at pickup, resize and commit, never per move.
    expand = compact && compact.matches && last<=limit && last-start>margin;
    return [...new Set(heights.map(height => Math.min(height,limit)))];
  };
  function resize(pixels) {
    // Fractional movement still changes the painted edge. Publish a new
    // accessible value only when the announced whole pixel changes.
    const value = Math.round(pixels);
    if (!preview || value!==Math.round(preview)) {
      grip.setAttribute("aria-valuenow",String(value));
      grip.setAttribute("aria-valuetext",value + " pixels");
    }
    preview = pixels;
    if (compact) dialog.style.setProperty("--gl-sheet-expansion",String(expansion(pixels)));
    dialog.style.height = pixels + "px";
  }
  function select(index,settle = false,sizes = stops()) {
    // A shorter viewport can merge several stops. Keep the requested
    // detent so restoring the viewport restores its height silently.
    const next = Math.min(sizes.length-1,index);
    grip.setAttribute("aria-valuemin",String(Math.round(sizes[0])));
    grip.setAttribute("aria-valuemax",String(Math.round(sizes.at(-1))));
    // Moving the committed box would open a gap beneath a shrinking
    // sheet. Start at the released geometry and let the new detent supply
    // the destination. Overscroll alone stays on the translation path.
    const offset = pull;
    let from;
    if (settle && sheet && preview!==sizes[next] && motion.enabled()) {
      from = {height:dialog.style.height};
      if (expand && expansion(preview)!==expansion(sizes[next])) {
        const style = win.getComputedStyle(dialog);
        for (const key of ["bottom","width","paddingBottom","borderBottomLeftRadius","borderBottomRightRadius"])
          from[key] = style[key];
      }
    }
    translate(0);
    resize(sizes[next]);
    if (settle && sheet) motion.slide(offset,from);
    else motion.stop();
    if (index !== selected) {
      selected = index;
      onChange(heights[selected]);
    }
  }
  function step(delta) {
    const sizes = stops();
    const next = Math.min(selected,sizes.length-1)+delta;
    if (next>=0 && next<sizes.length) select(next,false,sizes);
  }
  function clamp(height) { return Math.max(dragMin,Math.min(dragMax,height)); }
  function resist(excess) {
    // Once back inside the stops, reversing starts a fresh pull.
    if (caught && excess*caught<=0) caught = 0;
    if (!sheet || !excess || !motion.enabled()) return 0;
    // An opening sheet can be farther out than the entire pull limit.
    // Follow the finger back from that visible edge one for one. Only
    // resist new travel, using the remaining allowance on this side.
    const side = Math.sign(excess);
    const held = Math.max(0,side*caught);
    const extra = Math.abs(excess)-held;
    if (extra<=0) return excess;
    const room = Math.max(0,pullLimit-held);
    return side*(held+extra*room/(room+extra));
  }
  function pickup() {
    // Catch the visible edge if a second press interrupts the return.
    const offset = sheet ? motion.catchSlide() : 0;
    const sizes = stops();
    dragHeight = edge(preview)-offset;
    dragExpanded = expand;
    // Both viewport resize listeners cancel the gesture.
    dragMin = edge(sizes[0]);
    dragMax = edge(sizes.at(-1));
    const visible = clamp(dragHeight);
    caught = visible-dragHeight;
    // Keep the visible shape on re-grip. Only displacement outside
    // the detents belongs to elastic translation.
    if (visible!==edge(preview)) resize(heightAt(visible));
    translate(caught);
  }
  function move(dy) {
    const raw = dragHeight-dy;
    const distance = clamp(raw);
    const height = heightAt(distance);
    if (height!==preview) resize(height);
    // A 42.5 pt downward pull displaced the iPad sheet about 31 pt.
    // Keep overscroll out of the detent list and the scrollable area.
    translate(resist(distance-raw));
  }
  function release() {
    const sizes = stops();
    // Resize can arrive after pointerup. A preview measured against
    // the old stops cannot choose a detent in the new viewport.
    if (expand!==dragExpanded || edge(sizes[0])!==dragMin || edge(sizes.at(-1))!==dragMax)
      return select(selected,false,sizes);
    const nearest = sizes.reduce((best,h,i) => Math.abs(preview-h) < Math.abs(preview-sizes[best]) ? i : best,0);
    select(nearest===Math.min(selected,sizes.length-1) ? selected : nearest,true,sizes);
  }
  function restore() { select(selected); }
  const cancelGrip = grip && bindContact(grip, {
    signal,
    begin(event,lifetime) {
      cancelScroll?.();
      // On iOS, a short pull can replay a click against the moving sheet
      // after pointerup. Keep that contact on the grip through touchend.
      claimTouch(event,lifetime,signal);
      // Starting native text drag on the moving grip swallows Escape in WebKit.
      event.preventDefault();
      // A programmatic focus can inherit the dialog's keyboard ring on
      // touch. Keep focus for Escape and the next keyboard adjustment.
      if (sheet) grip.dataset.glGrip = "pointer";
      grip.focus({preventScroll:true,focusVisible:false});
      pickup();
    },
    move({dy,axis}) { if (axis==="y") move(dy); },
    end:release,
    cancel:restore,
  });
  const cancelScroll = (sheet && scroller) ? bindSheetScroll(scroller,dialog,grip,signal,
    {pickup,move,release,restore,composing}) : null;
  function cancel() {
    cancelGrip?.();
    cancelScroll?.();
  }
  function open(source = dialog.getRootNode().activeElement ?? dialog.ownerDocument.activeElement) {
    if (signal.aborted || dialog.open) return;
    // A native form can close the dialog and reopen it before the queued
    // close event arrives. Complete the old session before saving the new one.
    if (presented) finish();
    if (signal.aborted || dialog.open) return;
    opener = source;
    if (grip) select(0);
    const restore = modalFocusReturn(dialog);
    dialog.showModal();
    presented = restore;
    if (scroller) scroller.scrollTop = 0;
    initial.focus({preventScroll:true});
    motion.enter(dialog.matches(".gl-sheet,.gl-cover"));
  }
  function finish() {
    if (!presented) return;
    const restore = presented;
    presented = undefined;
    resetBackdrop?.();
    motion.stop();
    cancel();
    translate(0);
    const source = opener;
    opener = null;
    restore(source);
    onDismiss();
  }
  function dismiss() {
    // Returning focus can open another session on the very same dialog.
    const current = presented;
    if (dialog.open) dialog.close();
    if (presented === current) finish();
  }
  dialog.addEventListener("close",() => { if (!dialog.open) finish(); },{signal});
  if (grip) {
    if (sheet) {
      dialog.style.setProperty("--gl-sheet-margin",margin+"px");
      dialog.style.setProperty("--gl-sheet-tallest",heights.at(-1)+"px");
      grip.setAttribute("data-gl-grip","");
      win.matchMedia("(prefers-reduced-motion: reduce)").addEventListener("change",() => {
        cancel();
        translate(0);
      },{signal});
    }
    grip.setAttribute("role","slider");
    grip.setAttribute("aria-orientation","vertical");
    grip.tabIndex = 0;
    grip.addEventListener("blur",() => {
      if (sheet) grip.dataset.glGrip = "";
      cancel();
    },{signal});
    const adjust = () => {
      if (!dialog.open) return;
      cancel();
      select(selected);
    };
    win.addEventListener("resize",adjust,{signal});
    win.visualViewport?.addEventListener("resize",adjust,{signal});
    if (sheet) {
      win.visualViewport?.addEventListener("scroll",adjust,{signal});
      win.navigator.virtualKeyboard?.addEventListener("geometrychange",adjust,{signal});
    }
    // WebKit can deliver both resize events before updating the query.
    if (compact) compact.addEventListener("change",adjust,{signal});
    dialog.addEventListener("wheel",event => {
      if (!dialog.open || event.defaultPrevented || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey ||
          Math.abs(event.deltaY) <= Math.abs(event.deltaX) || event.target.closest("dialog")!==dialog ||
          event.target.closest("textarea,select,[contenteditable]") || disabledRegion(grip)) return;
      const down = event.deltaY > 0;
      if (scroller?.contains(event.target) &&
          ((down ? !atBottom(scroller) : scroller.scrollTop>0) || innerScroll(event.target,scroller))) return;
      event.preventDefault();
      cancel();
      step(down ? 1 : -1);
    },{signal,passive:false});
  }
  dialog.addEventListener("keydown",event => {
    if (!dialog.open || event.target.closest("dialog")!==dialog || composing(event)) return;
    if (event.target.localName === "button") preventReturnRepeat(event);
    if (sheet && event.target === grip) grip.dataset.glGrip = "keyboard";
    if (!dialogNavigation(event)) return;
    if (grip && event.target === grip && ["ArrowUp","ArrowDown","Home","End"].includes(event.key)) {
      if (disabledRegion(grip)) return;
      // Step from the last committed detent, even during a live resize.
      cancel();
      if (event.key === "Home" || event.key === "End") select(event.key === "Home" ? 0 : heights.length-1);
      else step(event.key === "ArrowUp" ? 1 : -1);
    } else if (scroller && ["PageUp","PageDown"].includes(event.key)) {
      if (event.target.closest("textarea,select,[contenteditable]")) return;
      scroller.scrollTop += (event.key === "PageUp" ? -1 : 1)*scroller.clientHeight;
    } else if (event.key === "Tab") {
      (dialogTabTarget(dialog,event.shiftKey) ?? initial).focus();
    } else if (event.key === "Escape") dismiss();
    else return;
    event.preventDefault();
    event.stopPropagation();
  },{signal});
  dialog.addEventListener("cancel",event => { event.preventDefault(); dismiss(); },{signal});
  const resetBackdrop = dismissOutside ? bindBackdropTap(dialog,signal,dismiss) : undefined;
  // A press belongs to one opening of the dialog. Observe interruptions
  // through release, but leave hit testing and the click to the browser.
  const releaseClose = bindContact(closeButton,{
    signal,capture:false,nativeClick:true,escapeOwner:dialog,
    begin(){},move(){},end(){},cancel(){},
  });
  bindActivation(closeButton,signal,releaseClose,closeButton,undefined,dialog);
  closeButton.addEventListener("click",event=>{
    if (!event.defaultPrevented && !disabledRegion(closeButton) && !closeButton.matches(":disabled")) dismiss();
  },{signal});
  return {open, dismiss, get height() { return heights[selected]; }, destroy() {
    events.abort();
    dismiss();
    if (sheet) {
      dialog.style.removeProperty("--gl-sheet-margin");
      dialog.style.removeProperty("--gl-sheet-tallest");
      dialog.style.removeProperty("--gl-sheet-keyboard-bottom");
      if (compact) dialog.style.removeProperty("--gl-sheet-expansion");
      grip.removeAttribute("data-gl-grip");
    }
  }};
}
