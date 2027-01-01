import {createSpring,motionClock} from "./spring.mjs";
import {bindActivation,bindContact,canShowFocus,choiceAt,claimTouch,dialogNavigation,disabledRegion,preventReturnRepeat,sameBox,watchAncestorScroll,watchChoices} from "./contact.mjs";

// BEGIN shared menu timing
// Generated from crates/glassloom/src/menu/motion.rs by scripts/check-menu-motion.py --write
const REVEAL_MS = 400;
const PERIOD_MS = 320;
const BOUNCE = 0.16;
const CARRY = [0.0, 78.0];
const LEAD = [12.0, 310.0];
const ACROSS = [43.0, 285.0];
const NEAR = [83.0, 230.0];
const ROUND = [112.0, 234.0];
const DIFFUSION = [98.0, 204.0];
const INK = [155.0, 100.0];
// END shared menu timing

const period = PERIOD_MS;
const segments = 40;
const stepMs = REVEAL_MS / segments;

// Inside a shadow tree only the local listener sees the real target.
// Watch each outer tree for departures, including from closed roots.
export function watchMenuExit(panel, launcher, signal, active, dismiss) {
  function watch(tree, host) {
    // A custom element can mount before its outer host joins the document.
    const scope = tree.host ? tree : panel.ownerDocument;
    function outside({target}) {
      if (!active()) return;
      const inside = host ? target === host : panel.contains(target) || launcher.contains(target);
      if (!inside) dismiss();
    }
    scope.addEventListener("pointerdown", outside, {capture:true, signal});
    scope.addEventListener("focusin", outside, {capture:true, signal});
    if (tree.host) watch(tree.host.getRootNode(), tree.host);
  }
  watch(panel.getRootNode());
}

export function watchMenuAnchor(button,signal,follow) {
  button.ownerDocument.defaultView.addEventListener("resize",follow,{capture:true,signal});
  watchAncestorScroll(button,signal,follow);
}

// A translated header or a wrapped toolbar can move a button without
// scrolling or changing its size. Trim the observation root to its last
// box. Multiple thresholds catch motion along a partially clipped edge.
const positionThresholds = Array.from({length:65}, (_,i) => i/64);
export function menuMovement(follow) {
  const targets = new Map();
  return {
    watch(node,rect) {
      const previous = targets.get(node);
      if (previous && sameBox(previous.rect,rect)) return;
      previous?.observer.disconnect();
      const page = node.ownerDocument.documentElement;
      const margins = [rect.top,page.clientWidth-rect.right,page.clientHeight-rect.bottom,rect.left];
      const rootMargin = margins.map(value => -Math.floor(value)+"px").join(" ");
      const win = node.ownerDocument.defaultView;
      const observer = new win.IntersectionObserver(entries => {
        if (targets.get(node)?.observer!==observer) return;
        // Initial delivery can already be clipped. Compare actual edges
        // so a stationary button never requests another placement.
        const next = entries.at(-1).boundingClientRect;
        if (["left","right","top","bottom"].some(edge=>Math.abs(next[edge]-rect[edge])>=1)) follow();
      },{rootMargin,threshold:positionThresholds});
      targets.set(node,{observer,rect});
      observer.observe(node);
    },
    clear() {
      for (const {observer} of targets.values()) observer.disconnect();
      targets.clear();
    },
  };
}

// A menu follows its resting launcher, never the temporary press scale.
// A popover can reposition on every frame, including the first 40 ms.
// Detach only this effect so ancestor translation and zoom still apply.
const lifts = new WeakMap();
export function menuAnchor(opener) {
  const lift = lifts.get(opener);
  if (!lift || lift.playState==="finished") return opener.getBoundingClientRect();
  lift.effect.target = null;
  try { return opener.getBoundingClientRect(); }
  finally { lift.effect.target = opener; }
}

// Include the settling tail. The spring period and the length of a CSS
// animation differ.
export function menuTiming(options = {}) {
  return sampleTiming(options,0);
}

export function sampleTiming({duration = period, bounce = BOUNCE} = {}, ramp, velocity = 0) {
  const spring = createSpring({duration,bounce});
  const span = (duration === period ? REVEAL_MS : duration * (REVEAL_MS / period)) + ramp/2;
  const stops = Array.from({length:segments+1},(_,i) => {
    // A stationary release can ease into the spring clock. Integrate
    // a linear speed ramp so progress and velocity meet continuously.
    const t = i*span/segments;
    const elapsed = t<ramp ? t*t/(2*ramp) : t-ramp/2;
    return i === segments ? 1 : +spring.sample(0,1,velocity,elapsed).value.toFixed(4);
  });
  return {duration:span,easing:"linear("+stops.join(",")+")"};
}

const standard = menuTiming();
const smooth = u => u<=0 ? 0 : u>=1 ? 1 : u*u*(3-2*u);

// In the fast Layers slide on both 27.3 devices the shoulder spends
// about 170 ms returning to its pinch, then another 115 ms widening
// into the trigger. Give the most time to the moving shoulder. The
// almost stationary tail of the reveal contributes little, so releasing
// a few frames earlier barely changes when the waist reaches the button.
const returnPeriod = .95*period;
const returnTime = ms => -returnPeriod*Math.expm1(-Math.pow(4*ms/returnPeriod,1.165));
let settledEasing;
function triggerReturn(win,end) {
  const duration = phases[end]?.returnMs ?? returnTime(end*stepMs);
  if (!win.CSS.supports("animation-timing-function",standard.easing))
    return {duration,easing:"ease-out"};
  // Settled menus share the complete clock, regardless of placement.
  if (end===segments && settledEasing) return {duration,easing:settledEasing};
  // Map the original offsets through the effect's easing so a re-open
  // can still read its exact reveal phase from getComputedTiming().
  const stops = ["0"];
  for (let i=Math.ceil(end)-1;i>0;i--) {
    const time = 100*(1-phases[i].returnMs/duration);
    stops.push((1-i/end).toFixed(6)+" "+time.toFixed(5)+"%");
  }
  const easing = "linear("+stops.join(",")+",1)";
  if (end===segments) settledEasing = easing;
  return {duration,easing};
}

