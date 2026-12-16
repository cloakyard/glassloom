import {followEditingViewport} from "./editing-viewport.mjs";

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
      list.scrollTop = 0;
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

  function close() {
    highlight(-1);
    input.setAttribute("aria-expanded", "false");
    list.hidden = true;
    list.replaceChildren();
  }

  function suggest() {
    close();
    if (composing || active() !== input || !query || !results.length) return;
    // Detach the old nodes on refresh. A delayed activation of option 2
    // must never submit a new occupant of the same slot.
    for (const item of results.slice(0, 8)) {
      const option = root.ownerDocument.createElement("div");
      option.id = list.id + "-" + ++serial;
      option.setAttribute("role", "option");
      option.setAttribute("aria-selected", "false");
      option.textContent = item.name;
      list.append(option);
    }
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
  }

  function refresh(open = true) {
    results = matches(query, scope);
    if (open) suggest();
    else close();
    if (empty) {
      empty.hidden = results.length !== 0;
      const term = empty.querySelector("[data-query]");
      if (term) term.textContent = query;
    }
    onChange({query, scope, results});
  }

  function selectScope(index) {
    scope = index;
    scopes[index].checked = true;
    refresh();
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
  listen(input, "input", event => { if (!composing && !event.isComposing) edit(); });
  listen(input, "keydown", event => {
    if (event.defaultPrevented || composing || event.isComposing || event.keyCode === 229 ||
        event.metaKey || event.altKey) return;
    const key = event.key;
    if (event.ctrlKey && !event.shiftKey && scopes.length && (key === "PageUp" || key === "PageDown")) {
      selectScope((scope + (key === "PageUp" ? -1 : 1) + scopes.length) % scopes.length);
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
    const index = Array.prototype.indexOf.call(list.children, event.target);
    if (index !== -1 && !composing && active() === input) submit(index);
  });
  // Clicking the text of a label can blur the editor before the browser
  // forwards its click to the radio. Keep the whole strip mounted.
  if (group) {
    listen(group, "mousedown", event => {
      if (event.button === 0 && event.target.closest("label")) event.preventDefault();
    });
    listen(group, "click", event => {
      if (!event.detail || event.defaultPrevented) return;
      const radio = event.target.closest("label")?.control ?? event.target;
      if (!scopes.includes(radio) || radio.disabled) return;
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
    listen(radio, "change", () => { if (radio.checked) selectScope(index); });
  });
  for (const button of root.querySelectorAll("[data-clear]")) listen(button, "click", clear);
  if (scopes.length) scopes[scope].checked = true;
  if (group) group.hidden = !editing(active());
  refresh();
  return {refresh: () => refresh(), clear, destroy() {
    events.abort();
    close();
    if (group) group.hidden = true;
  }};
}
