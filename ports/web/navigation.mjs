import {availableTab, bindEditorDock, dockOptions} from "./editor-dock.mjs";
import {setTabBadge} from "./badge.mjs";
import {tabNavigation} from "./editor-space.mjs";
import {bindDivider, focusPane, paneSpan} from "./panes.mjs";
import {bindActivation, bindContact, canShowFocus, disabledRegion, preventReturnRepeat, trackComposition, watchTabEntry} from "./contact.mjs";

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
  return bindTabs(group, onChange, () => false);
}

// Hiding or moving a tab can leave focus on the document. Restore that
// loss, but respect a host that already focused an editor or another tab.
function canRestoreFocus(group, previous) {
  const doc = group.ownerDocument;
  return group.getRootNode().activeElement===previous || !doc.activeElement || doc.activeElement===doc.body;
}

function bindTabs(group, onChange, showTogether, accessory, cancelGrip) {
  const events = new AbortController();
  const {signal} = events;
  const composing = trackComposition(group, signal);
  const tabs = [...group.querySelectorAll('button[role="tab"]')];
  const panels = tabs.map(tab => group.getRootNode().getElementById(tab.getAttribute("aria-controls")));
  if (panels.some(el => !el) || new Set(panels).size !== tabs.length) {
    throw new Error("Each tab must control a distinct panel");
  }
  // Read the live order so Home, End and arrow keys follow reordered sections.
  const known = new Set(tabs);
  const enabled = () => [...group.querySelectorAll('button[role="tab"]')].filter(tab =>
    known.has(tab) && availableTab(tab));
  const choice = key => tabs.find(tab => tab.id === key && group.contains(tab) && availableTab(tab));
  let active, stop, joined = false;
  // A compact layout may hide the selected tab but keep its panel in
  // use. Lend the tab stop without transferring focus or changing history.
  const entry = () => !active || (group.contains(active) && availableTab(active) && canShowFocus(active))
    ? active : enabled().find(canShowFocus) ?? active;
  function syncStop() {
    if (signal.aborted || !active) return;
    const next = entry();
    if (stop === next) return;
    stop.tabIndex = -1;
    next.tabIndex = 0;
    stop = next;
  }
  function activate(next) {
    const changed = next !== active, together = showTogether();
    if (!changed && !together && !joined) return false;
    const focused = changed && !together && group.getRootNode().activeElement;
    const refocus = focused && (known.has(focused) || panels[tabs.indexOf(active)]?.contains(focused));
    joined = together;
    active = next;
    if (changed) stop = entry();
    tabs.forEach((tab, i) => {
      const selected = tab === active;
      if (changed) {
        const state = String(selected), index = tab === stop ? "0" : "-1";
        if (tab.getAttribute("aria-selected") !== state) tab.setAttribute("aria-selected", state);
        if (tab.getAttribute("tabindex") !== index) tab.setAttribute("tabindex", index);
      }
      // A hidden tab bar can still own two visible writing panes. Never
      // transiently hide a live field when the remembered choice changes.
      const hidden = joined ? !group.contains(tab) || !availableTab(tab) : !selected;
      if (panels[i].hidden !== hidden) panels[i].hidden = hidden;
    });
    if (refocus && !signal.aborted && active===next && canRestoreFocus(group,focused)) {
      if (stop) stop.focus();
      else focusPane(accessory);
    }
    return changed;
  }
  function choose(tab) {
    // Focus handlers can replace the destination or destroy the dock
    // synchronously. Never publish the superseded choice to the host.
    if (activate(tab) && !signal.aborted && active===tab && group.contains(tab) && availableTab(tab))
      onChange(tab.id);
  }
  function update(key) {
    const next = choice(key);
    return !!next && activate(next);
  }
  const choices = enabled();
  const initial = choices.find(tab => tab.getAttribute("aria-selected") === "true") ?? choices[0];
  if (!initial || tabs.some(tab => !tab.id) || new Set(tabs.map(tab => tab.id)).size !== tabs.length) {
    throw new Error("Tabs need unique IDs and an enabled choice");
  }
  activate(initial);
  watchTabEntry(group,signal,syncStop);
  if (!cancelGrip) {
    // Adaptive docks already observe each button for indicator placement.
    const sizes = new group.ownerDocument.defaultView.ResizeObserver(syncStop);
    for (const tab of tabs) sizes.observe(tab);
    signal.addEventListener("abort", () => sizes.disconnect(), {once:true});
  }
  for (const tab of tabs) {
    // Watch the actual button and its ancestors through lift. A short
    // suspension can end before the browser delivers its native click.
    // Adaptive docks already own pointer input through the grip.
    const release = cancelGrip ? undefined : bindContact(tab, {
      signal, capture:false, nativeClick:true, unavailable:() => !availableTab(tab),
      begin(){}, move(){}, end(){}, cancel(){},
    });
    bindActivation(tab, signal, release);
  }
  for (const tab of tabs) tab.addEventListener("click", event => {
    if (event.defaultPrevented || !group.contains(tab) || !availableTab(tab) || disabledRegion(tab,true)) return;
    tabNavigation.set(event, group);
    const scope = group.getRootNode(), focus = scope.activeElement;
    const owner = group.ownerDocument.activeElement;
    choose(tab);
    // Both activation and the selection callback can transfer focus.
    if (!signal.aborted && active===tab && scope.activeElement===focus &&
        group.ownerDocument.activeElement===owner) tab.focus();
  }, {signal});
  group.addEventListener("keydown", event => {
    if (!known.has(event.target) || event.defaultPrevented || event.altKey || event.ctrlKey ||
        event.metaKey || event.shiftKey || composing(event)) return;
    // A destination can move focus before the user lifts Return.
    preventReturnRepeat(event);
    const key = event.key;
    // Only an accepted action takes over a live grip. Leave modifiers,
    // composition and unrelated keys alone, just as the picker does.
    if (key === "Enter" || key === " ") {
      cancelGrip?.(event.timeStamp);
      return;
    }
    const horizontal = key === "ArrowLeft" || key === "ArrowRight";
    const vertical = key === "ArrowUp" || key === "ArrowDown";
    if (key !== "Home" && key !== "End") {
      if (!horizontal && !vertical) return;
      if (vertical !== (group.getAttribute("aria-orientation") === "vertical")) return;
    }
    // CSS can suppress a destination at a breakpoint while its panel
    // remains available for explicit host selection.
    const choices = enabled().filter(tab => !disabledRegion(tab,true) && canShowFocus(tab));
    const i = choices.indexOf(event.target);
    if (i < 0) return;
    let index;
    if (key === "Home") index = 0;
    else if (key === "End") index = choices.length - 1;
    else {
      const rtl = horizontal && getComputedStyle(group).direction === "rtl";
      const forward = horizontal ? (key === "ArrowRight") !== rtl : key === "ArrowDown";
      index = (i + (forward ? 1 : choices.length - 1)) % choices.length;
    }
    event.preventDefault();
    tabNavigation.set(event, group);
    // A mousedown can focus an unselected tab. Moving back to the
    // current destination should move focus without publishing a change.
    if (active === choices[index]) active.focus();
    else choose(choices[index]);
    cancelGrip?.(event.timeStamp);
  }, {signal});
  return {get value() { return active?.id; }, update, ...(cancelGrip && {syncStop}),
    setBadge(id, value, notice) {
      const tab = !signal.aborted && tabs.find(item => item.id === id);
      return !!tab && group.contains(tab) && setTabBadge(tab, value, notice);
    },
    refresh(key = active?.id) {
      if (!activate(choice(key) ?? enabled()[0]) && stop !== active) syncStop();
    },
    destroy() {
      events.abort();
      for (const tab of tabs) setTabBadge(tab, null);
    }};
}

