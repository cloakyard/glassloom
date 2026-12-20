import {touchActivation} from "./contact.mjs";
import {mountTouchSlider} from "./slider.mjs";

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

function intersect(a, b) {
  return {left: Math.max(a.left, b.left), top: Math.max(a.top, b.top),
    right: Math.min(a.right, b.right), bottom: Math.min(a.bottom, b.bottom)};
}

// A keyboard can shrink the visual viewport, overlay it, or do both.
// Intersect first so we never subtract a keyboard height twice.
function availableArea(win, boundary) {
  const viewport = win.visualViewport;
  const left = viewport?.offsetLeft ?? 0, top = viewport?.offsetTop ?? 0;
  const screen = {left, top, right: left + (viewport?.width ?? win.innerWidth),
    bottom: top + (viewport?.height ?? win.innerHeight)};
  const area = boundary ? intersect(screen, boundary.getBoundingClientRect()) : screen;
  const keys = win.navigator.virtualKeyboard?.boundingRect;
  if (keys?.height && keys.left < area.right && keys.right > area.left &&
      keys.top < area.bottom && keys.bottom > area.top) {
    if (keys.top - area.top >= area.bottom - keys.bottom) area.bottom = keys.top;
    else area.top = keys.bottom;
  }
  return area;
}

let nextPopover = 0;

