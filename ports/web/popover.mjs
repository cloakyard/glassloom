import {availableArea, intersect} from "./editing-viewport.mjs";
import {bindBackdropTap,dialogNavigation,dialogTabTarget,disabledRegion,preventReturnRepeat,touchActivation,trackComposition} from "./contact.mjs";
import {menuAnchor,menuRect,touchMenuPosition} from "./menu-motion.mjs";
import {modalFocusReturn,presentationMotion} from "./presentation.mjs";
import {mountMediaSlider} from "./media-slider.mjs";
import {mountGlassButton} from "./button.mjs";

// Match GlassPopover's logical edges, gap and fallback order. Use viewport
// coordinates throughout so a native top-layer dialog escapes clipped parents.
function place(anchor, width, height, box, edge, rtl) {
  const [leading, trailing] = rtl ? ["right", "left"] : ["left", "right"];
  const sides = {
    bottom: ["bottom", "top", trailing, leading],
    top: ["top", "bottom", trailing, leading],
    leading: [leading, trailing, "bottom", "top"],
    trailing: [trailing, leading, "bottom", "top"],
  };
  if (!Object.hasOwn(sides, edge)) throw new RangeError("Unknown popover edge");
  const centerX = (anchor.left + anchor.right) / 2;
  const centerY = (anchor.top + anchor.bottom) / 2;
  const clamp = (n, min, max) => Math.max(min, Math.min(n, max));
  const x = clamp(centerX - width / 2, box.left, box.right - width);
  const y = clamp(centerY - height / 2, box.top, box.bottom - height);
  for (const side of sides[edge]) {
    const left = side === "right" ? anchor.right + 13 : side === "left" ? anchor.left - width - 13 : x;
    const top = side === "bottom" ? anchor.bottom + 13 : side === "top" ? anchor.top - height - 13 : y;
    if (left >= box.left && left + width <= box.right && top >= box.top && top + height <= box.bottom) {
      return {side, left, top};
    }
  }
  return {side: "center", left: x, top: y};
}

// The 13px gap fits one rounded arrow. Keep its shoulders on the straight
// edge even if the panel shifts against a window corner. A clipped anchor
// must still overlap the tip. Never point at a neighboring control.
function arrowPosition(panel,anchor,width,height) {
  const {side,left,top} = panel;
  if (!anchor || side==="center") return;
  const vertical = side==="top" || side==="bottom";
  const length = vertical ? width : height;
  if (length<68) return;
  const start = vertical ? anchor.left-left : anchor.top-top;
  const end = vertical ? anchor.right-left : anchor.bottom-top;
  const inset = Math.min(40,length/2);
  const center = Math.max(inset,Math.min(length-inset,(start+end)/2));
  if (center<start || center>end) return;
  const x = vertical ? center : side==="left" ? width : 0;
  const y = vertical ? side==="top" ? height : 0 : center;
  return {origin:x+"px "+y+"px",position:
    (left+x-(vertical ? 16 : side==="right" ? 13 : 0))+"px "+
    (top+y-(vertical ? side==="bottom" ? 13 : 0 : 16))+"px"};
}

// One profile, rotated to the panel edge. Keep the mask and rim separate
// so custom panel colors carry through the arrow in both appearances.
function paintArrow(style,side) {
  const vertical = side==="top" || side==="bottom";
  const transform = {top:"",bottom:"translate(32 13) rotate(180)",
    left:"translate(0 32) rotate(-90)",right:"translate(13 0) rotate(90)"}[side];
  const image = attrs => `url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='${vertical?32:13}' height='${vertical?13:32}'%3E%3Cpath transform='${transform}' d='M0 0C5 0 6 3 14 12Q16 14 18 12C26 3 27 0 32 0' ${attrs}/%3E%3C/svg%3E")`;
  style.setProperty("--gl-arrow-mask",image(""));
  style.setProperty("--gl-arrow-line",image("fill='none' stroke='%23888' stroke-opacity='.4' stroke-width='1.4'"));
}