// Selection belongs to the host. A temporarily hidden destination falls
// back to the first visible tab until a user chooses another destination.
export function mountTabDock(root, {selection, hiddenSections = [], order = [], minimized = false, adaptive,
  onChange = () => {}} = {}) {
  if (adaptive) adaptive = dockOptions(adaptive);
  const sections = [...root.querySelectorAll(":scope > [data-gl-section]")];
  const members = sections.map(section => [...section.querySelectorAll(':scope > button[role="tab"]')]);
  const names = sections.map(section => section.dataset.glSection);
  if (!names.length || names.some(name => !name) || names.length !== new Set(names).size ||
      members.flat().length !== root.querySelectorAll('[role="tab"]').length) {
    throw new TypeError("Expected named sections with direct tab buttons");
  }
  const accessory = root.querySelector(":scope > [data-gl-accessory]");
  let destroyed = false, editor, joined = false;
  function select(key) {
    selection = key;
    editor?.sync();
    onChange(key);
  }
  const tabs = bindTabs(root, select, () => joined, accessory, adaptive ? stamp => editor?.cancel(stamp) : null);
  // Explicitly choosing the temporary fallback replaces a hidden key.
  function reselect(event) {
    if (event.defaultPrevented || tabNavigation.get(event) !== root) return;
    const tab = event.target.closest('button[role="tab"]');
    if (tab && availableTab(tab) && tab.id === tabs.value && selection !== tab.id && !disabledRegion(root)) select(tab.id);
  }
  root.addEventListener("click", reselect);
  selection ??= tabs.value;
  hiddenSections = new Set(hiddenSections);
  function update(changes = {}, layoutChanged = false) {
    if (destroyed) return;
    const focused = root.getRootNode().activeElement;
    const refocus = members.some(row => row.includes(focused));
    const previous = tabs.value;
    let changed = layoutChanged || (changes.selection != null && changes.selection !== selection);
    selection = changes.selection ?? selection;
    minimized = changes.minimized ?? minimized;
    if (changes.hiddenSections) hiddenSections = new Set(changes.hiddenSections);
    const ranks = changes.order && new Map();
    if (changes.order) for (const id of changes.order) {
      if (!ranks.has(id)) ranks.set(id, ranks.size);
    }
    const priority = tab => ranks.get(tab.id) ?? ranks.size;
    sections.forEach((section, i) => {
      const row = members[i];
      const hidden = hiddenSections.has(names[i]) || !row.some(tab => section.contains(tab) && !tab.hidden);
      if (section.hidden !== hidden) {
        section.hidden = hidden;
        changed = true;
      }
      if (!ranks) return;
      const sorted = row.filter(tab => section.contains(tab)).sort((a, b) => priority(a) - priority(b));
      let next = section.querySelector(':scope > button[role="tab"]');
      for (const tab of sorted) {
        if (tab !== next) {
          section.insertBefore(tab, next);
          changed = true;
        } else {
          do { next = next.nextElementSibling; } while (next && !next.matches('button[role="tab"]'));
        }
      }
    });
    const visible = sections.some(el => !el.hidden);
    const placement = !visible && !accessory ? "empty" : minimized && visible ? "inline" : "expanded";
    if (root.dataset.glDock !== placement) {
      root.dataset.glDock = placement;
      changed = true;
    }
    tabs.refresh(selection);
    if (!changed && previous === tabs.value) return;
    editor?.sync();
    if (refocus && !destroyed && canRestoreFocus(root,focused)) {
      const current = root.querySelector('[role="tab"][aria-selected="true"]');
      if (current) current.focus({preventScroll: true});
      else focusPane(accessory);
    }
  }
  update({order});
  if (adaptive) editor = bindEditorDock(root,members.flat(),(changes,together) => {
    joined = together;
    update(changes,true);
  },adaptive,tabs.syncStop);
  return {indicator:editor?.marker, setBadge:tabs.setBadge, get value() { return tabs.value; }, get selection() { return selection; },
    get pressurePending() { return editor?.pending ?? false; },
    get lift() { return editor?.lift ?? 0; },
    get verticalLift() { return editor?.verticalLift ?? 0; },
    get releaseStrain() { return editor?.releaseStrain ?? 0; },
    get edgeRate() { return editor?.edgeRate ?? 0; },
    get plateLift() { return editor?.plateLift ?? 0; },
    get deformation() { return editor?.deformation ?? 0; },
    get sweep() { return editor?.sweep ?? 0; },
    get strain() { return editor?.strain ?? 0; },
    get compression() { return editor?.compression ?? 0; },
    get tension() { return editor?.tension ?? 0; },
    get flex() { return editor?.flex ?? 0; },
    get placement() { return root.dataset.glDock; }, update,
    destroy() {
      destroyed = true;
      editor?.destroy();
      tabs.destroy();
      root.removeEventListener("click", reselect);
      delete root.dataset.glDock;
    }};
}

