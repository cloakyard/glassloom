import {artwork,tabDockLayers} from "./glassloom/dock-lens.mjs";
import {bindContact} from "./glassloom/contact.mjs";
import {menuCurves,menuTiming} from "./glassloom/menu-motion.mjs";
import {GlassProfiles} from "./glassloom/profiles.mjs";
import {createSpring} from "./glassloom/spring.mjs";
import {editorLayer,mountSurface} from "./glassloom/surface.mjs";

const get = id => document.getElementById(id);
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
const contrast = matchMedia("(prefers-contrast: more)");
const touchMenu = matchMedia("(any-pointer:coarse) and (min-height:480px)");
const spring = createSpring({duration:380,bounce:.24});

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

export function mountGlass(dock,scene,slider) {
  const root = document.documentElement;
  const settings = get("settings"), bar = get("dock"), panel = get("player");
  root.dataset.finish = settings.querySelector("input[name=finish]:checked").value;
  const mask = maskPanel(panel,[bar,get("theme-face"),get("finish")]);
  const tint = artwork(), thumb = get("thumb");
  const glyphs = new Map([...bar.querySelectorAll("[role=tab]")].map(tab=>
    [tab,new Path2D(tab.querySelector("path").getAttribute("d"))]));
  const photo = new Image();
  let strength = .5, solid = false, loaded = false, covered = false;
  // The handheld stripe chart measures standalone capsules. Keep its
  // light-mode calibration off the album panel and magnifying lenses.
  const coarse = matchMedia("(any-pointer:coarse)");
  const clear = GlassProfiles.parse(orbitFiles.clear);
  const regular = GlassProfiles.parse(orbitFiles.regular);
  const capsule = value => ({strength:value,
    profiles:coarse.matches ? (value===0 ? clear : value===.5 ? regular : undefined) : undefined});
  const finish = (box, _scale, dark) => {
    const layer = capsule(strength);
    if (layer.profiles === clear && !dark) {
      // The chart's longest Clear ray spans one cap diameter. A compact
      // toolbar button must not sample across the opposite edge.
      const p = clear.forAppearance(false);
      layer.bend = Math.min(box.width,box.height,p["surface.refraction"]*p["refraction.scale"]);
    }
    return layer;
  };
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
        const player = {strength,continuous:true};
        if (!thumb.hasAttribute("data-lift")) return player;
        // While scrubbing, put the wash below the track and its lens.
        // A flat tint needs only one texel per CSS pixel. Reuse it for
        // the entire drag, independently of the playhead and backdrop.
        const style = getComputedStyle(panel);
        const wash = style.getPropertyValue("--wash").trim();
        const radius = parseFloat(style.borderTopLeftRadius);
        return {...player,...tint(box,1,wash+"/"+radius,(ctx,w,h)=>{
          ctx.beginPath();
          ctx.roundRect(0,0,w,h,radius);
          ctx.fillStyle = wash;
          ctx.fill();
        })};
      }),
      ...slider.layers,
      {...editorLayer(get("finish"),finish),enabled:()=>!covered},
      {...editorLayer(get("theme-face"),finish),enabled:()=>!covered},
      ...tabDockLayers(dock,{
        finish:()=>capsule(Math.max(.42,strength)),
        paintIcon(ctx,tab,selected) {
          ctx.lineWidth = selected ? 2.2 : 1.9;
          ctx.stroke(glyphs.get(tab));
          if (selected && tab.id==="saved") ctx.fill(glyphs.get(tab));
        },
      }),
    ],
    onState({backend,mode,detail,canRetry}) {
      const text = backend || (mode.startsWith("Checking") ? "Checking…" : "Solid");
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
  // The button and the menu share a single material on touch. A popover
  // stops matching :popover-open before its closing transition finishes.
  // Change the shader stack only at the two display boundaries.
  function syncCover() {
    const visible = touchMenu.matches && settings.getClientRects().length>0;
    if (visible===covered) return;
    covered = visible;
    surface.invalidate();
  }
  new ResizeObserver(syncCover).observe(settings);
  touchMenu.addEventListener("change",syncCover);
  coarse.addEventListener("change",surface.invalidate);
  mountFinishMenu(settings);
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

// Preserve popovertarget for the keyboard and mouse. A hold or downward
// pull can continue into a choice without lifting and tapping again.
function mountFinishMenu(menu) {
  const button = get("finish"), header = button.parentElement;
  const choices = get("choices"), graphics = get("graphics");
  const group = menu.querySelector("fieldset");
  const labels = [...menu.querySelectorAll("label")];
  const open = () => menu.matches(":popover-open");
  const timing = menuTiming();
  const easing = CSS.supports("transition-timing-function",timing.easing) ? timing.easing : "ease-out";
  menu.style.setProperty("--span",timing.duration+"ms");
  menu.style.setProperty("--curve",easing);
  for (const [name,curve] of Object.entries(menuCurves())) {
    menu.style.setProperty("--"+name,CSS.supports("transition-timing-function",curve) ? curve : easing);
  }

  function anchor() {
    const box = button.getBoundingClientRect();
    // A touch menu takes over the button. On the Mac and in short
    // landscape windows the button stays available above the menu.
    // The round opener nests inside the final corner on touch.
    const overlap = touchMenu.matches ? 3 : 0;
    const top = touchMenu.matches ? box.top-overlap : box.bottom+7;
    const end = header.getBoundingClientRect().right+overlap;
    const room = end-header.querySelector("h1").getBoundingClientRect().right-16;
    menu.style.setProperty("--menu-width",(touchMenu.matches ? Math.max(180,Math.min(224,room)) : 224)+"px");
    menu.style.setProperty("--menu-top",top+"px");
    menu.style.setProperty("--menu-end",document.documentElement.clientWidth-end+"px");
    menu.style.setProperty("--from-top",box.top-top+"px");
    menu.style.setProperty("--from-bottom",box.bottom-top+"px");
    menu.style.setProperty("--from-right",end-box.right+"px");
    menu.style.setProperty("--from-left",end-box.left+"px");
  }
  touchMenu.addEventListener("change",()=>{ if (open()) anchor(); });
  const resize = new ResizeObserver(()=>{
    anchor();
    // Prefer native scrolling when there isn't room for the full list.
    group.toggleAttribute("data-slide",choices.scrollHeight<=choices.clientHeight);
  });
  menu.addEventListener("beforetoggle",event=>{
    choices.inert = event.newState==="closed";
    if (event.newState==="open") {
      if (!menu.getClientRects().length) {
        graphics.open = false;
        choices.scrollTop = 0;
      }
      anchor();
      resize.observe(header);
      resize.observe(button);
      resize.observe(choices);
      resize.observe(graphics);
      resize.observe(group);
    } else {
      openingContact = false;
      relax();
      resize.disconnect();
      anchor();
    }
  });
  button.addEventListener("keydown",event=>{
    if (event.key!=="ArrowDown" && event.key!=="ArrowUp" || event.isComposing) return;
    event.preventDefault();
    if (!open()) menu.showPopover({source:button});
    menu.querySelector("input:checked").focus({preventScroll:true});
  });
  menu.addEventListener("keydown",event=>{
    if (event.key==="Enter" && event.target.matches("input") && !event.isComposing) {
      event.preventDefault();
      menu.hidePopover();
      button.focus({preventScroll:true});
    }
  });
  menu.addEventListener("click",event=>{
    if (event.target.matches("input") && event.detail) menu.hidePopover();
  });

  // With Reduce Motion, WebKit can send the opener's compatibility
  // click to a newly exposed row at the same coordinates. A fresh
  // pointerdown inside the menu always belongs to the next action.
  let openingContact = false;
  function openFromContact() {
    openingContact = true;
    menu.showPopover({source:button});
  }
  menu.addEventListener("pointerdown",()=>{ openingContact = false; },true);
  menu.addEventListener("click",event=>{
    if (openingContact && event.detail && contains(button,event)) {
      event.preventDefault();
      event.stopImmediatePropagation();
    }
    openingContact = false;
  },true);

  let tracking = false, active, timer;
  // Give the entire sheet a little travel under a finger. The layout
  // stays fixed and the browser reports the displaced row boxes for hits.
  function pull(dx,dy) {
    menu.toggleAttribute("data-pulling",true);
    menu.style.translate = 8*Math.tanh(dx/180)+"px "+14*Math.tanh(dy/210)+"px";
  }
  function relax() {
    menu.removeAttribute("data-pulling");
    menu.style.translate = "";
    highlight();
  }
  function highlight(next) {
    if (active===next) return;
    active?.removeAttribute("data-tracking");
    active = next;
    active?.setAttribute("data-tracking","");
  }
  function show() {
    clearTimeout(timer);
    if (tracking || open()) return;
    tracking = true;
    openFromContact();
  }
  function contains(element,{clientX:x,clientY:y}) {
    const box = element.getBoundingClientRect();
    return x>=box.left && x<box.right && y>=box.top && y<box.bottom;
  }
  const slide = {
    signal:new AbortController().signal,
    begin(event,signal) {
      if (event.currentTarget===group)
        return open() && event.target.matches("input") && group.hasAttribute("data-slide");
      if (open()) return false;
      timer = setTimeout(show,260);
      signal.addEventListener("abort",()=>clearTimeout(timer),{once:true});
    },
    move({dx,dy,axis},event) {
      if (!tracking && axis) {
        clearTimeout(timer);
        if (open()) tracking = true;
        else if (axis==="y" && dy>=6) show();
      }
      if (!tracking || !open() || !axis) return;
      if (event.pointerType==="touch" && !reduced.matches && group.hasAttribute("data-slide"))
        pull(dx,dy);
      // Pointer capture keeps events on the trigger. Hit-test the rows
      // themselves, independent of the growing glass boundary.
      highlight(contains(choices,event) ? labels.find(label=>contains(label,event)) : undefined);
    },
    end(_,event) {
      if (!tracking) return;
      tracking = false;
      const chosen = active?.control;
      relax();
      if (open()) {
        if (chosen) chosen.click();
        if (chosen || !contains(button,event)) menu.hidePopover();
      }
      return false;
    },
    cancel() {
      relax();
      if (tracking && open()) menu.hidePopover();
      tracking = false;
    },
  };
  bindContact(button,{...slide,end(state,event) {
    if (tracking) return slide.end(state,event);
    // A tap just after a drag can arrive without a compatibility click.
    // Own the release and consume any delayed click from the same finger.
    if (!state.axis && (event.pointerType==="touch" || event.pointerType==="pen")) {
      if (!open() && contains(button,event)) openFromContact();
      return false;
    }
  }});
  // Normal taps still belong to the native radio, including its focus
  // behavior. Only a drag consumes the browser's subsequent click.
  bindContact(group,{...slide,capture:false});
}
