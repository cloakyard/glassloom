import {commandAvailable, mountPopover} from "./popover.mjs";
import {editorBreakpoints, editorDefaults, watchEditorSpace} from "./editor-space.mjs";

// The host renders trusted icon nodes, supplies localized strings and owns selection.
export function mountIconRail(root, {items, strings, icon, onChoose, onIndexReady, selected, section = false,
  delay = editorDefaults.delay, breakpoints, container = root.ownerDocument.documentElement}) {
  const sizes = editorBreakpoints(breakpoints);
  if (!items.length || new Set(items.map(item => item.id)).size !== items.length ||
      items.some(({id,label}) => typeof id !== "string" || !id || !label?.trim()) ||
      !["title","browse","search","close"].every(name => strings[name]?.trim()) ||
      typeof strings.count !== "function" || typeof onChoose !== "function" ||
      !Number.isFinite(delay) || delay < 0) throw new TypeError("Expected unique named commands and localized labels");
  const doc = root.ownerDocument, win = doc.defaultView;
  const events = new AbortController(), {signal} = events;
  const listen = (el, name, fn, opts = {}) => el.addEventListener(name, fn, {...opts, signal});
  function make(tag, cls, parent, text) {
    const node = doc.createElement(tag);
    node.className = cls;
    if (text) node.textContent = text;
    parent.append(node);
    return node;
  }
  function button(parent, label, key, cls) {
    const b = make("button", cls, parent);
    b.type = "button";
    b.setAttribute("aria-label", label);
    const glyph = icon(key);
    glyph.setAttribute("aria-hidden", "true");
    b.append(glyph);
    return b;
  }
  const fragment = doc.createDocumentFragment();
  const rail = make("nav", "gl-rail", fragment);
  rail.setAttribute("aria-label", strings.title);
  const launcher = button(rail, strings.browse, "Search", "gl-find");
  const list = make("div", "gl-icons", rail);
  list.setAttribute("role", "toolbar");
  list.setAttribute("aria-orientation", "vertical");
  list.setAttribute("aria-label", strings.title);
  const hint = make("div", "gl-name", fragment);
  hint.setAttribute("aria-hidden", "true");
  hint.hidden = true;
  const dialog = make("dialog", "gl-index", fragment);
  dialog.style.setProperty("--gl-rows",items.length);
  dialog.setAttribute("aria-label", strings.browse);
  const head = make("div", "gl-heading", dialog);
  make("strong", "", head, strings.browse);
  const search = make("input", "", dialog);
  search.type = "search";
  search.placeholder = strings.search;
  search.autocomplete = "off";
  search.setAttribute("aria-label", strings.search);
  const count = make("div", "gl-count", dialog);
  count.setAttribute("role", "status");
  const results = make("div", "gl-results", dialog);
  const buttons = [], entries = [], visible = [];
  const indices = new Map(items.map(({id},i) => [id,i]));
  const positions = new WeakMap();
  const disabled = new Set();
  const labels = [];
  let active, focused, pointed, shown, timer, hideTimer;
  function hide() {
    win.clearTimeout(timer);
    win.clearTimeout(hideTimer);
    if (!hint.hidden) hint.hidden = true;
    shown = null;
  }
  function show(b, now) {
    if (shown !== b || !now) hide();
    else win.clearTimeout(hideTimer);
    shown = b;
    function position() {
      if (shown !== b || dialog.open || !b.getClientRects().length) return;
      if (hint.hidden) {
        hint.textContent = b.getAttribute("aria-label");
        hint.hidden = false;
      }
      const r = b.getBoundingClientRect(), h = hint.getBoundingClientRect();
      const left = r.right + 12 + h.width > win.innerWidth || (b.matches(":dir(rtl)") && r.left > h.width + 12);
      const x = left ? r.left - 12 - h.width : r.right + 12;
      hint.style.left = Math.max(6, Math.min(win.innerWidth - h.width - 6, x)) + "px";
      hint.style.top = Math.max(6, Math.min(win.innerHeight - h.height - 6, r.top + (r.height-h.height)/2)) + "px";
    }
    if (now) position();
    else timer = win.setTimeout(position, delay);
  }
  function hideSoon() {
    win.clearTimeout(timer);
    hideTimer = win.setTimeout(hide, 180);
  }
  listen(hint, "pointerenter", () => win.clearTimeout(hideTimer));
  listen(hint, "pointerleave", hideSoon);
  // Keyboard scrolling can move a new icon under a stationary pointer.
  // Only real pointer travel should replace a keyboard label with hover.
  let pointerX, pointerY;
  listen(rail, "pointermove", e => {
    if (e.pointerType === "touch" || (e.clientX === pointerX && e.clientY === pointerY)) return;
    pointerX = e.clientX;
    pointerY = e.clientY;
    if (pointed && pointed !== shown && shown?.matches(":focus-visible")) show(pointed,false);
  });
  // Capture the button's own enter/leave, ignoring crossings between
  // paths in a glyph. The rail needs one set of listeners at any size.
  const isTool = b => b === launcher || positions.has(b);
  listen(rail, "pointerenter", e => {
    const b = e.target;
    if (!isTool(b) || e.pointerType === "touch") return;
    pointed = b;
    if ((b === shown && !hint.hidden) || shown?.matches(":focus-visible")) return;
    show(b, false);
  },{capture:true});
  listen(rail, "pointerleave", ({target:b}) => {
    if (!isTool(b)) return;
    if (pointed === b) pointed = null;
    if (shown === b && !b.matches(":focus-visible")) hideSoon();
  },{capture:true});
  listen(rail, "focus", ({target:b}) => {
    if (!isTool(b)) return;
    if (b !== launcher) rove(positions.get(b));
    if (b.matches(":focus-visible")) show(b, true);
  },{capture:true});
  listen(rail, "blur", ({target:b}) => {
    if (b === shown && b !== pointed) hide();
  },{capture:true});
  listen(rail, "pointerdown", hide);
  listen(doc, "keydown", e => {
    if (e.key === "Escape" && shown && !e.isComposing && !dialog.open && !e.defaultPrevented) {
      const visible = !hint.hidden;
      hide();
      if (visible) {
        e.preventDefault();
        e.stopPropagation();
      }
    }
  }, {capture:true});
  listen(list, "scroll", () => {
    if (shown?.matches(":focus-visible")) show(shown, true);
    else hide();
  });
  listen(win, "resize", hide);
  function rove(i) {
    if (i === focused) return;
    if (focused != null) buttons[focused].tabIndex = -1;
    focused = i;
    buttons[i].tabIndex = 0;
  }
  // An unavailable tool stays discoverable with a name and a focus stop
  // in the toolbar's arrow order. Both presentations share one gate.
  function setDisabled(id, unavailable) {
    const i = indices.get(id);
    if (signal.aborted || i == null || typeof unavailable !== "boolean") return false;
    if (disabled.has(i) === unavailable) return true;
    if (unavailable) disabled.add(i);
    else disabled.delete(i);
    setAvailability(buttons[i],unavailable);
    if (entries[i]) setAvailability(entries[i],unavailable);
    return true;
  }
  function setAvailability(node, unavailable) {
    if (unavailable) node.setAttribute("aria-disabled","true");
    else node.removeAttribute("aria-disabled");
  }
  function markNode(node, selected) {
    if (!section) node.setAttribute("aria-pressed",String(selected));
    else if (selected) node.setAttribute("aria-current","page");
    else node.removeAttribute("aria-current");
  }
  function mark(i, selected) {
    markNode(buttons[i],selected);
    if (entries[i]) markNode(entries[i],selected);
  }
  function revealButton(container, button) {
    const box = container.getBoundingClientRect(), item = button.getBoundingClientRect();
    if (item.top < box.top) container.scrollTop += item.top - box.top;
    else if (item.bottom > box.bottom) container.scrollTop += item.bottom - box.bottom;
  }
  function reveal() {
    if (list.contains(rail.getRootNode().activeElement)) return;
    rove(Math.max(0,active));
    // Never move the surrounding document to reveal a restored selection.
    if (active < 0 || list.hidden) return;
    revealButton(list,buttons[active]);
  }
  function update(id) {
    if (signal.aborted || (id != null && !indices.has(id))) return false;
    const index = indices.get(id) ?? -1;
    // Replaying the current selection must leave manual browsing alone.
    if (active === index) return true;
    if (active >= 0) mark(active,false);
    if (index >= 0) mark(index,true);
    active = index;
    reveal();
    return true;
  }
  function filter() {
    const value = search.value.trim().toLocaleLowerCase();
    const query = value && value.split(/\s+/);
    visible.length = 0;
    entries.forEach((b,i) => {
      const hidden = !!query && !query.every(t => labels[i].includes(t));
      if (b.hidden !== hidden) b.hidden = hidden;
      if (!hidden) visible.push(b);
    });
    const summary = strings.count(visible.length, items.length);
    if (count.textContent !== summary) count.textContent = summary;
    results.scrollTop = 0;
  }
  items.forEach((item,i) => {
    const b = button(list,item.label,item.icon,"gl-glyph");
    buttons.push(b);
    positions.set(b,i);
    if (i && items[i-1].group !== item.group) b.classList.add("gl-break");
    b.dataset.key = item.id;
    b.tabIndex = -1;
    mark(i,false);
    if (item.disabled) setDisabled(item.id,true);
  });
  function populate() {
    if (entries.length) return;
    const close = button(head, strings.close, "X", "gl-close");
    listen(close, "click", () => popup.dismiss());
    const fragment = doc.createDocumentFragment();
    items.forEach((item,i) => {
      const row = button(fragment,item.label,item.icon,"gl-result");
      entries.push(row);
      positions.set(row,i);
      row.dataset.key = item.id;
      make("span", "", row, item.label);
      if (item.group) make("small", "", row, item.group);
      labels.push([item.label,item.group,...(item.aliases ?? [])].join(" ").toLocaleLowerCase());
      markNode(row,active === i);
      if (disabled.has(i)) setAvailability(row,true);
    });
    results.append(fragment);
    onIndexReady?.();
  }
  function available(i,proxy) {
    const b = buttons[i], row = entries[i];
    if (signal.aborted || disabled.has(i) || rail.parentNode !== root || list.parentNode !== rail ||
        b.parentNode !== list || rail.closest("[hidden]") || !commandAvailable(b)) return false;
    // Compact layouts hide the icon list. A search filter can hide just
    // the proxy while its sidebar button stays usable.
    if (proxy) return results.parentNode === dialog && row.parentNode === results && commandAvailable(row);
    return !list.hidden && !row?.matches(':disabled, [aria-disabled="true" i]');
  }
  function choose(e) {
    const node = e.target.closest("button");
    const i = positions.get(node), proxy = e.currentTarget === results;
    if (i === undefined || node !== (proxy ? entries[i] : buttons[i]) ||
        dialog.open !== proxy || !available(i,proxy)) return;
    hide();
    if (proxy) popup.dismiss();
    // Focus restoration can revoke the command before the click is delivered.
    if (!dialog.open && available(i,proxy)) onChoose(items[i].id);
  }
  listen(list,"click",choose);
  listen(results,"click",choose);
  listen(list,"keydown",e => {
    const i = positions.get(e.target);
    if (i === undefined || e.altKey || e.ctrlKey || e.metaKey || e.isComposing) return;
    const j = {ArrowUp:i-1, ArrowDown:i+1, Home:0, End:items.length-1}[e.key];
    if (!Number.isInteger(j)) return;
    e.preventDefault();
    buttons[(j+items.length)%items.length].focus();
  });
  listen(list, "focusout", e => {
    if (!list.contains(e.relatedTarget)) rove(Math.max(0,active));
  });
  root.append(rail);
  // Keep both overlays in the same tree as their opener, outside clipped lists.
  (root.getRootNode().host ? root.getRootNode() : doc.body).append(dialog,hint);
  // A virtual keyboard can shrink the results after arrow navigation.
  // Reveal just the focused row, without scrolling the underlying editor.
  const resultSize = new win.ResizeObserver(() => {
    const field = dialog.getRootNode().activeElement;
    if (dialog.open && field?.parentNode === results) revealButton(results,field);
  });
  const popup = mountPopover({opener:launcher, dialog, initial:search, adaptive:true,
    edge:() => list.hidden ? "center" : "trailing",
    onOpen() { hide(); populate(); search.value = ""; filter(); resultSize.observe(results); },
    onClose() { resultSize.disconnect(); hide(); }});
  listen(search, "input", e => { if (!e.isComposing) filter(); });
  listen(search, "compositionend", filter);
  listen(dialog, "keydown", e => {
    if (e.isComposing || e.keyCode === 229 || e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.key === "Escape") {
      // A native search input otherwise consumes the first Escape to clear text.
      e.preventDefault();
      e.stopPropagation();
      popup.dismiss("escape");
      return;
    }
    if (e.target === search && e.key === "Enter" && visible.length === 1) {
      e.preventDefault();
      visible[0].click();
    } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const i = visible.indexOf(dialog.getRootNode().activeElement);
      const next = e.key === "ArrowDown" ? i+1 : i < 0 ? visible.length-1 : i-1;
      (visible[next] ?? search).focus();
    }
  });
  watchEditorSpace(container, signal, sizes, (space, compact) => {
    if (compact && list.contains(rail.getRootNode().activeElement)) launcher.focus({preventScroll:true});
    rail.dataset.glSpace = space;
    list.hidden = compact;
    popup.reposition();
    hide();
    if (!compact && active >= 0) reveal();
  });
  if (!update(selected)) update(null);
  // A keyboard shortcut can come from an in-progress text edit. Let the
  // native modal restore its selection without focusing the launcher first.
  function open() {
    const field = rail.getRootNode().activeElement;
    popup.open({returnFocus:field && field !== doc.body ? field : undefined});
  }
  return {rail, launcher, update, setDisabled, open, dismiss:popup.dismiss,
    destroy() {
      events.abort();
      resultSize.disconnect();
      hide();
      popup.destroy();
      rail.remove();
      hint.remove();
      dialog.remove();
    }};
}
