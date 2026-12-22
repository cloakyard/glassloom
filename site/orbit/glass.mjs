import {bindContact} from "./glassloom/contact.mjs";
import {createLift,createSpring} from "./glassloom/spring.mjs";
import {editorLayer,mountSurface} from "./glassloom/surface.mjs";
import {GlassProfiles} from "./glassloom/profiles.mjs";

const get = id => document.getElementById(id);
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const contrast = matchMedia("(prefers-contrast: more)");
const spring = createSpring({duration:380,bounce:.24});

// Dimensions in CSS pixels. A finger obscures much more of the timeline
// than a pointer. Neither press size changes the range's usable travel.
const lenses = {
  thumb:{width:24,height:16},
  touch:{width:56,height:32,stretch:4,zoom:1.32},
  pointer:{width:28,height:22,stretch:3,zoom:1.18},
  tabs:{zoom:1.14,settleWidth:.16},
};
// The parent already diffuses the photograph. The lens must keep the
// lettering and the endpoint of the track sharp as it moves over them.
const reading = new GlassProfiles();
reading.set("frost.active.clear",0);

export function thumbMotion(invalidate) {
  const el = get("thumb"), rail = get("rail");
  const {width,height} = lenses.thumb;
  rail.style.setProperty("--thumb-width",width+"px");
  rail.style.setProperty("--thumb-height",height+"px");
  const spring = createLift(createSpring({duration:235,bounce:.24}));
  let size = lenses.pointer, frame = 0, held = false;
  let at = 0, last = 0, speed = 0, span = 0;
  function schedule() {
    if (!frame) frame = requestAnimationFrame(draw);
  }
  function draw(now) {
    frame = 0;
    const {lift,moving} = reduced.matches ? {lift:Number(held)} : spring.sample(now);
    // Position stays locked to the pointer. Only the silhouette carries
    // momentum, relaxing when the finger stops, even before it lifts.
    const velocity = reduced.matches ? 0 : Math.min(1,Math.abs(speed)/520)*Math.exp(-Math.max(0,now-last)/65);
    const stretch = velocity>.01 ? size.stretch*velocity : 0;
    if (lift) {
      el.dataset.lift = String(Math.min(1,lift));
      const w = width+(size.width-width+stretch)*lift;
      const h = height+(size.height-height-.4*stretch)*lift;
      el.style.transform = "scale("+w/width+","+h/height+")";
    } else {
      delete el.dataset.lift;
      el.style.transform = "";
    }
    // Give the surface a frame for this sample before scheduling the next.
    invalidate();
    if (moving || stretch) schedule();
  }
  function reset() {
    cancelAnimationFrame(frame);
    spring.reset();
    speed = 0;
    if (held) spring.press(performance.now());
    draw(performance.now());
  }
  reduced.addEventListener("change",reset);
  return {
    inset:width/2,
    press(type) {
      held = true;
      speed = 0;
      last = 0;
      span = rail.getBoundingClientRect().width;
      size = type === "touch" ? lenses.touch : lenses.pointer;
      el.dataset.contact = type;
      spring.press(performance.now());
      schedule();
    },
    move(fraction) {
      if (!held || reduced.matches) return;
      const now = performance.now(), dt = now-last;
      if (last && dt>0) {
        const v = Math.max(-1200,Math.min(1200,(fraction-at)*span*1000/dt));
        speed += (v-speed)*-Math.expm1(-dt/40);
        schedule();
      }
      last = now;
      at = fraction;
    },
    release() {
      held = false;
      spring.release(performance.now());
      schedule();
    },
    cancel() { held = false; reset(); },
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

// Small keyed textures let the lens see the same artwork that the user
// sees. Never capture a page, upload a whole player per move or read pixels.
function artwork() {
  const foreground = document.createElement("canvas");
  const ctx = foreground.getContext("2d");
  let previous, revision = 0;
  return ({width,height},scale,key,paint) => {
    const w = Math.max(1,Math.round(width*scale)), h = Math.max(1,Math.round(height*scale));
    if (previous!==key || foreground.width!==w || foreground.height!==h) {
      previous = key;
      if (foreground.width!==w) foreground.width = w;
      if (foreground.height!==h) foreground.height = h;
      ctx.save();
      ctx.setTransform(w/width,0,0,h/height,0,0);
      ctx.clearRect(0,0,width,height);
      paint(ctx,width,height);
      ctx.restore();
      revision++;
    }
    return {foreground,foregroundKey:revision};
  };
}

function capsule(ctx,w,h) {
  ctx.beginPath();
  ctx.roundRect(0,0,w,h,h/2);
}

function scrubLayers() {
  const rail = get("rail"), thumb = get("thumb"), seek = get("seek");
  const ink = artwork(), gleam = artwork();
  const enabled = () => thumb.hasAttribute("data-lift");
  return [
    {...editorLayer(rail,(box,scale) => {
      const fraction = seek.valueAsNumber/Number(seek.max);
      const style = getComputedStyle(rail);
      const filled = style.color, unfilled = style.getPropertyValue("--track").trim();
      return {foregroundOnly:true,...ink(box,scale,filled+unfilled+fraction,(ctx,w,h) => {
        capsule(ctx,w,h);
        ctx.clip();
        ctx.fillStyle = unfilled;
        ctx.fillRect(0,0,w,h);
        ctx.fillStyle = filled;
        if (fraction>0) {
          capsule(ctx,w*fraction,h);
          ctx.fill();
        }
      })};
    }),enabled},
    {...editorLayer(thumb,(box,scale) => {
      const lift = Number(thumb.dataset.lift);
      // A lifted thumb stays clear even when its enclosing player is frosted.
      const {zoom} = thumb.dataset.contact === "touch" ? lenses.touch : lenses.pointer;
      const dark = document.documentElement.dataset.theme==="dark";
      return {role:"slider",strength:0,profiles:reading,lift,magnification:1+(zoom-1)*lift,
        ...gleam(box,scale,dark ? lift : -lift,(ctx,w,h) => {
        capsule(ctx,w,h);
        ctx.clip();
        const shine = ctx.createLinearGradient(0,0,0,h);
        shine.addColorStop(0,"#ffffffac");
        shine.addColorStop(.18,"#ffffff27");
        shine.addColorStop(.55,"#ffffff09");
        shine.addColorStop(.9,"#ffffff24");
        shine.addColorStop(1,"#ffffffad");
        ctx.fillStyle = shine;
        ctx.fill();
        ctx.fillStyle = dark ? "white" : "#19191d";
        ctx.globalAlpha = 1-lift;
        ctx.fill();
      })};
    }),enabled},
  ];
}

// The shader draws the player first. Cut the same rounded openings in
// the DOM paint above it so the CSS rim, tint and shadow cannot cross
// a foreground control. Only the underlying glass feeds those lenses.
function maskPanel(panel,controls) {
  let previous = "";
  return box => {
    let holes = "";
    for (const control of controls) {
      const {x,y,width,height} = control.getBoundingClientRect();
      const left = x-box.x, top = y-box.y, r = height/2;
      if (!height || top>box.height+90 || top+height < -90 ||
        left>box.width+90 || left+width < -90) continue;
      const flat = Math.max(0,width-height);
      holes += "M"+(left+r)+" "+top+"h"+flat+"a"+r+" "+r+" 0 0 1 0 "+height+
        "h"+(-flat)+"a"+r+" "+r+" 0 0 1 0 "+(-height)+"Z";
    }
    const clip = holes ? 'path(evenodd,"M-128 -128H'+(box.width+128)+'V'+(box.height+128)+'H-128Z'+holes+'")' : "";
    if (previous!==clip) panel.style.clipPath = previous = clip;
  };
}

function dockLayers(bar,dock,finish) {
  const {indicator} = dock;
  const ink = artwork();
  const tabs = [...bar.querySelectorAll("[role=tab]")].map(tab => ({
    tab, glyph:new Path2D(tab.querySelector("path").getAttribute("d")),
  }));
  const face = indicator.firstElementChild;
  let activeBox, barLeft;
  const travelling = () => !reduced.matches && (!!face.style.transform || indicator.getAnimations().length>0);
  const layer = editorLayer(bar,(box,scale) => {
    barLeft = box.x;
    const active = bar.querySelector("[data-gl-highlight]") ?? bar.querySelector('[aria-selected=true]');
    const font = getComputedStyle(active);
    const style = getComputedStyle(bar);
    const color = style.color, accent = style.getPropertyValue("--accent").trim();
    const wash = style.getPropertyValue("--wash").trim();
    const lifted = travelling();
    const key = [active.id,lifted,color,wash,accent,font.fontSize,font.fontFamily].join("/");
    return {...finish(),...ink(box,scale,key,(ctx,w,h) => {
      capsule(ctx,w,h);
      ctx.fillStyle = wash;
      ctx.fill();
      for (const {tab,glyph} of tabs) {
        const b = tab.getBoundingClientRect(), selected = tab===active;
        if (selected) activeBox = {center:b.x-box.x+b.width/2,width:b.width};
        const x = b.x-box.x, y = b.y-box.y;
        ctx.save();
        ctx.translate(x,y);
        if (selected && !lifted) {
          capsule(ctx,b.width,b.height);
          ctx.fillStyle = document.documentElement.dataset.theme==="dark" ? "#ffffff29" : "#ffffffa8";
          ctx.fill();
        }
        const graphic = tab.querySelector("svg").getBoundingClientRect();
        const label = tab.querySelector("span").getBoundingClientRect();
        ctx.fillStyle = ctx.strokeStyle = selected ? accent : color;
        ctx.font = font.fontWeight+" "+font.fontSize+" "+font.fontFamily;
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(tab.textContent.trim(),b.width/2,label.y-b.y+label.height/2);
        ctx.translate(graphic.x-b.x,graphic.y-b.y);
        ctx.scale(graphic.width/24,graphic.height/24);
        ctx.lineCap = ctx.lineJoin = "round";
        ctx.lineWidth = selected ? 2.2 : 1.9;
        ctx.stroke(glyph);
        if (selected && tab.id==="saved") ctx.fill(glyph);
        ctx.restore();
      }
    })};
  });
  // The symbols stay in their cached texture while the lens moves over it.
  const smooth = t => t*t*(3-2*t);
  return [layer,{...editorLayer(indicator,box=>{
    // At the midpoint the bevel crosses two different labels. Ease the
    // zoom down there instead of pulling half of each word toward the rim.
    const center = box.x+box.width/2-barLeft;
    const distance = Math.abs(center-activeBox.center)/activeBox.width;
    const focus = 1-smooth(Math.min(1,2*distance));
    // A tap can end while the lens is still over the previous tab.
    // Let travel carry the optical lift until the final approach. The
    // same curve runs backwards if the user catches a returning lens.
    const approach = smooth(Math.min(1,distance/lenses.tabs.settleWidth));
    const lift = focus*Math.max(dock.lift,approach);
    return {role:"switch",strength:0,profiles:reading,lift:.06+.19*lift,
      magnification:1+(lenses.tabs.zoom-1)*lift};
  }),enabled:travelling}];
}

export function mountGlass(dock,scene) {
  const root = document.documentElement;
  const settings = get("settings"), bar = get("dock"), panel = get("player");
  const mask = maskPanel(panel,[bar,get("theme"),get("finish")]);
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
      editorLayer(panel,box=>{
        mask(box);
        return {strength,continuous:true};
      }),
      ...scrubLayers(),
      editorLayer(get("finish"),finish), editorLayer(get("theme"),finish),
      ...dockLayers(bar,dock,()=>({strength:Math.max(.42,strength)})),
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
  function anchorMenu() {
    const button = get("finish").getBoundingClientRect();
    settings.style.setProperty("--menu-top",button.bottom+8+"px");
    settings.style.setProperty("--anchor",button.width/2+get("theme").offsetWidth+10+"px");
  }
  settings.addEventListener("beforetoggle",event => {
    if (event.newState==="open") anchorMenu();
  });
  settings.addEventListener("toggle",() => {
    if (!settings.matches(":popover-open")) get("graphics").open = false;
  });
  window.addEventListener("resize",()=>{
    if (settings.matches(":popover-open")) anchorMenu();
  });
  settings.addEventListener("click",event=>{
    if (event.target.matches("input") && event.detail) settings.hidePopover();
  });
  settings.addEventListener("keydown",event=>{
    if (event.key==="Enter" && event.target.matches("input")) settings.hidePopover();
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
