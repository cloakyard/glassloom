import {mountGlassButton} from "./button.mjs";
import {contactParent,disabledRegion,exposedAt,trackComposition,watchGesture} from "./contact.mjs";
import {tabAccessory,tabNavigation} from "./editor-space.mjs";
import {tabDockLayers} from "./dock-lens.mjs";
import {availableArea,verticalScale} from "./editing-viewport.mjs";
import {createSpring,motionClock} from "./spring.mjs";
import {editorLayer} from "./surface.mjs";

// One reversible coordinate drives the departing tab rail, search outline,
// caption and return control. Never integrate from the last display frame.
export function searchTransition(spring) {
  const {duration=400,bounce=.09} = spring ?? {};
  const opening = createSpring({duration,bounce});
  // Close and the detached iPad field both cross halfway near 90 ms.
  // Neither needs the impulse that launches Search from the tab rail.
  const fromRest = spring?.duration===undefined ? createSpring({duration:360,bounce}) : opening;
  // Compact Back has no keyboard to dismiss. Its field reaches the
  // midpoint in 61–63 ms in the iPhone taps. Use the ordinary motion
  // for a reversal, a wide toolbar or a developer-supplied duration.
  const compactBack = spring?.duration===undefined
    ? createSpring({duration:260,bounce:spring?.bounce ?? .18}) : opening;
  let wave = opening, rebound = false, landing = Infinity;
  // On the compact bar, pressure launches the leading edge immediately.
  // The trailing edge tucks inward, then relaxes on a slower clock.
  const peak = duration/4, ramp = duration*(42.5/400);
  let pull = 0, rate = 0, impulse = false;
  let start = 0, from = 0, speed = 0, target = 0, moving = false;
  function sample(time, reduce = false) {
    if (moving && !reduce) {
      let elapsed = Math.max(0,time-start);
      // Join the spring at unit speed and zero clock acceleration.
      // Apply the time map's derivative to both edges before any reversal.
      let scale = 1;
      if (impulse && elapsed < ramp) {
        const t = elapsed/ramp, rest = 1-t, power = t*t*t*t;
        elapsed *= power*(1+rest*(4+10*rest));
        scale = power*(1+rest*(4+70*rest));
      }
      const state = wave.sample(from,target,speed,elapsed);
      const tail = wave.sample(pull,0,rate,elapsed);
      if (impulse && elapsed < 5*peak) {
        const phase = elapsed/peak, envelope = Math.exp(2*(1-phase));
        tail.value += phase*phase*envelope;
        tail.velocity += 2000*phase*(1-phase)*envelope/peak;
      }
      state.velocity *= scale;
      tail.velocity *= scale;
      // The first negative lobe carries the rail about 4 px past rest.
      // Stop before the next crossing could briefly reopen the field.
      if (elapsed<landing && (Math.abs(state.value-target) > .0005 || Math.abs(state.velocity) > .005 ||
          Math.abs(tail.value) > .001 || Math.abs(tail.velocity) > .01)) {
        const recoil = rebound ? Math.min(4,Math.max(0,-360*state.value)) : 0;
        return {...state,pull:tail.value,rate:tail.velocity,moving:true,recoil};
      }
    }
    moving = false;
    return {value:target,velocity:0,pull:0,rate:0,moving};
  }
  function to(next,time,reduce = false,fromButton = false) {
    const state = sample(time,reduce);
    if (next === target) return state;
    start = time;
    from = state.value;
    const toolbar = fromButton && spring?.duration===undefined && spring?.bounce===undefined;
    impulse = !!next && !state.moving && !toolbar;
    wave = impulse || state.moving ? opening : !next && fromButton ? compactBack : fromRest;
    rebound = (wave===compactBack && wave!==opening && spring?.bounce===undefined) || !!state.recoil;
    speed = impulse ? wave.omega*1.1 : state.velocity;
    // Dismissing a re-open while the cap is still compressed can leave
    // only a few milliseconds to rest. Stop there even on a skipped frame.
    landing = next || !rebound ? Infinity : from<0 ? wave.firstZero(from,speed) : 375;
    pull = state.pull;
    rate = state.rate;
    target = next;
    moving = !!wave.omega && !reduce;
    return sample(time,reduce);
  }
  // Only a new edit during keyboard dismissal needs a separate clock.
  // Preserve the original Close trajectory, even across skipped frames.
  function departure() {
    const curve = wave, origin = from, velocity = speed, since = start;
    const end = since + curve.firstZero(origin,velocity);
    return time=>{
      if (time>=end) return 0;
      const state = curve.sample(origin,0,velocity,Math.max(0,time-since));
      return Math.abs(state.velocity)>.005 || state.value>.0005 ? state.value : 0;
    };
  }
  return {sample,to,departure};
}

