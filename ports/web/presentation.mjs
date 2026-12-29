import {bindBackdropTap,bindContact,claimTouch,dialogNavigation,dialogTabTarget,preventReturnRepeat} from "./contact.mjs";
import {menuTiming} from "./menu-motion.mjs";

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
  function slide(offset) {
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

/**
 * Native modal dialogs handle background inertness and nesting. A grip
 * changes the visible height without moving focus out of the sheet.
 * @param {HTMLDialogElement} dialog
 * @param {object} options
 * @param {HTMLElement} options.initial
 * @param {HTMLElement} options.closeButton
 * @param {HTMLElement} [options.grip]
 * @param {HTMLElement} [options.scroller]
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
    const limit = Math.max(1, (win.visualViewport?.height ?? win.innerHeight) - 2*margin);
    // A stop clipped by the keyboard is still a floating sheet. Read
    // viewport geometry only at pickup, resize and commit, never per move.
    expand = compact && compact.matches && last<=limit && last-start>margin;
    return [...new Set(heights.map(height => Math.min(height,limit)))];
  };
  function resize(pixels) {
    preview = pixels;
    if (compact) dialog.style.setProperty("--gl-sheet-expansion",String(expansion(pixels)));
    dialog.style.height = pixels + "px";
    grip.setAttribute("aria-valuenow",String(Math.round(pixels)));
    grip.setAttribute("aria-valuetext",Math.round(pixels) + " pixels");
  }
  function select(index,settle = false,sizes = stops()) {
    // A shorter viewport can merge several stops. Keep the requested
    // detent so restoring the viewport restores its height silently.
    const next = Math.min(sizes.length-1,index);
    grip.setAttribute("aria-valuemin",String(Math.round(sizes[0])));
    grip.setAttribute("aria-valuemax",String(Math.round(sizes.at(-1))));
    // Commit the detent and accessible value once. Animate only the
    // difference between the released top edge and the committed one.
    const offset = pull + edge(sizes[next]) - edge(preview);
    translate(0);
    resize(sizes[next]);
    if (settle && sheet) motion.slide(offset);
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
  const cancel = grip && bindContact(grip, {
    signal,
    begin(event,lifetime) {
      // On iOS, a short pull can replay a click against the moving sheet
      // after pointerup. Keep that contact on the grip through touchend.
      claimTouch(event,lifetime,signal);
      // Starting native text drag on the moving grip swallows Escape in WebKit.
      event.preventDefault();
      // A programmatic focus can inherit the dialog's keyboard ring on
      // touch. Keep focus for Escape and the next keyboard adjustment.
      if (sheet) grip.dataset.glGrip = "pointer";
      grip.focus({preventScroll:true,focusVisible:false});
      // Catch the visible edge if a second press interrupts the return.
      const offset = sheet ? motion.catchSlide() : 0;
      translate(offset);
      const sizes = stops();
      dragHeight = edge(preview)-offset;
      dragExpanded = expand;
      // Both viewport resize listeners cancel the gesture.
      dragMin = edge(sizes[0]);
      dragMax = edge(sizes.at(-1));
      caught = clamp(dragHeight)-dragHeight;
    },
    move({dy,axis}) {
      if (axis !== "y") return;
      const raw = dragHeight-dy;
      const distance = clamp(raw);
      const height = heightAt(distance);
      if (height!==preview) resize(height);
      // A 42.5 pt downward pull displaced the iPad sheet about 31 pt.
      // Keep overscroll out of the detent list and the scrollable area.
      translate(resist(distance-raw));
    },
    end() {
      const sizes = stops();
      // Resize can arrive after pointerup. A preview measured against
      // the old stops cannot choose a detent in the new viewport.
      if (expand!==dragExpanded || edge(sizes[0])!==dragMin || edge(sizes.at(-1))!==dragMax)
        return select(selected,false,sizes);
      const nearest = sizes.reduce((best,h,i) => Math.abs(preview-h) < Math.abs(preview-sizes[best]) ? i : best,0);
      select(nearest===Math.min(selected,sizes.length-1) ? selected : nearest,true,sizes);
    },
    cancel:() => select(selected),
  });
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
    cancel?.();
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
    // WebKit can deliver both resize events before updating the query.
    if (compact) compact.addEventListener("change",adjust,{signal});
    dialog.addEventListener("wheel",event => {
      if (event.ctrlKey || Math.abs(event.deltaY) <= Math.abs(event.deltaX)) return;
      const down = event.deltaY > 0;
      if (scroller?.contains(event.target) && (down ?
        scroller.scrollTop + scroller.clientHeight < scroller.scrollHeight - 1 : scroller.scrollTop > 0)) return;
      event.preventDefault();
      cancel();
      step(down ? 1 : -1);
    },{signal,passive:false});
  }
  dialog.addEventListener("keydown",event => {
    if (event.target.localName === "button") preventReturnRepeat(event);
    if (sheet && event.target === grip) grip.dataset.glGrip = "keyboard";
    if (!dialogNavigation(event)) return;
    if (grip && event.target === grip && ["ArrowUp","ArrowDown","Home","End"].includes(event.key)) {
      // Step from the last committed detent, even during a live resize.
      cancel();
      if (event.key === "Home" || event.key === "End") select(event.key === "Home" ? 0 : heights.length-1);
      else step(event.key === "ArrowUp" ? 1 : -1);
    } else if (scroller && ["PageUp","PageDown"].includes(event.key)) {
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
  closeButton.addEventListener("click",dismiss,{signal});
  return {open, dismiss, get height() { return heights[selected]; }, destroy() {
    events.abort();
    dismiss();
    if (sheet) {
      dialog.style.removeProperty("--gl-sheet-margin");
      dialog.style.removeProperty("--gl-sheet-tallest");
      if (compact) dialog.style.removeProperty("--gl-sheet-expansion");
      grip.removeAttribute("data-gl-grip");
    }
  }};
}
