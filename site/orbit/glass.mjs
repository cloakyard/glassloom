import {bindContact} from "./glassloom/contact.mjs";
import {createSpring} from "./glassloom/spring.mjs";
import {editorLayer,mountSurface} from "./glassloom/surface.mjs";

const get = id => document.getElementById(id);
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const contrast = matchMedia("(prefers-contrast: more)");
const spring = createSpring({duration:380,bounce:.24});

// An ordinary playback tick only moves the solid DOM dot. During a scrub,
// the shared slider shader sees the actual stretched, lifted bounds.
export function thumbMotion(invalidate) {
  const el = get("thumb");
  const response = createSpring({duration:225,bounce:.19});
  let from = 0, to = 0, speed = 0, start = 0, frame = 0;
  const sample = now => response.sample(from,to,speed,Math.max(0,now-start));
  function draw(now) {
    const p = sample(now);
    const moving = !reduced.matches && now-start < 500 &&
      (Math.abs(p.value-to)>.001 || Math.abs(p.velocity)>.05);
    const lift = moving ? p.value : to;
    frame = moving ? requestAnimationFrame(draw) : 0;
    if (!moving) { from = to; speed = 0; }
    el.toggleAttribute("data-lift",lift>0);
    el.style.transform = lift ? "scale("+(1+13*lift/14)+","+(1+8*lift/14)+")" : "";
    invalidate();
  }
  return next => {
    if (next === to) return;
    const now = performance.now(), state = sample(now);
    from = state.value;
    speed = state.velocity;
    to = next;
    start = now;
    cancelAnimationFrame(frame);
    draw(now);
  };
}

// A catch can start in the elastic margin. Resist continued outward
// movement from that exact point without compressing its offset twice.
function travel(start,delta,limit) {
  const value = start+delta, direction = Math.sign(value);
  const edge = Math.max(limit,direction*start);
  if (Math.abs(value)<=edge) return value;
  const slack = Math.max(0,26-(edge-limit));
  return direction*(edge+slack*Math.tanh((Math.abs(value)-edge)/78));
}

// Direct travel, bounded at the edge. Only the return needs a running clock.
// A second press takes over the position from the last displayed frame.
export function mountSleeve(invalidate) {
  const panel = get("player"), handle = get("sleeve");
  let x = 0, y = 0, grip, frame = 0;
  const events = new AbortController();
  const draw = (left,top) => {
    if (x === left && y === top) return;
    x = left;
    y = top;
    panel.style.transform = x || y ? "translate("+x+"px,"+y+"px)" : "";
    invalidate();
  };
  const stop = () => { cancelAnimationFrame(frame); frame = 0; };
  const reset = () => { stop(); grip = null; draw(0,0); };
  function release() {
    if (!grip || reduced.matches || (!x && !y)) return reset();
    const fromX = x, fromY = y, start = performance.now();
    const {vx,vy} = grip;
    grip = null;
    function tick(now) {
      const elapsed = Math.max(0,now-start);
      const dx = spring.sample(fromX,0,vx,elapsed), dy = spring.sample(fromY,0,vy,elapsed);
      if (elapsed > 800 || (Math.hypot(dx.value,dy.value)<.05 && Math.hypot(dx.velocity,dy.velocity)<1)) {
        reset();
        return;
      }
      draw(dx.value,dy.value);
      frame = requestAnimationFrame(tick);
    }
    frame = requestAnimationFrame(tick);
  }
  const cancel = bindContact(handle,{
    signal:events.signal,
    begin(event) {
      stop();
      const stage = get("stage").getBoundingClientRect(), bounds = panel.getBoundingClientRect();
      grip = {x,y,vx:0,vy:0,time:event.timeStamp,
        maxX:Math.max(0,(stage.width-bounds.width)/2),maxY:Math.max(0,(stage.height-bounds.height)/2)};
    },
    move({dx,dy},event) {
      if (!grip || reduced.matches) return;
      const left = travel(grip.x,dx,grip.maxX), top = travel(grip.y,dy,grip.maxY);
      const dt = event.timeStamp-grip.time;
      if (dt>0) {
        const rate = (to,from,last) => {
          const speed = Math.min(850,Math.max(-850,(to-from)*1000/dt));
          return last+(speed-last)*-Math.expm1(-dt/40);
        };
        grip.vx = rate(left,x,grip.vx);
        grip.vy = rate(top,y,grip.vy);
        grip.time = event.timeStamp;
      }
      draw(left,top);
    },
    end() { release(); return false; },
    cancel() { if (grip) grip.vx = grip.vy = 0; release(); },
  });
  const interrupt = () => { cancel(); reset(); };
  window.addEventListener("resize",interrupt);
  window.addEventListener("pagehide",interrupt);
  reduced.addEventListener("change",interrupt);
  return interrupt;
}

