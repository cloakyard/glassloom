import {bindContact} from "./contact.mjs";
import {menuTiming} from "./menu-motion.mjs";

const standard = menuTiming();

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
  function enter(slide = false,margin = 0) {
    stop();
    if (signal.aborted || !dialog.open || !timing.duration || reduced.matches || !dialog.animate) return;
    const frames = slide
      ? [{translate:"0 calc(100% + "+margin+"px)"},{translate:"0 0"}]
      : [{scale:".94",opacity:0},{scale:"1",opacity:1}];
    const easing = win.CSS.supports("animation-timing-function",timing.easing)
      ? timing.easing : "cubic-bezier(.2,.8,.25,1)";
    running = dialog.animate(frames,{duration:timing.duration,easing});
    reduced.addEventListener("change",stop);
    running.onfinish = running.oncancel = stop;
  }
  return {enter,stop};
}

// Native modal dialogs handle background inertness and nesting. When a grip
// is supplied, use it to choose a height without moving focus out of the sheet.
export function mountPresentation(dialog, {initial, closeButton, grip, scroller, detents = [], spring,
  margin = 12, onChange = () => {}, onDismiss = () => {}, dismissOutside = true}) {
  const heights = [...new Set(detents)].sort((a,b) => a-b);
  if (grip && (!heights.length || heights.some(h => !Number.isFinite(h) || h <= 0))) {
    throw new RangeError("Supply positive sheet heights");
  }
  const events = new AbortController();
  const {signal} = events;
  const motion = presentationMotion(dialog,signal,spring);
  let opener, presented = false, selected = 0, dragHeight, outside;
  const stops = () => {
    const limit = Math.max(1, (window.visualViewport?.height ?? innerHeight) - 2*margin);
    return [...new Set(heights.map(height => Math.min(height,limit)))];
  };
  function resize(pixels) {
    dialog.style.height = pixels + "px";
    grip.setAttribute("aria-valuenow",String(Math.round(pixels)));
    grip.setAttribute("aria-valuetext",Math.round(pixels) + " pixels");
  }
  function select(index) {
    const sizes = stops();
    const next = Math.max(0, Math.min(sizes.length-1,index));
    grip.setAttribute("aria-valuemin",String(Math.round(sizes[0])));
    grip.setAttribute("aria-valuemax",String(Math.round(sizes.at(-1))));
    resize(sizes[next]);
    if (next !== selected) {
      selected = next;
      onChange(heights[selected]);
    }
  }
  function step(delta) { select(selected + delta); }
  const cancel = grip && bindContact(grip, {
    signal,
    begin(event) {
      // Starting native text drag on the moving grip swallows Escape in WebKit.
      event.preventDefault();
      grip.focus({preventScroll:true});
      dragHeight = dialog.getBoundingClientRect().height;
    },
    move({dy,axis}) {
      if (axis !== "y") return;
      const sizes = stops();
      resize(Math.max(sizes[0],Math.min(sizes.at(-1),dragHeight-dy)));
    },
    end() {
      const height = dialog.getBoundingClientRect().height;
      const sizes = stops();
      select(sizes.reduce((best,h,i) => Math.abs(height-h) < Math.abs(height-sizes[best]) ? i : best,0));
    },
    cancel:() => select(selected),
  });
  function open(source = document.activeElement) {
    if (signal.aborted || dialog.open) return;
    // A native form can close the dialog and reopen it before the queued
    // close event arrives. Complete the old session before saving the new one.
    if (presented) finish();
    if (signal.aborted || dialog.open) return;
    opener = source;
    outside = false;
    if (grip) select(0);
    dialog.showModal();
    presented = true;
    if (scroller) scroller.scrollTop = 0;
    initial.focus({preventScroll:true});
    motion.enter(dialog.matches(".gl-sheet,.gl-cover"),margin);
  }
  function finish(restore = false) {
    if (!presented) return;
    presented = false;
    motion.stop();
    cancel?.();
    const source = opener;
    opener = null;
    // Native close normally restores focus. Respect a new focus target
    // chosen by the host between close() and the asynchronous close event.
    const doc = dialog.ownerDocument;
    if (source?.isConnected && (restore || doc.activeElement === doc.body || dialog.contains(doc.activeElement))) {
      source.focus({preventScroll:true});
    }
    onDismiss();
  }
  function dismiss() {
    const restore = dialog.open;
    if (restore) dialog.close();
    finish(restore);
  }
  dialog.addEventListener("close",() => { if (!dialog.open) finish(); },{signal});
  if (grip) {
    grip.setAttribute("role","slider");
    grip.setAttribute("aria-orientation","vertical");
    grip.tabIndex = 0;
    grip.addEventListener("blur",cancel,{signal});
    const adjust = () => {
      if (!dialog.open) return;
      cancel();
      select(selected);
    };
    window.addEventListener("resize",adjust,{signal});
    window.visualViewport?.addEventListener("resize",adjust,{signal});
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
    if (event.defaultPrevented || event.isComposing || event.altKey || event.ctrlKey || event.metaKey) return;
    if (grip && event.target === grip && ["ArrowUp","ArrowDown","Home","End"].includes(event.key)) {
      // Step from the last committed detent, even during a live resize.
      cancel();
      if (event.key === "Home" || event.key === "End") select(event.key === "Home" ? 0 : heights.length-1);
      else step(event.key === "ArrowUp" ? 1 : -1);
    } else if (scroller && ["PageUp","PageDown"].includes(event.key)) {
      scroller.scrollTop += (event.key === "PageUp" ? -1 : 1)*scroller.clientHeight;
    } else if (event.key === "Tab") {
      const items = [...dialog.querySelectorAll("button,input,select,textarea,[href],[tabindex]")].filter(el =>
        !el.matches(":disabled") && el.tabIndex >= 0 && !el.closest("[inert]") &&
        el.getClientRects().length && getComputedStyle(el).visibility === "visible");
      const i = items.indexOf(document.activeElement);
      const target = event.shiftKey ? (i <= 0 ? items.at(-1) : items[i-1]) : items[i+1] ?? items[0];
      (target ?? initial).focus();
    } else if (event.key === "Escape") dismiss();
    else return;
    event.preventDefault();
    event.stopPropagation();
  },{signal});
  dialog.addEventListener("cancel",event => { event.preventDefault(); dismiss(); },{signal});
  function backdrop(event) {
    if (event.target !== dialog) return false;
    const box = dialog.getBoundingClientRect();
    return event.clientX < box.left || event.clientX >= box.right || event.clientY < box.top || event.clientY >= box.bottom;
  }
  dialog.addEventListener("pointerdown",event => { outside = backdrop(event); },{signal});
  dialog.addEventListener("click",event => {
    if (dismissOutside && outside && backdrop(event)) dismiss();
    outside = false;
  },{signal});
  closeButton.addEventListener("click",dismiss,{signal});
  return {open, dismiss, get height() { return heights[selected]; }, destroy() {
    events.abort();
    dismiss();
  }};
}
