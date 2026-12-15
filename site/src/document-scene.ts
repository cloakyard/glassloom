import {mountSurface, shapeLayer} from "../../ports/web/surface.mjs";
import shader from "../../shaders/glass.wgsl?raw";

// The DOM owns text, focus, selection and dialogs. Both writing tools share
// the same backdrop, appearance settings and per-control lens parameters.
export function documentScene(root: HTMLElement) {
  const get = (id: string) => root.querySelector<HTMLElement>("#" + id)!;
  const strength = get("strength") as HTMLInputElement, opaque = get("opaque") as HTMLInputElement;
  const [art, canvas] = root.querySelectorAll("canvas");
  const elements = Array.from(root.querySelectorAll<HTMLElement>("[data-gl-lens]"));
  const layers = elements.map(el => shapeLayer(el, () => ({
    strength: strength.valueAsNumber / 100, continuous: el.hasAttribute("data-continuous"),
  })));
  const surface = mountSurface({art, canvas, shader, layers, opaque: () => opaque.checked,
    diagnostic: get("diagnostic"),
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
      get("renderer").textContent = mode;
      strength.disabled = !available || opaque.checked;
      root.toggleAttribute("data-live", !canvas.hidden);
    },
  });
  function finish() {
    get("percent").textContent = strength.value + "%";
    surface.invalidate();
  }
  strength.oninput = opaque.onchange = finish;
  finish();
  window.addEventListener("pagehide", e => { if (!e.persisted) surface.destroy(); });
  return surface;
}
