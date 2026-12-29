import {mountTouchSlider} from "../../ports/web/slider.mjs";
import {mountSurface, shapeLayer, defaultGlassLayer} from "../../ports/web/surface.mjs";
import shader from "../../shaders/glass.wgsl?raw";

// The DOM owns text, focus, selection and dialogs. All document scenes share
// the same backdrop, appearance settings and per-control lens parameters.
export function documentScene(root: HTMLElement, boardLayers: ReturnType<typeof shapeLayer>[] = []) {
  const get = (id: string) => root.querySelector<HTMLElement>("#" + id)!;
  const strength = get("strength") as HTMLInputElement, opaque = get("opaque") as HTMLInputElement;
  // A modal owns its own top-layer canvas. Both surfaces read the same
  // strength and transparency preferences, including while the sheet resizes.
  function mount(board: HTMLElement, panel = false) {
    const [art, canvas] = board.querySelectorAll("canvas");
    const elements = Array.from(board.querySelectorAll<HTMLElement>("[data-gl-lens]"));
    if (panel) elements.unshift(board);
    const layers = elements.map(el => {
      const layer = el.hasAttribute("data-gl-default") ? defaultGlassLayer : shapeLayer;
      return layer(el, () => ({
        strength: strength.valueAsNumber / 100, continuous: el.hasAttribute("data-continuous"),
      }));
    });
    if (!panel) layers.push(...boardLayers);
    return mountSurface({art, canvas, shader, layers, preferStandalone: true, opaque: () => opaque.checked,
      diagnostic: panel ? undefined : get("diagnostic"),
      backdropKey: () => true,
      paintBackdrop(output: HTMLCanvasElement, dark: boolean) {
        const ctx = output.getContext("2d")!;
        const {width, height} = output;
        const wash = ctx.createLinearGradient(0, 0, width, height);
        wash.addColorStop(0, dark ? "#133343" : "#bededc");
        wash.addColorStop(.55, dark ? "#203349" : "#e0eafa");
        wash.addColorStop(1, dark ? "#3c3141" : "#edd4bc");
        ctx.fillStyle = wash;
        ctx.fillRect(0, 0, width, height);
        ctx.fillStyle = dark ? "#3f6f8738" : "#fff5";
        ctx.beginPath();
        ctx.ellipse(width*.8,height*.12,width*.56,height*.21,-.33,0,2*Math.PI);
        ctx.fill();
      },
      onState({mode, available}: {mode: string, available: boolean}) {
        if (panel) return;
        // Replacing identical text emits an accessibility event. Orca can
        // then discard a simultaneous live-region update as a duplicate.
        const renderer = get("renderer");
        if (renderer.textContent !== mode) renderer.textContent = mode;
        const disabled = !available || opaque.checked;
        if (strength.disabled !== disabled) strength.disabled = disabled;
        root.toggleAttribute("data-live", !canvas.hidden);
      },
    });
  }
  const sliders = Array.from(root.querySelectorAll<HTMLInputElement>('input[type="range"]'), field => mountTouchSlider(field));
  const surface = mount(root.querySelector<HTMLElement>(".gl-doc-board")!);
  const panels = Array.from(root.querySelectorAll<HTMLElement>("[data-gl-panel]"), el => mount(el,true));
  function finish() {
    get("percent").textContent = strength.value + "%";
    surface.invalidate();
    for (const panel of panels) panel.invalidate();
  }
  strength.oninput = opaque.onchange = finish;
  finish();
  window.addEventListener("pagehide", e => {
    if (e.persisted) return;
    for (const slider of sliders) slider.destroy();
    surface.destroy();
    for (const panel of panels) panel.destroy();
  });
  return surface;
}
