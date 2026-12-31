import {mountTouchSlider} from "./slider.mjs";
import {controlFocus,watchFormReset,afterFormReset,paintThumbLift} from "./contact.mjs";
import {artwork,capsule,controlProfile} from "./dock-lens.mjs";
import {controlLift,createSpring,dragSpeed,motionClock} from "./spring.mjs";
import {GlassProfiles} from "./profiles.mjs";
import {editorLayer,usesArtwork} from "./surface.mjs";

// Keep the range's hit box and end stops still. The rail and thumb can
// stretch together, then sleep during a stationary hold.
function thumbMotion({win,signal,rail,thumb:el,width,restHeight,touch,pointer,spring,rebound,velocityWindow,duration,instant,invalidate}) {
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  const native = win.matchMedia("(forced-colors: active), (prefers-contrast: more)");
  const clock = motionClock(win);
  // A hybrid input can catch the same physical cap with a different
  // raised size. Keep a single pressure spring and transfer the contact
  // shape separately. Only allocate the blend on an actual handoff.
  let weight = 0, blend, transfer;
  let size = pointer, frame = 0, held = false;
  function handoff(now) {
    if (!blend) return 0;
    const {from,to,speed,start} = blend;
    const p = transfer.sample(from,to,speed,now-start);
    if (Math.abs(p.value-to)<.00001 && Math.abs(p.velocity)<.001) {
      weight = to;
      blend = undefined;
      return 0;
    }
    weight = Math.min(1,Math.max(0,p.value));
    return p.velocity;
  }
  function dimension(key) {
    return blend ? pointer[key]*(1-weight)+touch[key]*weight : size[key];
  }
  let height = restHeight;
  let at = 0, sampledAt, last = 0, speed = 0, span = 0;
  let pull = 0, offset = 0, compression = 0, returning;
  const residualSpeed = now => Math.max(-520,Math.min(520,speed))*Math.exp(-Math.max(0,now-last)/65);
  function schedule(prime = true) {
    if (frame || signal.aborted) return;
    frame = clock.request(draw);
    if (prime && !reduced.matches && !native.matches) invalidate();
  }
  function draw(now) {
    frame = 0;
    now = clock.frame(now);
    const still = reduced.matches || instant;
    // SwiftUI retains the resting solid cap under Reduce Motion. An
    // explicit zero-duration spring can still request instant magnification.
    const {lift:pressure,moving} = native.matches || reduced.matches ? {lift:0}
      : instant ? {lift:Number(held)} : spring.sample(now);
    const lift = Math.max(0,pressure);
    if (blend) handoff(now);
    // The 252 pt SwiftUI rail moved about 5 pt at the held end and
    // 2 pt at the far end. Unwind with the same spring as the lens.
    let next = still ? 0 : pull*Math.min(1,lift);
    // A second finger can catch a returning end cap. Let the old rail
    // relax independently instead of snapping home or lifting it again.
    if (returning) {
      const age = now-returning.start;
      const value = !still && lift && age<returning.end
        ? rebound.sample(returning.offset,0,0,age).value : 0;
      if (Math.abs(value)>.001) next = value;
      else returning = undefined;
    }
    if (next !== offset) {
      offset = next;
      compression = offset ? touch.endCompression*Math.abs(offset)/touch.endTravel : 0;
      if (offset) {
        rail.style.setProperty("--gl-pull-left",(offset>0 ? .4 : 1)*offset+"px");
        rail.style.setProperty("--gl-pull-right",-(offset<0 ? .4 : 1)*offset+"px");
        rail.style.setProperty("--gl-pull-inset",50*compression+"%");
      } else {
        rail.style.removeProperty("--gl-pull-left");
        rail.style.removeProperty("--gl-pull-right");
        rail.style.removeProperty("--gl-pull-inset");
      }
    }
    // Position stays locked to the pointer. Only the silhouette carries
    // momentum, relaxing when the finger stops, even before it lifts.
    const velocity = still || !speed ? 0 : Math.abs(residualSpeed(now))/520;
    const stretch = velocity>.01 ? dimension("stretch")*velocity : 0;
    const redraw = paintThumbLift(el,Math.min(1,lift));
    if (lift) {
      const w = width+(dimension("width")-width+stretch)*lift;
      const h = height+(dimension("height")-height-.4*stretch)*lift;
      el.style.transform = (offset ? "translateX("+offset+"px) " : "")+"scale("+w/width+","+h/height+")";
    } else if (pressure<0 && weight) {
      // The solid cap compresses once after the glass has cleared. Bound
      // the scale even for a large custom lens or near-undamped spring.
      const x = Math.max(.90,1+Math.max(0,touch.width/width-1)*pressure*weight);
      const y = Math.max(.90,1+Math.max(0,touch.height/height-1)*pressure*weight);
      el.style.transform = "scale("+x+","+y+")";
    } else {
      el.style.transform = "";
    }
    // Clear both optical layers once. The solid tail only transforms
    // the CSS cap and never redraws the surface or stretches the rail.
    if (moving || returning || (lift && (stretch || blend))) schedule(false);
    if (redraw) invalidate();
  }
  function reset() {
    clock.cancel(frame);
    spring.reset();
    speed = pull = 0;
    blend = undefined;
    weight = Number(size===touch);
    returning = undefined;
    sampledAt = undefined;
    // Clearing a cancelled cap is synchronous. It must not date a
    // subsequent queued re-grip at the time we processed the cancellation.
    if (!held) {
      clock.reset();
      return draw(0);
    }
    const now = win.performance.now();
    spring.press(now);
    draw(now);
    // Resuming a held press starts at zero lift. Queue the surface
    // behind the first moving sample, before it hides the solid cap.
    if (frame) invalidate();
  }
  reduced.addEventListener("change",reset,{signal});
  native.addEventListener("change",reset,{signal});
  return {
    needsFrame:()=>!!frame && !signal.aborted && (held || el.hasAttribute("data-lift")),
    // A stepped range dispatches input before reporting the new speed.
    // Reserve its shape update first so a drag from a quiet hold cannot
    // submit the old stretch for the new position.
    refresh() {
      if (held && !instant && !reduced.matches && !native.matches) schedule();
      else invalidate();
    },
    dimension,
    get weight() { return weight; },
    get offset() { return offset; },
    get compression() { return compression; },
    overrun(distance) {
      if (!held || !touch.endTravel || reduced.matches || native.matches || instant) return;
      const limit = Math.min(touch.endTravel,span/4,width/2);
      const next = limit ? limit*Math.tanh(distance/(6*limit)) : 0;
      if (next===pull) return;
      returning = undefined;
      pull = next;
      schedule();
    },
    press(type,started) {
      held = true;
      const now = clock.input(started);
      // Age the old shape at input time. A skipped display interval may
      // have exhausted the release even though the last paint was raised.
      // Even an unpainted release may already carry speed and tension.
      const pressure = !instant && !reduced.matches && !native.matches && frame
        ? spring.sample(now).lift : 0;
      const caught = Math.max(0,Math.min(1,pressure));
      const to = Number(type==="touch");
      if (!pressure) {
        blend = undefined;
        weight = to;
      } else if (to!==Number(size===touch)) {
        const velocity = handoff(now);
        transfer ??= createSpring({duration});
        blend = {from:weight,to,speed:velocity,start:now};
      }
      speed = caught && speed ? residualSpeed(now) : 0;
      last = now;
      if (!caught) returning = undefined;
      else if (pull) returning = {start:now,offset:pull*caught,end:rebound.firstZero(1,0)};
      pull = 0;
      sampledAt = undefined;
      height = el.offsetHeight || restHeight;
      size = type === "touch" ? touch : pointer;
      el.dataset.contact = type;
      spring.press(now);
      schedule();
    },
    move(fraction,time,length) {
      span = length;
      if (returning && fraction>0 && fraction<1) returning = undefined;
      if (!held || reduced.matches || native.matches || instant || !velocityWindow || !size.stretch) return;
      if (sampledAt!=null) {
        // A coalesced position is evaluated directly. The same position
        // may round slightly when serialized by the native range. Neither
        // a duplicate nor this rounding should restart the stretch clock.
        const distance = (fraction-at)*span;
        if (Math.abs(distance)<1e-7) return;
        time = Math.max(time,sampledAt);
        const v = dragSpeed(speed,distance,time-sampledAt,velocityWindow);
        speed = Math.max(-1200,Math.min(1200,v));
        // A quiet tail can share a packet with the last moving sample.
        // Age the stretch from that sample, not the end of the packet.
        last = Math.min(time,win.performance.now());
        schedule();
      }
      sampledAt = time;
      at = fraction;
    },
    release(stamp) {
      held = false;
      spring.release(clock.input(stamp),false,size===touch ? rebound : undefined);
      schedule();
    },
    reset() { held = false; reset(); },
    stop() { clock.cancel(frame); },
  };
}

