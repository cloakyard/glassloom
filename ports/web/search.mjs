import {followEditingViewport, revealItem} from "./editing-viewport.mjs";
import {disabledRegion,preventReturnRepeat} from "./contact.mjs";

// A native editor owns selection, undo and marked text. The host supplies
// synchronous {id, name, ...} matches in display order and renders the results.
export function mountSearch(root, {matches, onChange = () => {}, onHighlight = () => {}, onSubmit = () => {}}) {
  const input = root.querySelector("input[role=combobox]");
  const list = root.querySelector("[role=listbox]");
  const group = root.querySelector("[data-scopes]");
  const scopes = Array.from(group?.querySelectorAll("input[type=radio]") ?? []);
  const empty = root.querySelector("[data-unavailable]");
  if (!input || !list?.id) throw new TypeError("Expected a combobox and a named listbox with an id");
  const events = new AbortController();
  followEditingViewport(input, events.signal);
  const listen = (node, type, fn) => node.addEventListener(type, fn, {signal: events.signal});
  const active = () => input.getRootNode().activeElement;
  const available = node => root.contains(node) && !node.matches(":disabled") &&
    !node.closest("[hidden]") && !disabledRegion(node);
  let query = input.value, scope = Math.max(0, scopes.findIndex(node => node.checked));
  let composing = false, cursor, results = [], serial = 0;
  // Keep the displayed record with its own option. A host may reorder
  // results or insert a stale node while the popup is still visible.
  const items = new Map();
  const current = node => items.has(node) && node.parentElement === list && available(node) &&
    node.getClientRects().length && getComputedStyle(node).visibility === "visible";
  input.setAttribute("aria-controls", list.id);
  input.setAttribute("aria-autocomplete", "list");

  function highlight(node) {
    const previous = cursor;
    previous?.setAttribute("aria-selected", "false");
    cursor = node;
    if (!node) {
      input.removeAttribute("aria-activedescendant");
      if (!list.hidden) list.scrollTop = 0;
      if (previous) onHighlight(null);
      return;
    }
    node.setAttribute("aria-selected", "true");
    input.setAttribute("aria-activedescendant", node.id);
    // Scroll the popup only. Keep the page and the caret in place.
    revealItem(list, node);
    if (previous !== node) onHighlight(items.get(node));
  }

  // Keep an open list expanded across edits. Swap the options in one
  // mutation so an assistive client never sees an intermediate collapse.
  function replaceOptions(options = []) {
    const open = options.length > 0;
    if (!open) items.clear();
    if (open || list.hasChildNodes()) list.replaceChildren(...options);
    if (list.hidden === open) list.hidden = !open;
    if (input.getAttribute("aria-expanded") !== String(open)) input.setAttribute("aria-expanded", String(open));
  }

  function close() {
    highlight();
    replaceOptions();
  }

  function suggest() {
    highlight();
    if (events.signal.aborted || composing || active() !== input || !query || !results.length || !available(input))
      return replaceOptions();
    // Detach the old nodes on refresh. A delayed activation of option 2
    // must never submit a new occupant of the same slot.
    items.clear();
    const options = results.slice(0, 8).map(item => {
      const option = root.ownerDocument.createElement("div");
      option.id = list.id + "-" + ++serial;
      option.setAttribute("role", "option");
      option.setAttribute("aria-selected", "false");
      option.textContent = item.name;
      items.set(option, item);
      return option;
    });
    replaceOptions(options);
  }

  function refresh(open = true) {
    results = matches(query, scope);
    if (open) suggest();
    else close();
    if (empty) {
      const hidden = results.length !== 0;
      if (empty.hidden !== hidden) empty.hidden = hidden;
      const term = empty.querySelector("[data-query]");
      if (term && term.textContent !== query) term.textContent = query;
    }
    onChange({query, scope, results});
  }

  function selectScope(index) {
    scope = index;
    scopes[index].checked = true;
    refresh();
  }

  function stepScope(direction) {
    // A native radio can inherit its disabled state from a fieldset or
    // an ancestor. Do not re-submit the current scope when it is alone.
    for (let distance = 1; distance < scopes.length; distance++) {
      const next = (scope + distance * direction + scopes.length) % scopes.length;
      if (available(scopes[next])) return selectScope(next);
    }
  }

  function step(backward) {
    const start = cursor?.parentElement === list ? cursor : null;
    let node = start ? (backward ? start.previousElementSibling : start.nextElementSibling)
      : (backward ? list.lastElementChild : list.firstElementChild);
    while (node && !current(node)) node = backward ? node.previousElementSibling : node.nextElementSibling;
    // Down stops on the final suggestion. Up past the first goes back
    // to the original query, preserving the native editor selection.
    if (!node && !backward && current(start)) return;
    highlight(node);
  }

  function submit(node) {
    const item = items.get(node);
    if (item) input.value = query = item.name;
    input.select();
    refresh(false);
    if (!events.signal.aborted) onSubmit({query, scope, item});
  }

  function restoreEditor(before, outer) {
    // The result callback may move focus to a different editor or unmount.
    if (events.signal.aborted || !available(input)) return;
    const doc = input.ownerDocument;
    const unchanged = active() === before && doc.activeElement === outer;
    if (unchanged || doc.activeElement === doc.body) input.focus({preventScroll: true});
  }

  function clear() {
    if (events.signal.aborted || composing) return;
    const before = active(), outer = input.ownerDocument.activeElement;
    input.value = query = "";
    refresh();
    restoreEditor(before, outer);
  }

  function refreshResults() {
    // New results can arrive while a recovery action has keyboard focus.
    // Keep it on that action through repeated misses, then return to Search.
    const before = active(), outer = input.ownerDocument.activeElement;
    const recovering = empty && !empty.hidden && empty.contains(before);
    refresh();
    if (recovering && empty.hidden) restoreEditor(before, outer);
  }

  const editing = node => node === input || group?.contains(node) || node?.matches?.("[data-clear]");
  listen(root, "focusin", () => {
    if (group) group.hidden = !editing(active());
    if (active() === input) suggest();
  });
  listen(root, "focusout", event => {
    close();
    if (!group || editing(event.relatedTarget)) return;
    // Firefox can send a null relatedTarget while moving between radios.
    // Removing the destination here would send focus back to the document.
    if (!event.relatedTarget && group.contains(event.target)) {
      setTimeout(() => {
        if (!events.signal.aborted) group.hidden = !editing(active());
      }, 0);
    } else group.hidden = true;
  });
  listen(input, "compositionstart", () => { composing = true; close(); });
  function edit() {
    if (query === input.value) return;
    query = input.value;
    refresh();
  }
  listen(input, "compositionend", () => { composing = false; edit(); });
  listen(input, "beforeinput", event => { if (!available(input)) event.preventDefault(); });
  listen(input, "input", event => { if (!composing && !event.isComposing) edit(); });
  listen(input, "keydown", event => {
    if (event.defaultPrevented || composing || event.isComposing || event.keyCode === 229 ||
        event.metaKey || event.altKey) return;
    const key = event.key;
    // A capture handler can move focus before this key reaches the field.
    if (active() !== input || !available(input)) {
      if (key === "Enter") event.preventDefault();
      return;
    }
    if (event.ctrlKey && !event.shiftKey && scopes.length && (key === "PageUp" || key === "PageDown")) {
      stepScope(key === "PageUp" ? -1 : 1);
    } else if (key === "ArrowLeft" || key === "ArrowRight" || (event.ctrlKey && key === "a")) {
      highlight();
      return;
    } else if (event.ctrlKey || event.shiftKey) return;
    else if (key === "ArrowDown" || key === "ArrowUp") {
      if (list.hidden) suggest();
      if (list.hidden) return;
      step(key === "ArrowUp");
    } else if (key === "Enter") {
      // A revoked preview must not turn Return into a different submission.
      if (cursor && !current(cursor)) close();
      else if (!event.repeat) submit(cursor);
    } else if (key === "Escape") {
      if (!list.hidden) close();
      else { clear(); input.blur(); }
    } else return;
    event.preventDefault();
  });
  listen(list, "pointerdown", event => event.preventDefault());
  listen(list, "click", event => {
    if (event.defaultPrevented || composing || active() !== input || !available(input)) return;
    const option = event.target.closest('[role="option"]');
    if (current(option)) submit(option);
  });
  // Clicking the text of a label can blur the editor before the browser
  // forwards its click to the radio. Keep the whole strip mounted.
  if (group) {
    listen(group, "mousedown", event => {
      if (event.button === 0 && event.target.closest("label")) event.preventDefault();
    });
    listen(group, "click", event => {
      if (event.defaultPrevented) return;
      const radio = event.target.closest("label")?.control ?? event.target;
      if (!scopes.includes(radio)) return;
      if (!available(radio)) return event.preventDefault();
      if (!event.detail) return;
      if (radio !== event.target) {
        // A forwarded label click in WebKit has the same detail as a
        // keyboard click. Forward once here so arrows keep radio focus.
        event.preventDefault();
        radio.click();
      }
      input.focus({preventScroll: true});
    });
  }
  scopes.forEach((radio, index) => {
    listen(radio, "change", () => { if (radio.checked && available(radio)) selectScope(index); });
  });
  for (const button of root.querySelectorAll("[data-clear]")) {
    listen(button, "keydown", preventReturnRepeat);
    listen(button, "click", event => {
      if (event.defaultPrevented) return;
      event.preventDefault();
      if (available(button) && available(input)) clear();
    });
  }
  if (scopes.length) scopes[scope].checked = true;
  if (group) group.hidden = !editing(active());
  refresh();
  return {refresh: refreshResults, clear, destroy() {
    events.abort();
    close();
    if (group) group.hidden = true;
  }};
}
