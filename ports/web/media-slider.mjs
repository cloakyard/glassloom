import {mountTouchSlider} from "./slider.mjs";
import {artwork,capsule,controlProfile} from "./dock-lens.mjs";
import {controlLift} from "./spring.mjs";
import {GlassProfiles} from "./profiles.mjs";
import {editorLayer} from "./surface.mjs";

// Hold the range's hit box and end stops still. Only the optical face
// stretches. A stationary contact sleeps until movement or release.
function thumbMotion({win,signal,rail,thumb:el,width,restHeight,touch,pointer,spring,instant,invalidate}) {
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  let height = restHeight;
  let size = pointer, frame = 0, held = false;
  let at = 0, last = 0, speed = 0, span = 0;
  function schedule() {
    if (!frame) frame = win.requestAnimationFrame(draw);
  }
  function draw(now) {
    frame = 0;
    const still = reduced.matches || instant;
    const {lift,moving} = still ? {lift:Number(held)} : spring.sample(now);
    // Position stays locked to the pointer. Only the silhouette carries
    // momentum, relaxing when the finger stops, even before it lifts.
    const velocity = still ? 0 : Math.min(1,Math.abs(speed)/520)*Math.exp(-Math.max(0,now-last)/65);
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
    win.cancelAnimationFrame(frame);
    spring.reset();
    speed = 0;
    if (held) spring.press(win.performance.now());
    draw(win.performance.now());
  }
  reduced.addEventListener("change",reset,{signal});
  return {
    press(type,started) {
      held = true;
      speed = 0;
      last = 0;
      span = rail.getBoundingClientRect().width-width;
      height = el.offsetHeight || restHeight;
      size = type === "touch" ? touch : pointer;
      el.dataset.contact = type;
      spring.press(started);
      schedule();
    },
    move(fraction) {
      if (!held || reduced.matches || instant || (last && fraction===at)) return;
      const now = win.performance.now(), dt = now-last;
      if (last && dt>0) {
        const v = Math.max(-1200,Math.min(1200,(fraction-at)*span*1000/dt));
        speed += (v-speed)*-Math.expm1(-dt/40);
        schedule();
      }
      last = now;
      at = fraction;
    },
    release(cancelled = false) {
      held = false;
      spring.release(win.performance.now(),cancelled);
      schedule();
    },
    reset() { held = false; reset(); },
    stop() { win.cancelAnimationFrame(frame); },
  };
}

// The same fractional position drives the CSS fallback and the ink seen
// through the shader. Rasterize the rail and highlight separately.
function layers({win,signal,rail,thumb,width,touch,pointer,fraction}) {
  const doc = rail.ownerDocument;
  const reading = new GlassProfiles();
  reading.set("frost.active.clear",0);
  const directProfile = controlProfile("slider",touch.profiles);
  const ink = artwork(doc), gleam = artwork(doc);
  const enabled = () => !signal.aborted && thumb.hasAttribute("data-lift");
  let expansion = 0;
  // Reserve the raised rail once. Change the coverage inside it, never
  // the DOM track, so the first live frame and the last share a center.
  const paintBounds = box => expansion ? {x:box.x,y:box.y-expansion/2,
    width:box.width,height:box.height+expansion} : box;
  return [
    {...editorLayer(rail,(box,scale) => {
      const amount = fraction();
      const lift = Number(thumb.dataset.lift);
      expansion = (thumb.dataset.contact==="touch" ? touch : pointer).trackExpansion;
      const thickness = box.height+expansion*lift;
      const style = win.getComputedStyle(rail);
      // A detached canvas has no access to the rail's color-scheme or
      // currentColor. Both paints must arrive as resolved colours.
      const filled = style.color, unfilled = style.borderTopColor;
      const rtl = style.direction==="rtl";
      return {foregroundOnly:true,...ink(paintBounds(box),scale,[filled,unfilled,amount,rtl,thickness].join("/"),(ctx,w,total) => {
        const h = thickness;
        ctx.translate(0,(total-h)/2);
        capsule(ctx,w,h);
        ctx.clip();
        ctx.fillStyle = unfilled;
        ctx.fillRect(0,0,w,h);
        ctx.fillStyle = filled;
        if (amount>0) {
          if (rtl) { ctx.translate(w,0); ctx.scale(-1,1); }
          const inset = Math.min(w,width)/2;
          capsule(ctx,inset+(w-2*inset)*amount,h);
          ctx.fill();
        }
      })};
    }),enabled,paintBounds},
    {...editorLayer(thumb,(box,scale) => {
      const lift = Number(thumb.dataset.lift);
      // A lifted thumb stays clear even when its enclosing player is frosted.
      const direct = thumb.dataset.contact === "touch";
      const {zoom,dispersion} = direct ? touch : pointer;
      const lens = {role:"slider",strength:0,profiles:direct ? directProfile : reading,lift,magnification:1+(zoom-1)*lift,
        controlBevel:direct ? "track" : undefined,
        lensOpacity:(direct ? 1 : .48)*lift*(2-lift),dispersion:dispersion*lift};
      // Only the resting cap needs foreground ink on touch. At full
      // pressure the shader owns the reflection, even during a stretch.
      if (direct && lift===1) return lens;
      const color = direct ? win.getComputedStyle(thumb).color : "white";
      return {...lens,...gleam(box,scale,[color,lift,direct].join("/"),(ctx,w,h) => {
        capsule(ctx,w,h);
        ctx.clip();
        if (direct) {
          ctx.fillStyle = color;
          ctx.globalAlpha = 1-lift;
          ctx.fill();
          return;
        }
        const shine = ctx.createLinearGradient(0,0,0,h);
        shine.addColorStop(0,"#ffffffac");
        shine.addColorStop(.18,"#ffffff27");
        shine.addColorStop(.55,"#ffffff09");
        shine.addColorStop(.9,"#ffffff24");
        shine.addColorStop(1,"#ffffffad");
        ctx.fillStyle = shine;
        // Keep the edge reflection faint. The track itself supplies the
        // bright highlight as it crosses the leading edge of the lens.
        ctx.globalAlpha = .23;
        ctx.fill();
        ctx.fillStyle = color;
        ctx.globalAlpha = 1-lift;
        ctx.fill();
      })};
    }),enabled},
  ];
}

