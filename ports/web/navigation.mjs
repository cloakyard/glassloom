import {availableTab, bindEditorDock} from "./editor-dock.mjs";
import {bindDivider} from "./panes.mjs";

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
  // Read the live order so Home, End and arrow keys follow reordered sections.
  const enabled = () => [...group.querySelectorAll('button[role="tab"]')].filter(tab =>
    tabs.includes(tab) && availableTab(tab));
  let active;
  function activate(next) {
    if (next === active) return false;
    const focused = group.getRootNode().activeElement;
    const refocus = tabs.includes(focused) || panels[tabs.indexOf(active)]?.contains(focused);
    active = next;
    tabs.forEach((tab, i) => {
      tab.setAttribute("aria-selected", String(tab === active));
      tab.tabIndex = tab === active ? 0 : -1;
      panels[i].hidden = tab !== active;
    });
    if (refocus) active?.focus();
    return true;
  }
  function update(key) {
    const next = enabled().find(tab => tab.id === key);
    return !!next && activate(next);
  }
  const initial = enabled().find(tab => tab.getAttribute("aria-selected") === "true") ?? enabled()[0];
  if (!initial || tabs.some(tab => !tab.id) || new Set(tabs.map(tab => tab.id)).size !== tabs.length) {
    throw new Error("Tabs need unique IDs and an enabled choice");
  }
  update(initial.id);
  for (const tab of tabs) tab.addEventListener("click", () => {
    if (!availableTab(tab)) return;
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
  return {get value() { return active?.id; }, update,
    refresh(key = active?.id) {
      const choices = enabled();
      activate(choices.find(tab => tab.id === key) ?? choices[0]);
    },
    destroy: () => events.abort()};
}

// Selection belongs to the host. A temporarily hidden destination falls
// back to the first visible tab until a user chooses another destination.
export function mountTabDock(root, {selection, hiddenSections = [], order = [], minimized = false, adaptive,
  onChange = () => {}} = {}) {
  const sections = [...root.querySelectorAll(":scope > [data-gl-section]")];
  const members = sections.map(section => [...section.querySelectorAll(':scope > button[role="tab"]')]);
  const names = sections.map(section => section.dataset.glSection);
  if (!names.length || names.some(name => !name) || names.length !== new Set(names).size ||
      members.flat().length !== root.querySelectorAll('[role="tab"]').length) {
    throw new TypeError("Expected named sections with direct tab buttons");
  }
  const accessory = root.querySelector(":scope > [data-gl-accessory]");
  let destroyed = false, editor;
  function select(key) {
    selection = key;
    editor?.sync();
    onChange(key);
  }
  const tabs = mountTabs(root, select);
  // Explicitly choosing the temporary fallback replaces a hidden key.
  function reselect(event) {
    const tab = event.target.closest('button[role="tab"]');
    if (tab && availableTab(tab) && tab.id === tabs.value && selection !== tab.id) select(tab.id);
  }
  root.addEventListener("click", reselect);
  selection ??= tabs.value;
  function update(changes = {}) {
    if (destroyed) return;
    const focused = root.getRootNode().activeElement;
    const refocus = members.some(row => row.includes(focused));
    selection = changes.selection ?? selection;
    minimized = changes.minimized ?? minimized;
    hiddenSections = [...(changes.hiddenSections ?? hiddenSections)];
    order = [...(changes.order ?? order)];
    const priority = tab => order.includes(tab.id) ? order.indexOf(tab.id) : order.length;
    sections.forEach((section, i) => {
      const row = members[i];
      section.hidden = hiddenSections.includes(names[i]) || !row.some(tab => section.contains(tab) && !tab.hidden);
      if (!changes.order && root.hasAttribute("data-gl-dock")) return;
      const sorted = row.filter(tab => section.contains(tab)).sort((a, b) => priority(a) - priority(b));
      sorted.forEach((tab, index) => {
        const next = section.querySelectorAll(':scope > button[role="tab"]')[index];
        if (next !== tab) section.insertBefore(tab, next);
      });
    });
    const visible = sections.some(el => !el.hidden);
    root.dataset.glDock = !visible && !accessory ? "empty" : minimized && visible ? "inline" : "expanded";
    tabs.refresh(selection);
    editor?.sync();
    if (refocus) {
      const current = root.querySelector('[role="tab"][aria-selected="true"]');
      (current || accessory?.querySelector("button, a, input, [tabindex]"))?.focus({preventScroll: true});
    }
  }
  update({order});
  if (adaptive) editor = bindEditorDock(root,members.flat(),update,adaptive);
  return {indicator:editor?.marker, get value() { return tabs.value; }, get selection() { return selection; },
    get placement() { return root.dataset.glDock; }, update,
    destroy() {
      destroyed = true;
      editor?.destroy();
      tabs.destroy();
      root.removeEventListener("click", reselect);
      delete root.dataset.glDock;
    }};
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
// temporary limits. A host can provide the main pane to replace in compact
// mode. Otherwise the inspector stacks below the content.
export function mountInspector(root, {opener, panel, divider, done, min = 164, width = 200, max = 280,
  contentMin = 160, step = 8, sizeInput, replaceOnCompact = null, initialFocus = done, restoreFocus = () => opener,
  onChange = () => {}, onResize = () => {}}) {
  if (!panel.id || ![min, width, max, contentMin, step].every(n => Number.isFinite(n) && n > 0)
      || min > width || width > max) throw new RangeError("Expected a panel id and valid inspector dimensions");
  if (replaceOnCompact !== null && (replaceOnCompact.parentElement !== root || replaceOnCompact === panel ||
      replaceOnCompact.contains(panel))) throw new TypeError("Expected the main pane alongside the inspector");
  const events = new AbortController();
  const options = {signal: events.signal};
  let concealed = false;
  let preferred = width, draft = width, shown = false, current = width, limit = max;
  function layout() {
    const space = root.clientWidth;
    const compact = space < contentMin + min;
    limit = Math.max(min, Math.min(max, space - contentMin));
    current = Math.min(limit, draft);
    const replace = shown && compact && replaceOnCompact !== null;
    const active = root.getRootNode().activeElement;
    const losingFocus = active === divider || active === sizeInput || (replace && replaceOnCompact.contains(active));
    root.toggleAttribute("data-stacked", compact && !replaceOnCompact);
    root.toggleAttribute("data-gl-inspector-only", replace);
    panel.style.width = compact ? "100%" : current + "px";
    // Move focus before either the separator or the opener is hidden.
    // Preserve other focused controls, including fields inside the inspector.
    if (shown && compact && losingFocus) initialFocus.focus();
    if (replace && !replaceOnCompact.hidden) {
      replaceOnCompact.hidden = true;
      concealed = true;
    } else if (!replace && concealed) {
      replaceOnCompact.hidden = false;
      concealed = false;
    }
    divider.hidden = compact;
    sync({current, limit}, shown && !compact);
    onChange({shown, compact, width: shown ? (compact ? space : current) : 0});
  }
  function setShown(open) {
    if (events.signal.aborted || shown === open) return;
    if (!open) cancel();
    shown = open;
    panel.hidden = !open;
    opener.setAttribute("aria-expanded", String(open));
    layout();
    (open ? initialFocus : restoreFocus()).focus();
  }
  let frame = 0, rollingBack = false;
  const {cancel, sync} = bindDivider(divider, {sizeInput, pane: panel, container: root, trailing: true, min, step, signal: events.signal,
    range() {
      // Input can arrive between a resize notification and the next paint.
      // Measure the new limits before applying that input.
      if (frame && !rollingBack) {
        cancelAnimationFrame(frame);
        frame = 0;
        layout();
      }
      return {current, preferred, limit};
    },
    resize(value) {
      draft = value;
      if (!rollingBack) layout();
    },
    commit(value) {
      preferred = value;
      onResize(value);
    }});
  opener.setAttribute("aria-controls", panel.id);
  opener.setAttribute("aria-expanded", "false");
  panel.hidden = true;
  opener.addEventListener("click", () => setShown(!shown), options);
  done.addEventListener("click", () => setShown(false), options);
  root.addEventListener("keydown", event => {
    if (!shown || event.defaultPrevented || event.key !== "Escape") return;
    event.preventDefault();
    setShown(false);
  }, options);
  let lastWidth = root.clientWidth;
  const observer = new ResizeObserver(() => {
    if (lastWidth === root.clientWidth) return;
    lastWidth = root.clientWidth;
    // Stacking changes this same box's height. Revoke capture now but
    // paint the rolled-back width outside the ResizeObserver delivery.
    if (!frame) frame = requestAnimationFrame(() => {
      frame = 0;
      layout();
    });
    rollingBack = true;
    try { cancel(); } finally { rollingBack = false; }
  });
  observer.observe(root);
  layout();
  return {open: () => setShown(true), dismiss: () => setShown(false), get shown() { return shown; },
    get preferred() { return preferred; },
    update(value) {
      if (events.signal.aborted || !Number.isFinite(value) || value < min || value > max) return false;
      cancel();
      preferred = draft = value;
      layout();
      return true;
    },
    destroy() {
      setShown(false);
      events.abort();
      observer.disconnect();
      cancelAnimationFrame(frame);
      root.removeAttribute("data-stacked");
      root.removeAttribute("data-gl-inspector-only");
      panel.style.width = "";
      opener.removeAttribute("aria-expanded");
      opener.removeAttribute("aria-controls");
      for (const name of ["role", "tabindex", "aria-orientation", "aria-controls", "aria-valuemin", "aria-valuenow", "aria-valuemax", "data-keyboard"]) {
        divider.removeAttribute(name);
      }
      divider.hidden = false;
    }};
}