// A search tab can be selected before the insertion point is active.
// Keep one real input across both presentations. The keyboard can move
// the whole bar without restarting the spring or changing the selection.
export function mountTabSearch(root, dock, {invalidate=()=>{},onChange=()=>{},
  activation="select",layout="automatic",wideClose=false,results,spring={},...lens} = {}) {
  const rail = root.querySelector(":scope > [data-gl-tab-rail]");
  const bar = dock.indicator?.parentElement;
  const field = root.querySelector(":scope > [data-gl-search-field]");
  const input = field?.querySelector("input");
  const open = field?.querySelector("button");
  const back = root.querySelector(":scope > button[data-gl-search-back]");
  const close = root.querySelector(":scope > button[data-gl-search-close]");
  if (typeof wideClose!=="boolean" || !["automatic","compact"].includes(layout) || !bar || bar.parentElement !== rail || !input || !["select","focus"].includes(activation) ||
      ![open,back,close].every(el=>el?.matches("button[type=button]:not(.gl-button)") &&
        el.childElementCount===1 && el.firstElementChild.tagName==="SPAN") ||
      root.hasAttribute("data-gl-tab-search"))
    throw new TypeError("Expected an adaptive dock, a search field, three button faces and select or focus activation");
  const win = root.ownerDocument.defaultView, doc = root.ownerDocument;
  const fold = searchTransition(spring), edit = searchTransition(spring), clock = motionClock(win);
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  const events = new AbortController(), {signal} = events;
  const composing = trackComposition(root,signal);
  const original = [bar,input,open,back,close].map(el=>[el,el.inert]);
  const expanded = open.getAttribute("aria-expanded");
  const vars = ["--gl-search-fold","--gl-search-edit","--gl-search-shift","--gl-search-pull","--gl-search-grip","--gl-search-back-lift","--gl-search-recoil"];
  const styles = vars.map(name=>[name,root.style.getPropertyValue(name),root.style.getPropertyPriority(name)]);
  let resizing = 0, wide = false, frame = 0, value = 0, focus = 0, pull = 0, grip = 0, stage = "tabs", shift = 0;
  let releaseShift = 0, releaseFrom = 0, departure, clearance = 0, backLift = 0, recoil = 0;
  let backCovered, closeCovered;
  const live = () => !signal.aborted;
  const traveling = () => value>0 || (!wide && recoil>0);
  const idle = () => live() && !traveling();
  const row = () => live() && (wide ? focus===0 : !traveling());
  // On the tablet Search shares the plate. Preserve the last real tab
  // for return while its visible selection moves to the end slot.
  const tabs = tabDockLayers(dock,{...lens,enabled:()=>row() && (lens.enabled?.() ?? true)},
    ()=>wide ? {button:back,progress:value} : null);
  const slot = tabAccessory.get(dock.indicator);
  if (slot) {
    slot.current = ()=>wide && stage==="selected" && value===1 ? back : null;
    signal.addEventListener("abort",()=>{
      delete slot.current;
      slot.setWide(undefined);
      slot.cancel();
    },{once:true});
    // The tab list already interrupts holds on its own keyboard input.
    // Back, Close and the editor are siblings outside that list.
    root.addEventListener("keydown",e=>{
      if (!bar.contains(e.target)) slot.cancel(e.timeStamp);
    },{signal});
  }
  // Pointer release can schedule a paint before the following click
  // launches Search. Keep the transition between the button step and
  // its surface paint, including when a held cap starts to settle.
  function queue() {
    if (!frame && live()) frame = clock.request(advance);
  }
  const feedback = {navigation:true,invalidate(){ queue(); invalidate(); }};
  const trigger = mountGlassButton(open,feedback);
  // A held Back or Close must relinquish its press and still let the
  // dock dismiss Search on the same Escape. Its late lift does nothing.
  const dismissButton = {...feedback,escapeOwner:root};
  const cancel = mountGlassButton(close,dismissButton);
  const previous = mountGlassButton(back,dismissButton);
  const buttons = [trigger,cancel,previous];
  // During travel the rail clips a fixed-size tab row. Drawing its
  // shrinking outline separately keeps hit testing and glyphs unscaled.
  const when = (layer,test) => ({...layer,enabled:()=>test() && (layer.enabled?.() ?? true)});
  const layers = [
    ...tabs.map(layer=>when(layer,row)),
    when(editorLayer(rail,lens.finish),()=>live() && !wide && traveling() && value<1),
    when(trigger.layer,()=>idle() && !wide),
    {...when(editorLayer(field,lens.finish),()=>live() && traveling()),
      needsFrame:()=>live() && !!frame},
    when(previous.layer,()=>live() && !wide && value>=1 && focus<1),
    when(cancel.layer,()=>live() && (!wide || wideClose) && focus>0),
  ];
  function draw(a,b,now) {
    const next = Math.min(1.02,Math.max(0,a.value));
    const editing = Math.min(1,next,Math.max(0,b.value));
    const tuck = Math.max(0,Math.min(next*2,a.pull));
    if (releaseFrom) {
      const remaining = reduced.matches ? 0 : Math.max(0,departure ? departure(now) : b.value);
      const offset = releaseShift*Math.min(1,remaining/releaseFrom);
      place(clearance ? Math.max(clearance,offset) : offset);
      if (!remaining) {
        releaseFrom = 0;
        departure = undefined;
      }
    }
    // The compact field replaces the pressed face. Inherit its actual
    // expansion until the field takes the label, without a layout read.
    const carry = next>0 && next<.5 ? (trigger.scale-1)*(1-2*next)**2 : 0;
    // The raised Back face hands its lift to the opening rail. Taper
    // to zero before the destinations can accept any input.
    const lift = stage==="tabs" && !wide ? Math.max(0,previous.scale-1)*Math.max(0,2*next-1) : 0;
    // Register the next geometry update before the surface's paint.
    if (a.moving || b.moving || departure || buttons.some(button=>button.layer.needsFrame())) queue();
    const extra = a.recoil ?? 0;
    if (next===value && editing===focus && carry===grip && lift===backLift &&
        (wide || (tuck===pull && extra===recoil))) {
      pull = tuck;
      recoil = extra;
      return;
    }
    const wasTraveling = traveling();
    if (extra!==recoil) {
      recoil = extra;
      if (!wide) root.style.setProperty(vars[6],recoil+"px");
    }
    if (lift!==backLift) {
      backLift = lift;
      root.style.setProperty(vars[5],String(lift));
    }
    if (carry!==grip) {
      grip = carry;
      root.style.setProperty(vars[4],String(grip));
    }
    // Only the compact field tucks its trailing edge. Keep sampling the
    // spring for a resize, but don't repaint a settled tablet for it.
    const moved = next!==value || editing!==focus;
    if (pull!==tuck) {
      pull = tuck;
      if (!wide) root.style.setProperty(vars[3],String(pull));
    }
    if (next!==value) root.style.setProperty(vars[0],String(next));
    if (editing!==focus) root.style.setProperty(vars[1],String(editing));
    value = next;
    focus = editing;
    if (wasTraveling!==traveling()) root.toggleAttribute("data-gl-search-travel",traveling());
    if (moved) targets();
    invalidate();
  }
  function advance(time) {
    frame = 0;
    const now = clock.frame(time);
    draw(fold.sample(now,reduced.matches),edit.sample(now,reduced.matches),now);
  }
  // Match the opacity thresholds in editor.css. A returning destination
  // rejoins the tab order when its rail reappears. Back and Close receive
  // keyboard focus immediately but only accept a new pointer when visible.
  function targets() {
    const hidden = stage==="editing" || (wide ? focus>=.5 : stage==="selected" || value>=.5);
    if (bar.inert!==hidden) bar.inert = hidden;
    const covered = wide ? value===0 || focus>=.5 : 3*value<=2+focus;
    if (covered!==backCovered) {
      backCovered = covered;
      back.toggleAttribute("data-gl-search-covered",covered);
    }
    if ((focus===0)!==closeCovered) {
      closeCovered = focus===0;
      close.toggleAttribute("data-gl-search-covered",closeCovered);
    }
  }
  function semantics(previousStage) {
    targets();
    open.inert = stage!=="tabs";
    // The field is live in both Search stages. A host may make it inert
    // while editing. Keep that lock through dismissal and layout changes.
    if (stage==="tabs" || previousStage==="tabs") input.inert = stage==="tabs";
    back.inert = stage!=="selected";
    close.inert = stage!=="editing" || (wide && !wideClose);
    close.toggleAttribute("data-gl-search-hidden",wide && !wideClose);
    open.setAttribute("aria-expanded",String(stage!=="tabs"));
    root.dataset.glTabSearch = stage;
    if (stage==="editing") {
      if (wide) observeEditor();
      else watchEditor.disconnect();
    }
  }
  // Account for an overlay keyboard OR a reduced visual viewport once.
  // Use the unshifted bar to avoid feedback on successive resize events.
  function place(next) {
    if (next===shift || (next!==0 && Math.abs(next-shift)<.1)) return;
    shift = next;
    root.style.setProperty(vars[2],-shift+"px");
    invalidate();
  }
  function crossesEditor(keys,rect) {
    if (!keys.width || keys.left>=rect.right || keys.right<=rect.left) return false;
    if (!wide) return true;
    // Test the settled wide editor even during expansion. It occupies
    // 280 px plus the optional Close and gap, inset 10 px from the end.
    const unit = rect.width/root.clientWidth;
    const reach = (10 + 280 + (wideClose ? 52 : 0))*unit;
    return win.getComputedStyle(root).direction==="rtl"
      ? keys.left<rect.left+reach && keys.right>rect.left+10*unit
      : keys.right>rect.right-reach && keys.left<rect.right-10*unit;
  }
  function fit() {
    if (!live()) return;
    // A panning WebKit viewport already supplies most of the travel.
    // Relax only our correction as the keyboard leaves. An overlay
    // keyboard instead gives the bar its entire displacement here.
    const unzoomed = (win.visualViewport?.scale ?? 1)===1;
    if (releaseFrom && !wide && unzoomed && stage!=="editing") return;
    let next = 0;
    if (stage==="editing" && unzoomed) {
      const rect = root.getBoundingClientRect();
      // WebKit can pan client rects with the keyboard and still report a
      // visual offset. In client coordinates the top is pageTop - scrollY.
      // Other engines already satisfy that identity, so pan stays zero.
      const view = win.visualViewport;
      const pan = view?.pageTop == null ? 0 :
        Math.max(0,Math.min(view.offsetTop,view.offsetTop + win.scrollY - view.pageTop));
      const keys = win.navigator.virtualKeyboard?.boundingRect;
      const top = view?.offsetTop ?? 0, left = view?.offsetLeft ?? 0;
      const end = top + (view?.height ?? win.innerHeight);
      // A floating keyboard can leave the editor unobstructed even when
      // it covers part of the tab rail. Fit the viewport first in that case.
      const floating = keys?.height && (keys.bottom<end || keys.left>left ||
        keys.right<left+(view?.width ?? win.innerWidth));
      const area = floating ? {top,bottom:end} : availableArea(win);
      const bottom = area.bottom - pan;
      // Undo the previous translation in viewport pixels before finding
      // the new clearance. Otherwise repeated keyboard updates amplify it.
      const scale = verticalScale(root,rect);
      const offset = shift*scale;
      const railBottom = rect.bottom + offset;
      // Only a bottom dock may give back excess browser pan. An inline
      // field or a tablet toolbar should never chase the keyboard down.
      // While compensating for WebKit's pan, the unshifted dock can
      // scroll above that band. Keep its anchor until the pan recedes.
      const docked = !wide && (railBottom >= bottom - rect.height || (pan>0 && shift<0));
      // The compact field sits seven pixels inside the resting rail.
      const inset = wide ? 0 : 7*scale;
      next = Math.max(docked ? -pan : 0,Math.min(rect.top+offset-area.top+pan,railBottom-inset-bottom+8))/scale;
      if (floating && crossesEditor(keys,rect)) {
        // Take the shorter displacement that keeps the editor visible.
        const lower = railBottom-inset-next*scale;
        const upper = rect.top+offset+inset-next*scale;
        const up = lower-keys.top+8, down = keys.bottom-upper+8;
        if (up>0 && down>0) {
          if (lower+down<=bottom && (down<up || upper-up<top-pan)) next -= down/scale;
          else next += Math.min(up,Math.max(0,upper-top+pan))/scale;
        }
      }
      // Focus can return before the next keyboard geometry event. Keep
      // descending until an actual obstruction takes over.
      if (departure && !wide && !pan && !floating && railBottom<=bottom+.1) {
        // A flush host still needs the last pixel of editing clearance.
        clearance = next;
        return;
      }
    }
    releaseFrom = 0;
    departure = undefined;
    place(next);
  }
  // The two controls alternate inertness as part of the transition.
  // Check the shared ancestor for inertness and each control for both
  // inherited fieldset disabling and explicit accessibility state.
  const disabled = ':disabled, [aria-disabled="true" i]';
  const blocked = button=>!root.contains(button) || button.matches(":disabled") || disabledRegion(button,true);
  const unavailable = ()=>!root.contains(field) || !field.contains(input) || !field.contains(open) ||
    disabledRegion(field,true) || input.matches(disabled) || open.matches(disabled) ||
    (stage!=="tabs" && input.inert) || input.closest("[hidden]");
  // With no focus inside a shadow tree, distinguish a plain blur to
  // the document body from focus moving to another editor.
  const focusOwner = ()=>root.getRootNode().activeElement ?? doc.activeElement;
  // Removing a focused field need not dispatch focusout. A host can
  // also revoke it after a plain blur, with no new focus event at all.
  const watchEditor = new win.MutationObserver(()=>{
    if (!wide || stage!=="editing") return;
    const owner = focusOwner();
    if (owner!==input && owner!==close && (unavailable() || (wideClose && blocked(close))))
      change("selected",undefined,"outside");
  });
  const locks = {attributeFilter:["hidden","disabled","inert","aria-disabled"]};
  function observeEditor() {
    watchEditor.observe(root,{...locks,childList:true});
    watchEditor.observe(field,{...locks,childList:true,subtree:true});
    if (wideClose) watchEditor.observe(close,locks);
    // A host can hide an already blurred editor across a shadow boundary.
    // Check only its composed path, never sibling trees.
    for (let node=contactParent(root);node;node=contactParent(node))
      if (node.nodeType===1) watchEditor.observe(node,locks);
  }
  signal.addEventListener("abort",()=>watchEditor.disconnect(),{once:true});
  function change(next, stamp, reason) {
    // Leaving a wide editor restores the destinations even when the app
    // disabled Search during the edit. Keep new entry points gated.
    const transfer = reason==="resize";
    if (!live() || (next!=="tabs" && reason!=="outside" && !transfer && unavailable())) return;
    if (stage===next) {
      if (next==="editing" && root.getRootNode().activeElement!==input) input.focus({preventScroll:true});
      return;
    }
    const owner = focusOwner();
    const previousStage = stage, wasEditing = stage==="editing";
    if (wasEditing) {
      doc.removeEventListener("focusin",resumeFocus,true);
      watchEditor.disconnect();
    }
    stage = next;
    slot?.cancel(stamp);
    semantics(previousStage);
    const now = clock.input(stamp);
    if (next==="editing" && releaseFrom && !departure) departure = edit.departure();
    // Sample at the input time. There may have been no display frame
    // between the tab arriving and the user tapping the detached button.
    const toolbar = wide && stage==="editing" && previousStage==="selected" &&
      fold.sample(now,reduced.matches).value>=1;
    const b = edit.to(+(stage==="editing"),now,reduced.matches,toolbar);
    // On a wide bar the destination already has the selection lens.
    // At commit the separate Search cap disappears in one display step.
    // Sliding it back across the bar would paint a second magnifier.
    // Keep the field spring for a reversal, editing or explicit timing.
    const detached = reason==="tab" && wide && !b.moving && b.value===0 &&
      spring?.duration===undefined && fold.sample(now,reduced.matches).value===1;
    const backButton = stage==="tabs" && !wide && !wasEditing && !b.moving;
    const a = fold.to(+(stage!=="tabs"),now,reduced.matches || detached,backButton);
    if (wasEditing && !wide && shift && !releaseFrom) {
      releaseFrom = Math.max(0,b.value);
      releaseShift = shift;
    }
    if (wasEditing) clearance = 0;
    draw(a,b,now);
    // The first sample is still the rest position. Prime the surface
    // now so it sees the first displacement on the same display tick.
    if (frame) invalidate();
    if (next==="editing") {
      if (owner!==input) input.focus({preventScroll:true});
    } else if (transfer) {
      if (!blocked(back)) back.focus({preventScroll:true});
    } else if (!reason && (next==="selected" || owner===doc.body ||
        owner===input || owner===back || owner===close)) {
      // A visible destination can already own focus on a wide bar.
      (next==="tabs" ? open : back).focus({preventScroll:true});
    }
    if (next==="editing" || wasEditing) fit();
    if (live() && stage===next) onChange(stage);
  }
  semantics();
  win.visualViewport?.addEventListener("resize",fit,{signal});
  for (const target of [win,win.visualViewport]) {
    target?.addEventListener("scroll",fit,{signal,passive:true});
  }
  win.navigator.virtualKeyboard?.addEventListener("geometrychange",fit,{signal});
  function resize() {
    const next = layout==="automatic" && root.clientWidth>=700;
    // A hidden host is not a compact layout. Keep its wide focus-loss
    // policy until the browser has delivered blur and laid it out again.
    if (wide && !next && !root.getClientRects().length) return;
    slot?.setWide(next);
    if (next!==wide) {
      // A split pane can hide the current keyboard target. Only move
      // focus when that specific control becomes unavailable.
      const owner = focusOwner();
      const wasTraveling = traveling();
      wide = next;
      root.toggleAttribute("data-gl-search-wide",wide);
      if (pull) root.style.setProperty(vars[3],wide ? "0" : String(pull));
      if (recoil) root.style.setProperty(vars[6],wide ? "0px" : recoil+"px");
      if (wasTraveling!==traveling()) root.toggleAttribute("data-gl-search-travel",traveling());
      // Compact Search stays expanded when focus moves away. On widening,
      // honor an outside keyboard owner just as a wide focusout would.
      // A plain blur alone must not dismiss a usable editor.
      const outside = owner && owner!==doc.body && !root.contains(owner);
      if (wide && stage==="editing" && owner!==input && !(owner===close && wideClose) && (outside || unavailable())) {
        change("selected",undefined,owner===close ? "resize" : "outside");
        return;
      }
      semantics();
      if (owner===close && close.inert && stage==="editing") input.focus({preventScroll:true});
      if (bar.inert && bar.contains(owner) && stage==="selected") back.focus({preventScroll:true});
      invalidate();
    }
    fit();
  }
  resize();
  // The two rows also have different heights. Never write that height
  // during the observer delivery which detected a changed width.
  win.addEventListener("resize",resize,{signal});
  const size = new win.ResizeObserver(()=>{
    if (!resizing && live()) resizing = win.requestAnimationFrame(()=>{
      resizing = 0;
      if (live()) resize();
    });
  });
  size.observe(root);
  const select = stamp=>change(activation==="select" ? "selected" : "editing",stamp);
  const actions = [open,back,close];
  let tap, space, touch;
  // A keyboard action can replace a Search button with the input under a
  // resting finger. Stop only that revoked touch's compatibility sequence,
  // before a retargeted mousedown can focus the input or reopen Search.
  signal.addEventListener("abort",()=>touch?.abort(),{once:true});
  root.addEventListener("touchstart",down=>{
    if (down.touches.length!==1) return;
    touch?.abort();
    const button = down.target.closest("button");
    const point = down.touches[0];
    // On tablet dismissal, the row takes over from the editor. A finger
    // can catch the field before the row reappears, but touch adjustment
    // must not pull an empty-slot tap into it. Once the row is showing,
    // let destinations respond while the two Search caps finish landing.
    const returning = wide && stage==="selected" && focus>0;
    const missed = returning && !bar.contains(down.target) &&
      (focus<.5 || down.target!==input || !exposedAt(input,point.clientX,point.clientY));
    if (!missed && !actions.includes(button)) return;
    const id = point.identifier;
    const pending = touch = new AbortController();
    let revoked = missed || blocked(button);
    const check = missed ? null : watchGesture(button,pending.signal,()=>{ revoked = true; });
    function end(up) {
      if (![...up.changedTouches].some(point=>point.identifier===id)) return;
      check?.();
      pending.abort();
      if (revoked && up.type==="touchend" && up.cancelable) up.preventDefault();
    }
    for (const type of ["touchend","touchcancel"])
      root.addEventListener(type,end,{signal:pending.signal,capture:true,passive:false});
  },{signal,capture:true,passive:true});
  root.addEventListener("pointerdown",e=>{
    if (!e.isPrimary) return;
    tap = undefined;
    root.toggleAttribute("data-gl-search-touch",e.pointerType==="touch" || e.pointerType==="pen");
  },{signal,capture:true});
  root.addEventListener("pointerup",e=>{
    if (!e.isPrimary || e.pointerType!=="touch") return;
    const button = e.target.closest("button");
    if (actions.includes(button)) tap = {button,used:false};
  },{signal,capture:true});
  input.addEventListener("blur",()=>root.removeAttribute("data-gl-search-touch"),{signal});
  function activate(button,stamp) {
    if (blocked(button)) return;
    if (button===open) select(stamp);
    else change("tabs",stamp);
  }
  for (const button of actions) button.addEventListener("click",e=>{
    // One contact can own just one action, even if a compatibility
    // click arrives after keyboard activation and a return to tabs.
    if (tap?.button===button) {
      if (e.detail && tap.used) return;
      tap.used = true;
    }
    if (!e.defaultPrevented) activate(button,e.timeStamp);
  },{signal});
  // Chromium can clear :active from the last touched button during
  // a subsequent Space hold. Recover only an observed loss, after the
  // browser has had its normal click opportunity. Never synthesize one.
  const cancelSpace = ()=>{ space?.abort(); space = undefined; };
  signal.addEventListener("abort",cancelSpace,{once:true});
  const plainSpace = e=>e.isTrusted && e.key===" " && !e.defaultPrevented &&
    !composing(e) && !e.altKey && !e.ctrlKey && !e.metaKey && !e.shiftKey;
  root.addEventListener("keydown",down=>{
    if (down.repeat || !down.isTrusted) return;
    cancelSpace();
    const button = down.target, contact = tap;
    if (contact?.button!==button || !plainSpace(down) || blocked(button)) return;
    space = new AbortController();
    const opts = {signal:space.signal,capture:true};
    watchGesture(button,opts.signal,cancelSpace);
    button.addEventListener("blur",cancelSpace,opts);
    win.addEventListener("pointerdown",cancelSpace,opts);
    win.addEventListener("click",e=>{
      if (!e.detail || !contact.used || !e.composedPath().includes(button)) cancelSpace();
    },opts);
    let active = false;
    win.requestAnimationFrame(()=>{ if (!opts.signal.aborted) active = button.matches(":active"); });
    button.addEventListener("keyup",up=>{
      if (up.key!==" " || !up.isTrusted) return;
      if (!active || button.matches(":active") || !plainSpace(up)) return cancelSpace();
      win.requestAnimationFrame(()=>{
        if (opts.signal.aborted) return;
        cancelSpace();
        if (tap===contact && plainSpace(down) && plainSpace(up) && root.getRootNode().activeElement===button) {
          contact.used = true;
          activate(button,up.timeStamp);
        }
      });
    },opts);
  },{signal});
  input.addEventListener("focus",e=>{
    if (unavailable()) input.blur();
    else change("editing",e.timeStamp);
  },{signal});
  // ARIA can change during an edit without blurring the native input.
  input.addEventListener("beforeinput",e=>{ if (unavailable()) e.preventDefault(); },{signal});
  // Tab to browser chrome and a secondary click outside the editor
  // can blur to the document with no relatedTarget. Remember the
  // gesture through its default action only. A microtask can run
  // before native focus moves, and a plain blur must preserve editing.
  let exit;
  function expectExit(event) {
    if (!wide || stage!=="editing") return;
    exit = event;
    win.setTimeout(()=>{ if (exit===event) exit = undefined; },0);
  }
  // A plain blur can precede the next keyboard owner by several frames.
  // Read focus inside the dock's own tree, even in a closed shadow root.
  function resumeFocus(e) {
    if (wide && stage==="editing" && !root.contains(root.getRootNode().activeElement))
      change("selected",e.timeStamp,"outside");
  }
  // A keyboard user can tab directly out of the editor. Reveal the
  // destinations again without overriding the browser's focus target.
  root.addEventListener("focusout",e=>{
    if (stage!=="editing") return;
    if (!e.relatedTarget) doc.addEventListener("focusin",resumeFocus,{signal,capture:true,once:true});
    if (!wide) return;
    const leaving = exit && !exit.defaultPrevented;
    exit = undefined;
    // A null target can mean the window lost focus or a host revoked
    // the field or the focused Close. Leave a compact Close disappearing
    // on resize to the layout's existing handoff to the input.
    const lost = e.relatedTarget ? !root.contains(e.relatedTarget) :
      e.target===input ? leaving || unavailable() :
      e.target===close && wideClose && (leaving || blocked(close));
    if (lost) change("selected",e.timeStamp,"outside");
  },{signal});
  // On a tablet, tapping outside the field returns to the Search
  // destination. Do not steal focus from the control being tapped.
  // A closed shadow root hides even an input tap from the document's
  // event path. Check each host from outside and its contents from inside.
  function watchOutside(node) {
    const tree = node.getRootNode();
    const scope = tree.host ? tree : doc;
    // Pane scrolls neither bubble nor cross a shadow boundary. Ignore
    // scrolling inside the query or in unrelated panes.
    scope.addEventListener("scroll",e=>{
      if (stage==="editing" && e.target!==doc && e.target.contains(node)) fit();
    },{signal,capture:true,passive:true});
    scope.addEventListener("pointerdown",e=>{
      if (stage!=="editing" || !e.isPrimary || (!wide && !results)) return;
      const path = e.composedPath();
      if (path.includes(node)) return;
      if (e.button!==0) {
        if (e.button===2) expectExit(e);
        return;
      }
      const editing = root.getRootNode().activeElement===input;
      // Dismissing the keyboard on press can move a suggestion before
      // release. Keep focus until the button's native click. A scroll
      // or a cancelled gesture should leave the query in the editor.
      if (editing && node===root && results && path.includes(results)) {
        const choice = path.find(el=>el.matches?.("button:enabled"));
        if (choice && !disabledRegion(choice)) {
          e.preventDefault();
          return;
        }
      }
      if (!wide) return;
      // iPad WebKit keeps the keyboard on a tap on non-focusable art.
      if (editing) input.blur();
      if (stage==="editing") change("selected",e.timeStamp,"outside");
    },{signal,capture:true});
    if (tree.host) watchOutside(tree.host);
  }
  watchOutside(root);
  bar.addEventListener("click",e=>{
    if (wide && stage==="selected" && !e.defaultPrevented && tabNavigation.get(e)===bar &&
        e.target.closest('[role="tab"][aria-selected=true]'))
      change("tabs",e.timeStamp,"tab");
  },{signal});
  bar.addEventListener("keydown",e=>{
    if (wide && stage==="selected" && tabNavigation.get(e)===bar) change("tabs",e.timeStamp,"tab");
  },{signal});
  const dismiss = stamp=>change("tabs",stamp);
  root.addEventListener("keydown",e=>{
    if (e.key==="Tab" || e.key==="Escape") root.removeAttribute("data-gl-search-touch");
    if (e.defaultPrevented || composing(e) || e.altKey || e.ctrlKey || e.metaKey) return;
    if (e.key==="Tab") expectExit(e);
    if (e.shiftKey) return;
    // Submit can move focus from the field to Search before Return lifts.
    // A held key must not alternate native clicks on Search and Back.
    if (e.key==="Enter" && e.repeat && actions.includes(e.target)) e.preventDefault();
    if (stage==="tabs" || e.key!=="Escape") return;
    e.preventDefault();
    e.stopPropagation();
    if (!e.repeat) dismiss(e.timeStamp);
  },{signal});
  reduced.addEventListener("change",()=>{
    if (!reduced.matches) return;
    clock.cancel(frame);
    advance(win.performance.now());
  },{signal});
  return {layers,select:()=>select(),focus:()=>change("editing"),close:()=>change("tabs"),
    get stage(){return stage;},get progress(){return value;},get editing(){return focus;},
    destroy(){
      if (!live()) return;
      events.abort();
      size.disconnect();
      win.cancelAnimationFrame(resizing);
      clock.cancel(frame);
      for (const [el,inert] of original) el.inert = inert;
      if (expanded===null) open.removeAttribute("aria-expanded");
      else open.setAttribute("aria-expanded",expanded);
      for (const args of styles) root.style.setProperty(...args);
      close.removeAttribute("data-gl-search-hidden");
      close.removeAttribute("data-gl-search-covered");
      back.removeAttribute("data-gl-search-covered");
      delete root.dataset.glTabSearch;
      delete root.dataset.glSearchWide;
      delete root.dataset.glSearchTravel;
      delete root.dataset.glSearchTouch;
      for (const button of buttons) button.destroy();
      for (const layer of layers) layer.destroy?.();
      invalidate();
    }};
}