// A proxy can be visible while its source group is collapsed. Check the
// command itself and explicit availability on its ancestors, not its size.
export function commandAvailable(command) {
  return command.isConnected && !command.hidden && !command.matches(":disabled") && !disabledRegion(command);
}

// Track roughly one CSS pixel of movement for a partially clipped 44px
// launcher too. A single 100% threshold cannot see it move along a clip.
const positionThresholds = Array.from({length:65}, (_,i) => i/64);
let nextPopover = 0;
// showModal blurs the source synchronously, sometimes without a relatedTarget.
// Only suspend a blur commit when the caller requested a round trip.
const transfers = new WeakSet();
export const openingPopoverFrom = field => transfers.has(field);

// Only the window holding keyboard focus receives the final blur and
// Escape. Listen in same-origin editors for the lifetime of this opening.
function trackEditors(dialog,dismiss,deactivate,signal) {
  const doc = dialog.ownerDocument, win = doc.defaultView;
  let child, check;
  function watch() {
    child?.abort();
    child = null;
    if (!dialog.open || signal.aborted) return;
    function visit(parent) {
      for (const element of parent.querySelectorAll("iframe")) {
        const {signal} = child ??= new AbortController();
        element.addEventListener("load",watch,{signal});
        const frame = element.contentDocument;
        const nested = frame?.defaultView;
        if (!nested) continue;
        nested.addEventListener("blur",blur,{signal});
        const composing = trackComposition(frame,signal);
        nested.addEventListener("keydown",event => {
          if (event.key !== "Escape" || event.repeat || event.shiftKey ||
              !dialogNavigation(event) || composing(event) || !frame.hasFocus()) return;
          // A Help panel may own its own editor inside another panel.
          // Never let an outer listener dismiss the wrong dialog.
          if (event.target.type === "search" && event.target.value) return;
          // The innermost frame can be inside another document's modal.
          // Check every intervening document before claiming its Escape.
          for (let current = frame; current !== doc;) {
            if (current.querySelector(":modal,:popover-open")) return;
            const host = current.defaultView?.frameElement;
            if (!host || (host.ownerDocument === doc &&
                host.closest("dialog[open],:popover-open") !== dialog)) return;
            current = host.ownerDocument;
          }
          event.preventDefault();
          dismiss("escape");
        },{signal});
        visit(frame);
      }
    }
    visit(dialog);
    if (child && deactivate) {
      watchAncestors(child.signal);
      if (doc.hasFocus()) checkEditor();
    }
  }
  // An opaque editor cannot tell us it lost focus. A same-origin ancestor
  // can observe even a short departure to a peer field between two checks.
  // Finish the focus transfer before closing, even if focus has come back.
  function watchAncestors(lifetime) {
    for (let host = win.frameElement; host; host = host.ownerDocument.defaultView?.frameElement) {
      host.ownerDocument.addEventListener("focus",event => {
        if (!event.isTrusted || event.target === host || doc.hasFocus()) return;
        win.queueMicrotask(() => {
          if (signal.aborted || !dialog.open) return;
          // A control about to disappear has regained focus. Restore the
          // launcher only in this case, never over a newly focused editor.
          if (doc.hasFocus() && dialog.contains(dialog.getRootNode().activeElement)) dismiss("deactivate");
          else deactivate();
        });
      },{capture:true,signal:lifetime});
    }
  }
  // Retain the host-only check for departures we cannot observe directly.
  function checkEditor() {
    if (check !== undefined) return;
    let node = dialog.getRootNode().activeElement;
    if (!dialog.contains(node)) return;
    while (node?.localName === "iframe") {
      const frame = node.contentDocument;
      if (!frame) {
        check = win.setTimeout(() => {
          check = undefined;
          if (!dialog.open || signal.aborted) return;
          if (!doc.hasFocus()) return deactivate();
          checkEditor();
        },100);
        return;
      }
      node = frame.activeElement;
    }
  }
  function blur() {
    if (!dialog.querySelector("iframe")) return deactivate?.();
    // Firefox exposes the new active frame after the blur handler.
    win.clearTimeout(check);
    check = win.setTimeout(() => {
      check = undefined;
      if (!dialog.open || signal.aborted) return;
      if (!doc.hasFocus()) return deactivate?.();
      // Catch frames inserted after the panel opened.
      const active = dialog.getRootNode().activeElement;
      if (active?.localName === "iframe" && dialog.contains(active)) watch();
    },0);
  }
  // A Help panel can mount its first editor after onShow. Its load
  // precedes the deferred blur check, even for an immediate focus.
  dialog.addEventListener("load",event => {
    if (!child && event.target.localName === "iframe") watch();
  },{capture:true,signal});
  win.addEventListener("blur",blur,{signal});
  signal.addEventListener("abort",() => {
    win.clearTimeout(check);
    child?.abort();
  },{once:true});
  watch();
}

