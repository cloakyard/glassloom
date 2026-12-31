import {bindContact, disabledRegion, sameBox, trackComposition, watchGesture} from "./contact.mjs";

// The inspector sizes its trailing pane. A split sizes its leading pane.
// A captured drag always uses the original pointer offset, even at a limit.
export function bindDivider(divider, {horizontal = true, trailing = false, pane, container,
  min, step, range, resize, sizeInput, begin = () => {}, commit = () => {}, signal}) {
  const options = {signal};
  const direction = () => (horizontal && divider.matches(":dir(rtl)") ? -1 : 1) * (trailing ? -1 : 1);
  const arrows = horizontal ? ["ArrowLeft", "ArrowRight"] : ["ArrowUp", "ArrowDown"];
  const bounds = () => container.getBoundingClientRect();
  let drag;
  // The containing pane can move sideways when a sidebar changes sides.
  // Only the divider itself should move during the edit.
  function displaced(origin = drag) {
    return origin && (direction() !== origin.sign || !sameBox(origin.bounds,bounds()));
  }
  function check() {
    if (displaced()) cancel();
  }
  divider.tabIndex = 0;
  divider.setAttribute("role", "separator");
  divider.setAttribute("aria-orientation", horizontal ? "vertical" : "horizontal");
  divider.setAttribute("aria-controls", pane.id);
  // Give every layout one path for the visible pane size, the native
  // number field and the range exposed to assistive technology.
  function sync(values, available = true) {
    if (values) {
      divider.setAttribute("aria-valuemin", String(values.min ?? min));
      divider.setAttribute("aria-valuemax", String(values.limit));
      divider.setAttribute("aria-valuenow", String(values.current));
    }
    field?.sync(available ? values : null);
  }
  function apply(value) {
    begin();
    resize(value);
    commit(value);
  }
  function rollback() {
    if (!drag) return;
    const {original,start} = drag;
    drag = undefined;
    divider.removeAttribute("data-dragging");
    if (range().current !== start) resize(original);
  }
  const cancel = bindContact(divider, {
    signal,
    onLayout:check,
    begin(event,contact) {
      event.preventDefault();
      if (!pane.isConnected || pane.hidden) return false;
      // The pane can be a sibling of the separator. Restoring it at the
      // same size must not transfer the old drag to a fresh layout.
      const checkPane = pane.contains(divider) ? null : watchGesture(pane,contact,cancel);
      divider.removeAttribute("data-keyboard");
      const origin = {sign:direction(), bounds:bounds()};
      if (divider.getRootNode().activeElement !== divider) {
        divider.focus({preventScroll:true,focusVisible:false});
        if (contact.aborted || signal.aborted || !divider.isConnected ||
            divider.getRootNode().activeElement !== divider || displaced(origin)) return false;
      }
      begin();
      const {current, preferred} = range({measure:true});
      if (contact.aborted) return; // Measuring can move focus into a compact inspector.
      // Pointer deltas are in viewport pixels. Resolve CSS zoom and any
      // ancestor scale once, using the same border box as the client rect.
      const local = paneSize(container,horizontal,true);
      const visible = horizontal ? origin.bounds.width : origin.bounds.height;
      const scale = local > 0 && visible > 0 && Math.abs(local-visible) > .001 ? visible/local : 1;
      drag = {start:current, original:preferred, ...origin, scale, pointer:event.pointerType,checkPane};
      checkPane?.();
      if (contact.aborted) return;
      // Only an active drag needs cross-axis resize and ancestor scroll
      // checks. A stationary contact must not leave a stale preview.
      const win = container.ownerDocument.defaultView;
      const observer = new win.ResizeObserver(check);
      observer.observe(container);
      contact.addEventListener("abort",() => observer.disconnect(),{once:true});
      win.addEventListener("scroll",check,{signal:contact,capture:true,passive:true});
    },
    move({axis,dx,dy}) {
      drag?.checkPane?.();
      if (!drag) return;
      if (displaced()) {
        cancel();
        return;
      }
      // Wait for an intentional touch drag on the resize axis. Let the
      // browser scroll or zoom across the divider without changing its size.
      if (drag.pointer === "touch" && axis !== (horizontal ? "x" : "y")) return;
      const target = drag.start + drag.sign * (horizontal ? dx : dy) / drag.scale;
      const {current, limit, min:lower = min} = range();
      const value = Math.max(lower, Math.min(limit, target));
      if (current !== value) {
        divider.toggleAttribute("data-dragging",true);
        resize(value === drag.start ? drag.original : value);
        drag?.checkPane?.();
      }
    },
    end() {
      if (!drag) return;
      const {start} = drag;
      drag = undefined;
      divider.removeAttribute("data-dragging");
      const {current} = range();
      if (start !== current) commit(current);
    },
    cancel:rollback,
  });
  divider.addEventListener("keydown", event => {
    if (event.defaultPrevented || event.isComposing || disabledRegion(divider)) return;
    if (event.metaKey || event.altKey || event.ctrlKey) return;
    if (event.key === "Enter" && field && !sizeInput.disabled) {
      event.preventDefault();
      if (drag) cancel();
      sizeInput.focus();
      sizeInput.select();
      return;
    }
    const index = arrows.indexOf(event.key);
    if (index < 0 && event.key !== "Home" && event.key !== "End") return;
    // Like a desktop splitter, step from the last committed pane size.
    // Revoke pointer capture so a late release cannot commit twice.
    if (drag) cancel();
    if (signal.aborted) return;
    const {current, limit, min:lower = min} = range({measure:true});
    let value;
    if (event.key === "Home") value = lower;
    else if (event.key === "End") value = limit;
    else value = current + (index ? step : -step) * direction();
    event.preventDefault();
    // Firefox can keep :focus-visible off after a pointer drag.
    divider.toggleAttribute("data-keyboard", true);
    value = Math.max(lower, Math.min(limit, value));
    if (value === current) return;
    apply(value);
  }, options);
  divider.addEventListener("blur", () => {
    divider.removeAttribute("data-keyboard");
    cancel();
  }, options);
  const field = sizeInput && bindSizeInput(sizeInput, divider, signal, min, range,
    () => horizontal ? bounds().width : bounds().height, apply);
  return {cancel, sync};
}