// A top-layer menu escapes transformed ancestors but inherits CSS zoom.
// Measure hits in viewport coordinates, then map placement and paint back
// to its local CSS pixels. Pinch zoom already affects the visual viewport.
export function menuRect(rect,zoom) {
  if (zoom===1) return rect;
  return {left:rect.left/zoom,top:rect.top/zoom,right:(rect.right ?? rect.left)/zoom,bottom:(rect.bottom ?? rect.top)/zoom,
    width:(rect.width ?? 0)/zoom,height:(rect.height ?? 0)/zoom};
}

export function placePointMenu(menu,x,y,inset,area) {
  const zoom = menu.currentCSSZoom || 1;
  const {left,top,right,bottom} = menuRect(area,zoom);
  menu.style.maxWidth = Math.max(1,right-left-2*inset)+"px";
  menu.style.maxHeight = Math.max(1,bottom-top-2*inset)+"px";
  menu.style.left = Math.max(left+inset,Math.min(x/zoom,right-menu.offsetWidth-inset))+"px";
  menu.style.top = Math.max(top+inset,Math.min(y/zoom,bottom-menu.offsetHeight-inset))+"px";
}

// A touch Menu takes the place of its trigger. On the right half of
// the window the trailing edges coincide. Flip up when that fits better.
// Only paint moves during reveal. Row coordinates are final from frame one.
export function touchMenuPosition(anchor,width,height,box) {
  const right = anchor.left+anchor.right > box.left+box.right;
  const below = box.bottom-anchor.top;
  const above = anchor.bottom-box.top;
  const up = below<height && above>below;
  const x = right ? anchor.right-width : anchor.left;
  const y = up ? anchor.bottom-height : anchor.top;
  return {side:up ? "top" : "bottom",
    left:Math.max(box.left,Math.min(x,box.right-width)),
    top:Math.max(box.top,Math.min(y,box.bottom-height))};
}

// Sample once for all menus. Opening a row menu should need only the
// current placement, even when many context menus share one document.
function samples() {
  const response = createSpring({duration:period,bounce:BOUNCE});
  return Array.from({length:segments+1},(_,i)=>{
    const ms = i*stepMs;
    const progress = (delay,span) => ms<=delay ? 0 : ms>=delay+span ? 1 :
      response.sample(0,1,0,(ms-delay)*REVEAL_MS/span).value;
    // In the 60 Hz touch reference the near edge travels *away* for
    // about five frames, then springs back. The corner closest to the
    // button turns first, while the opposite edge is still round.
    const ramp = ([delay,span]) => smooth((ms-delay)/span);
    const carry = ramp(CARRY);
    const round = progress(...ROUND);
    // The first drop is taller than it is wide. Draw in the shoulder
    // nearest the trigger before the body spreads across the commands.
    const pinch = smooth(ms/40)*Math.max(0,1-progress(40,160));
    // The sides move fastest halfway through contraction. Keep the
    // last interval into the button free of additional stretch.
    const flex = i<=1 ? 0 : 4*pinch*(1-pinch);
    return {carry,pinch,flex,returnMs:returnTime(ms),lead:progress(...LEAD),widen:progress(...ACROSS),unfurl:progress(...NEAR),
      round,tip:round+1.16*smooth(ms/48)*(1-progress(65,190)),
      ink:ramp(INK),
      // Clip clearance for the Web shadow grows once the panel has unfolded.
      shadow:24*progress(200,200),opacity:Math.min(1,ms/55),
      filter:"blur("+Math.max(0,3.5*(1-progress(...DIFFUSION)))+"px)"};
  });
}
let phases;

// A persistent popover can use the same trajectory with reversible CSS
// transitions. Each curve is normalized to the full reveal duration.
export function menuCurves() {
  phases ??= samples();
  return Object.fromEntries(["carry","lead","widen","unfurl","round","tip"].map(name=>
    [name,"linear("+phases.map(frame=>+frame[name].toFixed(4)).join(",")+")"]));
}

