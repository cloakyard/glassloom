import {anyContactPoint, auxiliaryPen, bindActivation, bindContact, disabledRegion, exposedAt, sameBox, watchContact} from "./contact.mjs";
import {rowTouch} from "./row-input.mjs";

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
    field.value = next?.current == null ? "" : String(next.current);
    if (next) field.max = String(next.count);
    else field.removeAttribute("max");
    field.disabled = button.disabled = !next;
    if (next) grid.setAttribute("aria-keyshortcuts", "Enter");
    else grid.removeAttribute("aria-keyshortcuts");
  }
  form.addEventListener("submit", event => {
    event.preventDefault();
    if (!range || disabledRegion(grid) || disabledRegion(form) || !field.reportValidity()) return;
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

export function bindTableBody(grid, body, thumb, line, {signal, reader, pick, dragPlan, deferPick, move, open}) {
  const win = grid.ownerDocument.defaultView;
  const coarse = win.matchMedia("(pointer: coarse)");
  const options = {signal};
  let drag, frame, revision = 0;
  function sync() {
    const height = body.clientHeight, content = body.scrollHeight, limit = content - height;
    const track = height - 6;
    const hidden = limit <= 0 || track <= 24;
    if (thumb.hidden !== hidden) thumb.hidden = hidden;
    if (hidden) return;
    // Keep travel positive even when a compact viewport clips the touch minimum.
    const size = Math.min(track - 1, Math.max(coarse.matches ? 36 : 24, track * height / content + 5));
    const top = body.offsetTop + 3 + (track - size) * body.scrollTop / limit;
    thumb.style.height = size + "px";
    thumb.style.top = top + "px";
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
    if (sameBox(drag.box,box) && drag.rtl === grid.matches(":dir(rtl)")) return box;
    cancel();
  }
  // Wheel, trackpad and host scrolling can move the rows underneath a
  // captured pointer. Keep fractional edge travel until the actual offset
  // changes independently, even if the scroll notification is still queued.
  function rebase() {
    const top = body.scrollTop;
    if (drag.actual !== top) drag.offset = drag.actual = top;
  }
  function mark(box) {
    const rowHeight = reader.cellSize;
    const {x, y, plan, actual} = drag;
    const pos = y - box.top + actual - topInset;
    let gap;
    if (plan && inside(x, y, box) && pos >= -topInset && pos < reader.count * rowHeight + bottomInset) {
      const index = clamp(0, Math.floor(pos / rowHeight), reader.count - 1);
      gap = plan.drop(reader.itemAt(index), pos >= (index + .5) * rowHeight);
    }
    if (gap) {
      const edge = gap.line * rowHeight + topInset - actual;
      const top = body.offsetTop + clamp(1, edge, box.height - 1) - 1 + "px";
      if (line.style.top !== top) line.style.top = top;
    }
    const hidden = !gap;
    if (line.hidden !== hidden) line.hidden = hidden;
    return gap?.request;
  }
  function preview(box) {
    rebase();
    drag.request = mark(box);
    if (drag.plan && frame === undefined && (drag.y > box.bottom - 24 || drag.y < box.top + 24)) {
      drag.time = win.performance.now();
      frame = win.requestAnimationFrame(tick);
    }
  }
  function tick(now) {
    frame = undefined;
    const box = currentBox();
    if (!box || !inside(drag.x, drag.y, box)) return;
    const speed = Math.max(0, 24 - (box.bottom - drag.y)) - Math.max(0, 24 - (drag.y - box.top));
    if (!speed) return;
    const dt = clamp(0, now - drag.time, 50);
    drag.time = now;
    const pending = drag, previous = drag.actual;
    rebase();
    drag.offset += speed * dt / 48;
    scroll(drag.offset);
    if (drag !== pending) return;
    drag.actual = body.scrollTop;
    if (drag.actual !== previous) drag.request = mark(box);
    if (speed > 0 ? drag.actual + body.clientHeight < body.scrollHeight : drag.actual > 0) {
      frame = win.requestAnimationFrame(tick);
    }
  }
  // Moving focus can synchronously suspend the page, detach the viewport
  // or end this contact. Guard the press before focus, then keep the same
  // listeners for the entire drag, including virtualized edge scrolling.
  function press(event, box, ready, capture = event.currentTarget) {
    const rtl = grid.matches(":dir(rtl)");
    const events = new AbortController();
    const opts = {signal: events.signal, capture:true};
    const checkRemoval = watchContact(capture,event,opts,() => {
      if (drag?.events === events) cancel();
      else events.abort();
    });
    const released = e => {
      if (e.pointerId === event.pointerId) events.abort();
    };
    win.addEventListener("pointerup",released,opts);
    try {
      if (grid.getRootNode().activeElement !== grid) {
        const before = revision;
        grid.focus({preventScroll:true});
        checkRemoval();
        if (events.signal.aborted || signal.aborted || before !== revision ||
            !grid.isConnected || grid.getRootNode().activeElement !== grid ||
            !sameBox(box,body.getBoundingClientRect()) || rtl !== grid.matches(":dir(rtl)")) return;
      }
      ready(start);
    } finally {
      if (drag?.events !== events) events.abort();
    }
    function start(data) {
      if (events.signal.aborted || signal.aborted || drag) return;
      win.removeEventListener("pointerup",released,true);
      if (event.isTrusted) {
        try { capture.setPointerCapture(event.pointerId); }
        catch (error) {
          if (error.name !== "NotFoundError") throw error;
          return;
        }
      }
      const top = body.scrollTop;
      drag = {...data, id: event.pointerId, capture, start: event.clientY, top, offset: top, actual: top, events, box, rtl, checkRemoval};
      if (data.ratio) thumb.setAttribute("data-dragging", "");
      win.addEventListener("scroll", e => {
        if (e.target !== body) currentBox();
      }, opts);
      if (data.grip) body.addEventListener("contextmenu", e => {
        e.preventDefault();
        e.stopImmediatePropagation();
      }, opts);
    }
  }
  // Only the first crossing chooses the axis. Once a vertical move
  // owns the grip, keep lateral travel available for positioning the drop.
  function rejectMove(point) {
    if (auxiliaryPen(point)) return true;
    if (drag.active || drag.ratio) return false;
    const dy = Math.abs(point.clientY - drag.start);
    if (drag.grip) {
      const dx = Math.abs(point.clientX - drag.grip.x);
      if (Math.hypot(dx,dy) < drag.grip.slop) return false;
      if (dx > dy) return true;
    } else if (dy < 4) return false;
    drag.active = true;
    return false;
  }
  function track(event) {
    if (drag?.id !== event.pointerId) return;
    const inspect = event.pointerType==="pen" || (!drag.active && !drag.ratio);
    if (inspect && anyContactPoint(event,rejectMove)) return cancel();
    const box = currentBox();
    if (!box) return;
    if (drag.ratio) return scroll(drag.top + (event.clientY - drag.start) * drag.ratio);
    if (!drag.active) return;
    drag.x = event.clientX;
    drag.y = event.clientY;
    preview(box);
  }
  function finish(cancel, event) {
    if (!drag) return;
    const {capture, id, request, top, active, tap} = drag;
    if (drag.ratio) thumb.removeAttribute("data-dragging");
    drag.events.abort();
    drag = undefined;
    win.cancelAnimationFrame(frame);
    frame = undefined;
    line.hidden = true;
    if (capture.hasPointerCapture(id)) capture.releasePointerCapture(id);
    if (cancel || (active && !request)) scroll(top);
    else if (request) move(request);
    else if (tap && exposedAt(tap,event.clientX,event.clientY)) {
      pick(tap.dataset.key,event);
    }
  }
  const touch = rowTouch(body,key => reader.get(key),(key,event) => {
    // Touch selection waits for release on the window. Keep watching the
    // original row if its tap still needs to move focus.
    if (grid.getRootNode().activeElement === grid) return pick(key,event);
    const row = reader.get(key);
    press(event,body.getBoundingClientRect(),() => {
      if (reader.get(key) === row) pick(key,event);
    },row);
  },open,signal);
  const cancel = () => { revision++; touch.cancel(); finish(true); };
  coarse.addEventListener("change", () => {
    if (drag?.ratio) cancel();
    sync();
  }, options);
  thumb.addEventListener("pointerdown", event => {
    if (drag || !event.isPrimary || event.button || auxiliaryPen(event) || disabledRegion(thumb)) return;
    event.preventDefault();
    press(event,body.getBoundingClientRect(),start => {
      const ratio = sync();
      if (ratio) start({ratio});
    });
  }, options);
  body.addEventListener("pointerdown", event => {
    if (drag || !event.isPrimary || event.button || auxiliaryPen(event) || event.target.closest("button,input,textarea,select,a,[contenteditable]")) return;
    const row = event.target.closest(".gl-table-row");
    if (!row || disabledRegion(event.target)) return;
    const box = body.getBoundingClientRect();
    if (!inside(event.clientX, event.clientY, box)) return;
    const id = row.dataset.key;
    const pen = event.pointerType === "pen";
    const handle = event.target.closest(".gl-table-move");
    if (event.pointerType === "touch" || (pen && handle)) {
      if (!handle) return touch.start(event,row);
      const plan = dragPlan(id);
      if (plan || deferPick(id)) {
        event.preventDefault();
        press(event,box,start => {
          if (reader.get(id) === row)
            start({plan,tap:row,grip:{x:event.clientX,slop:pen ? 2 : 10}});
        });
      }
      return;
    }
    // The scroll viewport can receive focus. Letting the mouse move focus
    // there after capture would immediately cancel the newly started drag.
    event.preventDefault();
    press(event,box,start => {
      if (reader.get(id) !== row) return;
      if (event.shiftKey || event.ctrlKey || event.metaKey) return pick(id, event);
      // Keep the group together until this proves to be a plain click.
      if (deferPick(id)) return start({plan:dragPlan(id), tap:row});
      pick(id,event,() => {
        const plan = dragPlan(id);
        if (plan) start({plan});
      });
    });
  }, options);
  grid.addEventListener("pointermove", track, options);
  // watchContact observes cancellation and capture loss even off-grid.
  grid.addEventListener("pointerup", event => {
    const pending = drag;
    if (!pending || pending.id !== event.pointerId) return;
    track(event);
    // A host can lock and reopen the panel during pointerup, after the
    // window capture listener ran. Drain those mutations before committing.
    if (drag !== pending) return;
    pending.checkRemoval();
    if (drag === pending) finish(false,event);
  }, options);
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
  body.addEventListener("scroll", () => {
    sync();
    if (drag?.active && drag.actual !== body.scrollTop) {
      const box = currentBox();
      if (box) preview(box);
    }
  }, {signal, passive: true});
  return {sync, cancel, scroll};
}

// Keep the original slots mounted throughout the preview. A native button
// click still sorts on a tap. Only a horizontal drop can change the order.
export function bindColumnMove(button, header, index, commit, signal) {
  const cell = button.parentElement;
  let edge, position, origin, rtl;
  function clear() {
    cell.removeAttribute("data-moving");
    edge?.removeAttribute("data-drop");
    edge = position = null;
  }
  const cancel = bindContact(button, {
    signal,
    begin() {
      clear();
      origin = header.getBoundingClientRect();
      rtl = header.matches(":dir(rtl)");
    },
    move({axis}, {clientX: x, clientY: y}) {
      // The header can move or mirror without a ResizeObserver callback.
      const rect = header.getBoundingClientRect();
      if (!sameBox(origin,rect) || rtl !== header.matches(":dir(rtl)")) {
        cancel();
        return;
      }
      if (axis !== "x") return;
      clear();
      cell.setAttribute("data-moving", "");
      if (x < rect.left || x > rect.right || y < rect.top || y > rect.bottom) return;
      const cells = [...header.children];
      let boundary = 0;
      for (const heading of cells) {
        const {left, right} = heading.getBoundingClientRect();
        if (rtl ? x > (left + right)/2 : x < (left + right)/2) break;
        boundary++;
      }
      const next = boundary > index ? boundary : boundary + 1;
      if (next === index + 1) return;
      position = next;
      edge = cells[boundary] ?? cells.at(-1);
      edge.dataset.drop = boundary === cells.length ? "end" : "start";
    },
    end() {
      const to = position;
      clear();
      if (to) commit(to);
    },
    cancel: clear
  });
  button.addEventListener("blur", cancel, {signal});
  return button.localName==="button" ? bindActivation(button,signal,cancel) : cancel;
}