// A labelled native number input is a non-drag alternative. The input can
// contain a partial number while typing. Only a valid change goes through
// the same commit path as a key press on the separator.
function bindSizeInput(input, divider, signal, minimum, range, measureSpan, apply) {
  if (input.localName !== "input" || input.type !== "number") {
    throw new TypeError("Expected a numeric size input");
  }
  const saved = ["min","max","step","required","disabled"].map(key => [key, input.getAttribute(key)]);
  const value = input.value, shortcuts = divider.getAttribute("aria-keyshortcuts");
  const restore = (node, key, previous) => previous == null
    ? node.removeAttribute(key) : node.setAttribute(key, previous);
  const options = {signal};
  let span;
  divider.setAttribute("aria-keyshortcuts", "Enter");
  input.step = "any";
  input.required = true;
  function sync(values) {
    input.value = values ? String(values.current) : "";
    input.disabled = !values || values.limit <= (values.min ?? minimum);
    if (values) {
      input.min = String(values.min ?? minimum);
      input.max = String(values.limit);
    }
    span = input === input.getRootNode().activeElement ? measureSpan() : undefined;
  }
  function accept() {
    if (input.disabled || signal.aborted) return;
    // Padding can change the content box without moving its outer bounds.
    // An early measurement may reflow the pane and disable this input.
    const values = range({measure:true});
    if (input.disabled || signal.aborted) return;
    const next = input.valueAsNumber;
    // A parent resize can precede its observer. Don't commit a draft
    // from the old layout against an unmeasured new set of limits.
    if (Number.isFinite(next) && next >= (values.min ?? minimum) && next <= values.limit &&
        next !== values.current && (span == null || span === measureSpan())) apply(next);
    else sync(values);
  }
  input.addEventListener("focus", () => { span = measureSpan(); }, options);
  input.addEventListener("change", accept, options);
  const composing = trackComposition(input,signal);
  input.addEventListener("keydown", event => {
    if (event.defaultPrevented || composing(event) || !["Enter", "Escape"].includes(event.key)) return;
    event.preventDefault();
    event.stopPropagation();
    if (event.key === "Escape") sync(range());
    else {
      if (!input.reportValidity()) return;
      accept();
    }
    if (!signal.aborted) divider.focus();
  }, options);
  signal.addEventListener("abort", () => {
    for (const [name, attr] of saved) restore(input, name, attr);
    input.value = value;
    restore(divider, "aria-keyshortcuts", shortcuts);
  }, {once:true});
  return {sync};
}

