import {followEditingViewport} from "./editing-viewport.mjs";
import {disabledRegion} from "./contact.mjs";

// The native text area owns the caret, touch handles, wrapping, selection and
// input method. A non-interactive mirror paints formatted runs in the same grid.
export function mountTextEditor(field, model, {onChange = () => {}} = {}) {
  const host = field.parentElement;
  const document = field.ownerDocument;
  const singleLine = field.tagName === "INPUT";
  const mirror = document.createElement("div");
  mirror.className = "gl-text-runs";
  mirror.setAttribute("aria-hidden", "true");
  if (!singleLine) host.insertBefore(mirror, field);
  const events = new AbortController();
  const listen = (node, name, fn) => node.addEventListener(name, fn, {signal: events.signal});
  let composing = false, restoring = false, before = null;
  function selection() {
    return {start: field.selectionStart, end: field.selectionEnd, direction: field.selectionDirection};
  }
  function read() {
    if (composing || restoring || field.value !== model.text) return;
    const {start, end, direction} = selection();
    model.select(start, end, direction);
    onChange(model);
  }
  function scroll() {
    mirror.scrollTop = field.scrollTop;
    mirror.scrollLeft = field.scrollLeft;
  }
  function layout() {
    if (singleLine) return;
    // An RTL field can have a scrollbar on the left.
    mirror.style.left = field.offsetLeft + field.clientLeft + "px";
    mirror.style.width = field.clientWidth + "px";
    mirror.style.height = field.clientHeight + "px";
    scroll();
  }
  function paint() {
    if (singleLine) return onChange(model);
    const runs = model.runs(), text = model.text;
    const nodes = [];
    let at = 0;
    for (const run of runs) {
      if (at < run.start) nodes.push(text.slice(at, run.start));
      const part = document.createElement("span");
      if (run.bold) part.style.fontWeight = "700";
      if (run.italic) part.style.fontStyle = "italic";
      if (run.underline) part.style.textDecoration = "underline";
      part.textContent = text.slice(run.start, run.end);
      nodes.push(part);
      at = run.end;
    }
    nodes.push(text.slice(at) + (text.endsWith("\n") ? "\u200b" : ""));
    mirror.replaceChildren(...nodes);
    field.style.textAlign = mirror.style.textAlign = model.alignment;
    host.toggleAttribute("data-formatted", runs.length > 0 && !composing);
    layout();
    onChange(model);
  }
  function caretRect(offset) {
    const walker = document.createTreeWalker(mirror, NodeFilter.SHOW_TEXT);
    for (let node; (node = walker.nextNode()); offset -= node.length) {
      if (offset > node.length) continue;
      const range = document.createRange();
      range.setStart(node, offset);
      range.collapse(true);
      return range.getBoundingClientRect();
    }
  }
  function reveal(offset) {
    const rect = caretRect(offset), bounds = mirror.getBoundingClientRect();
    if (rect?.height && (rect.bottom > bounds.bottom || rect.top < bounds.top)) {
      field.scrollTop += rect.top - bounds.top - bounds.height/2;
    }
    scroll();
  }
  followEditingViewport(field, events.signal, singleLine ? undefined : () => {
    // The mirror excludes marked text. Let the IME position its live preview.
    if (composing || field.value !== model.text) return;
    scroll();
    const {start, end, direction} = selection();
    return caretRect(direction === "backward" ? start : end);
  });
  function render(focus = true) {
    const {start,end,direction} = model.selection;
    // WebKit sends a synchronous focus event with a temporary caret at 0.
    // Don't feed that intermediate selection back into the document.
    restoring = true;
    try {
      if (field.value !== model.text) field.value = model.text;
      if (focus) field.focus({preventScroll: true});
      field.setSelectionRange(start,end,direction);
    } finally { restoring = false; }
    paint();
    if (focus && !singleLine) reveal(direction === "backward" ? start : end);
  }

  // Find the changed range within the previous selection boundaries. This
  // covers paste, cut, speech input and autocorrection as well as typing.
  function input(event) {
    if (composing) return;
    const old = model.text, next = field.value, after = selection();
    const prior = before ?? model.selection;
    before = null;
    if (old !== next) {
      let start = 0, right = old.length, nextRight = next.length;
      const stop = Math.min(prior.start, after.start);
      while (start < stop && old[start] === next[start]) start++;
      while (right > prior.end && nextRight > start && old[right-1] === next[nextRight-1]) {
        right--; nextRight--;
      }
      model.select(start, right);
      const typing = event.inputType === "insertText" && !event.isComposing;
      // Undo a keystroke at the trailing edge of the restored text, like
      // SwiftUI's editor. Explicit cut/paste commands retain their ranges.
      const restoreAtEnd = !singleLine && (typing || event.type === "compositionend" ||
        (prior.start === prior.end && event.inputType?.startsWith("delete")));
      model.replace(next.slice(start, nextRight), typing, restoreAtEnd);
    }
    model.select(after.start, after.end, after.direction);
    paint();
  }
  function run(action) {
    if (composing) return;
    read();
    action(model);
    render();
  }
  const editable = () => field.getRootNode().activeElement === field &&
    !field.readOnly && !field.matches(":disabled") && !disabledRegion(field);
  listen(field, "beforeinput", event => {
    if (event.defaultPrevented || composing) return;
    if (!editable()) return event.preventDefault();
    if (event.cancelable && ["historyUndo","historyRedo"].includes(event.inputType)) {
      event.preventDefault();
      run(doc => event.inputType === "historyUndo" ? doc.undo() : doc.redo());
    } else before = selection();
  });
  listen(field, "compositionstart", () => {
    before = selection();
    composing = true;
    if (!singleLine) host.removeAttribute("data-formatted");
  });
  listen(field, "compositionend", event => {
    // A document swap can end composition synchronously in blur, later,
    // or without a final event. Only the original live edit can commit.
    if (!composing || restoring) return;
    composing = false;
    input(event);
  });
  listen(field, "input", input);
  listen(field, "keydown", event => {
    if (event.defaultPrevented || composing || event.isComposing || event.keyCode === 229 ||
        event.altKey || !(event.ctrlKey || event.metaKey)) return;
    const key = event.key.toLowerCase();
    const style = {b:"bold", i:"italic", u:"underline"}[key];
    const history = key === "z" || key === "y";
    if (!history && (!style || singleLine)) return;
    event.preventDefault();
    // A capture handler may have locked the field or handed focus to
    // another editor. The stale shortcut must not reclaim that focus.
    if (!editable()) return;
    if (history) run(doc => key === "y" || event.shiftKey ? doc.redo() : doc.undo());
    else run(doc => doc.format(style));
  });
  for (const type of ["select","keyup","pointerup","blur"]) listen(field, type, read);
  function readFocused() {
    if (!events.signal.aborted && field.getRootNode().activeElement === field) read();
  }
  // During menu dismissal WebKit reports a collapsed caret inside focus
  // and restores the range before focus() returns. Keep the last selection
  // intact for synchronous command validation, then read the settled field.
  listen(field, "focus", event => {
    if (restoring) return;
    // Removing a focused field can drop compositionend. Reconcile the
    // native value on return before accepting the next keystroke.
    if (composing) {
      composing = false;
      input(event);
    } else queueMicrotask(readFocused);
  });
  listen(document, "selectionchange", readFocused);
  listen(field, "scroll", scroll);
  const observer = new document.defaultView.ResizeObserver(layout);
  observer.observe(field);
  // A textarea with dir="auto" resolves each paragraph independently.
  // A div with the same attribute needs plaintext bidi layout to match.
  function syncDirection() {
    if (field.dir) mirror.dir = field.dir;
    else mirror.removeAttribute("dir");
    mirror.style.unicodeBidi = field.dir === "auto" ? "plaintext" : "";
    // Firefox can reuse the previous paragraph order when the base
    // direction stays RTL but the bidi mode changes. Reflow only the
    // decorative layer, preserving native selection and composition.
    mirror.replaceChildren(...mirror.childNodes);
    layout();
  }
  const direction = singleLine ? null : new document.defaultView.MutationObserver(syncDirection);
  if (direction) {
    syncDirection();
    direction.observe(field, {attributes:true, attributeFilter:["dir"]});
  }
  render(false);
  return {
    singleLine,
    run,
    setDocument(next) {
      if (composing) {
        restoring = true;
        try { field.blur(); }
        finally {
          composing = false;
          restoring = false;
        }
      }
      // The previous model may already have been closed and reset. Don't
      // write the field's stale selection back into a saved revision.
      before = null;
      model = next;
      field.scrollTop = 0;
      render();
    },
    destroy() {
      events.abort();
      observer.disconnect();
      direction?.disconnect();
      mirror.remove();
      if (!singleLine) host.removeAttribute("data-formatted");
    },
  };
}
