import {bindContact,sameBox} from "./contact.mjs";
import {selectionMotion} from "./selection-motion.mjs";
import {artwork,capsule} from "./dock-lens.mjs";
import {editorLayer} from "./surface.mjs";
import {GlassProfiles} from "./profiles.mjs";

// Only allocate textures when the host uses a glass surface. The coloured
// rail belongs below the lens, the returning white thumb belongs above it.
function switchLayers(rail,thumb,enabled,zoom,dispersion,profiles) {
  const doc = rail.ownerDocument;
  const track = artwork(doc), face = artwork(doc);
  if (!profiles) {
    profiles = new GlassProfiles();
    profiles.set("frost.active.clear",0);
  }
  const fill = color => (ctx,w,h) => {
    capsule(ctx,w,h);
    ctx.fillStyle = color;
    ctx.fill();
  };
  return [
    {...editorLayer(rail,(box,scale) => {
      const color = doc.defaultView.getComputedStyle(rail).backgroundColor;
      const lift = Number(thumb.dataset.lift);
      const inset = 3.5*lift;
      return {foregroundOnly:true,...track(box,scale,color+"/"+lift,(ctx,w,h)=>{
        ctx.translate(0,inset);
        fill(color)(ctx,w,h-2*inset);
      })};
    }),enabled},
    {...editorLayer(thumb,(box,scale) => {
      const lift = Number(thumb.dataset.lift);
      return {role:"switch",strength:0,profiles,lift,lensOpacity:lift*(2-lift),
        magnification:1+(zoom-1)*lift,dispersion:dispersion*lift,
        ...face(box,scale,lift,fill("rgba(255,255,255,"+(1-lift)+")"))};
    }),enabled},
  ];
}

// Native activation owns mouse, keyboard and label clicks. Horizontal drags
// preview locally and send one native click only if the chosen end changed.
export function mountSwitch(field,{spring,profiles,zoom=1.12,dispersion=.32,invalidate=()=>{}}={}) {
  const host = field.parentElement, doc = field.ownerDocument, win = doc.defaultView;
  if (!host || host.classList.contains("gl-switch") || field.tagName!=="INPUT" ||
      field.type!=="checkbox" || host.childElementCount!==1)
    throw new TypeError("Expected a checkbox in its own horizontal wrapper");
  if (!Number.isFinite(zoom) || zoom<1 || !Number.isFinite(dispersion) || dispersion<0 || dispersion>1)
    throw new RangeError("Invalid switch optics");
  const controller = new AbortController(), {signal} = controller;
  const rail = doc.createElement("span"), thumb = doc.createElement("span");
  rail.className = "gl-switch-track";
  thumb.className = "gl-switch-thumb";
  rail.setAttribute("aria-hidden","true");
  rail.append(thumb);
  field.before(rail);
  host.classList.add("gl-switch");
  let drag, layers;
  const motion = selectionMotion(win,signal,()=>Number(field.checked),(position,lift,moving)=>{
    if (moving) rail.style.setProperty("--gl-slide",position);
    else rail.style.removeProperty("--gl-slide");
    // The thumb follows the finger continuously. The rail changes at the
    // midpoint instead of passing through grey-green on a sustained hold.
    rail.toggleAttribute("data-gl-on",position>=.5);
    if (lift) {
      thumb.dataset.lift = String(lift);
      thumb.style.setProperty("--gl-lift",lift);
    } else {
      delete thumb.dataset.lift;
      thumb.style.removeProperty("--gl-lift");
    }
    if (layers) invalidate();
  },spring);
  rail.toggleAttribute("data-gl-on",field.checked);
  function release(cancelled) {
    if (!drag) return;
    drag = null;
    motion.release(cancelled);
  }
  const cancel = bindContact(field,{
    signal,
    begin(e) {
      if (field.matches(":disabled") || motion.contrast) return false;
      const direction = win.getComputedStyle(field).direction==="rtl" ? -1 : 1;
      const span = rail.offsetWidth-thumb.offsetWidth-4;
      if (span<=0) return false;
      if (e.pointerType==="touch") e.preventDefault();
      const position = motion.press();
      drag = {checked:field.checked,box:field.getBoundingClientRect(),position,from:position,
        factor:direction/span};
    },
    move({dx,axis},e) {
      if (axis==="y" || field.checked!==drag.checked || field.matches(":disabled") ||
          !sameBox(drag.box,field.getBoundingClientRect())) return cancel();
      if (axis!=="x") return;
      e.preventDefault();
      drag.tracking = true;
      drag.position = Math.min(1,Math.max(0,drag.from+dx*drag.factor));
      motion.move(drag.position);
    },
    end(_,event) {
      const {tracking,position,checked} = drag;
      release(false);
      // Chromium can omit the compatibility click on a quick tap just
      // after a drag. Activate the native field on touch release and let
      // bindContact consume any follow-up click, just as for a slide.
      if (!tracking && event.pointerType!=="touch") return;
      if (!tracking || checked!==(position>=.5)) field.click();
      return false;
    },
    cancel() { release(true); },
  });
  function refresh() {
    cancel();
    motion.refresh();
  }
  field.addEventListener("change",refresh,{signal});
  field.addEventListener("blur",cancel,{signal});
  field.getRootNode().addEventListener("reset",e=>{
    if (e.target===field.form) refresh();
  },{capture:true,signal});
  return {
    rail,thumb,cancel,refresh,
    get layers() {
      return layers ??= switchLayers(rail,thumb,()=>!signal.aborted && thumb.hasAttribute("data-lift"),
        zoom,dispersion,profiles);
    },
    destroy() {
      controller.abort();
      rail.remove();
      host.classList.remove("gl-switch");
      if (layers) invalidate();
    },
  };
}
