import {mountTouchSlider} from "../../ports/web/slider.mjs";
import {mountSurface} from "../../ports/web/surface.mjs";
import shader from "../../shaders/glass.wgsl?raw";

// Keep the original backdrop separate. A second draw must never refract the previous frame.
function coast(canvas: HTMLCanvasElement, dark: boolean, shifted: boolean) {
  const ctx = canvas.getContext("2d")!;
  ctx.save();
  ctx.scale(canvas.width / 720, canvas.height / 540);
  const sky = ctx.createLinearGradient(0, 0, 0, 540);
  const stops = dark ? ["#101831", "#58548d", "#eb9389", "#455998", "#092038"]
    : ["#639fe0", "#b1dcef", "#ffe1b8", "#8ac8d8", "#1a7491"];
  stops.forEach((color, i) => sky.addColorStop(i / 4, color));
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, 720, 540);
  ctx.translate(shifted ? -128 : 0, 0);
  ctx.beginPath();
  ctx.ellipse(635, 100, 38, 38 * canvas.width / canvas.height * 0.75, 0, 0, 2 * Math.PI);
  ctx.fillStyle = "#fff8d9";
  ctx.fill();
  const paths = [
    "M0 172 Q120 225 190 170 T450 174 T705 188 L870 107 V300 H0Z",
    "M0 115 Q70 164 105 213 T305 270 L480 283 H0Z",
    "M870 144 Q720 156 657 262 L448 302 L870 318Z",
    "M0 325 Q146 319 207 402 T600 540 H0Z",
    "M870 340 Q680 349 630 431 T240 540 H870Z",
  ];
  const ink = dark ? ["#57557c","#30376a","#25395d","#142746","#0d1c37"]
    : ["#8eafc5","#567faf","#44869e","#255777","#153960"];
  for (const [i, shape] of paths.entries()) {
    ctx.fillStyle = ink[i];
    ctx.fill(new Path2D(shape));
  }
  ctx.restore();
}

export function mountScene(trial: HTMLElement) {
  const art = trial.querySelector<HTMLCanvasElement>("#art")!;
  const canvas = trial.querySelector<HTMLCanvasElement>("#lens")!;
  const form = trial.querySelector("form")!;
  const strength = trial.querySelector<HTMLInputElement>("#strength")!;
  mountTouchSlider(strength);
  const opaque = trial.querySelector<HTMLInputElement>("#opaque")!;
  const shift = trial.querySelector<HTMLInputElement>("#shift")!;
  const status = trial.querySelector<HTMLElement>("#render-status")!;
  const level = trial.querySelector<HTMLOutputElement>("#level")!;
  const surface = mountSurface({
    art, canvas, target: form, shader, preferStandalone: true,
    diagnostic: trial.querySelector("#diagnostic"),
    backdropKey: () => shift.checked,
    paintBackdrop: (source: HTMLCanvasElement, dark: boolean) => coast(source, dark, shift.checked),
    material: () => ({radius: 24, continuous: true, strength: strength.valueAsNumber / 100}),
    opaque: () => opaque.checked,
    onState({mode, available}: {mode: string, available: boolean}) {
      opaque.disabled = !available;
      strength.disabled = canvas.hidden;
      if (status.textContent !== mode) status.textContent = mode;
      const presets: Record<string, string> = {"0": "Clear", "50": "Regular", "100": "Frosted"};
      level.value = canvas.hidden ? "Off" : presets[strength.value] ?? strength.value + "%";
    },
  });
  for (const control of [strength, opaque, shift]) control.addEventListener("input", surface.invalidate);
}