// The same fractional position drives the CSS fallback and the ink seen
// through the shader. Rasterize the rail and highlight separately.
function layers({win,signal,rail,thumb,width,touch,pointer,fraction},motion) {
  const doc = rail.ownerDocument;
  const reading = new GlassProfiles();
  reading.set("frost.active.clear",0);
  const directProfile = controlProfile("slider",touch.profiles);
  const ink = artwork(doc), gleam = artwork(doc);
  const enabled = () => !signal.aborted && thumb.hasAttribute("data-lift");
  const expansion = Math.max(touch.trackExpansion,pointer.trackExpansion);
  let pad = 0;
  // Reserve the raised rail once. Change the coverage inside it, never
  // the DOM track, so the first live frame and the last share a center.
  const paintBounds = box => expansion || pad ? {x:box.x-pad,y:box.y-expansion/2,
    width:box.width+2*pad,height:box.height+expansion} : box;
  return [
    {...editorLayer(rail,(box,scale) => {
      const amount = fraction();
      const lift = Number(thumb.dataset.lift);
      const {offset,compression} = motion;
      // Reserve fixed transparent ends for the entire elastic excursion.
      // Reversing or releasing never resizes the texture frame by frame.
      pad = offset ? Math.ceil(Math.min(touch.endTravel,width/2)) : 0;
      const thickness = (box.height+motion.dimension("trackExpansion")*lift)*(1-compression);
      const style = win.getComputedStyle(rail);
      // A detached canvas has no access to the rail's color-scheme or
      // currentColor. Both paints must arrive as resolved colours.
      const filled = style.color, unfilled = style.borderTopColor;
      const rtl = style.direction==="rtl";
      return {foregroundOnly:true,...ink(paintBounds(box),scale,[filled,unfilled,amount,rtl,thickness,offset].join("/"),(ctx,w,total) => {
        const h = thickness;
        ctx.translate(pad+offset*(offset>0 ? .4 : 1),(total-h)/2);
        w += .6*Math.abs(offset)-2*pad;
        capsule(ctx,w,h);
        ctx.clip();
        ctx.fillStyle = unfilled;
        ctx.fillRect(0,0,w,h);
        ctx.fillStyle = filled;
        if (amount>0) {
          if (rtl) { ctx.translate(w,0); ctx.scale(-1,1); }
          const inset = Math.min(w,width)/2;
          capsule(ctx,amount===1 ? w : inset+(w-2*inset)*amount,h);
          ctx.fill();
        }
      })};
    }),enabled,paintBounds,[usesArtwork]:true},
    {...editorLayer(thumb,(box,scale) => {
      const lift = Number(thumb.dataset.lift);
      // A lifted thumb stays clear even when its enclosing player is frosted.
      const {weight,dimension} = motion;
      // Bevel and profile are discrete renderer choices. The cap, rail,
      // opacity, magnification and dispersion follow the same blend.
      const direct = weight>=.5;
      const zoom = dimension("zoom"), dispersion = dimension("dispersion");
      const lens = {role:"slider",strength:0,profiles:direct ? directProfile : reading,lift,magnification:1+(zoom-1)*lift,
        controlBevel:direct ? "track" : undefined,
        lensOpacity:(.48+.52*weight)*lift*(2-lift),dispersion:dispersion*lift};
      // Only the resting cap needs foreground ink on touch. At full
      // pressure the shader owns the reflection, even during a stretch.
      if (weight===1 && lift===1) return lens;
      const color = weight ? win.getComputedStyle(thumb).color : "white";
      return {...lens,...gleam(box,scale,[color,lift,weight].join("/"),(ctx,w,h) => {
        capsule(ctx,w,h);
        ctx.clip();
        if (weight===1) {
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
        ctx.globalAlpha = .23*(1-weight);
        ctx.fill();
        ctx.fillStyle = "white";
        if (weight) ctx.fillStyle = "color-mix(in srgb,"+color+" "+(100*weight)+"%,white)";
        ctx.globalAlpha = 1-lift;
        ctx.fill();
      })};
    }),enabled,needsFrame:motion.needsFrame},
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
  const touch = {width:57,height:37,stretch:4,zoom:1.08,dispersion:.2,trackExpansion:0,
    endTravel:6,endCompression:.36,dragThreshold:"auto",...options.touch};
  const pointer = {width:coarse ? 44 : 30,height:coarse ? 28 : 24,stretch:3,zoom:1.18,dispersion:.1,trackExpansion:0,...options.pointer};
  const timing = {duration:235,bounce:.24,velocityWindow:40,...options.spring};
  const spring = controlLift(timing);
  // The 37 × 24 pt SwiftUI touch cap compresses to about 36 × 23.3 pt
  // near 300 ms. Keep the faster pickup and mouse/pen response intact.
  const releaseDuration = timing.releaseDuration ?? options.spring?.duration ?? 450;
  const rebound = createSpring({duration:releaseDuration,
    bounce:timing.releaseBounce ?? options.spring?.bounce ?? .30});
  if (!host || host.classList.contains("gl-media-slider") || field.tagName!=="INPUT" ||
      field.type!=="range" || win.getComputedStyle(field).writingMode!=="horizontal-tb")
    throw new TypeError("Expected a horizontal range in its own container");
  if (![width,height,touch.width,touch.height,pointer.width,pointer.height].every(n=>Number.isFinite(n)&&n>0) ||
      ![gripRadius,touch.stretch,pointer.stretch,touch.trackExpansion,pointer.trackExpansion,touch.endTravel,timing.velocityWindow].every(n=>Number.isFinite(n)&&n>=0) ||
      !(Number.isFinite(touch.endCompression) && touch.endCompression>=0 && touch.endCompression<1) ||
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
  function fraction() {
    const low = Number(field.min), high = field.max==="" ? 100 : Number(field.max);
    return high>low ? Math.max(0,Math.min(1,(field.valueAsNumber-low)/(high-low))) : 0;
  }
  const config = {win,signal,rail,thumb,width,restHeight:height,touch,pointer,spring,rebound,
    duration:timing.duration,instant:timing.duration===0,velocityWindow:timing.velocityWindow,invalidate,fraction};
  let displayed, grip = 0;
  // :dir() follows HTML. Only override it when CSS changes the axis
  // of the native range that owns keyboard and pointer input.
  function onDirection(direction) {
    if ((direction==="rtl")===field.matches(":dir(rtl)")) {
      if (rail.dir) rail.removeAttribute("dir");
    } else if (rail.dir!==direction) rail.dir = direction;
  }
  function refresh(force) {
    if (signal.aborted) return;
    if (force===true) onDirection(win.getComputedStyle(field).direction);
    const f = fraction();
    // Playback ticks can quantize to the same native step. The slider
    // still owns the edit and event handling, but neither the rail nor
    // the active glass needs another update at the same fraction.
    const previous = displayed;
    if (previous===f && force!==true) return;
    displayed = f;
    rail.style.setProperty("--progress","calc("+100*f+"% + "+(1-2*f)*width/2+"px)");
    // At the stops the whole rail is filled or empty. The value still
    // positions the centre of the thumb half a cap inside the track.
    if (f===0 || f===1) rail.style.setProperty("--gl-end-fill",100*f+"%");
    else if (previous===0 || previous===1 || force===true) rail.style.removeProperty("--gl-end-fill");
    if (thumb.hasAttribute("data-lift")) motion.refresh();
  }
  function rollback() {
    onCancel?.();
    refresh();
  }
  const slider = mountTouchSlider(field,{
    onDirection,
    inset:width/2,gripRadius,mouse:true,previewOnPress:true,thumbOnly:touch.thumbOnly,
    touchThreshold:touch.dragThreshold,
    touchMomentum:config.instant || timing.releaseDuration===0 ? false : touch.momentum,
    // A lifted thumb can settle more than 22 px from the finger. Use
    // its contact width when picking it up again for a return stroke.
    touchGripRadius:options.gripRadius ?? Math.max(22,width/2,touch.width/2),
    onOverrun:distance=>motion.overrun(distance),
    onSample(time,span,fraction=displayed) {
      motion.move(fraction,time,span);
    },
    onBegin(type,started) {
      grip++;
      focusSource(type);
      motion.press(type,started);
      onBegin?.(type);
    },
    onLift(released) {
      // A blocked queue can deliver the entire drag after the cap
      // should have settled. Clear the lens without replaying a press.
      // The slider still commits the position from the final contact.
      if (released!=null && win.performance.now()-released>=releaseDuration) motion.reset();
      else motion.release(released);
    },
    onEnd,onRangeChange:refresh,
    onReturn:rollback,
    onCancel() {
      motion.reset();
      rollback();
    },
  });
  const motion = thumbMotion(config);
  const focusSource = controlFocus(field,signal);
  field.before(rail);
  host.classList.add("gl-media-slider");
  for (const type of ["input","change"]) field.addEventListener(type,refresh,{signal});
  watchFormReset(field,signal,event=>{
    const before = grip;
    afterFormReset(field,signal,event,()=>{
      if (grip===before) motion.reset();
      refresh();
    });
  });
  refresh();
  return {rail,thumb,layers:layers(config,motion),refresh:()=>refresh(true),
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
