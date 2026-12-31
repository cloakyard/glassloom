import {bindActivation,bindContact,claimTouch,controlFocus,coveredRelease,heldVertical,paintThumbLift,sameBox,watchFormReset} from "./contact.mjs";
import {selectionMotion} from "./selection-motion.mjs";
import {createSpring} from "./spring.mjs";
import {artwork,capsule,controlProfile} from "./dock-lens.mjs";
import {editorLayer,usesArtwork} from "./surface.mjs";

// Only allocate textures when the host uses a glass surface. The coloured
// rail belongs below the lens, the returning white thumb belongs above it.
function switchLayers(rail,thumb,enabled,zoom,dispersion,profiles,needsFrame) {
  const doc = rail.ownerDocument;
  const track = artwork(doc), face = artwork(doc);
  profiles = controlProfile("switch",profiles);
  const fill = color => (ctx,w,h) => {
    capsule(ctx,w,h);
    ctx.fillStyle = color;
    ctx.fill();
  };
  return [
    {...editorLayer(rail,(box,scale) => {
      const color = doc.defaultView.getComputedStyle(rail).backgroundColor;
      // Keep the exposed end at full height. Only the refracted pixels
      // under the thumb narrow. Lift alone never changes this texture.
      return {foregroundOnly:true,...track(box,scale,color,fill(color))};
    }),enabled,[usesArtwork]:true},
    {...editorLayer(thumb,(box,scale) => {
      const lift = Number(thumb.dataset.lift);
      return {role:"switch",controlBevel:"track",strength:0,profiles,lift,lensOpacity:lift*(2-lift),
        magnification:1+(zoom-1)*lift,dispersion:dispersion*lift,
        ...lift<1 && face(box,scale,lift,fill("rgba(255,255,255,"+(1-lift)+")"))};
    }),enabled,needsFrame},
  ];
}

