import {loadShader,mountGlassButton,mountSurface} from "./glassloom/index.mjs";

const get = id => document.getElementById(id);
const water = get("water"), output = document.querySelector("output");
let surface, generation = 0;
const trace = {actions:{fixed:0,moving:0},centers:{},paints:0,frames:0};
function control(id) {
  const field = get(id);
  field.addEventListener("click",() => {
    trace.actions[id]++;
    output.value = "Actions "+(trace.actions.fixed+trace.actions.moving);
  });
  const {layer} = mountGlassButton(field,{invalidate:() => surface?.invalidate()});
  return {...layer,material(box,...args) {
    trace.centers[id] = {x:box.x+box.width/2,y:box.y+box.height/2};
    return layer.material(box,...args);
  }};
}

// The chart is synthetic artwork, independent of the DOM controls above it.
// A changing key allows a clean comparison at the *same* scroll position.
function chart(el,dark) {
  trace.paints++;
  trace.paintedY = water.scrollTop;
  const w = innerWidth, h = innerHeight;
  trace.paintedSize = [w,h];
  const ctx = el.getContext("2d");
  ctx.setTransform(el.width/w,0,0,el.height/h,0,-trace.paintedY*el.height/h);
  const base = ctx.createLinearGradient(0,0,w,h);
  base.addColorStop(0,dark ? "#19465c" : "#91d7d3");
  base.addColorStop(.55,dark ? "#0d334f" : "#388fa3");
  base.addColorStop(1,dark ? "#051932" : "#0a435f");
  ctx.fillStyle = base;
  ctx.fillRect(0,trace.paintedY,w,h);
  for (let i = Math.floor(trace.paintedY/22)-4; i*22 < trace.paintedY+h+90; i++) {
    const y = i*22;
    ctx.beginPath();
    ctx.moveTo(0,y);
    ctx.bezierCurveTo(w*.38,y+122*Math.cos(i*.18),w*.63,y-118,w,y+40*Math.sin(i*.24));
    ctx.strokeStyle = i%5 ? "#e6fff933" : "#e6fff977";
    ctx.lineWidth = i%5 ? .8 : 1.4;
    ctx.stroke();
  }
  ctx.resetTransform();
}
surface = mountSurface({art:get("art"),canvas:get("lens"),shader:loadShader,overlay:true,
  scrollSource:document.querySelector("main"),layers:[control("moving"),control("fixed")],
  backdropKey:() => generation+":"+water.scrollTop,paintBackdrop:chart,
  onState({mode}) {
    trace.frames++;
    document.querySelector("p[role=status]").textContent = mode;
  }});
window.soundings = {trace,repaint() { generation++; surface.invalidate(); }};
