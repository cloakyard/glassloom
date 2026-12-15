// The inspector sizes its trailing pane. A split sizes its leading pane.
// A captured drag always uses the original pointer offset, even at a limit.
export function bindDivider(divider, {horizontal = true, trailing = false, pane,
  min, step, range, resize, commit = () => {}, signal}) {
  const options = {signal};
  const direction = () => (horizontal && divider.matches(":dir(rtl)") ? -1 : 1) * (trailing ? -1 : 1);
  const coordinate = event => horizontal ? event.clientX : event.clientY;
  const arrows = horizontal ? ["ArrowLeft", "ArrowRight"] : ["ArrowUp", "ArrowDown"];
  let drag;
  divider.tabIndex = 0;
  divider.setAttribute("role", "separator");
  divider.setAttribute("aria-orientation", horizontal ? "vertical" : "horizontal");
  divider.setAttribute("aria-controls", pane.id);
  divider.setAttribute("aria-valuemin", String(min));
  function finish(cancel) {
    if (!drag) return;
    const {id, original, start} = drag;
    drag = undefined;
    if (divider.hasPointerCapture(id)) divider.releasePointerCapture(id);
    if (cancel) resize(original);
    else if (start !== range().current) commit(range().current);
  }
  const cancel = () => finish(true);
  divider.addEventListener("keydown", event => {
    if (event.defaultPrevented) return;
    if (drag) {
      if (event.key !== "Escape") return;
      event.preventDefault();
      cancel();
      return;
    }
    if (event.metaKey || event.altKey || event.ctrlKey) return;
    const {current, limit} = range();
    const index = arrows.indexOf(event.key);
    let value;
    if (event.key === "Home") value = min;
    else if (event.key === "End") value = limit;
    else if (index >= 0) value = current + (index ? step : -step) * direction();
    else return;
    event.preventDefault();
    // Firefox can keep :focus-visible off after a pointer drag.
    divider.toggleAttribute("data-keyboard", true);
    value = Math.max(min, Math.min(limit, value));
    if (value === current) return;
    resize(value);
    commit(value);
  }, options);
  divider.addEventListener("blur", () => {
    divider.removeAttribute("data-keyboard");
    cancel();
  }, options);
  divider.ownerDocument.defaultView.addEventListener("blur", cancel, options);
  divider.addEventListener("pointerdown", event => {
    if (event.button !== 0 || drag || !event.isPrimary) return;
    event.preventDefault();
    divider.removeAttribute("data-keyboard");
    divider.focus({preventScroll: true});
    divider.setPointerCapture(event.pointerId);
    const {current, preferred} = range();
    drag = {id: event.pointerId, origin: coordinate(event), start: current, original: preferred, sign: direction()};
  }, options);
  function move(event) {
    if (drag?.id !== event.pointerId) return;
    const target = drag.start + drag.sign * (coordinate(event) - drag.origin);
    const {current, limit} = range();
    const value = Math.max(min, Math.min(limit, target));
    if (current !== value) resize(value === drag.start ? drag.original : value);
  }
  divider.addEventListener("pointermove", move, options);
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
    divider.addEventListener(type, event => {
      if (drag?.id !== event.pointerId) return;
      if (type === "pointerup") move(event);
      finish(type !== "pointerup");
    }, options);
  }
  return cancel;
}

let nextPane = 0;
const extent = n => Number.isFinite(n) && n >= 0;

