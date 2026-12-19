import {mountSurface} from "../../ports/web/surface.mjs";
import {GlassProfiles} from "../../ports/web/profiles.mjs";
import shader from "../../shaders/glass.wgsl?raw";

// The Mac captures have the same center (700, 365 pixels) at 2×.
// Use the masks from scripts/fixture.py, excluding the app's foreground text.
const width = 544, height = 192;
function specimenMask() {
  const mask = new Uint8Array(width * height);
  for (let i = 0; i < mask.length; i++) {
    const x = Math.abs((i % width + .5 - width / 2) / 2);
    const y = Math.abs((Math.floor(i / width) + .5 - height / 2) / 2);
    const distance = Math.hypot(Math.max(0, x - 86), y) - 38;
    if (distance <= 0 && distance >= -2) mask[i] = 2;
    else if (distance < -2 && (x > 53 || y > 12)) mask[i] = 1;
  }
  return mask;
}

function compare(mask: Uint8Array, source: ImageData, reference: ImageData, difference: boolean) {
  const counts = [0, 0, 0], sums = [0, 0, 0];
  const pixels = source.data;
  for (let i = 0; i < mask.length; i++) {
    const region = mask[i];
    if (!region) {
      if (difference) pixels[i * 4 + 3] = 0;
      continue;
    }
    counts[region]++;
    for (let j = i * 4; j < i * 4 + 3; j++) {
      const delta = Math.abs(pixels[j] - reference.data[j]);
      sums[region] += delta;
      if (difference) pixels[j] = delta * 4;
    }
  }
  return [1, 2].map(region => (sums[region] / (3 * counts[region])).toFixed(2));
}

async function decode(src: string) {
  const image = new Image();
  image.src = src;
  await image.decode();
  if (image.naturalWidth !== 1400 || image.naturalHeight !== 794) throw new Error("Unexpected capture size");
  return image;
}