export function mountGlass(dock,scene) {
  const root = document.documentElement;
  const settings = get("settings"), bar = get("dock"), panel = get("player");
  const photo = new Image();
  let strength = .5, solid = false, loaded = false;
  const finish = () => ({strength});
  const stops = Array.from({length:50},(_,i) => spring.sample(0,1,0,i*13).value.toFixed(4));
  root.style.setProperty("--response","linear("+stops.join(",")+")");

  function paintBackdrop(canvas) {
    const ctx = canvas.getContext("2d"), {width:w,height:h} = canvas;
    ctx.fillStyle = "#342027";
    ctx.fillRect(0,0,w,h);
    if (!loaded) return;
    const tile = scene(), size = photo.width/2;
    // Keep the neighboring tile out of the linear filter at screen edges.
    const scale = Math.max(w,h)/(size-4), sw = w/scale, sh = h/scale;
    ctx.drawImage(photo,size*(tile%2)+(size-sw)/2,size*Math.floor(tile/2)+(size-sh)/2,sw,sh,0,0,w,h);
    // A scrim for the white wordmark. The very same pixels feed the lenses.
    const fade = ctx.createLinearGradient(0,0,0,h);
    fade.addColorStop(0,"#100e23a8");
    fade.addColorStop(.3,"#11081818");
    fade.addColorStop(1,"#04071570");
    ctx.fillStyle = fade;
    ctx.fillRect(0,0,w,h);
  }
  const surface = mountSurface({
    art:get("art"),canvas:get("glass"),shader:async()=>orbitFiles.shader,
    overlay:true,preferStandalone:true,maxBackdropPixels:2500000,
    paintBackdrop,backdropKey:()=>loaded ? scene() : -1,
    appearance:()=>root.dataset.theme,opaque:()=>solid || contrast.matches,
    layers:[
      editorLayer(get("finish"),finish), editorLayer(get("theme"),finish),
      editorLayer(panel,()=>({strength,continuous:true})),
      {...editorLayer(get("thumb"),()=>({role:"slider",strength,lift:1})),
        enabled:()=>get("thumb").hasAttribute("data-lift")},
      editorLayer(bar,finish),
      editorLayer(dock.indicator,()=>({strength:bar.hasAttribute("data-gl-pressed") ? .55 : .22})),
    ],
    onState({backend,mode,detail,canRetry}) {
      const text = backend ? "Glassloom · "+backend : mode === "Opaque" ? "Solid controls" :
        mode.startsWith("Checking") ? mode : "Solid controls · graphics unavailable";
      if (get("renderer").textContent !== text) get("renderer").textContent = text;
      const note = detail || (mode === "Opaque" && !solid ? "Accessibility settings are active." : "");
      if (get("detail").textContent !== note) {
        get("detail").textContent = note;
        get("detail").hidden = !note;
      }
      if (get("retry").hidden === canRetry) get("retry").hidden = !canRetry;
      const name = !backend && !mode.startsWith("Checking") ? "Solid" :
        settings.querySelector("input:checked").value;
      if (get("finishName").textContent !== name) get("finishName").textContent = name;
    },
  });
  photo.onload = () => { loaded = true; surface.invalidate(); };
  photo.src = orbitFiles.media.woodland;
  get("retry").onclick = () => surface.retry();
  settings.onchange = event => {
    const name = event.target.value;
    solid = name === "Solid";
    if (!solid) strength = {Clear:0,Regular:.5,Frosted:1}[name];
    root.dataset.finish = name;
    surface.invalidate();
  };
  return surface;
}
