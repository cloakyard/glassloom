import {createKeyframes, createPhases, createTimeline} from "../../ports/web/animation.mjs";
import {createAsyncImage} from "../../ports/web/async-image.mjs";
import {mountRefreshable} from "../../ports/web/refresh.mjs";
import {mountTouchSlider} from "../../ports/web/slider.mjs";
import {createMeshGradient} from "../../ports/web/drawing.mjs";
import {mountSurface, shapeLayer} from "../../ports/web/surface.mjs";
import shader from "../../shaders/glass.wgsl?raw";

const dawn = [112, 158, .34, .58];
const orbit = createKeyframes(dawn, [
  {duration: 600, to: [352, 80, .5, .36]},
  {duration: 600, to: [592, 158, .66, .58]},
]);
const phases = createPhases([
  {value: "First light", duration: 450}, {value: "High noon", duration: 450},
  {value: "Afterglow", duration: 300},
]);
const skyMesh = createMeshGradient(3, 3, [
  0x192955, 0x3979a3, 0x484984, 0xff907a, 0xffda8c, 0xe77382, 0xfcb161, 0xff906d, 0x755a92,
]);

// Encode the same two transparent layers as the desktop Daybreak scene.
// Use the browser's real asynchronous image decoder, even when offline.
function landscape(peaks: boolean) {
  const canvas = document.createElement("canvas");
  canvas.width = 704;
  canvas.height = 304;
  const pen = canvas.getContext("2d")!;
  const image = pen.createImageData(704, 304);
  const {sin, cos} = Math;
  for (let x = 0; x < 704; x++) {
    const wave = 4*sin(x/19) + 2*sin(x/6) + sin(x/2.1);
    const far = peaks ? 173 + Math.min(48, Math.abs(x-338)*.3) + 13*sin(x/32) + wave : 214 + 15*sin(x/65) + wave;
    const mid = peaks ? 203 + 32*sin(x/102) + wave*.8 : 230 + 14*sin(x/78) + wave;
    const shore = peaks ? 250 + 22*sin(x/86) - wave : 266 + 38*sin(x/111) + wave*.4;
    for (let y = 140; y < 304; y++) {
      const color = y >= shore ? (peaks ? [20,48,65,255] : [17,60,78,255])
        : !peaks && y >= 232 ? (sin(x/10+y*11) + cos(y*8) > 1.65 ? [253,193,140,208] : [63,130,152,241])
        : y >= mid ? [59,70,111,242] : y >= far ? [104,80,127,205] : null;
      if (color) image.data.set(color, 4*(y*704+x));
    }
  }
  pen.putImageData(image, 0, 0);
  return new Promise<Blob>((resolve, reject) => canvas.toBlob(blob => blob ? resolve(blob) : reject()));
}

