// Use the editor's own measured space in a split window or embedded app.
// The host supplies a box with a definite size independent of the controls.
export function watchEditorSpace(container, signal, layout) {
  const win = container.ownerDocument.defaultView;
  const viewport = container === container.ownerDocument.documentElement;
  let last;
  function measure() {
    const width = viewport ? win.innerWidth : container.clientWidth;
    const height = viewport ? win.innerHeight : container.clientHeight;
    if (!width || !height) return;
    const next = height <= 560 && width >= 520 ? "short" : width < 700 ? "phone"
      : width < 1000 ? "tablet" : "wide";
    if (last !== next) {
      last = next;
      layout(next, next === "phone" || next === "short");
    }
  }
  const observer = new win.ResizeObserver(measure);
  observer.observe(container);
  if (viewport) win.addEventListener("resize", measure, {signal});
  signal.addEventListener("abort", () => observer.disconnect(), {once:true});
  measure();
}
