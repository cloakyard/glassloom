import {auxiliaryPen, watchContact} from "./contact.mjs";
import {rowTouch} from "./row-input.mjs";
import {destination} from "./table-model.mjs";

export const topInset = 5, bottomInset = 10;
const clamp = (min, value, max) => Math.max(min, Math.min(max, value));

// Moving data needs an explicit submit. Blurring a draft to inspect the
// table or dismiss a mobile keyboard must never reorder the application.
export function bindMoveForm(form, grid, signal, submit) {
  const field = form.elements?.namedItem("position");
  const button = form.querySelector('button[type="submit"]');
  if (field?.type !== "number" || !button) throw new TypeError("Expected a position input and a submit button");
  const attrs = ["min", "max", "step", "required", "disabled"].map(key => [key, field.getAttribute(key)]);
  const value = field.value, disabled = button.disabled;
  const options = {signal};
  let range;
  field.required = true;
  field.min = field.step = "1";
  function sync(next) {
    range = next;
    field.value = next ? String(next.current) : "";
    if (next) field.max = String(next.count);
    else field.removeAttribute("max");
    field.disabled = button.disabled = !next;
    if (next) grid.setAttribute("aria-keyshortcuts", "Enter");
    else grid.removeAttribute("aria-keyshortcuts");
  }
  form.addEventListener("submit", event => {
    event.preventDefault();
    if (!range || !field.reportValidity()) return;
    submit(field.valueAsNumber);
    if (!signal.aborted) grid.focus();
  }, options);
  form.addEventListener("keydown", event => {
    if (event.defaultPrevented || event.isComposing || event.key !== "Escape") return;
    event.preventDefault();
    event.stopPropagation();
    sync(range);
    grid.focus();
  }, options);
  signal.addEventListener("abort", () => {
    for (const [key, attr] of attrs) {
      if (attr == null) field.removeAttribute(key);
      else field.setAttribute(key, attr);
    }
    field.value = value;
    button.disabled = disabled;
  }, {once:true});
  return {sync, focus() {
    if (!range) return false;
    field.focus();
    field.select();
    return true;
  }};
}