// Reveal the surface from the nearest point to the invoker, including
// menus that flipped above it or were pushed sideways by a viewport edge.
// Clip the paint, never scale the hit targets or change layout measurements.
function reveal(panel,box,source) {
  const zoom = panel.currentCSSZoom || 1;
  box = menuRect(box,zoom);
  source = menuRect(source,zoom);
  const axis = (position,size,start,span) => {
    const extent = Math.min(span,Math.max(16,size));
    const offset = Math.min(span-extent,Math.max(0,position-start+(size-extent)/2));
    return [offset,span-extent-offset];
  };
  const [left,right] = axis(source.left,source.width ?? 0,box.left,box.width);
  const [top,bottom] = axis(source.top,source.height ?? 0,box.top,box.height);
  // The leading edge travels before the near edge unfurls. Mirror the
  // response after placement, including a submenu opening sideways.
  const vertical = source.top >= box.bottom || source.top+(source.height??0) <= box.top ||
    (source.left < box.right && source.left+(source.width??0) > box.left &&
      Math.abs(bottom-top)/box.height >= Math.abs(right-left)/box.width);
  const start = [top,right,bottom,left];
  const near = vertical ? (top<bottom ? 0 : 2) : (left<right ? 3 : 1);
  const radius = Math.min(80,box.width*.45,box.height*.45);
  // The compact touch menu has a rounder shoulder. Resolve after the
  // final placement so closing and reopening match the painted panel.
  const cornerSize = panel.ownerDocument.defaultView.getComputedStyle(panel).borderTopLeftRadius;
  const resting = cornerSize.endsWith("px") ? parseFloat(cornerSize) : 24;
  const travel = Math.min(48,start[(near+2)%4]*.2);
  const corner = top<bottom ? (left<right ? 0 : 1) : (left<right ? 3 : 2);
  // On iOS 27.3 the 119 pt trigger narrows to about 74 pt as the
  // first drop pulls away. Most contraction is on the outside edge.
  // Limit it to elongated triggers and mirror after placement. A point
  // invocation or a round icon has no long axis to compress.
  const cross = vertical ? 3 : 0, opposite = (cross+2)%4;
  const room = start[cross]+start[opposite];
  const length = (vertical ? box.width : box.height)-room;
  const depth = (vertical ? box.height : box.width)-start[near]-start[(near+2)%4];
  const pinchWidth = Math.min(48,travel*1.25,length*.4,Math.max(0,length-depth)*.7);
  const share = room ? .5+(start[opposite]-start[cross])/(3*room) : .5;
  // When the panel spans more than two triggers, more of its width
  // survives the return. Bound the extra stretch for very small buttons.
  const spread = room>length ? Math.min(.1,(room-length)/(room+length)) : 0;
  phases ??= samples();
  const cornerRadius = t => Math.max(0,radius+(resting-radius)*t).toFixed(2)+"px";
  // A reversal changes the insets but keeps the same corner at each phase.
  const rims = [];
  const frame = (i,pull=0,stretch=0,fold=0,coast=0,taper=0)=>{
    const {carry,pinch,flex,lead,widen,unfurl,round,tip,shadow,opacity,filter,ink} = phases[i];
    const edges = start.map((v,i)=>i===near ? v*(1-unfurl)+travel*(carry-unfurl) :
      Math.abs(i-near)===2 ? v*(1-lead)-travel*(carry-lead) : v*(1-widen));
    // The returning drop is taller and less pinched than the opening
    // drop. Let the far edge trail the near corner as it rounds off.
    // Limit this stretch to the same elongated triggers as the pinch.
    const trail = Math.min(travel,pinchWidth)*Math.max(0,tip-round)*(.5+spread+stretch);
    // Bend the shoulder halfway through its travel. Leave the pinch
    // and fully spread outline unchanged, including spring overshoot.
    const bend = pull*4*widen*Math.max(0,1-widen);
    edges[(near+2)%4] += pull*(fold*widen*(1-ink)-trail)-bend*coast;
    const insetWidth = bend*(taper-coast)+pinch*(1-pull*(.2+1.5*spread+(.1+spread)*flex))*pinchWidth;
    edges[cross] += insetWidth*share;
    edges[opposite] += insetWidth*(1-share);
    const inset = edges.map(v=>(v-shadow).toFixed(2)+"px").join(" ");
    if (!rims[i]) {
      const r = cornerRadius(round);
      const corners = [r,r,r,r];
      if (tip!==round) corners[corner] = cornerRadius(tip);
      rims[i] = corners.join(" ");
    }
    // As in the Rust reveal, wait for the growing shoulder to clear
    // the type. Use the panel padding and the spare room inside a row,
    // excluding the extra clip space reserved for the shadow.
    const shoulder = Math.max(0,(radius-resting)*(1-round))*(1-Math.SQRT1_2);
    const dx = Math.max(edges[1],edges[3])+shoulder;
    const dy = Math.max(edges[0],edges[2])+shoulder;
    const fit = smooth(1-Math.max((dx-5)/8,(dy-5)/14));
    return {clipPath:"inset("+inset+" round "+rims[i]+")",opacity,filter,
      "--gl-menu-ink":ink*fit};
  };
  const frames = phases.map((_,i)=>frame(i));
  let last = 0;
  return {frames,release(end) {
    // Leave both samples bracketing the handoff untouched, then build
    // tension over a quarter period. Re-gripping plays these same frames
    // forward. A second short reversal must never add the stretch twice.
    if (!pinchWidth || Math.floor(end)<=last) return;
    last = Math.floor(end);
    const recoil = (1-smooth(end*stepMs/period))/8;
    // A tall menu folds its extra depth in as the labels fade, before
    // the sides narrow. A slide released before the text appears has
    // no extra fold. The deeper the fold, the more its sides taper.
    const extra = vertical ? box.height-box.width : box.width-box.height;
    const ink = phases[last].ink;
    const fold = Math.min(extra,travel,pinchWidth)*smooth(2*extra/travel)*ink;
    const taper = Math.min(room/4,fold*fold/travel)*ink;
    // A wide panel released mid-reveal keeps spreading briefly. Bound
    // both corrections so the sides never reverse at the shoulder.
    const coast = Math.min(room/4,Math.max(0,room-length),travel/2,pinchWidth)*(1-ink);
    for (let i=1;i<last;i++) {
      const phase = phases[i];
      if (!phase.pinch && phase.tip<=phase.round && !(fold && phase.ink<1) && phase.widen>=1) continue;
      // On a quick reversal let the drop stretch back toward the
      // button as the near edge returns, after the narrowest point.
      const stretch = i===1 ? 0 : phase.flex*(4*spread+6*recoil*(1-phase.carry))-recoil*phase.pinch;
      frames[i] = frame(i,smooth((last-i)*stepMs/(period/4)),stretch,fold,coast,taper);
    }
  }};
}

