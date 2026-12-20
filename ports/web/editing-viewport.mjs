export function intersect(a, b) {
  return {left: Math.max(a.left, b.left), top: Math.max(a.top, b.top),
    right: Math.min(a.right, b.right), bottom: Math.min(a.bottom, b.bottom)};
}

// A keyboard can shrink the visual viewport, overlay it, or do both.
// Intersect first so we never subtract a keyboard height twice.
export function availableArea(win, boundary, allowSide = false) {
  const viewport = win.visualViewport;
  const left = viewport?.offsetLeft ?? 0, top = viewport?.offsetTop ?? 0;
  const screen = {left, top, right: left + (viewport?.width ?? win.innerWidth),
    bottom: top + (viewport?.height ?? win.innerHeight)};
  const area = boundary ? intersect(screen, boundary) : screen;
  const keys = win.navigator.virtualKeyboard?.boundingRect;
  if (keys?.height && keys.left < area.right && keys.right > area.left &&
      keys.top < area.bottom && keys.bottom > area.top) {
    const above = keys.top - area.top, below = area.bottom - keys.bottom;
    // A floating keyboard can leave a usable column on either side.
    // Only movable panels can take it. A writing field stays in its pane.
    if (allowSide) {
      const before = keys.left - area.left, after = area.right - keys.right;
      const width = Math.max(before,after);
      if (width >= 280 && width * (area.bottom-area.top) > Math.max(above,below) * (area.right-area.left)) {
        if (before >= after) area.right = keys.left;
        else area.left = keys.right;
        return area;
      }
    }
    if (above >= below) area.bottom = keys.top;
    else area.top = keys.bottom;
  }
  return area;
}

// Mobile browsers can shrink the visual viewport without resizing the
// layout, or report an overlapping keyboard. Leave zoom, native selection
// and manual panning to the browser. Never opt a page into keyboard overlay.
export function followEditingViewport(field, signal, measure, editor) {
  const doc = field.ownerDocument, win = doc.defaultView;
  const view = win.visualViewport, keyboard = win.navigator.virtualKeyboard;
  if (!view && !keyboard && !editor) return;
  let frame = 0;
  const focused = () => field.isConnected && field.getRootNode().activeElement === field;

  function reveal() {
    frame = 0;
    if (!focused() || (view && view.scale !== 1)) return;
    const top = view?.offsetTop ?? 0;
    let bottom = Math.min(win.innerHeight, top + (view?.height ?? win.innerHeight));
    const box = keyboard?.boundingRect;
    if (!editor && !box?.height && bottom >= win.innerHeight - 1 && top <= 1) return;
    const fieldBox = field.getBoundingClientRect();
    const caret = measure?.() ?? fieldBox;
    if (!caret.height) return;
    if (box?.height && box.left < caret.right && box.right > caret.left &&
        box.top < caret.bottom && box.bottom > caret.top) bottom = Math.min(box.top, bottom);
    if (!editor && bottom >= win.innerHeight - 1 && top <= 1) return;
    // Use the smallest displacement that clears the visible line. Spend
    // scroll distance in the containing panel before moving the page.
    let y = caret.top;
    for (let node = field; node; node = node.parentElement ?? node.getRootNode().host) {
      const root = node === doc.scrollingElement;
      const style = win.getComputedStyle(node);
      if ((root || /^(auto|scroll)$/.test(style.overflowY)) &&
          node.scrollHeight > node.clientHeight && (node !== field || caret !== fieldBox)) {
        const start = root ? top : node.getBoundingClientRect().top + node.clientTop;
        const first = Math.max(top, start);
        const last = Math.min(bottom, root ? bottom : start + node.clientHeight);
        // Preserve breathing room when possible. A full-height field
        // should still be revealed if it fits without the extra margins.
        const inset = Math.min(6,(last-first-caret.height)/2);
        if (inset >= 0) {
          const a = first + inset, b = last - inset;
          const delta = y < a ? Math.floor(y-a) : Math.ceil(Math.max(0, y+caret.height-b));
          if (!delta && !editor) return;
          const before = node.scrollTop;
          if (delta) node.scrollBy({top:delta, behavior:"instant"});
          y -= node.scrollTop - before;
        }
      }
      if (node === editor || root || style.position === "fixed") return;
    }
  }

  function schedule() {
    if (!frame && focused()) frame = win.requestAnimationFrame(reveal);
  }
  view?.addEventListener("resize", schedule, {signal});
  if (editor) {
    // Moving focus from the dock can happen during a host resize. Only
    // observe descendants here. Observing the host again in its own resize
    // callback would leave an undeliverable notification in WebKit.
    const observer = new win.ResizeObserver(schedule);
    for (const node of [field.closest(".gl-inspector"), field.closest(".gl-body"), field]) {
      if (node && node !== editor && editor.contains(node)) observer.observe(node);
    }
    signal.addEventListener("abort", () => observer.disconnect(), {once:true});
    view?.addEventListener("scroll", schedule, {signal});
  }
  keyboard?.addEventListener("geometrychange", schedule, {signal});
  // A plain editor field keeps the same bounds while typing. Only caret
  // tracking needs to measure each keystroke or selection change.
  if (!editor || measure) {
    for (const type of ["focus", "input", "select", "keyup", "compositionend"]) {
      field.addEventListener(type, schedule, {signal});
    }
  }
  signal.addEventListener("abort", () => win.cancelAnimationFrame(frame), {once:true});
  schedule();
}
