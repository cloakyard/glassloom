// A selected row and the target of an open context menu may be different.
// Keep both as element references so filtering never retargets a pending action.
export function mountLibrary(root, onSelection = () => {}) {
  const get = selector => root.querySelector(selector);
  const search = get('[type="search"]');
  const list = get('[role="listbox"]');
  const rows = Array.from(list.querySelectorAll('[role="option"]'));
  const previous = get("[data-previous]");
  const next = get("[data-next]");
  const more = get("[data-actions]");
  const menu = get('[role="menu"]');
  const commands = Array.from(menu.querySelectorAll('[role="menuitem"]'));
  const dialog = get("dialog");
  const heading = dialog.querySelector("h2");
  const accept = get("[data-accept]");
  const events = new AbortController();
  function listen(node, type, callback, capture = false) {
    node.addEventListener(type, callback, {capture, signal: events.signal});
  }

  const removed = new Set();
  let selection = rows.find(row => row.getAttribute("aria-selected") === "true");
  let matches = [], reviews = 0, anchor = null, pending = null;
  const name = row => row.getAttribute("aria-label");
  const visible = () => matches.includes(selection) ? selection : null;

  function refresh() {
    const query = search.value.toLowerCase();
    matches = rows.filter(row => !removed.has(row) && name(row).toLowerCase().includes(query));
    const selected = visible();
    for (const row of rows) {
      row.hidden = !matches.includes(row);
      row.setAttribute("aria-selected", String(row === selected));
    }
    if (selected) list.setAttribute("aria-activedescendant", selected.id);
    else list.removeAttribute("aria-activedescendant");
    const index = matches.indexOf(selected);
    previous.disabled = index <= 0;
    next.disabled = index + 1 >= matches.length;
    more.disabled = !selected;
    get("[data-title]").textContent = selected ? name(selected) : "No selection";
    get("[data-description]").textContent = selected ? selected.dataset.preview
      : matches.length ? "Choose a place" : "No places found";
    get("[data-count]").textContent = matches.length + (matches.length === 1 ? " place" : " places");
    get("[data-totals]").textContent = "Reviews: " + reviews + " · Removed: " + removed.size;
    get("[data-empty]").hidden = !!matches.length;
    onSelection(selected);
  }
  function select(row) {
    if (!matches.includes(row)) return;
    selection = row;
    refresh();
    list.focus();
  }
  const move = step => select(matches[matches.indexOf(visible()) + step]);
  listen(previous, "click", () => move(-1));
  listen(next, "click", () => move(1));
  listen(list, "click", event => select(event.target.closest('[role="option"]')));
  listen(search, "input", event => { if (!event.isComposing) refresh(); });
  listen(search, "compositionend", refresh);

  function dismiss(restore = true) {
    menu.hidden = true;
    more.setAttribute("aria-expanded", "false");
    anchor = null;
    if (restore) list.focus();
  }
  // A touch tap can arrive before the scroll event which brought it on screen.
  // Anchor to live geometry, including when zoom or scrolling moves the trigger.
  function position() {
    if (!anchor) return;
    const box = anchor.trigger.getBoundingClientRect();
    if (box.bottom <= 0 || box.top >= innerHeight || !box.width) {
      const trigger = anchor.trigger === more ? more : list;
      dismiss(false);
      trigger.focus({preventScroll: true});
      return;
    }
    const x = box.left + anchor.dx;
    const y = box.top + anchor.dy;
    menu.style.left = Math.max(8, Math.min(x, innerWidth - menu.offsetWidth - 8)) + "px";
    menu.style.top = Math.max(8, Math.min(y, innerHeight - menu.offsetHeight - 8)) + "px";
  }
  function open(row, trigger, dx, dy) {
    if (!matches.includes(row) || dialog.open) return;
    anchor = {row, trigger, dx, dy};
    menu.setAttribute("aria-label", name(row));
    menu.hidden = false;
    more.setAttribute("aria-expanded", String(trigger === more));
    position();
    menu.focus({preventScroll: true});
  }
  listen(list, "contextmenu", event => {
    const row = event.target.closest('[role="option"]');
    if (!row) return;
    event.preventDefault();
    const box = row.getBoundingClientRect();
    open(row, row, event.clientX - box.left, event.clientY - box.top);
  });
  listen(list, "keydown", event => {
    if (event.ctrlKey || event.altKey || event.metaKey || event.isComposing) return;
    const row = visible();
    if (row && (event.key === "ContextMenu" || event.shiftKey && event.key === "F10")) {
      open(row, row, 24, row.offsetHeight);
    } else if (event.shiftKey) return;
    else if (event.key === "ArrowDown") move(1);
    else if (event.key === "ArrowUp") move(-1);
    else if (event.key === "Home") select(matches[0]);
    else if (event.key === "End") select(matches.at(-1));
    else return;
    event.preventDefault();
  });
  listen(more, "click", () => {
    if (!menu.hidden) return dismiss();
    open(visible(), more, 0, more.offsetHeight + 6);
  });
  listen(menu, "keydown", event => {
    const i = commands.indexOf(document.activeElement);
    if (event.key === "Escape" || event.key === "Tab") {
      dismiss();
      if (event.key === "Tab") return;
    } else if (event.key === "ArrowDown") commands[(i + 1) % commands.length].focus();
    else if (event.key === "ArrowUp") commands[i <= 0 ? commands.length - 1 : i - 1].focus();
    else if (event.key === "Home") commands[0].focus();
    else if (event.key === "End") commands.at(-1).focus();
    else return;
    event.preventDefault();
  });
  listen(document, "pointerdown", event => {
    if (!menu.hidden && !menu.contains(event.target) && !more.contains(event.target)) dismiss(false);
  }, true);
  listen(document, "focusin", event => {
    if (!menu.hidden && !menu.contains(event.target) && !more.contains(event.target)) dismiss(false);
  });
  listen(window, "resize", position);
  listen(window, "scroll", position, true);

  function ask(remove) {
    if (!anchor || pending) return;
    const {row} = anchor;
    dismiss();
    pending = {row, remove};
    heading.textContent = (remove ? "Remove " : "Review ") + name(row) + "?";
    get("[data-prompt]").textContent = remove ? "Remove this place from this tab." : "Mark this place for review.";
    accept.textContent = remove ? "Remove" : "Mark reviewed";
    accept.toggleAttribute("data-destructive", remove);
    dialog.setAttribute("role", remove ? "dialog" : "alertdialog");
    // Return can accept a review. Removing a place requires focusing or clicking Remove.
    const initial = remove ? heading : accept;
    heading.autofocus = remove;
    accept.autofocus = !remove;
    dialog.showModal();
    initial.focus();
  }
  listen(get("[data-review]"), "click", () => ask(false));
  listen(get("[data-remove]"), "click", () => ask(true));
  function finish(commit) {
    if (!pending) return;
    const {row, remove} = pending;
    pending = null;
    if (commit) {
      if (remove) {
        removed.add(row);
        if (selection === row) selection = null;
      } else reviews++;
      refresh();
    }
    dialog.close();
    list.focus();
  }
  listen(dialog, "cancel", event => { event.preventDefault(); finish(false); });
  listen(get("[data-cancel]"), "click", () => finish(false));
  listen(accept, "click", () => finish(true));
  refresh();
  return {destroy() {
    events.abort();
    dismiss(false);
    if (dialog.open) dialog.close();
  }};
}