// The touch reference moves a single pill across stationary rows. Only
// the paint trails the contact. The destination owns the release at once.
const rowSpring = createSpring({duration:165});
const menuHoldMs = 200;
function rowMotion(panel,reduced) {
  const win = panel.ownerDocument.defaultView;
  const clock = motionClock(win);
  let flight,frame;
  const sample = now => rowSpring.sample(flight.from,flight.to,flight.velocity,Math.max(0,now-flight.start));
  function stop() {
    if (!flight) return;
    clock.reset();
    clock.cancel(frame);
    flight = undefined;
    panel.removeAttribute("data-gl-glide");
    panel.style.removeProperty("--gl-menu-box");
    panel.style.removeProperty("--gl-menu-radius");
    panel.style.removeProperty("--gl-menu-shift");
  }
  function paint(time) {
    const {value,velocity} = sample(clock.frame(time));
    const offset = value-flight.to;
    if (reduced.matches || (Math.abs(offset)<.1 && Math.abs(velocity)<4)) return stop();
    panel.style.setProperty("--gl-menu-shift",offset.toFixed(2)+"px");
    // A moving backdrop may already have queued a paint. Join its batch so
    // the glass and the moving highlight see the same presentation time.
    frame = clock.request(paint);
  }
  return (previous,next,bounds,stamp,zoom) => {
    if (!previous || !next || !bounds || reduced.matches) return stop();
    // Read geometry only on a change of row. Reversing during a slide
    // inherits the visible center and speed, including across a divider.
    bounds = menuRect(bounds,zoom);
    const rect = menuRect(next.getBoundingClientRect(),zoom);
    const center = r => (r.top+r.bottom)/2;
    const start = clock.input(stamp);
    const point = flight ? sample(start) : {value:center(menuRect(previous.getBoundingClientRect(),zoom)),velocity:0};
    if (flight) clock.cancel(frame);
    flight = {start,from:point.value,velocity:point.velocity,to:center(rect)};
    const x = rect.left-bounds.left-panel.clientLeft;
    const y = rect.top-bounds.top-panel.clientTop;
    const box = [y,panel.clientWidth-x-rect.width,panel.clientHeight-y-rect.height,x];
    // A keyboard-opened menu keeps compact rows even when the next
    // input is a pen or finger. Match its landing shape without resizing.
    panel.style.setProperty("--gl-menu-radius",win.getComputedStyle(next).borderRadius);
    panel.style.setProperty("--gl-menu-box",box.map(v=>v+"px").join(" "));
    panel.setAttribute("data-gl-glide","");
    paint(win.performance.now());
  };
}