export function bindTableBody(grid, body, thumb, line, {signal, reader, pick, movable, move, open}) {
  const win = grid.ownerDocument.defaultView;
  const options = {signal};
  let drag, frame;
  function sync() {
    const height = body.clientHeight, limit = body.scrollHeight - height;
    const track = height - 6;
    thumb.hidden = limit <= 0 || track <= 24;
    if (thumb.hidden) return;
    const size = clamp(24, track * height / body.scrollHeight + 5, track - 1);
    thumb.style.height = size + "px";
    thumb.style.top = body.offsetTop + 3 + (track - size) * body.scrollTop / limit + "px";
    return limit / (track - size);
  }
  function scroll(top) {
    body.scrollTop = top;
    reader.refresh();
    sync();
  }
  function inside(x, y, box) {
    const start = grid.matches(":dir(rtl)") ? box.right - x : x - box.left;
    return start >= 10 && start < box.width - 27 && y >= box.top && y < box.bottom;
  }
  // A moved viewport changes the drop target under a stationary pointer.
  // Check on release too, before resize or scroll notifications can run.
  // The body's own scroll offset is deliberately free to change.
  function currentBox() {
    const box = body.getBoundingClientRect();
    const {left, top, width, height} = drag.box;
    if (left === box.left && top === box.top && width === box.width &&
        height === box.height && drag.rtl === grid.matches(":dir(rtl)")) return box;
    cancel();
  }
  function mark(box) {
    const rowHeight = reader.cellSize;
    const {x, y, source} = drag;
    const local = y - box.top;
    const pos = local + body.scrollTop - topInset;
    line.hidden = true;
    if (!inside(x, y, box) ||
        pos < -topInset || pos >= reader.count * rowHeight + bottomInset) return;
    const index = clamp(0, Math.floor(pos / rowHeight), reader.count - 1);
    const target = reader.itemAt(index);
    const gap = destination(drag.rows, source, target, pos >= (index + .5) * rowHeight);
    if (gap) {
      const edge = gap.line * rowHeight + topInset - body.scrollTop;
      line.style.top = body.offsetTop + clamp(1, edge, box.height - 1) - 1 + "px";
      line.hidden = false;
    }
    return gap?.request;
  }
  function tick(now) {
    frame = undefined;
    const box = currentBox();
    if (!box || !inside(drag.x, drag.y, box)) return;
    const speed = Math.max(0, 24 - (box.bottom - drag.y)) - Math.max(0, 24 - (drag.y - box.top));
    if (!speed) return;
    const dt = clamp(0, now - drag.time, 50);
    drag.time = now;
    const previous = body.scrollTop;
    drag.offset += speed * dt / 48;
    scroll(drag.offset);
    if (body.scrollTop !== previous) drag.request = mark(box);
    if (speed > 0 ? body.scrollTop + body.clientHeight < body.scrollHeight : body.scrollTop > 0) {
      frame = win.requestAnimationFrame(tick);
    }
  }
  function start(event, data) {
    const capture = event.currentTarget;
    capture.setPointerCapture(event.pointerId);
    const top = body.scrollTop;
    const events = new AbortController();
    drag = {...data, id: event.pointerId, capture, start: event.clientY, top, offset: top, events,
      box: body.getBoundingClientRect(), rtl: grid.matches(":dir(rtl)")};
    // Keep capture on the viewport as rows unmount during edge scrolling.
    const opts = {signal: events.signal, capture:true};
    watchContact(capture,event,opts,cancel);
    win.addEventListener("scroll", e => {
      if (e.target !== body) currentBox();
    }, opts);
    if (data.grip) {
      body.addEventListener("contextmenu", e => {
        e.preventDefault();
        e.stopImmediatePropagation();
      }, opts);
    }
  }
  function track(event) {
    if (drag?.id !== event.pointerId) return;
    if (auxiliaryPen(event)) return cancel();
    const box = currentBox();
    if (!box) return;
    if (drag.ratio) return scroll(drag.top + (event.clientY - drag.start) * drag.ratio);
    if (!drag.active) {
      const dy = Math.abs(event.clientY - drag.start);
      if (drag.grip) {
        const dx = Math.abs(event.clientX - drag.grip.x);
        if (Math.hypot(dx,dy) < drag.grip.slop) return;
        if (dx > dy) return cancel();
      } else if (dy < 4) return;
    }
    drag.active = true;
    drag.x = event.clientX;
    drag.y = event.clientY;
    drag.request = mark(box);
    if (!frame) {
      drag.time = win.performance.now();
      frame = win.requestAnimationFrame(tick);
    }
  }
  function finish(cancel, event) {
    if (!drag) return;
    const {capture, id, request, top, active, grip, source} = drag;
    drag.events.abort();
    drag = undefined;
    win.cancelAnimationFrame(frame);
    frame = undefined;
    line.hidden = true;
    if (capture.hasPointerCapture(id)) capture.releasePointerCapture(id);
    if (cancel || (active && !request)) scroll(top);
    else if (request) move(request);
    else if (grip && grip.row.contains(grid.getRootNode().elementFromPoint(event.clientX,event.clientY))) {
      pick(source.id,event);
    }
  }
  const touch = rowTouch(body,key => reader.get(key),(key,event) => {
    grid.focus({preventScroll:true});
    pick(key,event);
  },open,signal);
  const cancel = () => { touch.cancel(); finish(true); };
  thumb.addEventListener("pointerdown", event => {
    if (drag || !event.isPrimary || event.button || auxiliaryPen(event)) return;
    event.preventDefault();
    grid.focus({preventScroll: true});
    start(event, {ratio: sync()});
  }, options);
  body.addEventListener("pointerdown", event => {
    if (drag || !event.isPrimary || event.button || auxiliaryPen(event) || event.target.closest("button,input,textarea,select,a,[contenteditable]")) return;
    const row = event.target.closest(".gl-table-row");
    if (!row || !inside(event.clientX, event.clientY, body.getBoundingClientRect())) return;
    const pen = event.pointerType === "pen";
    const handle = event.target.closest(".gl-table-move");
    if (event.pointerType === "touch" || (pen && handle)) {
      if (!handle) return touch.start(event,row);
      const rows = movable();
      const source = reader.itemAt(reader.indexOf(row.dataset.key));
      if (rows && source?.group.length > 1) {
        event.preventDefault();
        grid.focus({preventScroll:true});
        start(event,{source,rows,grip:{row,x:event.clientX,slop:pen ? 2 : 10}});
      }
      return;
    }
    // The scroll viewport can receive focus. Letting the mouse move focus
    // there after capture would immediately cancel the newly started drag.
    event.preventDefault();
    grid.focus({preventScroll: true});
    const id = row.dataset.key;
    pick(id, event);
    const rows = movable();
    if (rows && !event.shiftKey && !event.ctrlKey && !event.metaKey) {
      const source = reader.itemAt(reader.indexOf(id));
      if (source) start(event, {source, rows});
    }
  }, options);
  grid.addEventListener("pointermove", track, options);
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
    grid.addEventListener(type, event => {
      if (drag?.id !== event.pointerId) return;
      if (type === "pointerup") track(event);
      finish(type !== "pointerup",event);
    }, options);
  }
  grid.addEventListener("keydown", event => {
    if (!drag || event.defaultPrevented || event.isComposing) return;
    if (event.key === "Escape") event.preventDefault();
    else if (!["Home","End","PageUp","PageDown","ArrowUp","ArrowDown","ArrowLeft","ArrowRight",
               "ContextMenu","F10"].includes(event.key)) return;
    // Retire the marker and any edge-scroll timer before the keyboard
    // action changes the cursor. A late release must not move the old row.
    cancel();
  }, options);
  grid.addEventListener("blur", cancel, options);
  body.addEventListener("scroll", sync, {signal, passive: true});
  return {sync, cancel, scroll};
}
