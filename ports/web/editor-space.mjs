// One set of options can be shared by the layout, dock and tool rail.
// Each mount snapshots its values so later edits cannot split their layout.
export const editorDefaults = Object.freeze({
  breakpoints:Object.freeze({tablet:700,wide:1000,shortWidth:520,shortHeight:560}),
  spring:Object.freeze({duration:350,reversalImpulse:.16,velocityWindow:40,lift:3,bounce:.25}),
  delay:300,
});

// Hit testing, focus and optical artwork share the same availability.
export function availableTab(tab) {
  return !tab.hidden && !tab.matches(':disabled, [aria-disabled="true" i], [inert]') &&
    !tab.closest('[data-gl-section]:is([hidden],[inert],[aria-disabled="true" i])');
}

// Top bars use the larger layout's tab geometry, including split windows.
export function spaciousDock(bar) {
  return bar.dataset.glSpace === "tablet" || bar.dataset.glSpace === "wide";
}

// The shipped dock is border-box. Read its fractional CSS size rather
// than the integer offsetWidth, which can shift the rim on a split pane.
// A positive scale on any ancestor affects both hit boxes and artwork.
export function dockScale(box,style) {
  return style.boxSizing==="border-box" ? controlScale(box,style) : {sx:1,sy:1};
}

// A segmented picker has no padding or border under either box model.
export function controlScale(box,style) {
  function axis(visible,local) {
    return local>0 && visible>0 && Math.abs(visible-local)>.001 ? visible/local : 1;
  }
  return {sx:axis(box.width,parseFloat(style.width)),sy:axis(box.height,parseFloat(style.height))};
}

// Share the last painted magnification with the input controller only
// for the lifetime of the compositor animation that produced it.
export const tabGlideLift = new WeakMap();

// The glass pass needs both the switch speed and the optical offset
// from the same frame. A fallback face never applies this extra scale.
export const tabTransit = new WeakMap();

// A wide Search accessory can display the selection while the tab list
// keeps the last real destination selected for keyboard and focus return.
export const tabAccessory = new WeakMap();

// A prevented key or click may belong to the host. Only the dock that accepted
// navigation can tell its Search accessory to restore the tab row.
export const tabNavigation = new WeakMap();

export function editorBreakpoints(overrides) {
  if (overrides === undefined) return editorDefaults.breakpoints;
  const sizes = {...editorDefaults.breakpoints,...overrides};
  const {tablet,wide,shortWidth,shortHeight} = sizes;
  if (![tablet,wide,shortWidth,shortHeight].every(n => Number.isFinite(n) && n > 0) || tablet >= wide)
    throw new RangeError("Expected positive editor breakpoints with tablet below wide");
  return sizes;
}

// Use the editor's own measured space in a split window or embedded app.
// The host supplies a box with a definite size independent of the controls.
export function watchEditorSpace(container, signal, {tablet,wide,shortWidth,shortHeight}, layout) {
  const win = container.ownerDocument.defaultView;
  const viewport = container === container.ownerDocument.documentElement;
  let last;
  function measure() {
    const width = viewport ? win.innerWidth : container.clientWidth;
    const height = viewport ? win.innerHeight : container.clientHeight;
    if (!width || !height) return;
    const next = height <= shortHeight && width >= shortWidth ? "short" : width < tablet ? "phone"
      : width < wide ? "tablet" : "wide";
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
