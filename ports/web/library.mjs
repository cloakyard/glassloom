import {rowTouch} from "./row-input.mjs";
import {trackComposition} from "./contact.mjs";

// A selected row and the target of an open context menu may be different.
// Keep both as element references so filtering never retargets a pending action.
export function mountLibrary(root, onSelection = () => {}) {
  const get = selector => root.querySelector(selector);
  const search = get('[type="search"]');
  const list = get('[role="listbox"]');
  const instructions = list.getAttribute("aria-describedby");
  const empty = get("[data-empty]");
  const rows = Array.from(list.querySelectorAll('[role="option"]'));
  const previous = get("[data-previous]");
  const next = get("[data-next]");
  const more = get("[data-actions]");
  const menu = get('[role="menu"]');
  const commands = Array.from(menu.querySelectorAll('[role="menuitem"]'));
  const confirmation = get("template[data-confirmation]");
  const events = new AbortController();
  function listen(node, type, callback, capture = false) {
    node.addEventListener(type, callback, {capture, signal: events.signal});
  }

  const removed = new Set();
  const composing = trackComposition(search,events.signal);
  let query = search.value.toLowerCase();
  let selection = rows.find(row => row.getAttribute("aria-selected") === "true");
  let matches = [], reviews = 0, anchor = null, pending = null;
  const name = row => row.getAttribute("aria-label");
  const visible = () => matches.includes(selection) ? selection : null;
  function text(selector, value) {
    const el = get(selector);
    if (el.textContent !== value) el.textContent = value;
  }

  function refresh() {
    touch.cancel();
    if (anchor) dismiss(false);
    // Read current host labels even on a key step. Decide visibility once
    // per option instead of searching the entire result for every row.
    matches = [];
    for (const row of rows) {
      const shown = !removed.has(row) && name(row).toLowerCase().includes(query);
      if (shown) matches.push(row);
      if (row.hidden !== !shown) row.hidden = !shown;
      const value = String(shown && row === selection);
      if (row.getAttribute("aria-selected") !== value) row.setAttribute("aria-selected", value);
    }
    const selected = visible();
    if (selected) list.setAttribute("aria-activedescendant", selected.id);
    else list.removeAttribute("aria-activedescendant");
    const index = matches.indexOf(selected);
    previous.disabled = index <= 0;
    next.disabled = index + 1 >= matches.length;
    more.disabled = !selected;
    text("[data-title]", selected ? name(selected) : "No selection");
    text("[data-description]", selected ? selected.dataset.preview
      : matches.length ? "Choose a place" : "No places found");
    get("[data-description]").classList.toggle("place-preview", !!selected);
    text("[data-count]", matches.length + (matches.length === 1 ? " place" : " places"));
    text("[data-totals]", "Reviews: " + reviews + " · Removed: " + removed.size);
    empty.hidden = !!matches.length;
    const description = empty.hidden ? instructions : empty.id;
    if (!description) list.removeAttribute("aria-describedby");
    else if (list.getAttribute("aria-describedby") !== description) list.setAttribute("aria-describedby", description);
    onSelection(selected);
  }
  function select(row) {
    if (!matches.includes(row)) return;
    selection = row;
    refresh();
    list.focus({preventScroll: true});
    row.scrollIntoView({block: "nearest", inline: "nearest"});
  }
  const move = step => select(matches[matches.indexOf(visible()) + step]);
  listen(previous, "click", () => move(-1));
  listen(next, "click", () => move(1));
  // Browsers can synthesize a mouse press and click after a held touch.
  // An actual new contact outside the menu dismisses it on pointerdown.
  listen(list, "mousedown", event => { if (anchor) event.preventDefault(); });
  listen(list, "click", event => {
    if (!anchor) select(event.target.closest('[role="option"]'));
  });
  // A selection change during composition also refreshes the list.
  // Keep every refresh on the last committed filter until the IME exits.
  function filter() {
    query = search.value.toLowerCase();
    refresh();
  }
  listen(search, "input", event => { if (!composing(event)) filter(); });
  listen(search, "compositionend", filter);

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
    const view = window.visualViewport;
    const left = view?.offsetLeft ?? 0, top = view?.offsetTop ?? 0;
    const width = view?.width ?? innerWidth, height = view?.height ?? innerHeight;
    if (box.bottom <= top || box.top >= top + height || box.right <= left ||
        box.left >= left + width || !box.width) {
      const trigger = anchor.trigger === more ? more : list;
      dismiss(false);
      trigger.focus({preventScroll: true});
      return;
    }
    menu.style.maxWidth = Math.max(1, width - 16) + "px";
    menu.style.maxHeight = Math.max(1, height - 16) + "px";
    const x = box.left + anchor.dx;
    const y = box.top + (anchor.dy ?? box.height);
    menu.style.left = Math.max(left + 8, Math.min(x, left + width - menu.offsetWidth - 8)) + "px";
    menu.style.top = Math.max(top + 8, Math.min(y, top + height - menu.offsetHeight - 8)) + "px";
  }
  function open(row, trigger, dx, dy) {
    if (!matches.includes(row) || pending) return;
    anchor = {row, trigger, dx, dy};
    menu.setAttribute("aria-label", name(row));
    menu.hidden = false;
    more.setAttribute("aria-expanded", String(trigger === more));
    position();
    menu.scrollTop = 0;
    commands[0].focus({preventScroll: true});
  }
  function openAt(row, x, y) {
    if (anchor) return true;
    const box = row.getBoundingClientRect();
    open(row, row, x - box.left, y - box.top);
    return !!anchor;
  }
  const touch = rowTouch(list, id => matches.find(row => row.id === id),
    null, openAt, events.signal, row => row.id);
  listen(list, "pointerdown", event => {
    if (event.pointerType !== "touch" || !event.isPrimary || event.button) return;
    const row = event.target.closest('[role="option"]');
    if (matches.includes(row)) touch.start(event, row);
  });
  listen(list, "contextmenu", event => {
    const row = event.target.closest('[role="option"]');
    if (row && openAt(row, event.clientX, event.clientY)) event.preventDefault();
  });
  listen(list, "keydown", event => {
    if (event.ctrlKey || event.altKey || event.metaKey || event.isComposing) return;
    const row = visible();
    if (row && (event.key === "ContextMenu" || event.shiftKey && event.key === "F10")) {
      row.scrollIntoView({block: "nearest", inline: "nearest"});
      open(row, row, 24);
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
    open(visible(), more, 0);
  });
  // Firefox on Linux delivers a second contextmenu to the newly focused
  // command after Shift+F10. Its native menu would consume the next Enter.
  listen(menu, "contextmenu", event => event.preventDefault());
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
  if (window.visualViewport) {
    listen(window.visualViewport, "resize", position);
    listen(window.visualViewport, "scroll", position);
  }

  function ask(remove) {
    if (!anchor || pending) return;
    const {row} = anchor;
    dismiss();
    // WebKitGTK can retain the previous accessible role and prompt if the
    // same dialog changes from a review alert to a removal confirmation.
    const dialog = document.importNode(confirmation.content.querySelector("dialog"), true);
    const heading = dialog.querySelector("h2");
    const accept = dialog.querySelector("[data-accept]");
    pending = {row, remove, dialog};
    heading.textContent = (remove ? "Remove " : "Review ") + name(row) + "?";
    dialog.querySelector("[data-prompt]").textContent = remove ? "Remove this place from this tab." : "Mark this place for review.";
    accept.textContent = remove ? "Remove" : "Mark reviewed";
    accept.toggleAttribute("data-destructive", remove);
    dialog.setAttribute("role", remove ? "dialog" : "alertdialog");
    // Return can accept a review. Removing a place requires focusing or clicking Remove.
    const initial = remove ? heading : accept;
    heading.autofocus = remove;
    accept.autofocus = !remove;
    dialog.addEventListener("cancel", event => { event.preventDefault(); finish(false); });
    dialog.querySelector("[data-cancel]").addEventListener("click", () => finish(false));
    accept.addEventListener("click", () => finish(true));
    root.append(dialog);
    dialog.showModal();
    initial.focus();
  }
  listen(get("[data-review]"), "click", () => ask(false));
  listen(get("[data-remove]"), "click", () => ask(true));
  function finish(commit) {
    if (!pending) return;
    const {row, remove, dialog} = pending;
    pending = null;
    if (commit) {
      if (remove) {
        removed.add(row);
        if (selection === row) selection = null;
      } else reviews++;
      refresh();
    }
    dialog.close();
    dialog.remove();
    list.focus();
  }
  refresh();
  return {destroy() {
    events.abort();
    dismiss(false);
    finish(false);
  }};
}