export function mountDaybreak(root: HTMLElement) {
  const get = (id: string) => root.querySelector<HTMLElement>("#" + id)!;
  const sky = get("sky"), deck = get("deck"), badge = get("phase"), status = get("status");
  const strength = get("strength") as HTMLInputElement, opaque = get("opaque") as HTMLInputElement;
  const slider = mountTouchSlider(strength);
  const buttons = Array.from(deck.querySelectorAll("button"));
  const name = (button: HTMLButtonElement) => button.textContent!.trim();
  const profile = () => ({strength: strength.valueAsNumber / 100});
  const common = {shader, preferStandalone: true, opaque: () => opaque.checked};
  const mesh = document.createElement("canvas");
  mesh.width = 256;
  mesh.height = 111;
  let previous = "", track = orbit, reverse: number | null = null, reduce = false;
  let position = dawn, phaseTime = 0;
  const [art, canvas] = sky.querySelectorAll("canvas");
  const surface = mountSurface({...common, art, canvas, layers: [shapeLayer(badge, profile)],
    diagnostic: get("diagnostic"),
    onState({mode, available}: {mode: string, available: boolean}) {
      get("renderer").textContent = mode;
      strength.disabled = !available || opaque.checked;
    },
    paintBackdrop(output: HTMLCanvasElement) {
      const [x,y,u,v] = position;
      const key = u + "," + v;
      if (key !== previous) {
        const points = [[0,0],[.5,0],[1,0],[0,.5],[u,v],[1,.5],[0,1],[.5,1],[1,1]];
        mesh.getContext("2d")!.putImageData(skyMesh(mesh.width, mesh.height, points), 0, 0);
        previous = key;
      }
      const ctx = output.getContext("2d")!;
      ctx.setTransform(output.width/704, 0, 0, output.height/304, 0, 0);
      ctx.drawImage(mesh, 0, 0, 704, 304);
      ctx.fillStyle = "#fffbe1";
      ctx.beginPath();
      ctx.arc(x, y, 28, 0, 2*Math.PI);
      ctx.fill();
      const {image} = loader.state;
      if (image) ctx.drawImage(image, 0, 0, 704, 304);
    },
  });

  // Reuse the static panel while the sky moves.
  const [base, glass] = deck.querySelectorAll("canvas");
  const panel = mountSurface({...common, art: base, canvas: glass,
    layers: buttons.map(button => shapeLayer(button, profile)),
    paintBackdrop(output: HTMLCanvasElement, dark: boolean) {
      const ctx = output.getContext("2d")!;
      const wash = ctx.createLinearGradient(0, 0, output.width, output.height);
      wash.addColorStop(0, dark ? "#232e49" : "#d3e1f6");
      wash.addColorStop(.6, dark ? "#353145" : "#f7edf1");
      wash.addColorStop(1, dark ? "#213345" : "#dae9ef");
      ctx.fillStyle = wash;
      ctx.fillRect(0, 0, output.width, output.height);
    },
  });

  function describe() {
    sky.setAttribute("aria-label", badge.textContent + " · " + get("scene").textContent);
  }
  function timeline() {
    const clock = createTimeline({duration: track.duration, interval: 50,
      render({elapsed, playing}: {elapsed: number, playing: boolean}) {
        phaseTime = reverse === null ? elapsed : reverse * (1 - elapsed / track.duration);
        position = track.sample(elapsed);
        const label = phases.sample(phaseTime).value;
        if (badge.textContent !== label) { badge.textContent = label; describe(); }
        get("time").textContent = (elapsed / 1000).toFixed(2) + " s";
        root.dataset.playing = String(playing);
        surface.invalidate();
      },
    });
    clock.setReduced(reduce);
    return clock;
  }
  let clock = timeline();
  function reset(at: number, back = false) {
    clock.destroy();
    reverse = back ? phaseTime : null;
    track = back ? createKeyframes(position, [{duration: 600, to: dawn}]) : orbit;
    clock = timeline();
    clock.seek(at);
  }

  const messages = {empty: "Choose Coast or Peaks", loading: "Loading…", ready: "Pull down to refresh",
    failed: "Could not decode image", cancelled: "Refresh cancelled"};
  const loader = createAsyncImage((state: {phase: keyof typeof messages, key: string | null}) => {
    const busy = state.phase === "loading";
    if (busy) gesture.cancel();
    status.textContent = messages[state.phase];
    get("scene").textContent = state.key ?? "Sky";
    describe();
    for (const button of buttons) {
      const id = name(button);
      button.disabled = id === "Cancel" ? !busy : busy && ["Slow","Missing","Refresh"].includes(id);
    }
    root.dataset.state = state.phase;
    surface.invalidate();
  });
  const other = () => loader.state.key === "Coast" ? "Peaks" : "Coast";
  const assets = new Map<string, Blob>();
  const request = (key: string, delay = 0) => async (signal: AbortSignal) => {
    if (delay) await new Promise<void>((resolve, reject) => {
      const timer = setTimeout(resolve, delay);
      signal.addEventListener("abort", () => { clearTimeout(timer); reject(signal.reason); }, {once: true});
    });
    if (!assets.has(key)) assets.set(key, await landscape(key === "Peaks"));
    return assets.get(key)!;
  };
  const refresh = () => loader.refresh(other(), request(other(), 65));
  const gesture = mountRefreshable(sky, {refresh, enabled: () => loader.state.phase !== "loading",
    progress(fraction: number) {
      get("pull").style.width = 100*fraction + "%";
      get("pull").style.background = fraction === 1 ? "#51f2c2" : "white";
      status.textContent = fraction === 1 ? "Release to refresh" : messages[loader.state.phase as keyof typeof messages];
    },
  });

  function finish() {
    get("percent").textContent = strength.value + "%";
    for (const button of buttons) {
      const pressed = {Reduce: reduce, Back: reverse !== null, Clear: strength.value === "0", Frost: strength.value === "100"};
      const id = name(button);
      if (Object.hasOwn(pressed, id)) button.setAttribute("aria-pressed", String(pressed[id as keyof typeof pressed]));
    }
    surface.invalidate();
    panel.invalidate();
  }
  for (const button of buttons) {
    const action = name(button);
    button.disabled = action === "Cancel";
    button.onclick = () => {
      switch (action) {
        case "Dawn": reset(0); break;
        case "Noon": reset(600); break;
        case "Dusk": reset(1200); break;
        case "Back": reset(0, true); break;
        case "Play":
          if (clock.elapsed >= track.duration) reset(0);
          clock.play();
          break;
        case "Pause": clock.pause(); break;
        case "Step": clock.pause(); clock.seek(clock.elapsed + 300); break;
        case "Reduce": reduce = !reduce; clock.setReduced(reduce); break;
        case "Coast": case "Peaks": loader.load(action, request(action)); break;
        case "Slow": loader.refresh(other(), request(other(), 4000)); break;
        case "Missing": loader.refresh("Peaks", new Blob(["invalid image"], {type: "image/png"})); break;
        case "Cancel": loader.cancel(); break;
        case "Refresh": refresh(); break;
        case "Clear": slider.setValue(0); break;
        case "Frost": slider.setValue(100); break;
      }
      finish();
    };
  }
  strength.oninput = opaque.onchange = finish;
  root.hidden = false;
  root.dataset.state = "empty";
  status.textContent = messages.empty;
  get("scene").textContent = "Sky";
  describe();
  finish();
  window.addEventListener("pagehide", event => {
    clock.pause();
    loader.cancel();
    if (!event.persisted) {
      gesture.destroy(); loader.destroy(); clock.destroy(); surface.destroy(); panel.destroy();
    }
  });
}
