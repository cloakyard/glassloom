import {mountTouchSlider, mountSurface, shapeLayer, loadShader} from "./glassloom/index.mjs";

const volume = document.querySelector("#volume");
const readout = document.querySelector("output");
const status = document.querySelector("[role=status]");
mountTouchSlider(volume);
volume.addEventListener("input", () => { readout.value = volume.value + "%"; });
mountSurface({
  art: document.querySelector("#art"),
  canvas: document.querySelector("#lens"),
  diagnostic: document.querySelector("#diagnostic"),
  layers: [shapeLayer(document.querySelector("label"), () => ({continuous: true, strength: 0.5}))],
  shader: loadShader,
  backdropKey: () => true,
  paintBackdrop(canvas, dark) {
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
  onState({mode}) { status.textContent = mode; },
});