// Match the resting opacity curve in crates/glassloom/src/popover/motion.rs.
// On reversal read the painted value before stopping the previous effect.
function panelFeedback(dialog,signal) {
  const win = dialog.ownerDocument.defaultView;
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  let effect, leaving;
  function stop() {
    if (!effect) return;
    effect.onfinish = effect.oncancel = null;
    effect.cancel();
    effect = undefined;
    reduced.removeEventListener("change",stop);
    if (leaving) {
      dialog.classList.remove("gl-popover-return");
      // A host writing dialog.inert = true (including in onClose) owns
      // the resulting empty attribute. Remove only our temporary value.
      if (dialog.getAttribute("inert")==="inert") dialog.removeAttribute("inert");
      leaving = false;
    }
  }
  signal.addEventListener("abort",stop,{once:true});
  // A host can call showModal() directly before a return has finished.
  dialog.addEventListener("beforetoggle",event => {
    if (leaving && event.newState==="open") stop();
  },{signal});
  const enabled = () => !signal.aborted && !reduced.matches && dialog.animate && dialog.isConnected;
  function read() {
    const style = win.getComputedStyle(dialog);
    return {opacity:style.opacity,scale:style.scale};
  }
  function fade(from,to,duration) {
    // Linear time, cubic smoothstep. Hold a finished exit at zero until
    // the finish callback removes its temporary paint.
    effect = dialog.animate([from,to],{duration,easing:"cubic-bezier(.333333,0,.666667,1)",
      fill:leaving ? "forwards" : "none"});
    effect.onfinish = effect.oncancel = stop;
    reduced.addEventListener("change",stop);
  }
  return {
    resume() {
      const current = leaving && read();
      stop();
      return current;
    },
    enter(current) {
      if (enabled()) fade(current || {opacity:0},{},195);
    },
    closing(reason) {
      // Never prolong display of another document or an editing session.
      const current = (reason==="escape" || reason==="outside") && dialog.open &&
        enabled() && "inert" in dialog && !dialog.inert &&
        !dialog.querySelector("iframe,object,embed,input,textarea,[contenteditable]") &&
        {paint:read(),box:dialog.getBoundingClientRect()};
      stop();
      return current;
    },
    leave({paint,box}) {
      if (!Number(paint.opacity) || !enabled() || dialog.open || dialog.inert) return;
      // The actual modal is already closed. Preserve only its inert paint,
      // without cloning the caller's controls, IDs or event handlers.
      leaving = true;
      dialog.setAttribute("inert","inert");
      dialog.classList.add("gl-popover-return");
      fade(paint,{opacity:0,scale:paint.scale},135);
      // Leaving the top layer can place a fixed dialog inside a transformed
      // ancestor. Drop displaced paint before its first frame. Compare after
      // restoring the touch scale so an interrupted lift keeps its return.
      const next = dialog.getBoundingClientRect();
      if (["left","top","width","height"].some(k => Math.abs(box[k]-next[k])>.5)) stop();
    },
  };
}

