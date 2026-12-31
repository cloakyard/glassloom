import {mountGeometryReader} from "./adaptive.mjs";
import {commandAvailable as available, mountPopover} from "./popover.mjs";
import {menuMotion} from "./menu-motion.mjs";
import {editorDefaults} from "./editor-space.mjs";

// Match GlassToolbarMetrics in logical pixels. The title budget is separate
// from the edge insets. A flexible spacer can absorb slack before More.
const defaults = {
  leadingInset: 12, titleGap: 12, trailingInset: 8,
  diameter: 36, actionGap: 9, groupGap: 16, flexibleGap: 14,
  overflowGap: 8, flexibleOverflowGap: 7, restoreMargin: 12, liveRestoreMargin: 0,
};

function arrange(width, slots, titleWidth, trailing, previous, metrics, live, pinnedMore = false) {
  const {diameter, overflowGap, flexibleOverflowGap} = metrics;
  const nominal = metrics.leadingInset + metrics.titleGap + metrics.trailingInset;
  const inset = Math.min(nominal, Math.max(0, width - diameter));
  const available = width - inset;
  const visible = new Set(slots);
  // Mirror GlassAdaptiveToolbar::arrange. Only the gap before the next
  // visible group changes when we remove the leading one.
  let size = 0, flex = 0, ordered = true;
  for (let i = 0; i < slots.length; i++) {
    const slot = slots[i];
    size += slot.width;
    if (i) {
      size += slot.gap;
      if (slot.flexible && !trailing) flex++;
      if (slot.priority > slots[i - 1].priority) ordered = false;
    }
  }
  // A ToolbarOverflowMenu keeps More alongside the primary actions, even
  // at full width. Reserve its target before deciding what to collapse.
  let moreGap = pinnedMore && slots.length ? overflowGap : 0, stretch = false;
  const full = titleWidth + size + (pinnedMore ? diameter + moreGap : 0);
  const restoreMargin = live ? metrics.liveRestoreMargin : metrics.restoreMargin;
  if (full + (previous === full ? restoreMargin : 0) > available) {
    // Ties collapse from the end. The usual source order needs no sort.
    const order = ordered ? null : slots.map((_, i) => i).sort((a, b) =>
      slots[b].priority - slots[a].priority);
    let first = 0, end = slots.length;
    for (let n = end - 1; n >= 0; n--) {
      const i = order ? order[n] : n;
      visible.delete(slots[i]);
      size -= slots[i].width;
      while (first < end && !visible.has(slots[first])) first++;
      while (first < end && !visible.has(slots[end - 1])) end--;
      if (first === end) {
        size = moreGap = 0;
        stretch = false;
        break;
      }
      const orphan = slots[Math.max(first, i)];
      size -= orphan.gap;
      if (orphan.flexible && !trailing) flex--;
      stretch = !!slots[end]?.flexible;
      moreGap = stretch ? flexibleOverflowGap : overflowGap;
      if (titleWidth + size + moreGap + diameter <= available) break;
    }
  }
  const collapsed = visible.size < slots.length;
  const overflow = pinnedMore || collapsed;
  const rest = Math.max(0, available - size - (overflow ? diameter + moreGap : 0));
  const expandMore = collapsed && (trailing || stretch);
  const leading = flex || expandMore ? Math.min(rest, titleWidth) : rest;
  const share = (rest - leading) / Math.max(1, flex + Number(expandMore));
  return {visible, scale: nominal ? inset / nominal : 1, leading, extra: trailing ? 0 : share,
    moreGap: moreGap + (expandMore ? share : 0), collapsedAt: collapsed ? full : null};
}

function label(node) {
  return node.getAttribute("aria-label") || node.textContent.trim();
}

