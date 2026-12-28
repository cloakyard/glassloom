import {followEditingViewport} from "./editing-viewport.mjs";
import {disabledRegion} from "./contact.mjs";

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
  let composing = false, cursor = -1, results = [], serial = 0;
  input.setAttribute("aria-controls", list.id);
  input.setAttribute("aria-autocomplete", "list");

  function highlight(index) {
    const previous = cursor;
    list.children[cursor]?.setAttribute("aria-selected", "false");
    cursor = index;
    const node = list.children[index];
    if (!node) {
      input.removeAttribute("aria-activedescendant");
      if (!list.hidden) list.scrollTop = 0;
      if (previous !== -1) onHighlight(null);
      return;
    }
    node.setAttribute("aria-selected", "true");
    input.setAttribute("aria-activedescendant", node.id);
    // Scroll the popup only. Keep the page and the caret in place.
    const box = list.getBoundingClientRect(), row = node.getBoundingClientRect();
    const top = box.top + list.clientTop, bottom = top + list.clientHeight;
    if (row.top < top) list.scrollTop -= Math.ceil(top - row.top);
    else if (row.bottom > bottom) list.scrollTop += Math.ceil(row.bottom - bottom);
    if (previous !== index) onHighlight(results[index]);
  }

  // Keep an open list expanded across edits. Swap the options in one
  // mutation so an assistive client never sees an intermediate collapse.
  function replaceOptions(options = []) {
    const open = options.length > 0;
    if (open || list.hasChildNodes()) list.replaceChildren(...options);
    if (list.hidden === open) list.hidden = !open;
    if (input.getAttribute("aria-expanded") !== String(open)) input.setAttribute("aria-expanded", String(open));
  }

  function close() {
    highlight(-1);
    replaceOptions();
  }

  function suggest() {
    highlight(-1);
    if (events.signal.aborted || composing || active() !== input || !query || !results.length || !available(input))
      return replaceOptions();
    // Detach the old nodes on refresh. A delayed activation of option 2
    // must never submit a new occupant of the same slot.
    const options = results.slice(0, 8).map(item => {
      const option = root.ownerDocument.createElement("div");
      option.id = list.id + "-" + ++serial;
      option.setAttribute("role", "option");
      option.setAttribute("aria-selected", "false");
      option.textContent = item.name;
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

  function submit(index) {
    const item = index < 0 ? undefined : results[index];
    if (item) input.value = query = item.name;
    input.select();
    refresh(false);
    onSubmit({query, scope, item});
  }

  function clear() {
    if (composing) return;
    input.value = query = "";
    refresh();
    input.focus({preventScroll: true});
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
        event.metaKey || event.altKey || !available(input)) return;
    const key = event.key;
    if (event.ctrlKey && !event.shiftKey && scopes.length && (key === "PageUp" || key === "PageDown")) {
      stepScope(key === "PageUp" ? -1 : 1);
    } else if (key === "ArrowLeft" || key === "ArrowRight" || (event.ctrlKey && key === "a")) {
      highlight(-1);
      return;
    } else if (event.ctrlKey || event.shiftKey) return;
    else if (key === "ArrowDown" || key === "ArrowUp") {
      if (list.hidden) suggest();
      if (list.hidden) return;
      const last = list.childElementCount - 1;
      highlight(key === "ArrowDown" ? Math.min(last, cursor + 1) : cursor < 0 ? last : cursor - 1);
    } else if (key === "Enter") {
      if (!event.repeat) submit(cursor);
    } else if (key === "Escape") {
      if (!list.hidden) close();
      else { clear(); input.blur(); }
    } else return;
    event.preventDefault();
  });
  listen(list, "pointerdown", event => event.preventDefault());
  listen(list, "click", event => {
    if (event.defaultPrevented || composing || active() !== input || !available(input) || !available(list)) return;
    const index = Array.prototype.indexOf.call(list.children, event.target);
    if (index !== -1) submit(index);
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
  for (const button of root.querySelectorAll("[data-clear]")) listen(button, "click", event => {
    if (!event.defaultPrevented && available(button) && available(input)) clear();
  });
  if (scopes.length) scopes[scope].checked = true;
  if (group) group.hidden = !editing(active());
  refresh();
  return {refresh: () => refresh(), clear, destroy() {
    events.abort();
    close();
    if (group) group.hidden = true;
  }};
}
