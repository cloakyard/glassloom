// Mobile browsers can shrink the visual viewport without resizing the
// layout, or report an overlapping keyboard. Leave zoom, native selection
// and manual panning to the browser. Never opt a page into keyboard overlay.
export function followEditingViewport(field, signal, measure) {
  const doc = field.ownerDocument, win = doc.defaultView;
  const view = win.visualViewport, keyboard = win.navigator.virtualKeyboard;
  if (!view && !keyboard) return;
  let frame = 0;
  const focused = () => field.isConnected && field.getRootNode().activeElement === field;

  function reveal() {
    frame = 0;
    if (!focused() || (view && view.scale !== 1)) return;
    const top = view?.offsetTop ?? 0;
    let bottom = Math.min(win.innerHeight, top + (view?.height ?? win.innerHeight));
    const box = keyboard?.boundingRect;
    if ((!box || !box.height) && bottom >= win.innerHeight - 1 && top <= 1) return;
    const fieldBox = field.getBoundingClientRect();
    const caret = measure?.() ?? fieldBox;
    if (!caret.height) return;
    if (box?.height && box.left < caret.right && box.right > caret.left &&
        box.top < caret.bottom && box.bottom > caret.top) bottom = Math.min(box.top, bottom);
    if (bottom >= win.innerHeight - 1 && top <= 1) return;
    // Use the smallest displacement that clears the visible line. Spend
    // scroll distance in the containing panel before moving the page.
    let y = caret.top;
    for (let node = field; node; node = node.parentElement ?? node.getRootNode().host) {
      const root = node === doc.scrollingElement;
      const style = win.getComputedStyle(node);
      if ((root || /^(auto|scroll)$/.test(style.overflowY)) &&
          node.scrollHeight > node.clientHeight && (node !== field || caret !== fieldBox)) {
        const start = root ? top : node.getBoundingClientRect().top + node.clientTop;
        const a = Math.max(top, start) + 6;
        const b = Math.min(bottom, root ? bottom : start + node.clientHeight) - 6;
        if (b - a >= caret.height) {
          const delta = y < a ? Math.floor(y-a) : Math.ceil(Math.max(0, y+caret.height-b));
          if (!delta) return;
          const before = node.scrollTop;
          node.scrollBy({top:delta, behavior:"instant"});
          y -= node.scrollTop - before;
        }
      }
      if (root || style.position === "fixed") return;
    }
  }

  function schedule() {
    if (!frame && focused()) frame = win.requestAnimationFrame(reveal);
  }
  view?.addEventListener("resize", schedule, {signal});
  keyboard?.addEventListener("geometrychange", schedule, {signal});
  for (const type of ["focus", "input", "select", "keyup", "compositionend"]) {
    field.addEventListener(type, schedule, {signal});
  }
  signal.addEventListener("abort", () => win.cancelAnimationFrame(frame), {once:true});
  schedule();
}
