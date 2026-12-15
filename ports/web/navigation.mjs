// Controls report user changes. Hosts can restore a snapshot with update()
// without generating a second change or adding another history entry.
function keyed(root, attribute) {
  const items = new Map();
  for (const el of root.querySelectorAll("[" + attribute + "]")) {
    const key = el.getAttribute(attribute);
    if (!key || items.has(key)) throw new Error("Missing or duplicate " + attribute);
    items.set(key, el);
  }
  if (!items.size) throw new Error("Missing " + attribute);
  return items;
}

export function mountTabs(group, onChange = () => {}) {
  const events = new AbortController();
  const {signal} = events;
  const tabs = [...group.querySelectorAll('button[role="tab"]')];
  const panels = tabs.map(tab => group.getRootNode().getElementById(tab.getAttribute("aria-controls")));
  if (panels.some(el => !el) || new Set(panels).size !== tabs.length) {
    throw new Error("Each tab must control a distinct panel");
  }
  const enabled = () => tabs.filter(tab => !tab.disabled && !tab.hidden);
  let active;
  function update(key) {
    const next = enabled().find(tab => tab.id === key);
    if (!next || next === active) return false;
    const refocus = group.contains(document.activeElement) ||
      panels[tabs.indexOf(active)]?.contains(document.activeElement);
    active = next;
    tabs.forEach((tab, i) => {
      tab.setAttribute("aria-selected", String(tab === active));
      tab.tabIndex = tab === active ? 0 : -1;
      panels[i].hidden = tab !== active;
    });
    if (refocus) active.focus();
    return true;
  }
  const initial = enabled().find(tab => tab.getAttribute("aria-selected") === "true") ?? enabled()[0];
  if (!initial || tabs.some(tab => !tab.id) || new Set(tabs.map(tab => tab.id)).size !== tabs.length) {
    throw new Error("Tabs need unique IDs and an enabled choice");
  }
  update(initial.id);
  for (const tab of tabs) tab.addEventListener("click", () => {
    if (update(tab.id)) onChange(tab.id);
    tab.focus();
  }, {signal});
  group.addEventListener("keydown", event => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.isComposing) return;
    const choices = enabled(), i = choices.indexOf(event.target);
    if (i < 0) return;
    const vertical = group.getAttribute("aria-orientation") === "vertical";
    const rtl = getComputedStyle(group).direction === "rtl";
    const next = vertical ? "ArrowDown" : rtl ? "ArrowLeft" : "ArrowRight";
    const previous = vertical ? "ArrowUp" : rtl ? "ArrowRight" : "ArrowLeft";
    let index;
    if (event.key === next) index = (i + 1) % choices.length;
    else if (event.key === previous) index = (i + choices.length - 1) % choices.length;
    else if (event.key === "Home") index = 0;
    else if (event.key === "End") index = choices.length - 1;
    else return;
    event.preventDefault();
    const tab = choices[index];
    if (update(tab.id)) onChange(tab.id);
  }, {signal});
  return {get value() { return active.id; }, update, destroy: () => events.abort()};
}

export function mountNavigationStack(root, onChange = () => {}) {
  const events = new AbortController();
  const pages = keyed(root, "data-route");
  const first = pages.keys().next().value;
  const back = root.querySelector("[data-back]");
  const home = root.querySelector("[data-home]");
  const restore = root.querySelector("[data-restore]");
  let path = [], saved = [];
  const snapshot = () => ({path: [...path], saved: [...saved]});
  const current = () => pages.get(path.at(-1) ?? first);
  const valid = sequence => Array.isArray(sequence) && sequence.every(key => pages.has(key));
  function update(value) {
    if (!valid(value?.path) || !valid(value.saved)) return false;
    const focus = document.activeElement;
    const inside = root.contains(focus);
    path = [...value.path];
    saved = [...value.saved];
    for (const page of pages.values()) page.hidden = page !== current();
    if (back) back.disabled = !path.length;
    if (home) home.disabled = !path.length;
    if (restore) restore.disabled = !saved.length ||
      (path.length === saved.length && saved.every((key, i) => key === path[i]));
    if (inside && (focus.disabled || focus.closest("[hidden]"))) {
      const next = current().querySelector("[data-destination]:enabled") ??
        root.querySelector("[data-back]:enabled") ?? current();
      next.focus();
    }
    return true;
  }
  function change(next, bookmark = saved) {
    if (update({path: next, saved: bookmark})) onChange(snapshot());
  }
  root.addEventListener("click", event => {
    const button = event.target.closest("button");
    if (!button || button.disabled) return;
    if (button === back) change(path.slice(0, -1));
    else if (button === home) change([], path);
    else if (button === restore) change(saved);
    else if (current().contains(button) && button.hasAttribute("data-destination")) {
      change([...path, button.dataset.destination]);
    }
  }, {signal: events.signal});
  update(snapshot());
  return {get value() { return snapshot(); }, update, destroy: () => events.abort()};
}