export function mountPopover(options) {
  return bindPopover(options);
}

function bindPopover({opener, dialog, boundary, initial, fallbackFocus, edge = "bottom",
  adaptive = false, arrow = !adaptive, spring, preserveFocus, onOpen, onShow, onClose, onDeactivate,
  onMenuPosition}, feedback = false) {
  const events = new AbortController();
  const options = {signal: events.signal};
  const win = opener.ownerDocument.defaultView;
  let frame = 0, active = false, opening, closing = false, reopen, source, returnFocus, tracking, motion, paintedSide;
  const transition = feedback && !spring ? panelFeedback(dialog,events.signal) : null;
  const movement = new Map();
  function unwatch() {
    for (const observer of movement.values()) observer.disconnect();
    movement.clear();
  }
  function dismiss(reason = "action") {
    // showModal dispatches focus synchronously. A host can replace the
    // selection before it returns, while the dialog is still opening.
    if (opening) { opening.reason ??= reason; return; }
    if (!active) return;
    active = false;
    resetBackdrop();
    const exiting = transition?.closing(reason);
    motion?.stop();
    win.cancelAnimationFrame(frame);
    frame = 0;
    tracking?.abort();
    tracking = undefined;
    unwatch();
    visibility.disconnect();
    const previous = source, restore = returnFocus;
    source = returnFocus = undefined;
    // Native close can synchronously restore focus and replace this
    // controller. Do not overwrite the next owner's accessibility state.
    opener.setAttribute("aria-expanded", "false");
    // Focus callbacks can reopen the *same* popover synchronously. Finish
    // the old draft before the next onOpen initializes its replacement.
    closing = true;
    try {
      if (dialog.open) dialog.close(reason);
      if (exiting) transition.leave(exiting);
      const target = reason === "anchorHidden" || !commandAvailable(opener) || !opener.getClientRects().length
        ? fallbackFocus : opener;
      restore(previous && commandAvailable(previous) && previous.getClientRects().length ? previous : target);
      onClose?.(reason);
    } finally {
      closing = false;
      const next = reopen;
      reopen = undefined;
      next?.();
    }
  }
  const visibility = new win.IntersectionObserver(entries => {
    if (!entries.at(-1).isIntersecting) dismiss("anchorHidden");
  });
  function position() {
    frame = 0;
    if (!active) return;
    try { followAnchor(); }
    catch (error) {
      dismiss("error");
      throw error;
    }
  }
  function schedule() {
    if (active && !frame) frame = win.requestAnimationFrame(position);
  }
  // A ResizeObserver misses translation and layout shifts that preserve
  // the launcher's size. Trim the observation root to the last launcher
  // box so moving out of it requests a new placement, even without scroll.
  function watchPosition(node,rect) {
    const page = opener.ownerDocument.documentElement;
    const margins = [rect.top, page.clientWidth - rect.right, page.clientHeight - rect.bottom, rect.left];
    const rootMargin = margins.map(value => -Math.floor(value)+"px").join(" ");
    const observer = new win.IntersectionObserver(entries => {
      if (movement.get(node) !== observer) return;
      // The initial notification can already be clipped by a scroll
      // container. Compare actual edges rather than rearming indefinitely.
      const next = entries.at(-1).boundingClientRect;
      if (["left","right","top","bottom"].some(edge => Math.abs(next[edge]-rect[edge]) >= 1)) schedule();
    }, {rootMargin, threshold:positionThresholds});
    movement.set(node,observer);
    observer.observe(node);
  }
  function watchSpace() {
    if (tracking) return;
    tracking = new AbortController();
    const {signal} = tracking;
    trackEditors(dialog,dismiss,onDeactivate,signal);
    const size = new win.ResizeObserver(schedule);
    size.observe(dialog);
    size.observe(opener);
    if (boundary) size.observe(boundary);
    const direction = new win.MutationObserver(schedule);
    for (let node = opener; node; node = node.parentElement ?? node.getRootNode().host) {
      direction.observe(node,{attributes:true,attributeFilter:["dir"]});
    }
    signal.addEventListener("abort", () => direction.disconnect(), {once:true});
    signal.addEventListener("abort", () => size.disconnect(), {once:true});
    win.addEventListener("scroll",schedule,{signal,capture:true,passive:true});
    win.addEventListener("resize", schedule, {signal});
    win.visualViewport?.addEventListener("resize", schedule, {signal});
    win.visualViewport?.addEventListener("scroll", schedule, {signal});
    win.navigator.virtualKeyboard?.addEventListener("geometrychange", schedule, {signal});
  }
  function followAnchor() {
    if (!dialog.open || !dialog.isConnected) return dismiss("closed");
    const limit = boundary?.getBoundingClientRect();
    const zoom = dialog.currentCSSZoom || 1;
    const area = menuRect(availableArea(win,limit,adaptive),zoom);
    const preferred = typeof edge === "function" ? edge() : edge;
    const centered = preferred === "center";
    watchSpace();
    unwatch();
    const rect = centered ? null : menuAnchor(opener);
    if (rect) watchPosition(opener,rect);
    if (limit && boundary!==opener) watchPosition(boundary,limit);
    let anchor = rect && intersect(area,menuRect(rect,zoom));
    if (anchor && (anchor.left >= anchor.right || anchor.top >= anchor.bottom)) {
      // Zoom or a keyboard can cover the launcher without removing it.
      // Keep the live search and its selection until the rail reappears.
      // The visibility observer still dismisses a lost layout anchor.
      if (!adaptive || !opener.getClientRects().length) return dismiss("anchorHidden");
      anchor = null;
    }
    if (area.right <= area.left || area.bottom <= area.top) return;
    const margin = Math.min(8, (area.right-area.left)/4, (area.bottom-area.top)/4);
    const box = {left: area.left + margin, top: area.top + margin,
      right: area.right - margin, bottom: area.bottom - margin};
    const set = (name, value) => {
      if (dialog.style[name] !== value + "px") dialog.style[name] = value + "px";
    };
    set("maxWidth", box.right - box.left);
    set("maxHeight", box.bottom - box.top);
    // A touch reveal scales around the attachment. Measure its settled
    // border box so a viewport change cannot feed that scale into layout.
    let width, height;
    if (motion && dialog.classList.contains("gl-anchored")) {
      const style = win.getComputedStyle(dialog);
      width = parseFloat(style.width);
      height = parseFloat(style.height);
    }
    if (!width || !height) ({width,height} = menuRect(dialog.getBoundingClientRect(),zoom));
    const touchMenu = anchor && dialog.hasAttribute("data-gl-touch") && opener.hasAttribute("data-gl-menu-trigger");
    const panel = touchMenu ? touchMenuPosition(anchor,width,height,box) : anchor
      ? place(anchor, width, height, box, preferred, win.getComputedStyle(opener).direction === "rtl")
      : {side:"center", left:(box.left+box.right-width)/2, top:(box.top+box.bottom-height)/2};
    set("left", panel.left);
    set("top", panel.top);
    if (dialog.dataset.side !== panel.side) dialog.dataset.side = panel.side;
    // A viewport shift can flip the reveal without changing either
    // box's size. Rebase the existing mask and return on the same frame.
    if (touchMenu) onMenuPosition?.(rect);
    const tip = arrow && !opener.hasAttribute("data-gl-menu-trigger") && arrowPosition(panel,anchor,width,height);
    dialog.classList.toggle("gl-anchored",!!tip);
    if (tip) {
      if (paintedSide !== panel.side) {
        paintArrow(dialog.style,panel.side);
        paintedSide = panel.side;
      }
      dialog.style.setProperty("--gl-arrow",tip.position);
      dialog.style.setProperty("--gl-anchor",tip.origin);
    } else motion?.stop();
  }
  const touched = touchActivation(opener, events.signal);
  // A launcher can temporarily borrow focus from a draft, like a
  // keyboard shortcut. Keep it in the field through the button's default
  // mousedown so showModal can save its native selection on activation.
  function editing() {
    if (!preserveFocus) return;
    const field = opener.getRootNode().activeElement;
    if (field && preserveFocus(field)) return field;
  }
  if (preserveFocus) opener.addEventListener("mousedown", event => {
    if (event.button === 0 && editing()) event.preventDefault();
  },options);
  function open(event) {
    if (closing || opening?.reason != null) { reopen = () => open(event); return; }
    if (opening) return;
    // A native form can close the previous session before its queued
    // close event arrives. Finish it without losing the new activation.
    if (active && !dialog.open) dismiss("closed");
    if (event?.defaultPrevented || active || events.signal.aborted || !commandAvailable(opener) || !opener.getClientRects().length) return;
    source = event?.returnFocus ?? editing();
    if (!source) opener.focus({preventScroll: true});
    if (active || events.signal.aborted || !commandAvailable(opener)) return;
    const current = transition?.resume();
    dialog.toggleAttribute("data-gl-touch",touched(event));
    const pending = opening = {};
    try {
      onOpen?.();
      if (events.signal.aborted) return;
      returnFocus = modalFocusReturn(dialog);
      if (pending.reason == null) {
        const returning = source;
        if (returning) transfers.add(returning);
        try { dialog.showModal(); }
        finally { if (returning) transfers.delete(returning); }
      }
    } finally { opening = undefined; }
    if (events.signal.aborted) return dialog.close();
    active = true;
    if (pending.reason != null) return dismiss(pending.reason);
    if (!dialog.open) return dismiss("closed");
    opener.setAttribute("aria-expanded", "true");
    visibility.observe(opener);
    position();
    if (active && !current && dialog.hasAttribute("data-gl-touch") && dialog.classList.contains("gl-anchored")) {
      motion ??= presentationMotion(dialog,events.signal,spring);
      motion.enter();
    } else if (active && event?.isTrusted) transition?.enter(current);
    if (active) onShow?.(menuAnchor(opener),opener);
    if (active) initial?.focus({preventScroll: true});
  }
  // Link the opener before exposing the popup. WebKitGTK with Orca can
  // lose the accessible target on focus return without this relationship.
  const attributes = ["aria-haspopup", "aria-expanded", "aria-controls"].map(name => [name, opener.getAttribute(name)]);
  const originalId = dialog.getAttribute("id");
  if (!originalId) {
    let id;
    do { id = "gl-popover-" + ++nextPopover; }
    while (dialog.getRootNode().getElementById?.(id) || dialog.ownerDocument.getElementById(id));
    dialog.id = id;
  }
  dialog.classList.add("gl-popover");
  opener.setAttribute("aria-controls", dialog.id);
  opener.setAttribute("aria-haspopup", "dialog");
  opener.setAttribute("aria-expanded", "false");
  opener.addEventListener("keydown",preventReturnRepeat,options);
  opener.addEventListener("click", open, options);
  dialog.addEventListener("close", () => { if (!dialog.open) dismiss("closed"); }, options);
  dialog.addEventListener("cancel", event => {
    event.preventDefault();
    dismiss("escape");
  }, options);
  const resetBackdrop = bindBackdropTap(dialog,events.signal,() => dismiss("outside"));
  const composing = trackComposition(dialog,events.signal);
  dialog.addEventListener("keydown", event => {
    if (!dialog.open || event.target.closest("dialog") !== dialog || composing(event)) return;
    // Leave repeated line breaks in a text editor to the browser.
    if (event.target.localName==="button") preventReturnRepeat(event);
    if (event.key !== "Tab" || !dialogNavigation(event)) return;
    // Let the browser traverse embedded documents and native radio groups.
    if (dialog.querySelector('iframe,input[type="radio"]')) return;
    const next = dialogTabTarget(dialog,event.shiftKey);
    if (next) {
      event.preventDefault();
      next.focus();
    }
  }, options);
  return {open, dismiss, reposition:schedule, destroy() {
    events.abort();
    dismiss("destroy");
    dialog.removeAttribute("data-gl-touch");
    dialog.classList.remove("gl-popover","gl-anchored");
    for (const name of ["--gl-anchor","--gl-arrow","--gl-arrow-mask","--gl-arrow-line"]) dialog.style.removeProperty(name);
    for (const [name, value] of attributes) {
      if (value === null) opener.removeAttribute(name);
      else opener.setAttribute(name, value);
    }
    if (originalId === null) dialog.removeAttribute("id");
    else dialog.id = originalId;
  }};
}