function overflowMenu(more, backLabel, signal) {
  const doc = more.ownerDocument;
  const dialog = doc.createElement("dialog");
  const menu = doc.createElement("div");
  dialog.className = "gl-overflow";
  dialog.setAttribute("aria-label", label(more));
  menu.setAttribute("role", "menu");
  dialog.append(menu);
  more.after(dialog);
  const motion = menuMotion(dialog,signal);
  let groups = [], branch;
  const entries = new Map();
  const focused = () => dialog.getRootNode().activeElement;
  function enabled(item) {
    if (!item) return true; // Back
    if (item.commands) return item.commands.some(enabled);
    return available(item) && groups.some(({node, commands}) =>
      node.parentElement === more.parentElement && item.parentElement === node && commands.includes(item));
  }
  function focusAvailable() {
    const next = menu.querySelector("button:enabled:not([data-back])") ?? menu.querySelector("button:enabled");
    if (next) next.focus();
    else popup.dismiss();
  }
  function sync(button,item) {
    button.disabled = !enabled(item);
    const pressed = item?.getAttribute?.("aria-pressed");
    const toggle = ["true","false","mixed"].includes(pressed);
    button.setAttribute("role",toggle ? "menuitemcheckbox" : "menuitem");
    if (toggle) button.setAttribute("aria-checked",pressed);
    else button.removeAttribute("aria-checked");
  }
  const rowName = item => item ? label(item.node ?? item) : backLabel;
  const currentName = (button,item) => button.textContent === rowName(item) &&
    (!branch || menu.getAttribute("aria-label") === label(branch.node));
  // Keep the menu live if undo history changes while it is open. A renamed
  // command needs a new row so a held key or pointer cannot invoke its
  // replacement on release. Restore focus to the same source when possible.
  const availability = new MutationObserver(() => {
    const active = focused();
    for (const [button, item] of entries) {
      if (!currentName(button,item)) {
        const before = entries.get(active);
        rows(branch);
        if (before !== undefined) {
          for (const [row, source] of entries) {
            if (source === before && !row.disabled) return row.focus();
          }
          focusAvailable();
        }
        return;
      }
      sync(button,item);
    }
    if (active?.disabled) focusAvailable();
  });
  function rows(group) {
    branch = group;
    entries.clear();
    menu.replaceChildren();
    menu.setAttribute("aria-label", label(group?.node ?? more));
    function add(item) {
      const button = doc.createElement("button");
      button.type = "button";
      button.textContent = rowName(item);
      if (item?.commands) button.setAttribute("aria-haspopup", "menu");
      sync(button,item);
      if (!item) button.dataset.back = "";
      entries.set(button, item);
      menu.append(button);
    }
    if (group) {
      add(null);
      for (const command of group.commands) add(command);
    } else {
      for (const slot of groups) {
        add(slot.commands.length === 1 ? slot.commands[0] : slot);
      }
    }
    // Place a taller branch before the next paint. Waiting for the
    // size observer would leave its last row offscreen for a frame.
    if (dialog.open) popup.reposition();
  }
  const popup = mountPopover({opener: more, dialog, adaptive:true, onOpen() {
    rows(null);
    for (const {node} of groups) availability.observe(node, {childList:true, subtree:true, characterData:true,
      attributes:true, attributeFilter:["disabled","aria-disabled","inert","hidden","aria-pressed","aria-label"]});
    availability.observe(more.parentElement, {childList:true, attributes:true, attributeFilter:["aria-disabled","inert"]});
  }, onShow:motion.open, onMenuPosition:motion.reposition,
  onClose(reason) { motion.stop(reason); availability.disconnect(); }});
  motion.attach(more,() => popup.open({detail:1,pointerType:"touch"}),popup.dismiss);
  const options = {signal};
  more.addEventListener("keydown", event => {
    const {key} = event;
    if (event.defaultPrevented || event.isComposing || event.altKey || event.ctrlKey || event.metaKey ||
        (key !== "ArrowDown" && key !== "ArrowUp")) return;
    event.preventDefault();
    popup.open();
    if (dialog.open && key === "ArrowUp") [...menu.querySelectorAll("button:enabled")].at(-1)?.focus();
  }, options);
  function enter(group) {
    rows(group);
    motion.branch(menu,false);
    focusAvailable();
  }
  function back() {
    const parent = branch;
    rows(null);
    motion.branch(menu,true);
    for (const [button, item] of entries) {
      if (item.node === parent.node && !button.disabled) return button.focus();
    }
    focusAvailable();
  }
  menu.addEventListener("click", event => {
    const item = entries.get(event.target);
    if (!dialog.open || item === undefined || !enabled(item) || !currentName(event.target,item)) return;
    if (item === null) back();
    else if (item.commands) enter(item);
    else {
      popup.dismiss();
      // Returning focus can itself replace or disable a command.
      if (!signal.aborted && enabled(item) && currentName(event.target,item)) item.click();
    }
  }, options);
  dialog.addEventListener("keydown", event => {
    if (event.defaultPrevented || event.isComposing || event.altKey || event.ctrlKey || event.metaKey) return;
    const {key} = event;
    const rtl = getComputedStyle(more).direction === "rtl";
    const active = focused();
    const item = entries.get(active);
    if (branch && (key === "Escape" || key === (rtl ? "ArrowRight" : "ArrowLeft"))) back();
    else if (item?.commands && enabled(item) && key === (rtl ? "ArrowLeft" : "ArrowRight")) enter(item);
    else if (["ArrowDown", "ArrowUp", "Home", "End"].includes(key)) {
      const enabled = [...menu.querySelectorAll("button:enabled:not([data-back])")];
      const i = enabled.indexOf(active), count = enabled.length;
      const next = key === "Home" ? 0 : key === "End" ? count - 1
        : (i + (key === "ArrowDown" ? 1 : -1) + count) % count;
      enabled[next]?.focus();
    } else return;
    event.preventDefault();
  }, options);
  return {
    get open() { return dialog.open; },
    update(displaced) {
      // Resolve the old highlighted command before changing row membership.
      const current = entries.get(focused());
      const changed = displaced.length !== groups.length || displaced.some((slot, i) => {
        const old = groups[i];
        return slot.node !== old.node || slot.commands.length !== old.commands.length ||
          slot.commands.some((button, j) => button !== old.commands[j]);
      });
      if (changed) popup.dismiss("reflow");
      groups = displaced;
      return changed && current?.tagName === "BUTTON" ? current : null;
    },
    destroy() { popup.destroy(); dialog.remove(); },
  };
}