// A finger can slide across a short list without moving keyboard focus.
// Leave overflowing menus to native scrolling and preserve pinch zoom.
function trackRows(panel,signal,reduced,onResize,motion,branchMotion) {
  const win = panel.ownerDocument.defaultView;
  const glide = rowMotion(panel,reduced);
  const row = node => node?.closest?.('button[role^="menuitem"]');
  const revealing = () => {
    const animation = motion();
    return animation?.effect.target===panel && animation.playState!=="finished" ? animation : undefined;
  };
  const withinPanel = () => panel.clientHeight > 0 && panel.scrollHeight <= panel.clientHeight &&
    panel.scrollWidth <= panel.clientWidth;
  function fits() {
    if (withinPanel()) return true;
    // A sideways branch transition can inflate scrollWidth temporarily.
    // ResizeObserver will not fire when that transform settles.
    const effect = branchMotion()?.effect, branch = effect?.target;
    if (!branch || !panel.contains(branch)) return false;
    effect.target = null;
    try { return withinPanel(); }
    finally { effect.target = branch; }
  }
  let start, bounds, zoom, direction, active, owner, point, frame, choices, light, handoff, opening;
  function measurePress() {
    bounds = panel.getBoundingClientRect();
    zoom = panel.currentCSSZoom || 1;
    direction = win.getComputedStyle(panel).direction;
  }
  // Mirroring can change row contents without moving the outer rectangle.
  const matchesPress = () => sameBox(bounds,panel.getBoundingClientRect()) &&
    direction===win.getComputedStyle(panel).direction;
  // The expanding mask can expose a button before its label appears.
  const hiddenInk = () => revealing() && parseFloat(win.getComputedStyle(panel).getPropertyValue("--gl-menu-ink"))===0;
  const hit = event => {
    // Firefox can still hit the row inside a shadow root when a newer
    // popover covers the host. Check the full path for preview and lift.
    if (hiddenInk()) return;
    const item = choiceAt(panel,event.clientX,event.clientY);
    if (!item?.matches('[role^="menuitem"]:enabled') || !panel.contains(item) || disabledRegion(item,true)) return;
    return item;
  };
  function highlight(next) {
    if (next===active) return;
    glide(active,next,bounds,point?.timeStamp,zoom);
    active?.removeAttribute("data-gl-preview");
    active = next;
    active?.setAttribute("data-gl-preview","");
  }
  // A quick slide can outrun the opening clip. A finger held over
  // the destination sends no further pointermove when the row appears.
  // Hit-test only visible ink and stop as soon as the row is exposed.
  function follow() {
    frame = undefined;
    if (!point || !panel.isConnected) return;
    highlight(hit(point));
    if (!active && revealing()?.playState==="running") frame = win.requestAnimationFrame(follow);
  }
  function preview(event) {
    if (frame!=null) win.cancelAnimationFrame(frame);
    point = {clientX:event.clientX,clientY:event.clientY,timeStamp:event.timeStamp};
    follow();
    // The soft light follows the contact across row boundaries. Reuse
    // the press bounds and avoid repainting for subpixel finger jitter.
    const position = Math.round((event.clientX-bounds.left)/zoom)+"px "+Math.round((event.clientY-bounds.top)/zoom)+"px";
    if (position!==light) {
      panel.style.setProperty("--gl-menu-contact",position);
      light = position;
    }
  }
  function clear() {
    pendingTap = undefined;
    choices?.disconnect();
    choices = undefined;
    if (frame!=null) win.cancelAnimationFrame(frame);
    point = frame = undefined;
    highlight();
    panel.style.removeProperty("--gl-menu-contact");
    light = undefined;
    panel.removeAttribute("data-gl-sliding");
    start = bounds = undefined;
  }
  let rowGuard, pendingTap, revoked, launcher, activatedAt;
  // A compatibility click can trail a keyboard handoff or the next
  // row's release. A pen taking over the same row can still slide
  // away, so wait for its lift. Keyboard clicks have zero detail.
  function revokeTap() {
    if (!pendingTap) return;
    (revoked ??= new WeakSet()).add(pendingTap.item);
    pendingTap = undefined;
  }
  panel.addEventListener("click",event=>{
    const item = row(event.target);
    if (event.detail && revoked?.delete(item)) {
      event.preventDefault();
      event.stopImmediatePropagation();
    } else if (pendingTap && item===pendingTap.item) {
      if (event.detail) activatedAt = event.timeStamp;
      pendingTap = undefined;
    }
  },{signal,capture:true});
  const cancel = bindContact(panel,{
    signal,capture:false,
    begin(event,lifetime) {
      const item = row(event.target);
      if (event.pointerType!=="touch" || item!==pendingTap?.item) revokeTap();
      if (!item || !panel.contains(item)) return false;
      // A stationary hold can outlive the reveal. A touch beginning on
      // invisible ink never owns a row, even when this short panel fits.
      // The separate drag from the opener still follows emerging labels.
      if (hiddenInk() || item.matches(":disabled") || disabledRegion(item,true)) {
        event.preventDefault(); // Also block compatibility mousedown from focusing the row.
        return cancel();
      }
      start = item;
      choices = watchChoices(panel,cancel);
      // Mouse clicks and taps on a scrollable menu remain native, but
      // disabling and restoring the command must still revoke the press.
      if ((event.pointerType!=="touch" && event.pointerType!=="pen") ||
          !panel.hasAttribute("data-gl-slide") || !fits()) {
        revoked?.delete(item);
        return "native";
      }
      rowGuard = claimTouch(event,lifetime);
      measurePress();
      panel.setAttribute("data-gl-sliding","");
      preview(event);
    },
    move({axis,nativeClick},event) {
      if (nativeClick || (!axis && event.type!=="pointerup")) return;
      // A second finger press on the same row can turn into a slide.
      // The first click loses ownership as soon as that happens.
      if (axis) revokeTap();
      preview(event);
    },
    end({axis,touch,nativeClick},event) {
      if (nativeClick) {
        const valid = !choices.changed();
        clear();
        return valid;
      }
      const item = active;
      // A stylesheet can hide the pressed row without moving the panel
      // or changing an attribute watched by the command observer.
      const valid = item && !choices.changed() && panel.contains(start) && !start.disabled &&
        (item===start || canShowFocus(start)) && fits() && matchesPress();
      // WebKit can omit both clicks for two quick taps. Wait through the
      // second lift so a delayed first click, a scroll or cancellation
      // still wins. Only an unclaimed pair on the same row acts as a slide.
      const elapsed = event.timeStamp - pendingTap?.time;
      const repeat = touch && pendingTap?.item===item && elapsed>=0 && elapsed<menuHoldMs;
      const tap = !axis && !!valid && item===start && !repeat;
      if (tap) {
        revoked?.delete(item);
        rowGuard?.abort();
      }
      clear();
      if (tap && touch) pendingTap = {item,time:event.timeStamp};
      if ((axis || repeat) && valid) item.click();
      return tap;
    },
    cancel:clear,
  });
  const measure = entries => {
    const ready = fits();
    if (!ready && panel.hasAttribute("data-gl-sliding")) cancel();
    panel.toggleAttribute("data-gl-slide",ready);
    onResize(entries);
  };
  const size = new win.ResizeObserver(measure);
  function settleLift(keep) {
    if (!handoff || handoff.effect.target===keep) return;
    lifts.delete(handoff.effect.target);
    handoff.cancel();
    handoff = undefined;
    reduced.removeEventListener("change",settleLift);
  }
  function contract(opener,lift) {
    if (!(lift>1) || reduced.matches) return;
    settleLift();
    // Unwind the lift independently of activation. A native click can
    // arrive a frame later or never. Keep this clock through the reveal.
    const animation = handoff = opener.animate([{scale:String(lift)},{scale:"1"}],
      {duration:40,easing:"ease-in",composite:"add"});
    lifts.set(opener,animation);
    reduced.addEventListener("change",settleLift);
    animation.onfinish = animation.oncancel = () => {
      if (handoff===animation) settleLift();
    };
  }
  function interrupt(keep) {
    revokeTap();
    settleLift(keep);
    if (opening?.opener!==keep) opening = undefined;
    if (!owner && !start) return;
    // A keyboard handoff or a new branch owns the menu now. Disarm the
    // previous opener before cancelling its contact so its cancellation
    // cannot dismiss the new commands. Consume any late pointer click.
    const previous = owner;
    owner = undefined;
    previous?.cancel?.();
    cancel();
    clear();
  }
  function stop(keep) {
    interrupt(keep);
    size.disconnect();
    panel.removeAttribute("data-gl-slide");
  }
  // A long press starts on a scrollable row, before the menu exists.
  // Borrow that contact until lift. Never transfer it to a reopened menu.
  function hold() {
    if (!fits()) return;
    const token = owner = {};
    measurePress();
    function release() {
      if (owner!==token) return;
      owner = undefined;
      clear();
    }
    choices = watchChoices(panel,release);
    return {
      active:() => owner===token,
      move(event) {
        if (owner!==token) return;
        panel.setAttribute("data-gl-sliding","");
        preview(event);
      },
      end() {
        if (owner!==token) return;
        const item = active;
        const valid = item && !choices.changed() && fits() && matchesPress();
        release();
        if (valid) item.click();
      },
      cancel:release,
    };
  }
  // A single contact can reveal a menu, browse and invoke a command.
  // Bind to the opener since a finger retains capture through the reveal.
  function attach(opener,open,close) {
    let shown, timer, holdFrame, anchor, anchorDirection, pressure, peak, tapGuard, release, menuPress;
    const expanded = () => opener.getAttribute("aria-expanded")==="true";
    const isMenu = () => opener.hasAttribute("data-gl-menu-trigger");
    function anchored() {
      return sameBox(anchor,menuAnchor(opener)) && anchorDirection===win.getComputedStyle(opener).direction;
    }
    function settle() {
      pressure?.cancel();
      pressure = undefined;
    }
    function raised() {
      // A delayed hold timer can find WebKit measuring an already
      // finished, filled animation near its first scale. Its last
      // keyframe is known. Only sample the box during a partial lift.
      return pressure?.playState==="finished" ? peak :
        pressure && anchor.width>0 ? opener.getBoundingClientRect().width/anchor.width : 1;
    }
    function cancelHold() {
      if (holdFrame!=null) win.cancelAnimationFrame(holdFrame);
      if (timer!=null) win.clearTimeout(timer);
      holdFrame = timer = undefined;
    }
    function show() {
      cancelHold();
      if (owner!==grip || !menuPress || !isMenu()) return;
      const lift = raised();
      settle();
      if (shown || expanded() || opener.matches(':disabled,[aria-disabled="true"]') || !anchored()) return;
      // Focus moves synchronously inside open(). The same button may
      // already own a replacement menu by the time focus returns.
      owner = undefined;
      const transfer = opening = {opener};
      open();
      if (opening!==transfer) return;
      opening = undefined;
      if (signal.aborted || owner || !expanded()) return;
      if (transfer.cancelled) return close();
      shown = true;
      owner = grip;
      choices = watchChoices(panel,cancelOpener);
      measurePress();
      contract(opener,lift);
    }
    opener.setAttribute("data-gl-menu-trigger","");
    opener.addEventListener("keydown",preventReturnRepeat,{signal});
    signal.addEventListener("abort",()=>opener.removeAttribute("data-gl-menu-trigger"),{once:true});
    opener.addEventListener("contextmenu",event => {
      if (owner===grip && shown) event.preventDefault();
    },{signal});
    const cancelOpener = bindContact(opener,{
      signal,capture:false,
      begin(event,lifetime) {
        if (!(event.buttons&1)) return false;
        if (!["touch","pen"].includes(event.pointerType) || expanded()) return "native";
        // WKWebView can queue the second down before it clicks the row
        // and deliver it to the button exposed by that click. A press
        // begun after activation can re-grip the return immediately.
        if (event.pointerType==="touch" && opener===launcher && event.timeStamp<=activatedAt)
          return "disabled";
        tapGuard = claimTouch(event,lifetime,signal);
        owner = grip;
        const width = handoff?.effect.target===opener ? opener.getBoundingClientRect().width : 0;
        settleLift();
        release = 1;
        anchor = opener.getBoundingClientRect();
        anchorDirection = win.getComputedStyle(opener).direction;
        shown = false;
        menuPress = isMenu();
        opener.setAttribute("data-gl-menu-pressed","");
        // A busy frame can queue the entire press. Advance the lift and
        // hold together, keeping an overdue reveal cancellable by up.
        const elapsed = Number.isFinite(event.timeStamp) && event.timeStamp>=0 ?
          Math.min(menuHoldMs,Math.max(0,win.performance.now()-event.timeStamp)) : 0;
        // On both 27.3 devices the trigger is almost fully raised
        // at 120 ms. Ease symmetrically over the first 3/4 of the hold.
        if (!reduced.matches && opener.animate) {
          peak = 1+Math.min(.13,17/Math.max(1,anchor.width,anchor.height));
          pressure = opener.animate([
            {scale:String(anchor.width ? Math.max(1,width/anchor.width) : 1),easing:"cubic-bezier(.5,0,.5,1)"},
            {scale:String(peak),offset:.75},
            {scale:String(peak)},
          ],{duration:menuHoldMs,fill:"forwards",composite:"add"});
          if (elapsed) pressure.currentTime = elapsed;
          reduced.addEventListener("change",settle,{signal:lifetime});
        }
        // A status panel borrows the button's lift but opens on click.
        // Keep its tap alive even past the command menu's hold deadline.
        if (menuPress) {
          const remaining = menuHoldMs-elapsed;
          // Chromium can defer timers for 100 ms after dispatching touch.
          // Only poll during a late press, and never open before its deadline.
          if (remaining>=100) timer = win.setTimeout(show,remaining);
          else {
            const deadline = remaining ? event.timeStamp+menuHoldMs : 0;
            holdFrame = win.requestAnimationFrame(function check() {
              if (win.performance.now()<deadline) holdFrame = win.requestAnimationFrame(check);
              else show();
            });
          }
        }
        lifetime.addEventListener("abort",()=>{
          cancelHold();
          // Both release and capture loss end the contact before their
          // callbacks run. Read the visible scale before removing it.
          if (owner===grip && !shown) release = raised();
          settle();
          opener.removeAttribute("data-gl-menu-pressed");
        },{once:true});
      },
      move({axis},event) {
        if (!axis) return;
        if (!shown) {
          cancelHold();
          if (event.type!=="pointerup") show();
        }
        if (!shown || owner!==grip) return;
        panel.setAttribute("data-gl-sliding","");
        preview(event);
      },
      end({axis,nativeClick}) {
        if (nativeClick) return true;
        if (owner!==grip) return false;
        const item = active;
        owner = undefined;
        if (!shown) {
          if (expanded() || menuPress!==isMenu() || !anchored()) return false;
          contract(opener,release);
          if (!axis) tapGuard?.abort();
          return !axis;
        }
        const valid = expanded() && !choices.changed() && !opener.matches(':disabled,[aria-disabled="true"]') &&
          matchesPress() && anchored();
        clear();
        // A slide past the last command clears the highlight. The
        // menu stays available for a fresh choice or an outside tap.
        if (!valid) close();
        else if (axis && item) item.click();
        return false;
      },
      cancel(_stamp,interruption) {
        if (opening?.opener===opener) opening.cancelled = true;
        if (owner!==grip) return;
        owner = undefined;
        if (!shown) {
          if (interruption && release>1 && opener.isConnected && !expanded() && anchored())
            contract(opener,release);
          return;
        }
        clear();
        close();
      },
    });
    bindActivation(opener,signal,cancelOpener);
    const grip = {cancel:cancelOpener};
  }
  signal.addEventListener("abort",stop,{once:true});
  bindActivation(panel,signal,cancel);
  panel.addEventListener("keydown",preventReturnRepeat,{signal});
  return {stop,attach,hold,interrupt,settleLift,watch(keep) {
    interrupt(keep);
    launcher = keep;
    activatedAt = undefined;
    measure();
    size.observe(panel);
  }};
}

