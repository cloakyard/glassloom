// Playwright init script for the no-renderer comparisons. Keep 2D canvases
// available to paint the app backdrop and render native fallback controls.
export function disableGlassAPIs() {
  Object.defineProperty(navigator, "gpu", {value: undefined});
  const get = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function(kind, ...args) {
    return kind === "webgl2" ? null : get.call(this, kind, ...args);
  };
}