export function mountToolbar(root, {
  placement = "automatic", titleWidth, trailing, metrics = {}, backLabel = "Back", onChange = () => {},
} = {}) {
  const title = root.querySelector(":scope > [data-toolbar-title]");
  const more = root.querySelector(":scope > [data-more]");
  // Choosing a phone/tablet placement on desktop preserves touch diameters.
  // Only the geometry changes. Priorities, focus and overflow stay shared.
  const top = placement === "topBarTrailing", bottom = placement === "bottomBar";
  if (!top && !bottom && placement !== "automatic") throw new TypeError("Unknown toolbar placement");
  const mobile = top || bottom;
  titleWidth ??= title ? 232 : 0;
  trailing ??= top || (!bottom && !!title);
  const m = {...defaults,
    ...(!title && {titleGap: 0, trailingInset: defaults.leadingInset}),
    ...(mobile && {actionGap: 10, groupGap: 13}), ...metrics};
  const {leadingInset, trailingInset} = metrics;
  if ((!title && (titleWidth || m.titleGap)) || !more ||
      ![titleWidth, ...Object.values(m)].every(n => Number.isFinite(n) && n >= 0) || !m.diameter) {
    throw new TypeError("Expected a More button, finite dimensions and a title for title spacing");
  }
  const events = new AbortController();
  const popup = overflowMenu(more, backLabel, events.signal);
  const px = n => n + "px";
  root.style.setProperty("--gl-action-gap", px(m.actionGap));
  let collapsedAt = null, origin = null, lastWidth, liveResize = false;
  const coarse = root.ownerDocument.defaultView.matchMedia("(any-pointer: coarse)");
  // Size the layout and the targets together. A trackpad can become the
  // primary pointer on a tablet while touch remains available.
  function syncSize() {
    m.diameter = metrics.diameter ?? (mobile || coarse.matches ? 44 : defaults.diameter);
    root.style.setProperty("--gl-action-size",px(m.diameter));
    collapsedAt = lastWidth = null;
    liveResize = false;
  }
  syncSize();
  if (!mobile && metrics.diameter === undefined) coarse.addEventListener("change",() => {
    syncSize();
    refresh();
  },{signal:events.signal});
  // Compare the bar with local slot widths even inside a zoomed editor.
  const localWidth = width => width/(root.currentCSSZoom || 1);
  function refresh({live} = {}) {
    if (events.signal.aborted || !root.getClientRects().length) return;
    const slots = [], inlineGroups = [];
    for (const node of root.querySelectorAll(":scope > .gl-control-group")) {
      // The toolbar hides entire groups to overflow them. A hidden button
      // inside the group was removed from both presentations by the app.
      const commands = [...node.querySelectorAll(":scope > button:not([hidden])")];
      if (!commands.length) {
        node.hidden = true;
        continue;
      }
      const {spacer, priority = 0} = node.dataset;
      const flexible = spacer === "flexible";
      const gap = flexible ? m.flexibleGap : Number(spacer ?? m.groupGap);
      if (!Number.isFinite(gap) || gap < 0 || !Number.isFinite(Number(priority))) {
        throw new TypeError("Expected finite priority and nonnegative spacing");
      }
      const width = commands.length * m.diameter + (commands.length - 1) * m.actionGap;
      const slot = {node, commands, width, flexible, gap, priority: Number(priority)};
      slots.push(slot);
      if (!node.hasAttribute("data-overflow-only")) inlineGroups.push(slot);
    }
    const width = localWidth(root.getBoundingClientRect().width);
    if (mobile) {
      // Use the bar's own width. A split pane can become compact without
      // changing the viewport. Blend the outer insets during that resize.
      const {shortWidth, tablet} = editorDefaults.breakpoints;
      const compact = Math.min(1, Math.max(0, (tablet - width) / (tablet - shortWidth)));
      const edge = 10 + compact * (top ? 6 : 20);
      m.leadingInset = leadingInset ?? edge;
      m.trailingInset = trailingInset ?? edge;
    }
    // A scroll or repaint at the same width must not change the threshold.
    if (width !== lastWidth) liveResize = !!live;
    lastWidth = width;
    const plan = arrange(width, inlineGroups, titleWidth, trailing, collapsedAt, m, liveResize,
      inlineGroups.length !== slots.length);
    collapsedAt = plan.collapsedAt;
    const hidden = slots.filter(slot => !plan.visible.has(slot));
    const highlighted = popup.update(hidden);
    const active = root.getRootNode().activeElement;
    if (active !== more && !popup.open) origin = null;
    if (highlighted) origin = highlighted;
    const moved = hidden.some(slot => slot.commands.includes(active));
    if (moved) origin = active;
    const start = m.leadingInset * plan.scale + (title ? 0 : plan.leading);
    root.style.paddingInline = px(start) + " " + px(m.trailingInset * plan.scale);
    if (title) {
      title.style.width = px(plan.leading);
      title.style.marginInlineEnd = px(m.titleGap * plan.scale);
    }
    more.style.marginInlineStart = px(plan.moreGap);
    if (hidden.length) more.hidden = false;
    if (moved) more.focus({preventScroll: true});
    let first = true;
    let promoted;
    for (const slot of slots) {
      if (slot.node.hidden && plan.visible.has(slot)) promoted ??= slot.commands.find(available);
      slot.node.hidden = !plan.visible.has(slot);
      if (slot.node.hidden) continue;
      const gap = first ? 0 : slot.gap + (slot.flexible ? plan.extra : 0);
      slot.node.style.marginInlineStart = px(gap);
      first = false;
    }
    const inline = [...plan.visible].flatMap(slot => slot.commands);
    if (active === more && (inline.includes(origin) || !hidden.length)) {
      const target = inline.includes(origin) && available(origin) ? origin : promoted ?? inline.find(available);
      target?.focus({preventScroll: true});
      origin = null;
    }
    more.hidden = !hidden.length;
    onChange({inline, overflow: hidden.map(slot => slot.node)});
  }
  const reader = mountGeometryReader(root, ({frame}) => {
    if (localWidth(frame.width) !== lastWidth) refresh();
  });
  return {refresh, destroy() {
    events.abort();
    reader.destroy();
    popup.destroy();
    root.style.removeProperty("--gl-action-size");
    root.style.removeProperty("--gl-action-gap");
    root.style.paddingInline = "";
    if (title) {
      title.style.width = "";
      title.style.marginInlineEnd = "";
    }
    more.style.marginInlineStart = "";
    more.hidden = true;
    for (const group of root.querySelectorAll(":scope > .gl-control-group")) {
      group.hidden = group.hasAttribute("data-overflow-only");
      group.style.marginInlineStart = "";
    }
  }};
}