// Commands and focus are released immediately. Only an empty surface
// returns to the button. Never retain the command nodes or their labels.
export function menuMotion(panel,signal,keys=panel,onSize) {
  const win = panel.ownerDocument.defaultView;
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  let running, branch, origin, returning;
  // A fling can outlive the menu. The inert return is fixed in the top
  // layer, so carry its outline with the button until the fade finishes.
  function followReturn({button,shell,source,box}) {
    const events = new AbortController();
    const movement = menuMovement(follow);
    function follow() {
      const anchor = menuAnchor(button);
      if (!button.isConnected || anchor.width!==source.width || anchor.height!==source.height) return stop();
      if (sameBox(anchor,returning.source)) return;
      const left = box.left+(anchor.left-source.left);
      const top = box.top+(anchor.top-source.top);
      const zoom = shell.currentCSSZoom || 1;
      shell.style.left = left/zoom+"px";
      shell.style.top = top/zoom+"px";
      // Re-grip compares both boxes before reversing the current phase.
      returning.source = anchor;
      returning.box = new DOMRect(left,top,box.width,box.height);
      movement.watch(button,anchor);
    }
    movement.watch(button,source);
    events.signal.addEventListener("abort",movement.clear,{once:true});
    watchMenuAnchor(button,events.signal,follow);
    return events;
  }
  function reposition(source,detached=false) {
    if (!origin) return;
    const {source:anchor,box:before,button} = origin;
    const box = panel.getBoundingClientRect();
    origin.source = source;
    origin.box = box;
    // Scrolling usually translates the menu and trigger together. Keep
    // the same clip and clock, but return to their new screen position.
    if (origin.detached===detached && before.width===box.width && before.height===box.height &&
        anchor.width===source.width && anchor.height===source.height &&
        anchor.left-before.left===source.left-box.left && anchor.top-before.top===source.top-box.top) return;
    if (origin.detached!==detached) {
      origin.detached = detached;
      origin.fade?.cancel();
      button.toggleAttribute("data-gl-menu-covered",!detached);
    }
    // An edge clamp or rotation changes the shoulder during the reveal.
    // Replace its shape without skipping ahead to the settled commands.
    // A settled menu only needs a new path if it animates back.
    origin.path = undefined;
    if (running?.effect.target===panel && running.playState!=="finished") {
      origin.path = reveal(panel,box,source);
      running.effect.setKeyframes(origin.path.frames);
    }
  }
  const rows = trackRows(panel,signal,reduced,entries => {
    // A changed command label or text scale can flip the panel above
    // its button. Reposition first so the new mask uses the final box.
    if (entries && onSize) return onSize();
    // A nested menu may be shorter than its parent. Save its outline
    // before dismissal even if the dialog closes before the return.
    if (origin) reposition(origin.source,origin.detached);
  },() => running,() => branch);
  function settle() {
    reduced.removeEventListener("change",settle);
    branch?.cancel();
    branch = undefined;
    running?.cancel();
    running = undefined;
    returning?.events?.abort();
    returning?.fade?.cancel();
    returning?.shell.remove();
    returning = undefined;
    origin?.fade?.cancel();
  }
  function stop(keep) {
    settle();
    rows.settleLift(keep);
    origin?.button?.removeAttribute("data-gl-menu-covered");
    origin = undefined;
  }
  function play(node,frames,sampled = false,elapsed = 0) {
    if (signal.aborted || reduced.matches || !node.animate) return;
    const timing = win.CSS.supports("animation-timing-function",standard.easing) ? standard :
      {duration:standard.duration,easing:"cubic-bezier(.2,.8,.25,1)"};
    const animation = node.animate(frames,sampled ? standard.duration : timing);
    if (elapsed) animation.currentTime = elapsed;
    if (node===panel) running = animation;
    else branch = animation;
    reduced.addEventListener("change",settle);
    animation.onfinish = animation.oncancel = () => {
      if (running===animation) running = undefined;
      if (branch===animation) branch = undefined;
      if (!running && !branch) reduced.removeEventListener("change",settle);
    };
  }
  signal.addEventListener("abort",stop,{once:true});
  // Modal autofocus can match :focus-visible even on a touchscreen.
  // Keep real focus for accessibility and expose it on menu navigation.
  const keyboard = () => panel.removeAttribute("data-gl-menu-direct");
  // Command bars capture navigation on their root before it can
  // reach the popup, including when focus is still on the trigger.
  keys.addEventListener("keydown",event=>{
    // Shift before Shift+Tab, IME input and host shortcuts must not
    // jump a partly revealed menu to its fully open outline.
    const {key} = event;
    if (event.keyCode===229 || !dialogNavigation(event)) return;
    if (key==="Escape") return keyboard();
    if (key.length!==1 && !key.startsWith("Arrow") && !["Home","End","Enter","Tab"].includes(key)) return;
    rows.interrupt(key==="Tab" ? origin?.button : undefined);
    if (!panel.hasAttribute("data-gl-menu-direct")) return;
    // A keyboard handoff must expose the focused command immediately.
    // Tab can dismiss the menu from the current visible outline.
    keyboard();
    if (key!=="Tab" && running?.effect?.target===panel) {
      running.finish();
      origin?.fade?.finish();
    }
  },{capture:true,signal});
  signal.addEventListener("abort",keyboard,{once:true});
  return {
    attach:rows.attach,
    hold:rows.hold,
    stop(reason,next) {
      keyboard();
      const from = origin;
      // During the first 40 ms the trigger still carries the press.
      // Let its existing contraction finish even if the returning panel
      // has little or no distance left. Never carry it to a moved anchor.
      const trigger = from?.button;
      const canReturn = from && !next && !signal.aborted && !reduced.matches && panel.animate && panel.isConnected &&
        reason!=="destroy" && reason!=="anchorHidden" && reason!=="error" &&
        (!trigger || (trigger.isConnected && sameBox(menuAnchor(trigger),from.source)));
      const keep = canReturn && lifts.has(trigger) ? trigger : next;
      rows.stop(keep);
      // Switching commands reuses this panel immediately. Retire the
      // old reveal without cancelling the incoming button's contraction
      // or constructing a return shell that could never be presented.
      if (next) return stop(next);
      const elapsed = running?.effect?.target===panel ?
        Math.min(standard.duration,running.currentTime ?? 0) : standard.duration;
      // Keep the painted outline between the sampled frames.
      // Read it before cancelling the reveal. A closed dialog may have
      // already discarded its mask, in which case use the nearest sample.
      let first;
      if (canReturn && elapsed>0 && elapsed%stepMs) {
        const {clipPath,opacity,filter} = win.getComputedStyle(panel);
        if (clipPath!=="none") first = {clipPath,opacity,filter,offset:0};
      }
      stop(keep);
      if (!canReturn || elapsed<=0) return;
      const {button,box,source,path = reveal(panel,box,source)} = from;
      const end = first ? elapsed/stepMs : Math.round(elapsed/stepMs);
      if (!end) return;
      const shell = panel.ownerDocument.createElement("div");
      if (!shell.showPopover) return;
      shell.className = "gl-menu-return";
      shell.inert = true;
      shell.setAttribute("aria-hidden","true");
      shell.popover = "manual";
      const local = menuRect(box,panel.currentCSSZoom || 1);
      Object.assign(shell.style,{pointerEvents:"none",left:local.left+"px",top:local.top+"px",
        width:local.width+"px",height:local.height+"px"});
      panel.after(shell);
      returning = {shell,button,source,box,end,path};
      // Closing is unconditional, even if a beforetoggle listener
      // vetoes the decoration, detaches the host or reopens the menu.
      try { shell.showPopover(); }
      catch { shell.remove(); }
      if (returning?.shell!==shell || !shell.matches(":popover-open")) {
        shell.remove();
        if (returning?.shell===shell) returning = undefined;
        return;
      }
      // Start a quick dismissal at the currently visible outline. No
      // flash of the fully open panel if the finger released early.
      if (button) path.release(end);
      const reverse = first ? [first] : [];
      for (let i=Math.floor(end);i>=0;i--) {
        const {clipPath,opacity,filter} = path.frames[i];
        reverse.push({clipPath,opacity,filter,offset:1-i/end});
      }
      const timing = button ? triggerReturn(win,end) : {duration:Math.min(240,end*(stepMs*.7)),easing:"ease-out"};
      running = shell.animate(reverse,timing);
      // Return the trigger ink as the lens reaches it. Use the same
      // clock as the shell and let the underlying opacity win at rest.
      if (button && !from.detached) {
        // An early reversal starts partway through the opener fade. Keep
        // that fraction even when the button has its own resting opacity.
        const fade = end*stepMs < 55 ?
          [{opacity:Number(win.getComputedStyle(button).opacity)*(1-end*stepMs/55)},{offset:1}] :
          [{opacity:0,offset:0},{opacity:0,offset:1-55/(end*stepMs)},{offset:1}];
        returning.fade = button.animate?.(fade,timing);
        returning.events = followReturn(returning);
      }
      const animation = running;
      animation.onfinish = animation.oncancel = () => { if (running===animation) stop(button); };
      reduced.addEventListener("change",settle);
    },
    reposition,
    open(source,button,detached=false) {
      // Reverse at the *painted* point of the return curve. A changed
      // command list is always rebuilt, even when the outline still fits.
      const previous = returning;
      const progress = previous && running?.effect.getComputedTiming().progress;
      stop(button);
      rows.watch(button);
      // The first visible frame of a SwiftUI Menu on macOS already has
      // its full command list. Point anchors also come from Shift+F10
      // and right clicks. Decide from the opener, not the anchor shape.
      const touch = panel.hasAttribute("data-touch") || panel.hasAttribute("data-gl-touch");
      panel.toggleAttribute("data-gl-menu-direct",touch);
      if (!touch) return;
      const box = panel.getBoundingClientRect();
      // Reduce Motion skips the transition, but the open glass still
      // replaces the trigger. Keep its anchor through preference changes.
      origin = {button,source,box,detached};
      if (reduced.matches || !panel.animate) {
        if (button && !detached) button.setAttribute("data-gl-menu-covered","");
        return;
      }
      const elapsed = progress!=null && button===previous.button &&
        sameBox(source,previous.source) && sameBox(box,previous.box) ?
        previous.end*stepMs*(1-progress) : 0;
      const path = elapsed ? previous.path : reveal(panel,box,source);
      // A row context menu has a point origin and no button. Preserve
      // that geometry too so dismissal can return to the original touch.
      origin.path = path;
      if (button && !detached) {
        // Keep the opener visible through the first transparent frame.
        // Draw its existing ink in place until the new surface covers it.
        const fade = elapsed<55 ?
          button.animate?.([{opacity:win.getComputedStyle(button).opacity},{opacity:0}],55) : undefined;
        if (fade && elapsed) fade.currentTime = elapsed;
        origin.fade = fade;
        button.setAttribute("data-gl-menu-covered","");
      }
      play(panel,path.frames,true,elapsed);
    },
    branch(menu,back) {
      rows.watch();
      // Rows can change while their enclosing outline is still expanding.
      // A fast Back replaces the rows in the same moving container. Keep
      // its remaining travel instead of jumping to the opposite edge.
      if (reduced.matches || (branch?.effect.target===menu && branch.playState!=="finished")) return;
      const direction = (win.getComputedStyle(menu).direction === "rtl") !== back ? -1 : 1;
      play(menu,[{translate:direction*12+"px",opacity:.2},{translate:"0px",opacity:1}]);
    },
  };
}
