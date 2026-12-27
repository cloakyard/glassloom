import {createGlassMorph,createSpring,editorLayer,loadShader,mountSurface} from "./glassloom/index.mjs";

const $ = selector => document.querySelector(selector);
const lens = $("#lens"), finish = $("#finish"), status = $("output");
const buttons = [...document.querySelectorAll("[data-shape]")];
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const photo = new Image();
photo.src = "./river.jpg";
await photo.decode();

const morph = createGlassMorph(), pickup = createSpring({duration:240});
let base, lift = 0, lifting;
let shape = "circle", strength = 0, grip, bounds;
let width = innerWidth, height = innerHeight;
let x = width/2, y = height*.47;
const shapes = {capsule:[1.52,.61,.305],circle:[1,1,.5],tile:[1,1,.24]};
function target() {
  const size = Math.max(1,Math.min(254,innerWidth*.53,innerHeight*.38));
  const [width,height,radius] = shapes[shape];
  return {width:size*width,height:size*height,radius:size*radius};
}
function sample() {
  const now = performance.now();
  base = morph.sample(grip?.base ?? target(),now,reduced.matches);
  // Grow every edge by the same distance. Keep pickup independent of the
  // outline so repeated catches never add another lift to its resting size.
  const to = grip && !reduced.matches ? 8 : 0;
  if (reduced.matches) {
    lifting = undefined;
    lift = 0;
  } else {
    if (lifting) {
      const elapsed = Math.max(0,now-lifting.start);
      const {value} = pickup.sample(lifting.from,lifting.to,0,elapsed);
      lift = value;
      if (Math.abs(value-lifting.to)<.001) {
        lift = lifting.to;
        lifting = undefined;
      }
    }
    if ((lifting?.to ?? lift)!==to) lifting = {from:lift,to,start:now};
  }
  const width = base.width+2*lift, height = base.height+2*lift, radius = base.radius+lift;
  bounds = {width,height,radius,x:x-width/2,y:y-height/2,active:base.active || !!lifting};
  Object.assign(lens.style,{left:bounds.x+"px",top:bounds.y+"px",width:width+"px",
    height:height+"px",borderRadius:radius+"px"});
}
sample();
const activeLens = {
  ...editorLayer(lens),
  // Sample on the surface's own frame. The optical bounds and DOM hit
  // area then use one shape, including the last frame after a reversal.
  material() {
    sample();
    return {radius:bounds.radius,strength};
  },
  paintBounds:()=>bounds,
};
const surface = mountSurface({
  art:$("#art"),canvas:$("#glass"),shader:loadShader,overlay:true,preferStandalone:true,
  layers:[activeLens,...[...document.querySelectorAll(".plate")].map(el=>editorLayer(el,()=>({strength:.5})))],
  appearance:()=>"dark",backdropKey:()=>photo,
  paintBackdrop(canvas) {
    const {width:w,height:h} = canvas, ctx = canvas.getContext("2d");
    const scale = Math.max(w/photo.width,h/photo.height);
    const dw = photo.width*scale, dh = photo.height*scale;
    ctx.drawImage(photo,(w-dw)/2,(h-dh)/2,dw,dh);
    const shade = ctx.createLinearGradient(0,0,0,h);
    for (const [at,color] of [[0,"#0a1528a8"],[.24,"#0a152800"],[.7,"#0a152800"],[1,"#071326c9"]])
      shade.addColorStop(at,color);
    ctx.fillStyle = shade;
    ctx.fillRect(0,0,w,h);
  },
  onState({backend,mode}) {
    if (!backend) sample();
    const message = backend ? "Drag the lens or tap a shape" : mode.startsWith("Opaque") ? "Solid preview" : "Preparing glass…";
    if (status.textContent!==message) status.textContent = message;
    if (bounds.active) surface.invalidateLayout();
  }
});
function retarget() {
  sample(); // Take over the previous curve at input time, even between paints.
  surface.invalidateLayout();
}
function choose(value) {
  shape = value;
  for (const button of buttons) button.setAttribute("aria-pressed",button.dataset.shape===shape);
  retarget();
}
for (const button of buttons) button.onclick = () => choose(button.dataset.shape);
finish.onclick = () => {
  strength = strength ? 0 : .5;
  finish.textContent = strength ? "Regular" : "Clear";
  surface.invalidate();
};

function move(left,top) {
  x = Math.max(0,Math.min(innerWidth,left));
  y = Math.max(0,Math.min(innerHeight,top));
  surface.invalidateLayout();
}
$("#reset").onclick = () => move(innerWidth/2,innerHeight*.47);
lens.onpointerdown = event => {
  if (grip || !event.isPrimary || event.button!==0) return;
  lens.setPointerCapture(event.pointerId);
  // A shrinking destination can be narrower than the point the user hit.
  // Hold the painted outline until release, including a grab on its rim.
  morph.sample(base,performance.now(),true);
  grip = {id:event.pointerId,base,x,y,left:event.clientX,top:event.clientY,moved:false};
  retarget();
};
function drag(event) {
  if (event.pointerId!==grip?.id) return;
  const dx = event.clientX-grip.left, dy = event.clientY-grip.top;
  if (!grip.moved && Math.hypot(dx,dy)<4) return;
  grip.moved = true;
  move(grip.x+dx,grip.y+dy);
}
function end(cancel) {
  if (!grip) return;
  const old = grip;
  grip = undefined;
  if (lens.hasPointerCapture(old.id)) lens.releasePointerCapture(old.id);
  if (cancel) move(old.x,old.y);
  retarget();
}
lens.onpointermove = event => {
  if (grip?.id===event.pointerId && event.pointerType==="mouse" && !(event.buttons&1)) end(true);
  else drag(event);
};
lens.onpointerup = event => {
  if (event.pointerId!==grip?.id) return;
  if (event.button!==0) return end(true);
  drag(event);
  const tap = !grip.moved;
  end(false);
  if (tap) cycle();
};
lens.onlostpointercapture = lens.onpointercancel = event => {
  if (event.pointerId===grip?.id) end(true);
};
function cycle() {
  choose(buttons[(buttons.findIndex(b=>b.dataset.shape===shape)+1)%buttons.length].dataset.shape);
}
lens.onclick = event => { if (!grip && !event.detail) cycle(); };
window.addEventListener("pointerdown",()=>end(true),{capture:true});
window.addEventListener("focusin",event=>{ if (event.target!==lens) end(true); });
lens.onblur = () => end(true);
window.addEventListener("keydown",event=>{
  if (event.key==="Escape") end(true);
  if (event.target!==lens) return;
  const direction = {ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[event.key];
  if (!direction) return;
  event.preventDefault();
  end(true);
  const step = event.shiftKey ? 1 : 12;
  move(x+direction[0]*step,y+direction[1]*step);
});
window.addEventListener("blur",()=>end(true));
window.addEventListener("resize",()=>{
  const at = grip ?? {x,y};
  end(true);
  move(at.x*innerWidth/Math.max(width,1),at.y*innerHeight/Math.max(height,1));
  width = innerWidth;
  height = innerHeight;
  retarget();
});
reduced.addEventListener("change",retarget);