// A title menu browses independently of the committed title. Escape and
// clicks outside the dialog return to the opener without calling onChange.
export function mountToolbarTitleMenu(opener, {items, value, label, boundary, onChange}) {
  const doc = opener.ownerDocument;
  const dialog = doc.createElement("dialog"), menu = doc.createElement("div");
  const buttons = new Map();
  let revision = 0, destroyed = false;
  const eligible = button => menu.parentNode === dialog && button.parentNode === menu && available(button);
  const enabled = () => [...buttons.values()].filter(eligible);
  if (!label?.trim()) throw new TypeError("Expected a title menu label");
  dialog.className = "gl-overflow gl-title-menu";
  dialog.setAttribute("aria-label", label);
  menu.setAttribute("role", "menu");
  menu.setAttribute("aria-label", label);
  dialog.append(menu);
  for (const item of items) {
    if (typeof item.id !== "string" || !item.id || buttons.has(item.id) || !item.label?.trim()) {
      throw new TypeError("Expected unique menu ids and nonempty labels");
    }
    const button = doc.createElement("button");
    button.type = "button";
    button.setAttribute("role", "menuitemradio");
    button.disabled = !!item.disabled;
    button.textContent = item.label;
    const id = item.id;
    button.addEventListener("click", () => {
      if (!dialog.open || !eligible(button) || !available(opener)) return;
      const before = revision;
      popup.dismiss();
      // A host update or unmount during focus return owns the selection,
      // even if it restored the same id that was current before the press.
      if (before !== revision || !eligible(button) || !available(opener) || value === id) return;
      select(id);
      onChange?.(id);
    });
    buttons.set(id, button);
    menu.append(button);
  }
  function select(id) {
    if (!buttons.has(id) || buttons.get(id).disabled) throw new RangeError("Expected an enabled menu item");
    value = id;
    opener.textContent = buttons.get(id).textContent;
    for (const [key, button] of buttons) button.setAttribute("aria-checked", String(key === id));
  }
  const original = [...opener.childNodes];
  const styled = opener.classList.contains("gl-title-button");
  select(value);
  opener.classList.add("gl-title-button");
  opener.after(dialog);
  let prefix = "", lastKey = 0;
  const events = new AbortController();
  const motion = menuMotion(dialog,events.signal);
  const popup = mountPopover({opener, dialog, boundary, onShow:motion.open, onMenuPosition:motion.reposition,
    onClose:motion.stop, onOpen() {
    revision++;
    prefix = "";
    const selected = buttons.get(value);
    const target = eligible(selected) ? selected : enabled()[0];
    for (const button of buttons.values()) button.autofocus = button === target;
  }});
  motion.attach(opener,() => popup.open({detail:1,pointerType:"touch"}),popup.dismiss);
  function move(button) {
    button?.focus();
    button?.scrollIntoView({block: "nearest"});
  }
  function open() {
    popup.open();
    if (dialog.open) move(menu.querySelector("[autofocus]"));
  }
  const expand = event => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      open();
    }
  };
  opener.addEventListener("keydown", expand, {signal:events.signal});
  dialog.addEventListener("keydown", event => {
    const {key} = event;
    if (!dialog.open || event.isComposing || event.ctrlKey || event.altKey || event.metaKey) return;
    const choices = enabled();
    if (!choices.length) return;
    const index = choices.indexOf(dialog.getRootNode().activeElement);
    if (key === "Home") move(choices[0]);
    else if (key === "End") move(choices.at(-1));
    else if (key === "ArrowDown") move(choices[index+1] ?? choices[0]);
    else if (key === "ArrowUp") move(choices[index-1] ?? choices.at(-1));
    else if (key.length === 1 && key !== " ") {
      const char = key.toLocaleLowerCase();
      prefix = event.timeStamp - lastKey < 750 && prefix !== char ? prefix + char : char;
      lastKey = event.timeStamp;
      const candidates = [...choices.slice(index + 1), ...choices.slice(0, index + 1)];
      move(candidates.find(button => button.textContent.toLocaleLowerCase().startsWith(prefix)));
    } else return;
    event.preventDefault();
  });
  return {open, dismiss: popup.dismiss, get value() { return value; },
    update(id) {
      if (destroyed) return;
      const before = ++revision;
      popup.dismiss();
      if (revision === before) select(id);
    },
    destroy() {
      if (destroyed) return;
      destroyed = true;
      revision++;
      events.abort();
      popup.destroy();
      dialog.remove();
      opener.replaceChildren(...original);
      if (!styled) opener.classList.remove("gl-title-button");
    }};
}
