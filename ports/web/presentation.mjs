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

// Native modal dialogs handle background inertness and nesting. When a grip
// is supplied, use it to choose a height without moving focus out of the sheet.
export function mountPresentation(dialog, {initial, closeButton, grip, scroller, detents = [], spring,
  margin = 8, pullLimit = 112, onChange = () => {}, onDismiss = () => {}, dismissOutside = true}) {
  const heights = [...new Set(detents)].sort((a,b) => a-b);
  if (grip && (!heights.length || heights.some(h => !Number.isFinite(h) || h <= 0))) {
    throw new RangeError("Supply positive sheet heights");
  }
  if (![margin,pullLimit].every(n => Number.isFinite(n) && n>=0))
    throw new RangeError("Expected nonnegative sheet margin and pull limit");
  const win = dialog.ownerDocument.defaultView;
  const events = new AbortController();
  const {signal} = events;
  const motion = presentationMotion(dialog,signal,spring);
  let opener, presented = false, selected = 0, dragHeight, outside;
  let pull = 0, preview = 0;
  const sheet = grip && dialog.classList.contains("gl-sheet");
  function translate(offset) {
    if (pull===offset) return;
    pull = offset;
    if (offset) dialog.style.setProperty("--gl-sheet-pull",offset+"px");
    else dialog.style.removeProperty("--gl-sheet-pull");
  }
  const stops = () => {
    const limit = Math.max(1, (win.visualViewport?.height ?? win.innerHeight) - 2*margin);
    return [...new Set(heights.map(height => Math.min(height,limit)))];
  };
  function resize(pixels) {
    preview = pixels;
    dialog.style.height = pixels + "px";
    grip.setAttribute("aria-valuenow",String(Math.round(pixels)));
    grip.setAttribute("aria-valuetext",Math.round(pixels) + " pixels");
  }
  function select(index,settle = false) {
    const sizes = stops();
    const next = Math.max(0, Math.min(sizes.length-1,index));
    grip.setAttribute("aria-valuemin",String(Math.round(sizes[0])));
    grip.setAttribute("aria-valuemax",String(Math.round(sizes.at(-1))));
    // Commit the detent and accessible value once. Animate only the
    // difference between the released top edge and the committed one.
    const offset = pull + sizes[next] - preview;
    translate(0);
    resize(sizes[next]);
    if (settle && sheet) motion.slide(offset);
    else motion.stop();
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
      // A programmatic focus can inherit the dialog's keyboard ring on
      // touch. Keep focus for Escape and the next keyboard adjustment.
      if (sheet) grip.dataset.glGrip = "pointer";
      grip.focus({preventScroll:true,focusVisible:false});
      // Catch the visible edge if a second press interrupts the return.
      const offset = sheet ? motion.catchSlide() : 0;
      translate(offset);
      dragHeight = preview-offset;
      const sizes = stops();
      const beyond = dragHeight-Math.max(sizes[0],Math.min(sizes.at(-1),dragHeight));
      if (beyond && Math.abs(beyond)<pullLimit)
        dragHeight += beyond*Math.abs(beyond)/(pullLimit-Math.abs(beyond));
    },
    move({dy,axis}) {
      if (axis !== "y") return;
      const sizes = stops();
      const raw = dragHeight-dy;
      const height = Math.max(sizes[0],Math.min(sizes.at(-1),raw));
      if (height!==preview) resize(height);
      // A 42.5 pt downward pull displaced the iPad sheet about 31 pt.
      // Keep overscroll out of the detent list and the scrollable area.
      const excess = height-raw;
      translate(sheet && pullLimit && motion.enabled()
        ? excess*pullLimit/(pullLimit+Math.abs(excess)) : 0);
    },
    end() {
      const sizes = stops();
      select(sizes.reduce((best,h,i) => Math.abs(preview-h) < Math.abs(preview-sizes[best]) ? i : best,0),true);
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
    motion.enter(dialog.matches(".gl-sheet,.gl-cover"));
  }
  function finish(restore = false) {
    if (!presented) return;
    presented = false;
    motion.stop();
    cancel?.();
    translate(0);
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
    if (sheet && event.target === grip) grip.dataset.glGrip = "keyboard";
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
    if (sheet) {
      dialog.style.removeProperty("--gl-sheet-margin");
      dialog.style.removeProperty("--gl-sheet-tallest");
      grip.removeAttribute("data-gl-grip");
    }
  }};
}