export function mountCalibration(root: HTMLElement) {
  const paths: Record<string, string> = JSON.parse(decodeURIComponent(root.dataset.captures!));
  const get = <T extends HTMLElement = HTMLElement>(id: string) => root.querySelector<T>("#" + id)!;
  const preset = get<HTMLSelectElement>("preset"), theme = get<HTMLSelectElement>("appearance");
  const activity = get<HTMLSelectElement>("activity"), scene = get<HTMLSelectElement>("scene");
  const difference = get<HTMLInputElement>("difference"), label = get("label");
  const canvas = get<HTMLCanvasElement>("lens"), art = get<HTMLCanvasElement>("art");
  const context = (id: string) => get<HTMLCanvasElement>(id).getContext("2d", {willReadFrequently: true})!;
  const live = context("live"), native = context("native"), mask = specimenMask();
  const profiles = new GlassProfiles();
  const active = () => activity.value === "active";
  const dark = () => theme.value === "dark";
  const contrast = matchMedia("(prefers-contrast: more)");
  const strength = {clear: 0, regular: .5, frosted: 1};
  const sliders = root.querySelectorAll<HTMLInputElement>("input[type=range]");
  const notice = get("notice"), renderer = get("renderer");
  const explanation = get("explanation"), legend = explanation.textContent;
  let generation = 0, backdrop: HTMLImageElement | undefined, reference: ImageData | undefined;
  function metrics(inside = "—", rim = "—") {
    get("interior").textContent = inside;
    get("rim-error").textContent = rim;
  }
  function crop(ctx: CanvasRenderingContext2D, image: CanvasImageSource) {
    ctx.drawImage(image, 428, 269, width, height, 0, 0, width, height);
    return ctx.getImageData(0, 0, width, height);
  }

  // Render at the fixed capture scale independently of viewport size or zoom.
  // Sample synchronously before the browser discards the drawing buffer.
  const surface = mountSurface({
    art, canvas, target: get("anchor"), shader, profiles, active, pixelRatio: 2,
    appearance: () => theme.value, diagnostic: get("diagnostic"),
    material: () => ({radius: 38, strength: strength[preset.value as keyof typeof strength]}),
    backdropKey: () => backdrop,
    paintBackdrop() {
      if (backdrop) art.getContext("2d")!.drawImage(backdrop, 0, 0);
    },
    onState({backend, mode}: {backend: string | null; mode: string}) {
      if (!reference || !backdrop) return;
      const comparable = !!backend && !contrast.matches;
      difference.disabled = !comparable;
      if (!comparable) difference.checked = false;
      label.hidden = difference.checked;
      label.classList.toggle("solid", !backend);
      label.classList.toggle("dark", dark());
      renderer.textContent = (backend ?? mode) + (contrast.matches && backend ? " · Increased contrast" : "");
      explanation.textContent = comparable ? legend : backend
        ? "Scores are hidden because the SwiftUI capture uses standard contrast."
        : "Pixel comparison needs live glass. You can still edit, load and save profiles.";
      const current = crop(live, backend ? canvas : art);
      if (comparable) {
        const [inside, rim] = compare(mask, current, reference, difference.checked);
        metrics(inside, rim);
        if (difference.checked) live.putImageData(current, 0, 0);
      } else metrics();
    },
  });

  function updateControls() {
    get("edits").textContent = dark() ? "Dark profile" : "Light profile";
    const profile = profiles.forAppearance(dark());
    for (const slider of sliders) {
      const value = profile[slider.id];
      slider.value = String(value);
      slider.disabled = slider.id === "inactive.refraction.scale" && active();
      slider.parentElement!.querySelector("output")!.value = slider.disabled ? "Off" : String(+value.toFixed(4));
    }
  }
  async function select() {
    const request = ++generation;
    scene.disabled = !active();
    if (!active()) scene.value = "steps";
    updateControls();
    backdrop = reference = undefined;
    renderer.textContent = "Loading…";
    explanation.textContent = legend;
    label.hidden = difference.disabled = true;
    metrics();
    live.clearRect(0, 0, width, height);
    native.clearRect(0, 0, width, height);
    const composite = preset.value === "frosted";
    get("reference").textContent = composite ? "Thick over Regular" : "Mac capture";
    const prefix = scene.value === "steps" ? "steps-" : "";
    const path = (name: string) => active()
      ? (dark() ? "dark/" : "") + (name !== "backdrop" && composite ? "strength/" : "") + prefix + name + ".png"
      : "activation/" + theme.value + "/steps-" + name + "-inactive.png";
    try {
      const [bare, glass] = await Promise.all([decode(paths[path("backdrop")]), decode(paths[path("swiftui-" + preset.value)])]);
      if (generation !== request) return;
      reference = crop(native, glass);
      backdrop = bare;
      surface.invalidate();
    } catch {
      if (generation === request) renderer.textContent = "Capture unavailable";
    }
  }
  for (const input of [preset, theme, activity, scene]) input.addEventListener("change", select);
  difference.addEventListener("change", surface.invalidate);
  for (const slider of sliders) slider.addEventListener("input", () => {
    profiles.set(slider.id, slider.valueAsNumber, theme.value);
    updateControls();
  });

  get("reset").onclick = () => {
    profiles.reset();
    updateControls();
    notice.textContent = "Both profiles are back to their defaults.";
  };
  const file = get<HTMLInputElement>("file");
  get("open").onclick = () => file.click();
  file.onchange = async () => {
    const source = file.files?.[0];
    if (!source) return;
    file.value = "";
    try {
      if (source.size > 65536) throw new Error("Choose a calibration file under 64 KiB");
      profiles.load(await source.text());
      updateControls();
      notice.textContent = "Loaded both profiles from " + source.name;
    } catch (error) {
      notice.textContent = "Profiles unchanged. " + (error instanceof Error ? error.message.slice(0, 150) : "Cannot read file.");
    }
  };
  get("save").onclick = () => {
    const link = document.createElement("a");
    link.download = "glassloom.calibration";
    link.href = URL.createObjectURL(new Blob([profiles.toString()], {type: "text/plain"}));
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
  };
  root.hidden = false;
  void select();
}