export function mountSplitView(root, {compactBelow = 520, onChange = () => {}} = {}) {
  const events = new AbortController();
  const {signal} = events;
  const sidebar = root.querySelector("[data-sidebar]");
  const toggle = root.querySelector("[data-toggle-sidebar]");
  const choices = keyed(sidebar, "data-folder");
  const details = keyed(root, "data-detail");
  for (const key of choices.keys()) {
    if (!details.has(key)) throw new Error("Missing detail for " + key);
  }
  let folder = choices.keys().next().value;
  let collapsed = sidebar.hidden, compact = false, compactOpen = false;
  const snapshot = () => ({folder, collapsed});
  function paint() {
    const open = compact ? compactOpen : !collapsed;
    const focused = document.activeElement;
    const inSidebar = sidebar.contains(focused);
    root.toggleAttribute("data-compact", compact);
    sidebar.hidden = !open;
    toggle.setAttribute("aria-expanded", String(open));
    for (const [key, button] of choices) button.disabled = key === folder;
    for (const [key, detail] of details) detail.hidden = key !== folder;
    if (inSidebar && (!open || focused.disabled)) toggle.focus();
  }
  function update(value) {
    if (!choices.has(value?.folder) || typeof value.collapsed !== "boolean") return false;
    ({folder, collapsed} = value);
    compactOpen = false;
    paint();
    return true;
  }
  for (const [key, button] of choices) button.addEventListener("click", () => {
    if (key === folder) return;
    update({folder: key, collapsed});
    onChange(snapshot());
  }, {signal});
  toggle.addEventListener("click", () => {
    if (compact) compactOpen = !compactOpen;
    else collapsed = !collapsed;
    paint();
    // Compact disclosure is transient. Remember the user's wide layout.
    if (!compact) onChange(snapshot());
  }, {signal});
  // Hiding the sidebar can also change this box's height. Commit outside
  // the resize callback so a compact layout can't invalidate its own delivery.
  let frame = 0;
  const observer = new ResizeObserver(([entry]) => {
    const width = entry.contentRect.width;
    cancelAnimationFrame(frame);
    if (!width || compact === (width < compactBelow)) return;
    frame = requestAnimationFrame(() => {
      compact = width < compactBelow;
      compactOpen = false;
      paint();
    });
  });
  observer.observe(root);
  paint();
  return {get value() { return snapshot(); }, update, destroy() {
    cancelAnimationFrame(frame);
    observer.disconnect();
    events.abort();
  }};
}

