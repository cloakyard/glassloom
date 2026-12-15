import {destination} from "./table-model.mjs";

export const topInset = 5, bottomInset = 10, rowHeight = 24;
const clamp = (min, value, max) => Math.max(min, Math.min(max, value));

export function bindTableBody(grid, body, thumb, line, {signal, reader, pick, movable, move}) {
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
  function mark() {
    const {x, y, source} = drag;
    const box = body.getBoundingClientRect();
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
    const box = body.getBoundingClientRect();
    if (!inside(drag.x, drag.y, box)) return;
    const speed = Math.max(0, 24 - (box.bottom - drag.y)) - Math.max(0, 24 - (drag.y - box.top));
    if (!speed) return;
    const dt = clamp(0, now - drag.time, 50);
    drag.time = now;
    const previous = body.scrollTop;
    drag.offset += speed * dt / 48;
    scroll(drag.offset);
    if (body.scrollTop !== previous) drag.request = mark();
    if (speed > 0 ? body.scrollTop + body.clientHeight < body.scrollHeight : body.scrollTop > 0) {
      frame = win.requestAnimationFrame(tick);
    }
  }
  function start(event, data) {
    const capture = event.currentTarget;
    capture.setPointerCapture(event.pointerId);
    const top = body.scrollTop;
    drag = {...data, id: event.pointerId, capture, start: event.clientY, top, offset: top};
  }
  function track(event) {
    if (drag?.id !== event.pointerId) return;
    if (drag.ratio) return scroll(drag.top + (event.clientY - drag.start) * drag.ratio);
    if (!drag.active && Math.abs(event.clientY - drag.start) < 4) return;
    drag.active = true;
    drag.x = event.clientX;
    drag.y = event.clientY;
    drag.request = mark();
    if (!frame) {
      drag.time = win.performance.now();
      frame = win.requestAnimationFrame(tick);
    }
  }
  function finish(cancel) {
    if (!drag) return;
    const {capture, id, request, top, active} = drag;
    drag = undefined;
    win.cancelAnimationFrame(frame);
    frame = undefined;
    line.hidden = true;
    if (capture.hasPointerCapture(id)) capture.releasePointerCapture(id);
    if (cancel || (active && !request)) scroll(top);
    else if (request) move(request);
  }
  const cancel = () => finish(true);
  thumb.addEventListener("pointerdown", event => {
    if (drag || !event.isPrimary || event.button) return;
    event.preventDefault();
    grid.focus({preventScroll: true});
    start(event, {ratio: sync()});
  }, options);
  body.addEventListener("pointerdown", event => {
    if (drag || !event.isPrimary || event.button || event.target.closest("button,input,textarea,select,a,[contenteditable]")) return;
    const row = event.target.closest(".gl-table-row");
    if (!row || !inside(event.clientX, event.clientY, body.getBoundingClientRect())) return;
    // The scroll viewport can receive focus. Letting the mouse move focus
    // there after capture would immediately cancel the newly started drag.
    if (event.pointerType === "mouse") event.preventDefault();
    grid.focus({preventScroll: true});
    const id = row.dataset.key;
    pick(id, event);
    const rows = movable();
    if (rows && !event.shiftKey && !event.ctrlKey && !event.metaKey && event.pointerType !== "touch") {
      const source = reader.itemAt(reader.indexOf(id));
      if (source) start(event, {source, rows});
    }
  }, options);
  grid.addEventListener("pointermove", track, options);
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
    grid.addEventListener(type, event => {
      if (drag?.id !== event.pointerId) return;
      if (type === "pointerup") track(event);
      finish(type !== "pointerup");
    }, options);
  }
  grid.addEventListener("keydown", event => {
    if (drag && event.key === "Escape") {
      event.preventDefault();
      cancel();
    }
  }, options);
  win.addEventListener("blur", cancel, options);
  grid.addEventListener("blur", cancel, options);
  body.addEventListener("scroll", sync, {signal, passive: true});
  return {sync, cancel, scroll};
}

// Use the top layer so a narrow or horizontally scrolled grid cannot clip a
// row command. The context target is independent of the selected rows.
export function rowMenu(grid, actions, signal) {
  const doc = grid.ownerDocument;
  const menu = doc.createElement("div");
  menu.className = "gl-table-menu";
  menu.setAttribute("role", "menu");
  menu.popover = "manual";
  menu.tabIndex = -1;
  grid.after(menu);
  function close(restore = true) {
    if (!menu.matches(":popover-open")) return;
    menu.hidePopover();
    menu.replaceChildren();
    delete grid.dataset.popup;
    if (restore) grid.focus({preventScroll: true});
  }
  function open(row, x, y) {
    const commands = actions(row.item);
    if (!commands?.length) return false;
    close(false);
    for (const {label, disabled, run} of commands) {
      const button = doc.createElement("button");
      button.type = "button";
      button.tabIndex = -1;
      button.setAttribute("role", "menuitem");
      button.textContent = label;
      button.disabled = !!disabled;
      button.onclick = () => { close(); run(); };
      menu.append(button);
    }
    menu.setAttribute("aria-label", row.item.label ?? row.id);
    grid.dataset.popup = "";
    menu.showPopover();
    menu.style.left = clamp(4, x, doc.documentElement.clientWidth - menu.offsetWidth - 4) + "px";
    menu.style.top = clamp(4, y, doc.documentElement.clientHeight - menu.offsetHeight - 4) + "px";
    menu.focus({preventScroll: true});
    return true;
  }
  menu.addEventListener("contextmenu", event => event.preventDefault(), {signal});
  menu.addEventListener("keydown", event => {
    const buttons = [...menu.querySelectorAll("button:enabled")];
    const i = buttons.indexOf(menu.getRootNode().activeElement);
    switch (event.key) {
      case "ArrowDown": buttons[(i + 1) % buttons.length]?.focus(); break;
      case "ArrowUp": buttons[i <= 0 ? buttons.length - 1 : i - 1]?.focus(); break;
      case "Home": buttons[0]?.focus(); break;
      case "End": buttons.at(-1)?.focus(); break;
      case "Escape": close(); break;
      case "Tab": close(); return;
      default: return;
    }
    event.preventDefault();
  }, {signal});
  for (const type of ["pointerdown", "focusin", "scroll", "resize", "blur"]) {
    doc.defaultView.addEventListener(type, event => {
      if (type === "blur" && event.target !== doc.defaultView) return;
      if (!event.composedPath().includes(menu)) close(type === "scroll" || type === "resize");
    }, {capture: true, signal});
  }
  return {open, close, destroy() { close(false); menu.remove(); }};
}
