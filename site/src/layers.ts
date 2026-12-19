import {mountSurface} from "../../ports/web/surface.mjs";
import shader from "../../shaders/glass.wgsl?raw";
import {landscape} from "./places";

// Render the symbols into each group's own transparent foreground. The second
// group sees the first group's symbols and refracts them along with the backdrop.
function symbols(width: number, height: number, rounded: boolean) {
  const image = document.createElement("canvas");
  image.width = width;
  image.height = height;
  const pen = image.getContext("2d")!;
  pen.strokeStyle = "white";
  pen.shadowColor = "rgba(8, 24, 52, .48)";
  pen.shadowBlur = height * .045;
  pen.shadowOffsetY = height * .015;
  pen.lineWidth = height * .055;
  pen.lineCap = "round";
  pen.lineJoin = "round";
  const d = height / 7;
  for (const x of [height / 2, width - height / 2]) {
    pen.save();
    pen.translate(x, height / 2);
    pen.beginPath();
    if (rounded) {
      if (x === height / 2) pen.arc(0, 0, d, 0, 2 * Math.PI);
      else { pen.rotate(Math.PI / 4); pen.rect(-d * .83, -d * .83, 1.66 * d, 1.66 * d); }
    } else {
      pen.moveTo(-d, 0);
      pen.lineTo(d, 0);
      if (x !== height / 2) { pen.moveTo(0, -d); pen.lineTo(0, d); }
    }
    pen.stroke();
    pen.restore();
  }
  return image;
}

export function mountLayers(root: HTMLElement, photo: string) {
  const get = <T extends HTMLElement>(selector: string) => root.querySelector<T>(selector)!;
  const stage = get(".lens-stage");
  const scroll = get(".scroll");
  const scene = get<HTMLSelectElement>("select");
  const offset = get<HTMLInputElement>("#offset");
  const strength = get<HTMLInputElement>("#finish");
  const gap = get<HTMLInputElement>("#gap");
  const swap = get<HTMLButtonElement>("#swap");
  const opaque = get<HTMLInputElement>("#opaque");
  const status = get("[data-mode]");
  const picture = new Image();
  picture.src = photo;
  const drawing = document.createElement("canvas");
  let cache = "";
  const scrollPosition = () => scroll.scrollTop / Math.max(1, scroll.scrollHeight - scroll.clientHeight);
  function paintBackdrop(art: HTMLCanvasElement, dark: boolean) {
    const {width, height} = art;
    const position = scrollPosition();
    offset.value = String(Math.round(position * 100));
    get("#position").textContent = offset.value + "%";
    const h = Math.ceil(height * 1.5);
    const key = [width, h, dark, scene.value, picture.naturalWidth].join("-");
    if (cache !== key) {
      cache = key;
      drawing.width = width;
      drawing.height = h;
      const pen = drawing.getContext("2d")!;
      if (scene.value === "photo" && picture.naturalWidth) {
        const ratio = Math.max(width / picture.width, h / picture.height);
        const w = picture.width * ratio, scaled = picture.height * ratio;
        pen.drawImage(picture, (width-w)/2, (h-scaled)/2, w, scaled);
      } else if (scene.value === "stripes") {
        const step = Math.max(8, Math.round(width / 23));
        pen.fillStyle = "#1d518b";
        pen.fillRect(0, 0, width, h);
        pen.fillStyle = "#ff9e53";
        pen.transform(1, 0, -.6, 1, 0, 0);
        for (let x = 0; x < width + h; x += step * 2) pen.fillRect(x, 0, step, h);
      } else landscape(drawing, 0, dark);
    }
    art.getContext("2d")!.drawImage(drawing, 0, -Math.round(position * (h-height)));
  }
  const layers = Array.from(root.querySelectorAll<HTMLElement>(".lens-pair"), (target, index) => {
    let foreground: HTMLCanvasElement;
    return {target, material(box: DOMRect, scale: number) {
      const w = Math.round(box.width * scale), h = Math.round(box.height * scale);
      if (foreground?.width !== w || foreground.height !== h) foreground = symbols(w, h, index === 1);
      // Symbols are immutable. Resizing creates a new canvas.
      return {foreground, foregroundKey: true, group: {members: 2, spacing: 32 * box.height / 44, shadow: 1},
        strength: strength.valueAsNumber / 100};
    }};
  });
  const surface = mountSurface({
    art: get("#art"), canvas: get("#lens"), layers, shader, scrollSource: scroll, paintBackdrop,
    backdropKey: () => [scene.value, picture.naturalWidth, scrollPosition()].join("/"),
    opaque: () => opaque.checked,
    onState({mode, available}: {mode: string, available: boolean}) {
      if (status.textContent !== mode) status.textContent = mode;
      opaque.disabled = !available;
      strength.disabled = get("#lens").hidden;
    },
  });
  picture.addEventListener("load", surface.invalidate);
  offset.addEventListener("input", () => {
    scroll.scrollTop = (scroll.scrollHeight - scroll.clientHeight) * offset.valueAsNumber / 100;
  });
  swap.addEventListener("click", () => {
    layers.reverse();
    const left = stage.toggleAttribute("data-left-front");
    get("#order").textContent = left ? "Left pair in front" : "Right pair in front";
    surface.invalidate();
  });
  function update() {
    stage.style.setProperty("--gap", gap.value + "px");
    get("#distance").textContent = gap.value + " px";
    get("#strength").textContent = strength.value + "%";
    surface.invalidate();
  }
  for (const el of [scene, gap, strength, opaque]) el.addEventListener("input", update);
  root.hidden = false;
  scroll.scrollTop = (scroll.scrollHeight - scroll.clientHeight) / 2;
  update();
}