// A trailing inspector remembers its preferred width across dismissal and
// temporary limits. Below the two minima, move it below the content.
export function mountInspector(root, {opener, panel, divider, done, min = 164, width = 200, max = 280,
  contentMin = 160, step = 8, onChange = () => {}}) {
  if (!panel.id || ![min, width, max, contentMin, step].every(n => Number.isFinite(n) && n > 0)
      || min > width || width > max) throw new RangeError("Expected a panel id and valid inspector dimensions");
  const events = new AbortController();
  const options = {signal: events.signal};
  let drag, preferred = width, shown = false, current = width, limit = max;
  const rtl = () => root.matches(":dir(rtl)");
  function layout() {
    const space = root.clientWidth;
    const compact = space < contentMin + min;
    limit = Math.max(min, Math.min(max, space - contentMin));
    current = Math.min(limit, preferred);
    root.toggleAttribute("data-stacked", compact);
    panel.style.width = compact ? "100%" : current + "px";
    if (compact && divider === root.getRootNode().activeElement) done.focus();
    divider.hidden = compact;
    divider.setAttribute("aria-valuenow", String(current));
    divider.setAttribute("aria-valuemax", String(limit));
    onChange({shown, compact, width: shown ? (compact ? space : current) : 0});
  }
  function finish(cancel) {
    if (!drag) return;
    const {id, original} = drag;
    drag = undefined;
    if (divider.hasPointerCapture(id)) divider.releasePointerCapture(id);
    if (cancel) { preferred = original; layout(); }
  }
  function setShown(open) {
    if (events.signal.aborted || shown === open) return;
    if (!open) finish(true);
    shown = open;
    panel.hidden = !open;
    opener.setAttribute("aria-expanded", String(open));
    layout();
    (open ? done : opener).focus();
  }
  function resize(value) {
    preferred = Math.max(min, Math.min(limit, value));
    layout();
  }
  opener.setAttribute("aria-controls", panel.id);
  opener.setAttribute("aria-expanded", "false");
  panel.hidden = true;
  divider.tabIndex = 0;
  divider.setAttribute("role", "separator");
  divider.setAttribute("aria-orientation", "vertical");
  divider.setAttribute("aria-controls", panel.id);
  divider.setAttribute("aria-valuemin", String(min));
  opener.addEventListener("click", () => setShown(!shown), options);
  done.addEventListener("click", () => setShown(false), options);
  root.addEventListener("keydown", event => {
    if (!shown || event.defaultPrevented) return;
    if (event.key === "Escape") {
      if (drag) finish(true);
      else setShown(false);
    } else if (event.target === divider && !drag) {
      if (event.key === "Home") resize(min);
      else if (event.key === "End") resize(limit);
      else if (["ArrowLeft", "ArrowRight"].includes(event.key)) {
        resize(current + ((event.key === "ArrowRight") === rtl() ? step : -step));
      } else return;
      // Firefox can keep :focus-visible off after a pointer drag even
      // when the user switches to keyboard resizing.
      divider.toggleAttribute("data-keyboard", true);
    } else return;
    event.preventDefault();
  }, options);
  divider.addEventListener("blur", () => divider.removeAttribute("data-keyboard"), options);
  divider.addEventListener("pointerdown", event => {
    if (event.button !== 0 || drag || !event.isPrimary) return;
    event.preventDefault();
    divider.removeAttribute("data-keyboard");
    divider.focus({preventScroll: true});
    divider.setPointerCapture(event.pointerId);
    drag = {id: event.pointerId, x: event.clientX, start: current, original: preferred, sign: rtl() ? 1 : -1};
  }, options);
  divider.addEventListener("pointermove", event => {
    if (drag?.id === event.pointerId) resize(drag.start + drag.sign * (event.clientX - drag.x));
  }, options);
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
    divider.addEventListener(type, event => {
      if (drag?.id === event.pointerId) finish(type !== "pointerup");
    }, options);
  }
  const observer = new ResizeObserver(layout);
  observer.observe(root);
  layout();
  return {open: () => setShown(true), dismiss: () => setShown(false), get shown() { return shown; },
    destroy() {
      setShown(false);
      events.abort();
      observer.disconnect();
      root.removeAttribute("data-stacked");
      panel.style.width = "";
      opener.removeAttribute("aria-expanded");
      opener.removeAttribute("aria-controls");
      for (const name of ["role", "tabindex", "aria-orientation", "aria-controls", "aria-valuemin", "aria-valuenow", "aria-valuemax", "data-keyboard"]) {
        divider.removeAttribute(name);
      }
      divider.hidden = false;
    }};
}
