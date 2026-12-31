// A snapshot uses the visual border box in viewport CSS pixels. Subtract
// snapshots taken in the same pass, including any ancestor scroll offsets.
export function readGeometry(element) {
  const frame = element.getBoundingClientRect();
  const scaleFactor = element.ownerDocument.defaultView.devicePixelRatio;
  return {
    frame, scaleFactor,
    get local() { return new DOMRectReadOnly(0, 0, frame.width, frame.height); },
    relativeTo(origin) {
      return new DOMRectReadOnly(frame.x - origin.frame.x, frame.y - origin.frame.y, frame.width, frame.height);
    },
  };
}

function sameFrame(a, b) {
  return a === b || (!!a && !!b && a.scaleFactor === b.scaleFactor &&
    a.frame.x === b.frame.x && a.frame.y === b.frame.y &&
    a.frame.width === b.frame.width && a.frame.height === b.frame.height);
}

// Moving between displays can change only the device pixel ratio. A query
// for the old resolution stops matching once, so re-arm it at every crossing.
export function watchScale(win, schedule, signal) {
  function listen() {
    const resolution = win.matchMedia("(resolution: " + win.devicePixelRatio + "dppx)");
    resolution.addEventListener("change", () => { listen(); schedule(); }, {once: true, signal});
  }
  listen();
}

// Observe border-box size, nested scroll, zoom and display scale. Call refresh
// after a position-only change, e.g. an application-driven transform.
export function mountGeometryReader(element, onChange, {relativeTo} = {}) {
  const win = element.ownerDocument.defaultView;
  const events = new AbortController();
  const {signal} = events;
  let previous, origin, frame = 0;
  function refresh() {
    if (signal.aborted) return;
    const next = readGeometry(element);
    const parent = relativeTo && readGeometry(relativeTo);
    if (sameFrame(next, previous) && sameFrame(parent, origin)) return;
    previous = next;
    origin = parent;
    onChange(next, parent);
  }
  function schedule() {
    if (frame || signal.aborted) return;
    frame = win.requestAnimationFrame(() => { frame = 0; refresh(); });
  }
  watchScale(win, schedule, signal);
  const sizes = new ResizeObserver(refresh);
  sizes.observe(element, {box: "border-box"});
  if (relativeTo) sizes.observe(relativeTo, {box: "border-box"});
  win.addEventListener("resize", schedule, {signal});
  // Scroll events stay inside their shadow root. Follow the composed
  // ancestor chain of both boxes, including light DOM assigned to a slot.
  const scopes = new Set([win]);
  for (let node of [element, relativeTo]) {
    while (node) {
      if (node.nodeType === 11 && node.host) {
        if (scopes.has(node)) break;
        scopes.add(node);
        node = node.host;
      } else {
        node = node.assignedSlot || node.parentNode;
      }
    }
  }
  for (const scope of scopes) scope.addEventListener("scroll", schedule, {signal, capture: true, passive: true});
  win.visualViewport?.addEventListener("resize", schedule, {signal});
  refresh();
  return {refresh, destroy() {
    events.abort();
    sizes.disconnect();
    win.cancelAnimationFrame(frame);
  }};
}

function transferFocus(from, to) {
  const key = from.dataset.fitFocus;
  const controls = to.querySelectorAll("button, input, select, textarea, a[href], [tabindex], [contenteditable]");
  // Hidden and inert controls can still have a box. Check only matching
  // keys first to avoid measuring every button in a long alternative.
  const available = el => el.tabIndex >= 0 && !el.matches(":disabled") && !el.closest("[inert]") &&
    el.getClientRects().length && el.ownerDocument.defaultView.getComputedStyle(el).visibility === "visible";
  const find = predicate => Array.prototype.find.call(controls, predicate);
  const next = (key && find(el => el.dataset.fitFocus === key && available(el))) || find(available);
  if (next) next.focus({preventScroll: true});
  else {
    // A text-only alternative has no natural tab stop.
    const temporary = !to.hasAttribute("tabindex");
    if (temporary) to.tabIndex = -1;
    to.focus({preventScroll: true});
    if (temporary) to.removeAttribute("tabindex");
  }
}

// Each direct child is a full-slot wrapper containing one candidate. Keep
// every candidate measurable in its own grid, without cloning live controls
// or letting rejected alternatives grow the page's scrollable extent.
export function mountViewThatFits(root, {axis = "both", onChange = () => {}} = {}) {
  if (!["horizontal", "vertical", "both"].includes(axis)) throw new RangeError("Unknown fit axis");
  const slots = [...root.children];
  if (!slots.length || slots.some(slot => slot.childElementCount !== 1 || slot.inert)) {
    throw new TypeError("Expected one or more non-inert wrappers with one alternative each");
  }
  const choices = slots.map(slot => slot.firstElementChild);
  let index, destroyed = false;
  function refresh() {
    if (destroyed || !root.getClientRects().length) return;
    // The last visible alternative is the fallback even when none fit.
    let bounds, next = -1;
    for (let i = 0; i < choices.length; i++) {
      if (slots[i].hidden || choices[i].hasAttribute("hidden")) continue;
      next = i;
      if (i === choices.length - 1) break;
      bounds ??= slots[i].getBoundingClientRect();
      const ideal = choices[i].getBoundingClientRect();
      if ((axis === "vertical" || ideal.width <= bounds.width) &&
          (axis === "horizontal" || ideal.height <= bounds.height)) break;
    }
    if (next === index) return;
    const target = slots[next];
    if (target) {
      const active = root.getRootNode().activeElement;
      target.inert = false;
      if (root.contains(active) && !target.contains(active)) transferFocus(active, target);
    }
    slots.forEach((slot, i) => { slot.inert = i !== next; });
    index = next;
    onChange(choices[index], index);
  }
  root.dataset.glFit = axis;
  const observer = new ResizeObserver(refresh);
  for (const node of [...slots, ...choices]) observer.observe(node, {box: "border-box"});
  refresh();
  return {
    get selected() { return choices[index]; },
    refresh,
    destroy() {
      destroyed = true;
      observer.disconnect();
      delete root.dataset.glFit;
      for (const slot of slots) slot.inert = false;
    },
  };
}