export function mountPopover({opener, dialog, boundary, initial, fallbackFocus, edge = "bottom", onOpen, onClose}) {
  const events = new AbortController();
  const options = {signal: events.signal};
  const win = opener.ownerDocument.defaultView;
  let frame = 0, active = false, source, tracking;
  function dismiss(reason = "action") {
    if (!active) return;
    active = false;
    win.cancelAnimationFrame(frame);
    frame = 0;
    tracking?.abort();
    tracking = undefined;
    visibility.disconnect();
    const previous = source;
    source = undefined;
    if (dialog.open) dialog.close(reason);
    opener.setAttribute("aria-expanded", "false");
    const target = reason === "anchorHidden" || opener.disabled || !opener.getClientRects().length
      ? fallbackFocus : opener;
    const restore = previous?.isConnected && !previous.matches(":disabled") &&
      !previous.closest("[inert]") && previous.getClientRects().length ? previous : target;
    restore?.focus({preventScroll: true});
    onClose?.(reason);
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
  // A centered catalog is independent of its launcher's position. Only
  // changes to the available space need another layout measurement.
  function watchSpace() {
    if (tracking) return;
    tracking = new AbortController();
    const {signal} = tracking;
    const size = new win.ResizeObserver(schedule);
    size.observe(dialog);
    signal.addEventListener("abort", () => size.disconnect(), {once:true});
    win.addEventListener("resize", schedule, {signal});
    win.visualViewport?.addEventListener("resize", schedule, {signal});
    win.visualViewport?.addEventListener("scroll", schedule, {signal});
    win.navigator.virtualKeyboard?.addEventListener("geometrychange", schedule, {signal});
  }
  function followAnchor() {
    if (!dialog.open || !dialog.isConnected) return dismiss("closed");
    const area = availableArea(win,boundary);
    const preferred = typeof edge === "function" ? edge() : edge;
    const centered = preferred === "center";
    if (centered && !boundary) watchSpace();
    else if (tracking) {
      tracking.abort();
      tracking = undefined;
    }
    const anchor = centered ? null : intersect(area, opener.getBoundingClientRect());
    if (anchor && (anchor.left >= anchor.right || anchor.top >= anchor.bottom)) return dismiss("anchorHidden");
    if (area.right <= area.left || area.bottom <= area.top) return;
    const margin = Math.min(8, (area.right-area.left)/4, (area.bottom-area.top)/4);
    const box = {left: area.left + margin, top: area.top + margin,
      right: area.right - margin, bottom: area.bottom - margin};
    const set = (name, value) => {
      if (dialog.style[name] !== value + "px") dialog.style[name] = value + "px";
    };
    set("maxWidth", box.right - box.left);
    set("maxHeight", box.bottom - box.top);
    const {width, height} = dialog.getBoundingClientRect();
    const panel = anchor
      ? place(anchor, width, height, box, preferred, win.getComputedStyle(opener).direction === "rtl")
      : {side:"center", left:(box.left+box.right-width)/2, top:(box.top+box.bottom-height)/2};
    set("left", panel.left);
    set("top", panel.top);
    if (dialog.dataset.side !== panel.side) dialog.dataset.side = panel.side;
    // A moving opener can change position without resizing or scrolling.
    if (!centered || boundary) schedule();
  }
  const touched = touchActivation(opener, events.signal);
  function open(event) {
    if (active || events.signal.aborted || opener.disabled || !opener.getClientRects().length) return;
    source = event?.returnFocus;
    if (!source) opener.focus({preventScroll: true});
    if (events.signal.aborted) return;
    dialog.toggleAttribute("data-gl-touch",touched(event));
    onOpen?.();
    if (events.signal.aborted) return;
    dialog.showModal();
    if (events.signal.aborted) return dialog.close();
    active = true;
    opener.setAttribute("aria-expanded", "true");
    visibility.observe(opener);
    position();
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
  opener.addEventListener("click", open, options);
  dialog.addEventListener("close", () => { if (!dialog.open) dismiss("closed"); }, options);
  dialog.addEventListener("cancel", event => {
    event.preventDefault();
    dismiss("escape");
  }, options);
  dialog.addEventListener("click", event => {
    if (event.target !== dialog) return;
    const {left, top, right, bottom} = dialog.getBoundingClientRect();
    if (event.clientX < left || event.clientX >= right || event.clientY < top || event.clientY >= bottom) {
      event.preventDefault();
      dismiss("outside");
    }
  }, options);
  dialog.addEventListener("keydown", event => {
    if (event.key !== "Tab" || event.ctrlKey || event.altKey || event.metaKey || event.defaultPrevented) return;
    const stops = [...dialog.querySelectorAll("button,input,select,textarea,a[href],[tabindex]")]
      .filter(el => el.tabIndex >= 0 && !el.matches(":disabled") && !el.closest("[inert]") &&
        el.getClientRects().length && getComputedStyle(el).visibility === "visible");
    if (stops.length && event.target === stops.at(event.shiftKey ? 0 : -1)) {
      event.preventDefault();
      stops.at(event.shiftKey ? -1 : 0).focus();
    }
  }, options);
  return {open, dismiss, reposition:schedule, destroy() {
    events.abort();
    dismiss("destroy");
    dialog.removeAttribute("data-gl-touch");
    dialog.classList.remove("gl-popover");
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
  const channels = ["Red", "Green", "Blue", "Opacity"].map((name, index) => {
    const row = element("label", name);
    const slider = element("input");
    slider.type = "range";
    slider.max = "255";
    slider.setAttribute("aria-label", name);
    const number = element("span");
    number.setAttribute("aria-hidden", "true");
    row.append(slider, number);
    dialog.append(row);
    slider.addEventListener("input", () => {
      draft[index] = slider.valueAsNumber;
      number.textContent = slider.value;
      onChange?.([...draft]);
    });
    return {row, slider, number, touch:mountTouchSlider(slider)};
  });
  function displayDraft() {
    channels.forEach(({touch, number}, i) => {
      touch.setValue(draft[i]);
      number.textContent = String(draft[i]);
    });
  }
  const actions = element("div"), cancel = element("button", "Cancel"), done = element("button", "Done");
  actions.append(cancel, done);
  dialog.append(actions);
  opener.ownerDocument.body.append(dialog);
  const panel = mountPopover({...placement, opener, dialog, initial: channels[0].slider,
    onOpen() {
      draft = [...saved];
      const alpha = typeof supportsOpacity === "function" ? supportsOpacity() : supportsOpacity;
      channels[3].row.hidden = !alpha;
      if (!alpha) draft[3] = 255;
      displayDraft();
      if (draft[3] !== saved[3]) onChange?.([...draft]);
    },
    onClose(reason) {
      for (const channel of channels) channel.touch.cancel();
      if (reason === "commit") {
        saved = [...draft];
        onCommit?.([...saved]);
      } else if (draft.some((v, i) => v !== saved[i])) {
        draft = [...saved];
        onChange?.([...draft]);
      }
    },
  });
  done.addEventListener("click", () => panel.dismiss("commit"));
  cancel.addEventListener("click", () => panel.dismiss("cancel"));
  return {open: panel.open, cancel: () => panel.dismiss("cancel"), get value() { return [...saved]; },
    setValue(next) {
      saved = rgba(next);
      draft = [...saved];
      // Revoke channel previews before closing. Blur would otherwise send
      // the previous color back to the owner as a new edit.
      displayDraft();
      panel.dismiss("reset");
    },
    destroy() { panel.destroy(); for (const channel of channels) channel.touch.destroy(); dialog.remove(); }};
}

// A named help button opens the caller's content. Share placement, focus
// trapping and outside dismissal with every other anchored panel.
export function mountHelpLink({opener, dialog, label, done, ...placement}) {
  if (!label?.trim() || !dialog.contains(done)) throw new TypeError("Expected a help label and a dismissal button inside the dialog");
  const before = [opener, dialog].map(el => el.getAttribute("aria-label"));
  const original = [...opener.childNodes];
  const styled = opener.classList.contains("gl-help-link");
  opener.classList.add("gl-help-link");
  opener.setAttribute("aria-label", label);
  dialog.setAttribute("aria-label", label);
  opener.textContent = "?";
  const popup = mountPopover({opener, dialog, initial: done, ...placement});
  const finish = () => popup.dismiss("done");
  done.addEventListener("click", finish);
  return {...popup, destroy() {
    done.removeEventListener("click", finish);
    popup.destroy();
    opener.replaceChildren(...original);
    if (!styled) opener.classList.remove("gl-help-link");
    for (const [i, el] of [opener, dialog].entries()) {
      if (before[i] === null) el.removeAttribute("aria-label");
      else el.setAttribute("aria-label", before[i]);
    }
  }};
}