let nextPane = 0;
const extent = n => Number.isFinite(n) && n >= 0;

function paneSize(root,horizontal,borderBox = false) {
  const style = root.ownerDocument.defaultView.getComputedStyle(root);
  const size = parseFloat(horizontal ? style.width : style.height);
  if (!Number.isFinite(size)) return 0;
  if ((style.boxSizing === "border-box") === borderBox) return size;
  const inset = side => parseFloat(style["padding"+side]) + parseFloat(style["border"+side+"Width"]);
  const edges = horizontal ? inset("Left")+inset("Right") : inset("Top")+inset("Bottom");
  return Math.max(0, borderBox ? size+edges : size-edges);
}

// Split panes and inspectors both use the content box. A press or key
// can arrive before ResizeObserver delivers new dimensions. Only measure
// synchronously then, never on every move of a captured drag.
export function paneSpan(root, horizontal = true) {
  const measureSpan = () => paneSize(root,horizontal);
  let value = measureSpan(), measuredEarly = true;
  return {
    get value() { return value; },
    measure() {
      const next = measureSpan();
      if (value === next) return false;
      value = next;
      measuredEarly = true;
      return true;
    },
    observe(next) {
      // Computed style can serialize 520.328125px as 520.328px. Compare
      // like measurements before interrupting a drag that already saw it.
      const unchanged = value === next || (measuredEarly && value === measureSpan());
      measuredEarly = false;
      if (unchanged) return false;
      value = next;
      return true;
    },
  };
}

