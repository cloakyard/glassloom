import {mountTouchSlider} from "./glassloom/slider.mjs";
import {mountSurface, shapeLayer} from "./glassloom/surface.mjs";
import {loadShader} from "./glassloom/shader.mjs";

const volume = document.querySelector("#volume");
const readout = document.querySelector("output");
const status = document.querySelector("[role=status]");
const retry = document.querySelector("#retry");
const fader = new URLSearchParams(location.search).has("glass");
const auto = document.querySelector("#auto");
const labels = document.querySelectorAll("#name, output, #stops span");
let adaptive = false, reverse = false;
if (fader) {
  for (const label of labels) label.classList.add("gl-legible");
  document.querySelector("#contrast").hidden = false;
  document.title = "Glassloom · Glass strength";
  document.querySelector("section").classList.add("fader");
  document.querySelector("section").setAttribute("aria-label", "Material");
  document.querySelector("#name").textContent = "Glass strength";
  const link = document.querySelector("a");
  link.href = "./";
  link.textContent = "Back to Volume";
}
mountTouchSlider(volume);
function showValue() {
  readout.value = volume.value + "%";
  const stop = fader && ({0:"Clear", 50:"Regular", 100:"Frosted"})[volume.value];
  volume.setAttribute("aria-valuetext", stop ? readout.value + " " + stop : readout.value);
}
showValue();
const surface = mountSurface({
  art: document.querySelector("#art"),
  canvas: document.querySelector("#lens"),
  diagnostic: document.querySelector("#diagnostic"),
  layers: [shapeLayer(document.querySelector("label"), () => ({
    continuous: true,
    strength: fader ? volume.valueAsNumber / 100 : 0.5,
  }))],
  shader: loadShader, preferStandalone: true,
  adaptiveForeground: fader && (() => adaptive && labels),
  foregroundHistory: fader,
  backdropKey: () => reverse,
  paintBackdrop(canvas, dark) {
    if (reverse) dark = !dark;
    const ctx = canvas.getContext("2d");
    const {width, height} = canvas;
    const gradient = ctx.createLinearGradient(0, 0, width, height);
    gradient.addColorStop(0, dark ? "#172150" : "#66bde2");
    gradient.addColorStop(1, dark ? "#815769" : "#fed39a");
    ctx.fillStyle = gradient;
    ctx.fillRect(0, 0, width, height);
    ctx.fillStyle = dark ? "#366780" : "#387eb4";
    ctx.beginPath();
    ctx.arc(width / 4, height * 1.23, height * 0.8, 0, 2 * Math.PI);
    ctx.fill();
  },
  onState({mode,canRetry}) {
    if (status.textContent !== mode) status.textContent = mode;
    if (retry.hidden === canRetry) retry.hidden = !canRetry;
  },
});
retry.onclick = () => {
  if (surface.retry() && document.activeElement === retry) volume.focus({preventScroll:true});
};
volume.addEventListener("input", () => {
  showValue();
  if (fader) surface.invalidate();
});
auto.addEventListener("click", () => {
  adaptive = !adaptive;
  auto.setAttribute("aria-pressed", String(adaptive));
  document.querySelector("section").toggleAttribute("data-auto", adaptive);
  surface.invalidate();
});
document.querySelector("#swap").addEventListener("click", () => {
  reverse = !reverse;
  surface.invalidate();
});