// Native activation owns mouse, keyboard and label clicks. Horizontal drags
// preview locally and send one native click only if the chosen end changed.
export function mountSwitch(field,{spring,profiles,zoom=1,dispersion=.32,tapTravel=10,invalidate=()=>{}}={}) {
  const host = field.parentElement, doc = field.ownerDocument, win = doc.defaultView;
  if (!host || host.classList.contains("gl-switch") || field.tagName!=="INPUT" ||
      field.type!=="checkbox" || host.childElementCount!==1)
    throw new TypeError("Expected a checkbox in its own horizontal wrapper");
  if (!Number.isFinite(zoom) || zoom<1 || !Number.isFinite(dispersion) || dispersion<0 || dispersion>1 ||
      !Number.isFinite(tapTravel) || tapTravel<0)
    throw new RangeError("Invalid switch optics");
  const duration = spring?.duration ?? 245;
  const on = createSpring({duration:spring?.onDuration ?? duration*1.9});
  const off = createSpring({duration:spring?.offDuration ?? duration*1.2});
  const controller = new AbortController(), {signal} = controller;
  const rail = doc.createElement("span"), thumb = doc.createElement("span");
  rail.className = "gl-switch-track";
  thumb.className = "gl-switch-thumb";
  rail.setAttribute("aria-hidden","true");
  rail.append(thumb);
  let drag, layers, tint = Number(field.checked), speed = 0;
  let target = tint, mixing = false;
  let paintedTarget = target, paintedTint, paintedSlide;
  // The rail returns to grey faster. Keep its colour and velocity
  // through successive reversals, with just one paint per frame.
  function track(next,dt,still) {
    if (!mixing && target===next) return;
    target = next;
    const color = still ? {value:target,velocity:0} : (target ? on : off).sample(tint,target,speed,dt);
    mixing = Math.abs(color.value-target)>.002 || Math.abs(color.velocity)>.05;
    tint = mixing ? color.value : target;
    speed = mixing ? color.velocity : 0;
  }
  const motion = selectionMotion(win,signal,()=>Number(field.checked),(position,lift,moving)=>{
    // Input can cross the centre twice before one paint. Compare with
    // the last displayed rail, keeping a zero override distinct from
    // the native checkbox's resting position.
    const slide = moving ? position : undefined;
    if (paintedSlide!==slide) {
      if (moving) rail.style.setProperty("--gl-slide",slide);
      else rail.style.removeProperty("--gl-slide");
      paintedSlide = slide;
    }
    if (paintedTarget!==target) {
      rail.toggleAttribute("data-gl-on",!!target);
      paintedTarget = target;
    }
    const percent = mixing ? Math.min(100,Math.max(0,100*tint)) : undefined;
    if (paintedTint!==percent) {
      if ((paintedTint!==undefined)!==mixing) rail.toggleAttribute("data-gl-mixing",mixing);
      if (mixing) rail.style.setProperty("--gl-tint",percent+"%");
      else rail.style.removeProperty("--gl-tint");
      paintedTint = percent;
    }
    const redraw = paintThumbLift(thumb,lift,true);
    // After landing the DOM owns the entire rail. A fading tint alone
    // should not wake the compositor or upload a fresh track texture.
    if (layers && redraw) invalidate();
    return mixing;
  },spring,track,()=>{ if (layers) invalidate(); });
  field.before(rail);
  host.classList.add("gl-switch");
  const focusSource = controlFocus(field,signal);
  if (paintedTarget) rail.toggleAttribute("data-gl-on",true);
  function release(cancelled,stamp) {
    if (!drag) return;
    drag = null;
    motion.release(cancelled,stamp);
  }
  function follow(dx,time) {
    let raw = drag.from+dx*drag.factor;
    // A thumb touch wins a midpoint tie from either end. Put the
    // checked-side tie just below the shared tint and release threshold.
    if (raw===.5 && drag.touch && !drag.exposed && drag.checked) raw -= Number.EPSILON;
    drag.position = Math.min(1,Math.max(0,raw));
    // Crossing the tap limit once makes the return a drag, even if
    // both legs arrived in the same browser event.
    if (Math.abs(dx)>tapTravel) drag.crossed = true;
    const excess = raw-drag.position;
    const slack = drag.touch ? excess/(2+4*Math.abs(excess)) : 0;
    motion.move(drag.position+slack,time);
  }
  function ownsRail() {
    return (win.getComputedStyle(rail).direction==="rtl")===(drag.direction<0) &&
      sameBox(drag.box,field.getBoundingClientRect());
  }
  const releaseContact = bindContact(field,{
    signal,coalesced:true,retainPan:heldVertical,
    onLayout() { if (drag && !ownsRail()) cancel(); },
    begin(e,lifetime) {
      if (field.matches(":disabled") || motion.contrast) return false;
      // The hidden checkbox can have a text direction of its own.
      // Track the rail that positions the visible thumb.
      const direction = win.getComputedStyle(rail).direction==="rtl" ? -1 : 1;
      // Pointer samples are in viewport pixels. Map the unlifted thumb's
      // travel there once, including an ancestor's scale. Measuring the
      // painted thumb instead would shorten travel on a mid-flight catch.
      const bounds = field.getBoundingClientRect(), width = rail.offsetWidth;
      if (!width || !bounds.width) return false;
      const span = (width-thumb.offsetWidth-4)*(bounds.width/width);
      if (span<=0) return false;
      // A sheet may already have focused its first switch. WebKit can
      // blur that field on mouse down, cancelling the grip it just took.
      // Preserve existing focus and let the native click own a simple tap.
      if (e.pointerType==="touch" || field.getRootNode().activeElement===field) e.preventDefault();
      claimTouch(e,lifetime);
      focusSource(e.pointerType);
      const box = e.pointerType==="touch" && thumb.getBoundingClientRect();
      const exposed = box && (e.clientX<box.left || e.clientX>box.right);
      const position = motion.press(e.timeStamp);
      drag = {exposed,checked:field.checked,box:bounds,position,from:position,direction,
        factor:direction/span,touch:e.pointerType==="touch"};
    },
    move(contact,e,history) {
      const {dx,axis,x} = contact;
      const yieldPan = axis==="y" && (!contact.scroll?.y || contact.afterHold===false ||
        (e.type==="pointerup" && !heldVertical(contact)));
      if (yieldPan || (e.type==="pointerup" && coveredRelease(field,e,drag.box))) return cancel(e.timeStamp);
      if (motion.contrast || field.checked!==drag.checked || field.matches(":disabled") || !ownsRail()) return cancel();
      if (axis!=="x") return;
      // Starting on the exposed end is a press, even when the finger
      // returns over the resting thumb. Never change grips mid-stroke.
      if (drag.exposed && contact.scroll?.y) return;
      e.preventDefault();
      drag.tracking = true;
      if (history) for (const point of history) follow(point.clientX-x,point.timeStamp);
      follow(dx,e.timeStamp);
    },
    end(_,event) {
      const {tracking,position,checked,touch,crossed} = drag;
      const stamp = event.timeStamp;
      release(false,stamp);
      // Chromium can omit the compatibility click on a quick tap just
      // after a drag. Activate the native field on touch release and let
      // bindContact consume any follow-up click, just as for a slide.
      if (!tracking && event.pointerType!=="touch") return;
      if (!tracking || (touch && !crossed) || checked!==(position>=.5))
        motion.activate(stamp,()=>field.click());
      return false;
    },
    cancel(stamp) { release(true,stamp); },
  });
  const cancel = bindActivation(field,signal,releaseContact);
  function refresh(event) {
    // A render can replay the current binding while a finger is down.
    // Compare with the value at contact, not the travelling thumb. An
    // explicit change or form reset still takes ownership immediately.
    if (event || field.checked!==(drag?.checked ?? !!motion.destination)) cancel();
    motion.refresh(event?.type==="reset");
  }
  // A host can set the default on a pristine checkbox without a change
  // event. Once edited, the default need not be its current value.
  const defaults = new win.MutationObserver(()=>refresh());
  defaults.observe(field,{attributeFilter:["checked"]});
  signal.addEventListener("abort",()=>defaults.disconnect(),{once:true});
  for (const type of ["input","change"]) field.addEventListener(type,refresh,{signal});
  field.addEventListener("blur",cancel,{signal});
  watchFormReset(field,signal,refresh);
  return {
    rail,thumb,cancel,refresh,
    get layers() {
      return layers ??= switchLayers(rail,thumb,()=>!signal.aborted && thumb.hasAttribute("data-lift"),
        zoom,dispersion,profiles,motion.needsFrame);
    },
    destroy() {
      controller.abort();
      rail.remove();
      host.classList.remove("gl-switch");
      if (layers) invalidate();
    },
  };
}