// A host can cancel a route in capture, or disable its panel while a
// command is in flight. Include hidden ancestors across shadow boundaries.
function canNavigate(event, root, button) {
  return !event.defaultPrevented && button && root.contains(button) &&
    !button.matches(":disabled") && !disabledRegion(button) &&
    !event.composedPath().some(node => node.hidden);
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
    const focus = root.getRootNode().activeElement;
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
  // Holding Return through a push must not open the next destination
  // or activate Back after focus transfers to the remaining action.
  root.addEventListener("keydown", event => {
    const button = event.target.closest("button");
    if (button && (button === back || button === home || button === restore ||
        button.hasAttribute("data-destination"))) preventReturnRepeat(event);
  }, {signal:events.signal});
  root.addEventListener("click", event => {
    const button = event.target.closest("button");
    if (!canNavigate(event, root, button)) return;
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
    const focused = root.getRootNode().activeElement;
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
  for (const [key, button] of choices) button.addEventListener("click", event => {
    if (key === folder || !canNavigate(event, sidebar, button)) return;
    update({folder: key, collapsed});
    onChange(snapshot());
  }, {signal});
  toggle.addEventListener("keydown", preventReturnRepeat, {signal});
  toggle.addEventListener("click", event => {
    if (!canNavigate(event, root, toggle)) return;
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
  const span = paneSpan(root);
  let frame = 0, rollingBack = false;
  function layout() {
    if (frame) {
      cancelAnimationFrame(frame);
      frame = 0;
    }
    const space = span.value;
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
    span.measure();
    layout();
    if (shown === open && !events.signal.aborted) (open ? initialFocus : restoreFocus()).focus();
  }
  const {cancel, sync} = bindDivider(divider, {sizeInput, pane: panel, container: root, trailing: true, min, step, signal: events.signal,
    range({measure = false} = {}) {
      if (!rollingBack && ((measure && span.measure()) || frame)) layout();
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
  // A toolbar opener may live outside the layout. A held Enter must
  // not also fire the newly focused action after we transfer focus.
  for (const button of [opener, done]) {
    button.addEventListener("keydown", preventReturnRepeat, options);
    button.addEventListener("click", event => {
      const owner = button === done ? panel : opener.getRootNode();
      if (canNavigate(event, owner, button)) setShown(button === opener && !shown);
    }, options);
  }
  const composing = trackComposition(root,events.signal);
  root.addEventListener("keydown", event => {
    if (!shown || event.defaultPrevented || event.key !== "Escape" || composing(event)) return;
    event.preventDefault();
    setShown(false);
  }, options);
  const observer = new ResizeObserver(([entry]) => {
    if (!span.observe(entry.contentRect.width)) return;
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
      span.measure();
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