// Keep the user's preference independent of the space currently available.
// null means equal shares, including after subsequent parent resizes.
export function mountSplitPanes(root, {axis = "horizontal", min = 0, secondMin = 0,
  initial = null, label = "Resize panes", step = 8, onResize = () => {}} = {}) {
  if (!["horizontal", "vertical"].includes(axis) || !extent(min) || !extent(secondMin) ||
      !(initial === null || extent(initial)) || !extent(step) || !step) throw new RangeError("Invalid split dimensions");
  if (root.childElementCount !== 2 || root.hasAttribute("data-gl-split") || !label.trim()) {
    throw new TypeError("A split needs two pane elements and a divider name");
  }
  const horizontal = axis === "horizontal";
  const first = root.firstElementChild;
  const previousId = first.getAttribute("id");
  if (!first.id) {
    let id;
    do { id = "gl-pane-" + ++nextPane; } while (root.getRootNode().getElementById?.(id));
    first.id = id;
  }
  const divider = root.ownerDocument.createElement("div");
  divider.className = "gl-splitter";
  divider.setAttribute("aria-label", label);
  root.dataset.glSplit = axis;
  first.after(divider);
  let preferred = initial, current, limit;
  let span = horizontal ? root.clientWidth : root.clientHeight;
  const events = new AbortController();
  function layout() {
    limit = Math.max(min, span - 1 - secondMin);
    current = Math.max(min, Math.min(limit, preferred ?? (span - 1) / 2));
    root.style.setProperty("--gl-leading", current + "px");
    root.toggleAttribute("data-gl-half", current % 1 === .5);
    divider.setAttribute("aria-valuenow", String(current));
    divider.setAttribute("aria-valuemax", String(limit));
  }
  function resize(value) {
    preferred = value;
    layout();
  }
  root.style.setProperty("--gl-trailing-min", secondMin + "px");
  const cancel = bindDivider(divider, {horizontal, pane: first, min, step, signal: events.signal,
    range: () => ({current, preferred, limit}), resize, commit: onResize});
  const observer = new ResizeObserver(([entry]) => {
    span = horizontal ? entry.contentRect.width : entry.contentRect.height;
    layout();
  });
  observer.observe(root);
  layout();
  return {divider, get value() { return current; }, get preferred() { return preferred; },
    update(value) {
      if (events.signal.aborted || !(value === null || extent(value))) return false;
      cancel();
      resize(value);
      return true;
    },
    destroy() {
      if (events.signal.aborted) return;
      cancel();
      events.abort();
      observer.disconnect();
      divider.remove();
      delete root.dataset.glSplit;
      root.removeAttribute("data-gl-half");
      root.style.removeProperty("--gl-leading");
      root.style.removeProperty("--gl-trailing-min");
      if (previousId === null) first.removeAttribute("id");
      else first.id = previousId;
    }};
}

// Match GlassArrangementView::frames. Pick the long axis when both
// splits fit, and cover only the trailing or bottom edge when neither fits.
export function arrangementFrames({width, height}, {primary = {width: 280, height: 160},
  secondary = {width: 160, height: 96}, fraction = 1 / 3, gap = 0, overlay = false, rtl = false} = {}) {
  if (![width, height, primary.width, primary.height, secondary.width, secondary.height, gap].every(extent)
      || !Number.isFinite(fraction)) throw new RangeError("Invalid arrangement dimensions");
  const columns = width >= primary.width + secondary.width + gap && height >= Math.max(primary.height, secondary.height);
  const rows = height >= primary.height + secondary.height + gap && width >= Math.max(primary.width, secondary.width);
  const cover = overlay || !(columns || rows);
  const horizontal = cover || (columns && rows) ? width >= height : columns;
  const key = horizontal ? "width" : "height";
  const length = horizontal ? width : height;
  const available = cover ? length : length - gap;
  const limit = cover ? length : Math.max(0, available - primary[key]);
  const share = Math.min(limit, Math.max(secondary[key], available * Math.min(fraction, 1)));
  const rest = cover ? length : available - share;
  function frame(offset, size) {
    if (!horizontal) return {x: 0, y: offset, width, height: size};
    return {x: rtl ? length - offset - size : offset, y: 0, width: size, height};
  }
  return {placement: horizontal ? (cover ? "trailing overlay" : "beside") : (cover ? "bottom overlay" : "below"),
    primary: frame(0, rest), secondary: frame(length - share, share)};
}

export function mountArrangement(root, {onChange = () => {}, ...options} = {}) {
  if (root.childElementCount !== 2 || root.hasAttribute("data-gl-arrangement")) {
    throw new TypeError("Expected a primary and secondary pane");
  }
  let space = {width: root.clientWidth, height: root.clientHeight}, active = true;
  const frames = () => arrangementFrames(space, {...options, rtl: root.matches(":dir(rtl)")});
  function layout(next) {
    root.dataset.glArrangement = next.placement;
    const axis = ["beside", "trailing overlay"].includes(next.placement) ? "width" : "height";
    root.style.setProperty("--gl-primary", next.primary[axis] + "px");
    root.style.setProperty("--gl-secondary", next.secondary[axis] + "px");
    onChange(next);
  }
  layout(frames());
  const observer = new ResizeObserver(([entry]) => {
    const {width, height} = entry.contentRect;
    if (space.width === width && space.height === height) return;
    space = {width, height};
    layout(frames());
  });
  observer.observe(root);
  return {get frames() { return frames(); },
    update(changes) {
      if (!active) return;
      const next = {...options, ...changes};
      const result = arrangementFrames(space, {...next, rtl: root.matches(":dir(rtl)")});
      options = next;
      layout(result);
    },
    destroy() {
      active = false;
      observer.disconnect();
      delete root.dataset.glArrangement;
      root.style.removeProperty("--gl-primary");
      root.style.removeProperty("--gl-secondary");
    }};
}