function rgba(value) {
  if (!Array.isArray(value) || value.length !== 4 ||
      !Array.from(value).every(byte => Number.isInteger(byte) && byte >= 0 && byte <= 255)) {
    throw new RangeError("Expected four sRGB and opacity bytes");
  }
  return [...value];
}

// Live edits belong to one presentation. Only Done replaces the saved color.
export function mountColorPicker({opener, label, value, supportsOpacity = true, onChange, onCommit, ...placement}) {
  let saved = rgba(value), draft = [...saved];
  const element = (name, text) => {
    const node = opener.ownerDocument.createElement(name);
    if (text) node.textContent = text;
    return node;
  };
  const dialog = element("dialog");
  dialog.className = "gl-color-picker";
  dialog.setAttribute("aria-label", label);
  dialog.append(element("strong", label));
  opener.ownerDocument.body.append(dialog);
  const channels = ["Red", "Green", "Blue", "Opacity"].map((name, index) => {
    const row = element("label", name);
    const slider = element("input");
    slider.type = "range";
    slider.max = "255";
    slider.setAttribute("aria-label", name);
    const number = element("span");
    number.setAttribute("aria-hidden", "true");
    const track = element("span");
    track.append(slider);
    row.append(track, number);
    dialog.append(row);
    const control = mountMediaSlider(slider);
    function readout() {
      if (number.textContent === slider.value) return;
      number.textContent = slider.value;
      slider.setAttribute("aria-valuetext",slider.value+" of 255");
    }
    slider.addEventListener("input", () => {
      if (!dialog.open || row.hidden) return;
      draft[index] = slider.valueAsNumber;
      readout();
      onChange?.([...draft]);
    });
    return {row, slider, control, readout};
  });
  function displayDraft() {
    channels.forEach(({control, readout}, i) => {
      control.setValue(draft[i]);
      readout();
    });
  }
  const actions = element("div");
  dialog.append(actions);
  const buttons = ["Cancel","Done"].map((text,index) => {
    const button = element("button");
    button.append(element("span",text));
    actions.append(button);
    const control = mountGlassButton(button,{escapeOwner:dialog});
    button.addEventListener("click", () => panel.dismiss(index ? "commit" : "cancel"));
    return control;
  });
  const panel = mountPopover({...placement, opener, dialog, initial: channels[0].slider,
    onOpen() {
      draft = [...saved];
      const alpha = typeof supportsOpacity === "function" ? supportsOpacity() : supportsOpacity;
      channels[3].row.hidden = !alpha;
      if (!alpha) draft[3] = 255;
      displayDraft();
    },
    onShow(...args) {
      // A host reacting to an RGB-only preview can call setValue or
      // cancel synchronously. The panel must already own this edit.
      if (draft[3] !== saved[3]) onChange?.([...draft]);
      if (dialog.open) placement.onShow?.(...args);
    },
    onClose(reason) {
      for (const channel of channels) channel.control.cancel();
      for (const button of buttons) button.cancel();
      if (reason === "commit") {
        saved = [...draft];
        onCommit?.([...saved]);
      } else if (draft.some((v, i) => v !== saved[i])) {
        draft = [...saved];
        onChange?.([...draft]);
      }
    },
  });
  return {open: panel.open, cancel: () => panel.dismiss("cancel"), get value() { return [...saved]; },
    setValue(next) {
      saved = rgba(next);
      draft = [...saved];
      // Revoke channel previews before closing. Blur would otherwise send
      // the previous color back to the owner as a new edit.
      displayDraft();
      panel.dismiss("reset");
    },
    destroy() {
      panel.destroy();
      for (const channel of channels) channel.control.destroy();
      for (const button of buttons) button.destroy();
      dialog.remove();
    }};
}