// Keep the user's preference independent of the space currently available.
// null means equal shares, including after subsequent parent resizes.
export function mountSplitPanes(root, {axis = "horizontal", min = 0, secondMin = 0,
  initial = null, label = "Resize panes", step = 8, sizeInput, onResize = () => {}} = {}) {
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
  // A host can snapshot both axes while a pointer is still captured.
  // Only the visible value follows a preview. Keep the last accepted
  // preference (including null for equal shares) until release.
  let preferred = initial, draft = initial, current, limit;
  const span = paneSpan(root, horizontal);
  const events = new AbortController();
  function layout() {
    limit = Math.max(min, span.value - 1 - secondMin);
    current = Math.max(min, Math.min(limit, draft ?? (span.value - 1) / 2));
    root.style.setProperty("--gl-leading", current + "px");
    root.toggleAttribute("data-gl-half", current % 1 === .5);
    sync({current, limit});
  }
  function resize(value) {
    draft = value;
    layout();
  }
  root.style.setProperty("--gl-trailing-min", secondMin + "px");
  const {cancel, sync} = bindDivider(divider, {horizontal, sizeInput, pane: first, container: root, min, step, signal: events.signal,
    range({measure = false} = {}) {
      if (measure && span.measure()) layout();
      return {current, preferred, limit};
    }, resize,
    commit(value) {
      preferred = value;
      onResize(value);
    }});
  const observer = new ResizeObserver(([entry]) => {
    if (!span.observe(horizontal ? entry.contentRect.width : entry.contentRect.height)) return;
    cancel();
    layout();
  });
  observer.observe(root);
  layout();
  return {divider, get value() { return current; }, get preferred() { return preferred; },
    update(value) {
      if (events.signal.aborted || !(value === null || extent(value))) return false;
      cancel();
      preferred = value;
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
  secondary = {width: 160, height: 96}, fraction = 1 / 3, gap = 0, overlay = false, rtl = false,
  compact = false, axis = "auto"} = {}) {
  if (!["auto", "horizontal", "vertical"].includes(axis)) throw new RangeError("Invalid arrangement axis");
  if (![width, height, primary.width, primary.height, secondary.width, secondary.height, gap].every(extent)
      || !Number.isFinite(fraction)) throw new RangeError("Invalid arrangement dimensions");
  if (compact) return {placement: "primary", primary: {x: 0, y: 0, width, height},
    secondary: {x: 0, y: 0, width: 0, height: 0}};
  const columns = axis !== "vertical" && width >= primary.width + secondary.width + gap && height >= Math.max(primary.height, secondary.height);
  const rows = axis !== "horizontal" && height >= primary.height + secondary.height + gap && width >= Math.max(primary.width, secondary.width);
  const cover = overlay || !(columns || rows);
  const horizontal = axis === "horizontal" || (axis === "auto" && (cover || (columns && rows) ? width >= height : columns));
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

// Keep keyboard focus in a surviving pane when its companion disappears.
// Exclude disabled or hidden controls and preserve authored tab order.
export function focusPane(pane) {
  if (!pane || disabledRegion(pane)) return;
  const scope = pane.getRootNode();
  for (const child of pane.querySelectorAll("button, a[href], input, select, textarea, [tabindex], [contenteditable]")) {
    if (child.tabIndex < 0 || child.matches(":disabled") || disabledRegion(child)) continue;
    const previous = scope.activeElement;
    child.focus({preventScroll: true});
    if (scope.activeElement !== previous || scope.activeElement === child) return;
  }
  const temporary = !pane.hasAttribute("tabindex");
  if (temporary) pane.tabIndex = -1;
  pane.focus({preventScroll: true});
  if (temporary && pane.getAttribute("tabindex") === "-1") pane.removeAttribute("tabindex");
}

function sameFrame(a, b) {
  return a.x === b.x && a.y === b.y && a.width === b.width && a.height === b.height;
}

export function mountArrangement(root, {onChange = () => {}, ...options} = {}) {
  if (root.childElementCount !== 2 || root.hasAttribute("data-gl-arrangement")) {
    throw new TypeError("Expected a primary and secondary pane");
  }
  let space = {width: root.clientWidth, height: root.clientHeight}, active = true;
  const frames = () => arrangementFrames(space, {...options, rtl: root.matches(":dir(rtl)")});
  let applied;
  function layout(next) {
    if (applied?.placement === next.placement && sameFrame(applied.primary, next.primary) &&
        sameFrame(applied.secondary, next.secondary)) return;
    applied = next;
    const scope = root.getRootNode(), focused = scope.activeElement;
    const refocus = next.placement === "primary" && root.lastElementChild.contains(focused);
    root.dataset.glArrangement = next.placement;
    const axis = ["beside", "trailing overlay"].includes(next.placement) ? "width" : "height";
    root.style.setProperty("--gl-primary", next.primary[axis] + "px");
    root.style.setProperty("--gl-secondary", next.secondary[axis] + "px");
    onChange({placement: next.placement, primary: {...next.primary}, secondary: {...next.secondary}});
    if (refocus && active && applied === next && (scope.activeElement === focused ||
        !scope.activeElement || scope.activeElement === root.ownerDocument.body)) focusPane(root.firstElementChild);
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