// The field stays native for keyboard commands, forms and accessibility.
// Supply a dedicated horizontal wrapper so the track and input coincide.
export function mountMediaSlider(field,options = {}) {
  const host = field.parentElement, doc = field.ownerDocument, win = doc.defaultView;
  // The large SwiftUI slider retains its six-point rail during a drag.
  // Select resting geometry once so input mapping stays stable mid-scrub.
  const coarse = win.matchMedia("(any-pointer:coarse)").matches;
  const {width=coarse ? 37 : 24,height=coarse ? 24 : 16,gripRadius=Math.max(16,width/2),invalidate=()=>{},
    onBegin,onEnd,onCancel} = options;
  const touch = {width:56,height:36,stretch:4,zoom:1.08,dispersion:.2,trackExpansion:0,...options.touch};
  const pointer = {width:coarse ? 44 : 30,height:coarse ? 28 : 24,stretch:3,zoom:1.18,dispersion:.1,trackExpansion:0,...options.pointer};
  const timing = {duration:235,bounce:.24,...options.spring};
  const spring = controlLift(timing);
  if (!host || host.classList.contains("gl-media-slider") || field.tagName!=="INPUT" ||
      field.type!=="range" || win.getComputedStyle(field).writingMode!=="horizontal-tb")
    throw new TypeError("Expected a horizontal range in its own container");
  if (![width,height,touch.width,touch.height,pointer.width,pointer.height].every(n=>Number.isFinite(n)&&n>0) ||
      ![gripRadius,touch.stretch,pointer.stretch,touch.trackExpansion,pointer.trackExpansion].every(n=>Number.isFinite(n)&&n>=0) ||
      ![touch.zoom,pointer.zoom].every(n=>Number.isFinite(n)&&n>=1) ||
      ![touch.dispersion,pointer.dispersion].every(n=>Number.isFinite(n)&&n>=0&&n<=1))
    throw new RangeError("Invalid media slider geometry");
  const events = new AbortController(), {signal} = events;
  const rail = doc.createElement("span"), thumb = doc.createElement("span");
  rail.className = "gl-media-rail";
  rail.setAttribute("aria-hidden","true");
  thumb.className = "gl-media-thumb";
  rail.style.setProperty("--thumb-width",width+"px");
  rail.style.setProperty("--thumb-height",height+"px");
  rail.append(thumb);
  field.before(rail);
  host.classList.add("gl-media-slider");
  function fraction() {
    const low = Number(field.min), high = field.max==="" ? 100 : Number(field.max);
    return high>low ? Math.max(0,Math.min(1,(field.valueAsNumber-low)/(high-low))) : 0;
  }
  const config = {win,signal,rail,thumb,width,restHeight:height,touch,pointer,spring,
    instant:timing.duration===0,invalidate,fraction};
  const motion = thumbMotion(config);
  function refresh() {
    if (signal.aborted) return;
    const f = fraction();
    rail.style.setProperty("--progress","calc("+100*f+"% + "+(1-2*f)*width/2+"px)");
    motion.move(f);
    if (thumb.hasAttribute("data-lift")) invalidate();
  }
  let started;
  field.addEventListener("pointerdown",event=>{
    if (event.isPrimary && event.button===0) started = win.performance.now();
  },{signal});
  const slider = mountTouchSlider(field,{
    inset:width/2,gripRadius,mouse:true,previewOnPress:true,
    onBegin(type) {
      motion.press(type,started);
      onBegin?.(type);
    },
    onEnd() { motion.release(); onEnd?.(); },
    onCancel() {
      motion.reset();
      onCancel?.();
      refresh();
    },
  });
  // Seed velocity after a bare-track preview, or immediately on a grip.
  field.addEventListener("pointerdown",event=>{
    if (event.isPrimary && event.button===0) motion.move(fraction());
  },{signal});
  field.addEventListener("input",refresh,{signal});
  field.getRootNode().addEventListener("reset",e=>{
    if (e.target===field.form) win.queueMicrotask(()=>{
      if (signal.aborted || e.defaultPrevented) return;
      motion.reset();
      refresh();
    });
  },{signal,capture:true});
  refresh();
  return {rail,thumb,layers:layers(config),refresh,
    setValue(value) { slider.setValue(value); refresh(); },
    cancel() {
      if (signal.aborted) return;
      slider.cancel();
      motion.reset();
    },
    destroy() {
      if (signal.aborted) return;
      events.abort();
      slider.destroy();
      motion.stop();
      rail.remove();
      host.classList.remove("gl-media-slider");
    },
  };
}