// A help anchor keeps its native destination, modified clicks and context
// menu. A button opens a local popover with the same glass face.
export function mountHelpLink({opener, dialog, label, done, invalidate, ...placement}) {
  const link = opener.localName === "a";
  if (!label?.trim() || opener.classList.contains("gl-button") ||
      (link ? dialog || done : opener.localName !== "button" || !done || !dialog?.contains(done)))
    throw new TypeError("Expected a named help link or a help button with a dialog and dismissal button");
  const nodes = link ? [opener] : [opener,dialog];
  const before = nodes.map(el => [el.getAttribute("aria-label"),el.getAttribute("aria-labelledby")]);
  const original = [...opener.childNodes];
  const styled = opener.classList.contains("gl-help-link");
  const needsType = !link && !opener.hasAttribute("type");
  if (needsType) opener.type = "button";
  opener.classList.add("gl-help-link");
  // aria-labelledby would override this name in the accessibility tree.
  for (const el of nodes) {
    el.removeAttribute("aria-labelledby");
    el.setAttribute("aria-label", label);
  }
  const face = opener.ownerDocument.createElement("span");
  // The opener supplies the accessible name. Exposing the glyph makes
  // WebKit report the ink bounds instead of the full circular target.
  face.setAttribute("aria-hidden", "true");
  face.textContent = "?";
  opener.replaceChildren(face);
  const button = mountGlassButton(opener,{invalidate,navigation:true});
  // Opt into the shared return without changing menus, pickers or custom springs.
  const popup = link ? null : bindPopover({opener, dialog, initial: done, ...placement},true);
  function finish(event) {
    if (!event.defaultPrevented && commandAvailable(done)) popup.dismiss("done");
  }
  function focusLink(event) {
    // WebKit may otherwise leave focus behind in the preceding editor
    // when returning from a help tab. Leave modified navigation alone.
    if (!event.defaultPrevented && !event.metaKey && !event.ctrlKey && !event.shiftKey &&
        !event.altKey && opener.hasAttribute("href") && commandAvailable(opener))
      opener.focus({preventScroll:true});
  }
  if (link) opener.addEventListener("click", focusLink);
  else done.addEventListener("click", finish);
  let destroyed = false;
  return {...popup,layer:button.layer,destroy() {
    if (destroyed) return;
    destroyed = true;
    if (link) opener.removeEventListener("click", focusLink);
    else done.removeEventListener("click", finish);
    popup?.destroy();
    button.destroy();
    opener.replaceChildren(...original);
    if (!styled) opener.classList.remove("gl-help-link");
    if (needsType) opener.removeAttribute("type");
    for (const [i, el] of nodes.entries()) {
      const [name,by] = before[i];
      if (name === null) el.removeAttribute("aria-label");
      else el.setAttribute("aria-label", name);
      if (by !== null) el.setAttribute("aria-labelledby", by);
    }
  }};
}
