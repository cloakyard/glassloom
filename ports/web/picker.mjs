import {bindContact,canShowFocus,changedAttribute,choiceAt,claimTouch,disabledRegion,heldVertical,sameBox,trackComposition,watchAncestorScroll,watchChoices,watchTabEntry} from "./contact.mjs";
import {selectionMotion} from "./selection-motion.mjs";
import {applyLabelFont,artwork,capsule,controlProfile,disabledRadio,labelFont,tabDockLayers} from "./dock-lens.mjs";
import {bindEditorDock,dockOptions} from "./editor-dock.mjs";
import {controlScale} from "./editor-space.mjs";
import {usesArtwork} from "./surface.mjs";

// SwiftUI's raised picker widens over the first part of a drag. Applying
// the full speed response immediately makes a quick swipe jump to maximum
// width. Blend into sustained travel on the same clock as the centre.
function pickerStretch(speed,phase) {
  // Slow SwiftUI drags keep the pickup width while travelling. The
  // initial swell is about 3 pt at 100 pt/s. Blend down to zero on
  // a stop or reversal, retaining the faster response above 200 pt/s.
  const pickup = Math.min(1,speed/75);
  const steady = Math.min(8,Math.max(pickup,speed*speed/18000));
  if (phase>=2.5) return steady;
  const peak = Math.min(8,Math.max(2*pickup+speed/100,speed/50));
  const rising = phase<1;
  const t = rising ? phase : (phase-1)/1.5;
  const from = rising ? pickup : peak;
  return from+((rising ? peak : steady)-from)*t*t*(3-2*t);
}

// Rasterize the text strip only when a label, selection, font or layout
// changes. The optical face can then cross glyphs without moving the DOM.
function pickerLayers(group,state,options,needsFrame) {
  const doc = group.ownerDocument, win = doc.defaultView;
  const {zoom=1.025,dispersion=.6} = options;
  if (!Number.isFinite(zoom) || zoom<1 || !Number.isFinite(dispersion) || dispersion<0 || dispersion>1)
    throw new RangeError("Invalid picker optics");
  const profiles = controlProfile("picker",options.profiles);
  const enabled = () => state.lift>0 && !state.signal.aborted;
  const reset = () => group.removeAttribute("data-gl-picker-ink");
  let bounds, rendered, groupStyle;
  function measure(box) {
    groupStyle ??= win.getComputedStyle(group);
    const rtl = groupStyle.direction==="rtl";
    const {sx,sy} = controlScale(box,groupStyle);
    const {slots:choices} = state;
    const step = box.width/choices.length;
    const index = rtl ? choices.length-1-state.index : state.index;
    // Both the 252 and 300 pt SwiftUI controls gain 12 pt on each
    // side. A percentage would overinflate a wide two-way picker.
    const width = (step/sx-4+24*state.lift+state.stretch)*sx, height = (box.height/sy-16+16*state.lift)*sy;
    bounds = {x:box.x+(index+.5)*step-width/2,y:box.y+(box.height-height)/2,width,height};
    return {rtl,step:step/sx,index,sx,sy};
  }
  // Keep icons and thumbnails in the DOM. A text-only rasterization
  // would hide them during pickup and do unnecessary canvas work.
  const dom = options.foreground === "dom";
  const lens = {target:group,enabled,needsFrame,paintBounds:()=>bounds,material(box) {
    if (dom) measure(box);
    const {lift} = state;
    return {role:"switch",controlBevel:"selection",profiles,radius:bounds.height/2,strength:0,lift,
      magnification:1+(zoom-1)*lift,lensOpacity:lift*(2-lift),dispersion:dispersion*lift};
  }};
  if (dom) return [lens];
  const ink = artwork(doc);
  // Computed declarations stay live. Keep one per fixed element, but
  // read the current values for the texture key on every sample.
  let fits, trackStyle, labelStyles, renderedSlots;
  return [
    {target:group,enabled,[usesArtwork]:true,material(box,scale,dark) {
      const {rtl,step,index,sx,sy} = measure(box);
      trackStyle ??= win.getComputedStyle(group,"::before");
      const {slots:choices} = state;
      if (renderedSlots!==choices) {
        renderedSlots = choices;
        labelStyles = choices.map(el=>win.getComputedStyle(el));
      }
      const wash = trackStyle.backgroundColor;
      const labels = choices.map((el,i)=>{
        const css = labelStyles[i];
        return [el.textContent.trim(),labelFont(css),css.color,disabledRadio(el),
          parseFloat(css.paddingLeft)+parseFloat(css.paddingRight),
          el.childElementCount>0 || css.textTransform!=="none" ||
          css.visibility!=="visible" || css.display==="none"];
      });
      // Return the resting fill underneath the glyphs as the lens lands.
      // At full lift movement changes only the lens, never this texture.
      const opacity = Math.max(0,1-2*state.lift);
      const key = [rtl,wash,labels,opacity,opacity && index,dark,sx,sy];
      const strip = ink(box,scale,JSON.stringify(key),(ctx,w,h)=>{
        // Paint the rail and type in the same local units as the CSS face.
        ctx.scale(sx,sy);
        w /= sx;
        h /= sy;
        // Canvas fillText(maxWidth) condenses wrapped labels into one line.
        // Leave hidden, complex or wrapping labels in the DOM for the entire strip
        // and keep the moving lens. Cache the decision with its artwork.
        ctx.direction = rtl ? "rtl" : "ltr";
        fits = labels.every(([text,font,,,padding,complex])=>{
          if (complex) return false;
          applyLabelFont(ctx,font);
          return ctx.measureText(text).width <= step-padding;
        });
        if (!fits) return;
        ctx.save();
        ctx.translate(0,6);
        capsule(ctx,w,h-12);
        ctx.fillStyle = wash;
        ctx.fill();
        ctx.restore();
        if (opacity) {
          ctx.save();
          ctx.translate(index*step+2,8);
          capsule(ctx,step-4,h-16);
          ctx.globalAlpha = opacity;
          ctx.fillStyle = dark ? "#ffffff47" : "white";
          ctx.fill();
          ctx.restore();
        }
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        labels.forEach(([text,font,color,disabled],i)=>{
          applyLabelFont(ctx,font);
          ctx.fillStyle = color;
          ctx.globalAlpha = disabled ? .45 : 1;
          ctx.fillText(text,step*((rtl ? choices.length-1-i : i)+.5),h/2+.5);
        });
      });
      rendered = fits;
      return {radius:0,foregroundOnly:true,...strip};
    },present({live}) {
      group.toggleAttribute("data-gl-picker-ink",live && rendered && enabled());
      rendered = false;
    },destroy:reset},
    lens,
  ];
}

// Controlled selection. The host supplies the committed index and availability on each update.
export function mountPicker(group, onChange, optics = {}) {
  const choices = Array.from(group.querySelectorAll('button[role="radio"]'));
  const doc = group.ownerDocument, win = doc.defaultView;
  const segmented = group.classList.contains("gl-segmented");
  const reduced = segmented && win.matchMedia("(prefers-reduced-motion: reduce)");
  const plate = optics.dock && group.parentElement;
  if (optics.dock && (segmented || !plate || plate.hasAttribute("data-gl-dock") ||
      !group.matches('[role="radiogroup"][data-gl-section]') || !choices.length ||
      choices.some(button => button.parentElement!==group))) {
    throw new TypeError("A dock picker needs one radiogroup section with direct radio buttons on its own plate");
  }
  // The dock is the sole contact recognizer and optical plate in this
  // presentation. Keyboard preview and the committed value stay here.
  let dock, layers;
  if (plate) {
    const adaptive = dockOptions({...optics.dock,showTogether:false});
    plate.dataset.glDock = "picker";
    dock = bindEditorDock(plate,choices,()=>dock?.sync(),adaptive);
  }
  const controller = new AbortController();
  const options = {signal: controller.signal};
  const composing = trackComposition(group, controller.signal);
  let selected = -1;
  let preview = null;
  let drag = null;
  // Keep the public value in DOM order. Only visible radios occupy slots
  // in the CSS grid, the spring and the foreground texture.
  const visibleSlots = () => choices.some(el=>el.hidden) ? choices.filter(el=>!el.hidden) : choices;
  const state = {lift:0,index:0,stretch:0,signal:controller.signal,slots:segmented ? visibleSlots() : choices};
  const slotOf = i => state.slots===choices ? i : state.slots.indexOf(choices[i]);
  let emphasized, painted = false, step = 0;
  // A raised face tracks faster than it lifts or lands. Honor callers
  // who already use a custom duration for both phases.
  const spring = {...optics.spring};
  spring.followDuration ??= spring.duration ?? 190;
  const motion = segmented && selectionMotion(win,controller.signal,()=>slotOf(selected),(index,lift,_,velocity=0,phase)=>{
    const wasRaised = state.lift>0;
    // A hold can raise a stationary face, then drag it at constant lift.
    // Set both properties on mount, including an initial zero selection.
    // After that write only the part of the animation that changed.
    if (!painted || index!==state.index) group.style.setProperty("--gl-index",index);
    if (!painted || lift!==state.lift) group.style.setProperty("--gl-lift",lift);
    // Both directions broaden the moving face. Use the spring's velocity
    // in px/s so the lens relaxes even if the finger stops sending events.
    // Quantize only the extra width, leaving the center free to travel.
    const stretch = lift && velocity ? Math.round(lift*pickerStretch(Math.abs(velocity*step),phase)*4)/4 : 0;
    if (stretch!==state.stretch) {
      group.style.setProperty("--gl-picker-stretch",stretch+"px");
      state.stretch = stretch;
    }
    painted = true;
    state.index = index;
    state.lift = lift;
    // Carry the heavier glyphs with the lens. Accessibility selection
    // and the bound value stay on the old segment until release.
    const nearest = state.slots===choices ? Math.round(index) : choices.indexOf(state.slots[Math.round(index)]);
    const next = lift>.5 && available(nearest) ? choices[nearest] : undefined;
    if (next !== emphasized) {
      emphasized?.removeAttribute("data-gl-emphasis");
      next?.setAttribute("data-gl-emphasis","");
      emphasized = next;
    }
    // The resting face travels in CSS. Clear the lens once on landing
    // and leave the surface asleep for keyboard and binding changes.
    if (layers && (wasRaised || lift)) optics.invalidate?.();
  },spring,undefined,()=>{ if (layers) optics.invalidate?.(); });
  const count = () => group.style.setProperty("--gl-count",Math.max(1,state.slots.length));
  if (segmented) count();
  // A form or panel can restore the choices without changing the bound
  // value. Restore the group and its tab stop together in both layouts.
  const observer = new win.MutationObserver(records=>{
    if (!records.some(changedAttribute)) return;
    if (segmented && records.some(r=>r.attributeName==="hidden")) {
      const slots = visibleSlots();
      if (slots.length!==state.slots.length || slots.some((el,i)=>el!==state.slots[i])) {
        if (drag) cancel();
        state.slots = slots;
        count();
        // A slot disappeared. Do not animate through its old coordinates.
        motion.settle(-1,slotOf(selected));
      }
    }
    if (preview!==null && !available(preview)) preview = null;
    const focused = !drag && choices.includes(group.getRootNode().activeElement);
    syncEntry(focused ? entry() : cursor());
  });
  for (const radio of choices) observer.observe(radio,{
    attributeOldValue:true,attributeFilter:["hidden","inert","aria-disabled","disabled"],
  });
  // A disabled fieldset changes :disabled without changing the buttons.
  for (let set=group.closest("fieldset");set;set=set.parentElement?.closest("fieldset"))
    observer.observe(set,{attributeOldValue:true,attributeFilter:["disabled"]});
  controller.signal.addEventListener("abort",()=>observer.disconnect(),{once:true});
  const available = i => !!choices[i] && group.contains(choices[i]) &&
    !choices[i].matches(':disabled,[aria-disabled="true" i],[hidden],[inert]');
  function cursor() {
    if (available(preview)) return preview;
    return available(selected) ? selected : choices.findIndex((_,i) => available(i));
  }
  // Check layout only for focus and Tab, never while tracking a drag.
  function entry() {
    const index = cursor();
    if (index<0 || canShowFocus(choices[index])) return index;
    const visible = choices.findIndex((button,i)=>available(i) && canShowFocus(button));
    return visible<0 ? index : visible;
  }
  watchTabEntry(group,controller.signal,()=>{
    const position = entry();
    if (choices[position]?.tabIndex!==0) paint(false,position);
  });
  // A host can assert its own lock while every choice is unavailable,
  // even by writing "true" again. Watch only while we own the attribute.
  let pickerLock;
  function forgetLock() {
    pickerLock?.disconnect();
    pickerLock = undefined;
  }
  function ownsLock() {
    // update() or destroy() may run before the observer callback.
    if (pickerLock?.takeRecords().length) forgetLock();
    return !!pickerLock;
  }
  function syncEntry(position) {
    if (ownsLock() || !group.matches('[aria-disabled="true" i]')) {
      const disabled = String(position < 0);
      if (group.getAttribute("aria-disabled")!==disabled) {
        forgetLock();
        group.setAttribute("aria-disabled",disabled);
        if (position < 0) {
          pickerLock = new win.MutationObserver(forgetLock);
          pickerLock.observe(group,{attributeFilter:["aria-disabled"]});
        }
      }
    }
    return paint(false,position);
  }
  function paint(focus = false,position = focus ? entry() : cursor()) {
    if (segmented) group.toggleAttribute("data-gl-pointing",!!drag?.pointing);
    choices.forEach((button, i) => {
      const stop = i === position ? 0 : -1;
      if (button.tabIndex !== stop) button.tabIndex = stop;
      if (button.getAttribute("aria-checked") !== String(i === selected))
        button.setAttribute("aria-checked", String(i === selected));
      button.toggleAttribute("data-pressed", i === drag?.over);
    });
    if (focus) choices[position]?.focus({preventScroll: !!drag});
    return choices[position];
  }
  function release(cancelled,stamp) {
    if (drag?.from!=null) motion.release(cancelled,stamp);
    drag = null;
  }
  function cancel() {
    cancelContact();
    // A focus handler can redirect the press while begin() is still
    // running, before bindContact can deliver its cancellation.
    release(true);
    preview = null;
  }
  function select(i) {
    cancel();
    const scope = group.getRootNode(), focus = scope.activeElement;
    if (available(i) && i !== selected) onChange(i);
    // A selection can replace the picker or transfer focus to its editor.
    if (!controller.signal.aborted) paint(scope.activeElement===focus);
  }
  function hit(e,y=e.clientY) {
    const i = choices.indexOf(choiceAt(group,e.clientX,y,e.type==="pointerup"));
    return available(i) && (!drag || drag.visible[i]) ? i : -1;
  }
  // Firefox can keep :focus-visible off when a key cancels the press
  // without changing the focused radio. Scope the override to this visit.
  function keyboardFocus() {
    if (segmented && group.dataset.glFocus!=="keyboard") group.dataset.glFocus = "keyboard";
  }
  group.addEventListener("keydown", e => {
    if (e.defaultPrevented || composing(e)) return;
    if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || disabledRegion(group)) return;
    keyboardFocus();
    const target = choices.indexOf(e.target);
    const current = available(target) ? target : cursor();
    if (current < 0) return;
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      const rtl = win.getComputedStyle(group).direction === "rtl";
      const step = (e.key === "ArrowRight") !== rtl ? 1 : -1;
      cancel();
      let i = current;
      do {
        i = (i + choices.length + step) % choices.length;
      } while (i !== current && (!available(i) || !canShowFocus(choices[i])));
      preview = i;
      paint(true);
    } else if (e.key === " " || e.key === "Enter") {
      // A host may disable the preview between the arrow and Return.
      // Never activate the fallback tab stop in place of that radio.
      if (!e.repeat) select(target < 0 ? current : target);
    } else if (e.key === "Escape" && (drag || preview !== null)) {
      cancel();
      paint(true);
    } else return;
    e.preventDefault();
    e.stopPropagation();
  }, options);

  function follow(dx,time) {
    const offset = dx * drag.direction * state.slots.length / drag.box.width;
    motion.move(Math.max(0,Math.min(state.slots.length-1,drag.from+offset)),time);
  }
  function displaced() {
    return !sameBox(drag.box,group.getBoundingClientRect()) ||
      (win.getComputedStyle(group).direction==="rtl")!==(drag.direction<0);
  }
  function checkPosition() {
    if (drag && displaced()) cancelContact();
  }
  const cancelContact = dock ? dock.cancel : bindContact(group, {
    signal: controller.signal, coalesced: segmented,
    retainPan:segmented && heldVertical, onEscape:keyboardFocus,
    onLayout(records) {
      // The lens writes its own CSS variables on each frame.
      if (records.some(r=>r.target!==group || r.attributeName!=="style")) checkPosition();
    },
    begin(e,lifetime,scroll) {
      // A disabled option must leave keyboard focus on the current choice.
      e.preventDefault();
      const origin = hit(e);
      // A disabled radio can become enabled before the browser sends
      // its native click. Leave clicks in the gaps to the host.
      if (origin < 0) return choices.includes(e.target.closest("button")) ? "disabled" : false;
      claimTouch(e,lifetime);
      // Some browsers keep :focus-visible on a programmatic focus transfer
      // after touch. Preserve actual focus for keyboard handoff.
      if (segmented) {
        if (e.pointerType==="mouse") group.removeAttribute("data-gl-focus");
        else group.dataset.glFocus = "direct";
      }
      const style = win.getComputedStyle(group);
      drag = {origin, over: origin, touch: e.pointerType === "touch",
        pointing:segmented && origin!==selected && scroll?.y,
        // A breakpoint can reveal another radio without resizing the strip.
        visible:choices.map(canShowFocus),
        choices:watchChoices(group,cancelContact),
        box:group.getBoundingClientRect(), direction:style.direction==="rtl" ? -1 : 1};
      // A sibling pane can shrink the strip and restore it between two
      // pointer samples. Retire this grip as soon as its slots move.
      const grip = drag;
      watchAncestorScroll(group,lifetime,checkPosition);
      const size = new win.ResizeObserver(checkPosition);
      size.observe(group,{box:"border-box"});
      lifetime.addEventListener("abort",()=>{
        size.disconnect();
        grip.choices.disconnect();
      },{once:true});
      // As in Slide::catch, a returning capsule can cover two radios.
      // Test the last painted slot in client coordinates, independently
      // of which radio owns the binding. Ignore the decorative overhang.
      const slot = drag.direction<0 ? state.slots.length-1-state.index : state.index;
      const x = (e.clientX-drag.box.left)*state.slots.length/drag.box.width;
      const caught = motion && state.index!==slotOf(selected) && available(selected) &&
        !reduced.matches && !motion.contrast && spring.duration!==0 && x>=slot && x<slot+1;
      if (motion && (origin===selected || caught)) {
        drag.pointing = false;
        step = drag.box.width/state.slots.length/controlScale(drag.box,style).sx;
        drag.from = motion.press(e.timeStamp);
        // SwiftUI keeps the selected face in place for a touch that starts
        // in Reduce Motion. Only the label under the finger dims until lift.
        // Changing the setting during an existing grip keeps its position.
        drag.deferTravel = drag.touch && reduced.matches;
      }
      preview = null;
      paint(true);
    },
    move(contact, e, history) {
      const {axis,dx,x} = contact;
      // A direction change can mirror every button without moving the
      // group. A held press must not commit the newly underlying option.
      if (drag.choices.changed() || !available(drag.origin) || displaced())
        return cancelContact(e.timeStamp);
      // Once the selected face has taken a vertical drag, track the
      // finger's horizontal position along the original strip. Keep
      // normal hit testing for disabled options and the two outer ends.
      const held = segmented && drag.origin===selected && heldVertical(contact);
      const i = hit(e,held ? drag.box.top+drag.box.height/2 : e.clientY);
      // In a scrolling strip, a horizontal press can land on another
      // option. Only a grip on the selected face moves the lens. Otherwise
      // the label under the finger dims until the binding changes on lift.
      const slide = held || (axis==="x" && (drag.origin===selected || drag.from!=null));
      const pointing = axis==="x" && drag.pointing;
      const over = drag.touch && !slide && !pointing && (axis || i!==drag.origin) ? -1 : i;
      if (segmented && slide && !(drag.deferTravel && reduced.matches)) {
        if (history) for (const point of history) follow(point.clientX-x,point.timeStamp);
        follow(dx,e.timeStamp);
      }
      if (over === drag.over) return;
      drag.over = over;
      paint();
    },
    end(_,event) {
      const {over} = drag;
      release(over<0,event.timeStamp);
      if (motion) motion.activate(event.timeStamp,()=>select(over));
      else select(over);
      return false;
    },
    cancel(stamp) {
      release(true,stamp);
      paint();
    },
  });
  function reset() {
    if (segmented) group.removeAttribute("data-gl-focus");
    cancel();
    paint();
  }
  // Assistive activation has no pointer sequence. A pointer-generated click
  // following a cancelled press must never commit a second time.
  group.addEventListener("click", e => {
    if (e.defaultPrevented || disabledRegion(group)) return;
    const i = choices.indexOf(e.target.closest("button"));
    // The dock owns cancellation and dispatches a single click for a
    // direct tap or drag. Ordinary mouse clicks use native activation.
    if ((dock || !e.detail) && available(i)) select(i);
  }, options);
  group.addEventListener("focusout", e => {
    // A press focuses the current tab stop. Moving to any other radio
    // while held hands control to the host, even inside the same group.
    if (!group.contains(e.relatedTarget) || (drag && e.relatedTarget!==choices[cursor()])) reset();
  }, options);
  win.addEventListener("blur", reset, options);
  return {
    get layers() {
      if (dock) return layers ??= tabDockLayers(dock,optics);
      if (!segmented) throw new TypeError("A picker lens needs a gl-segmented strip");
      return layers ??= pickerLayers(group,state,optics,motion.needsFrame);
    },
    update(value, unavailable = []) {
      const scope = group.getRootNode(), focused = scope.activeElement;
      const ownsFocus = choices.includes(focused);
      const blocked = new Set(unavailable);
      if (value !== selected || blocked.has(preview) ||
          (drag && (blocked.has(drag.origin) || blocked.has(drag.over)))) cancel();
      const changed = value!==selected;
      if (motion && changed) motion.settle(slotOf(selected),slotOf(value));
      selected = value;
      choices.forEach((button, i) => {
        if (button.disabled !== blocked.has(i)) button.disabled = blocked.has(i);
      });
      const position = ownsFocus ? entry() : cursor();
      // Chromium can fire blur while paint changes the tab stops.
      // Respect a host redirect. WebKit and Firefox can leave focus on
      // the disabled radio until after this update returns.
      const stop = syncEntry(position);
      if (ownsFocus && !controller.signal.aborted) {
        if (!stop) focused.blur();
        else if (scope.activeElement===focused || !doc.activeElement || doc.activeElement===doc.body)
          stop.focus({preventScroll:!!drag});
      }
      if (changed && !controller.signal.aborted) dock?.sync();
    },
    focus() { paint(true); },
    destroy() {
      if (controller.signal.aborted) return;
      reset();
      controller.abort();
      if (ownsLock()) {
        forgetLock();
        group.removeAttribute("aria-disabled");
      }
      if (dock) {
        dock.destroy();
        delete plate.dataset.glDock;
        layers?.forEach(layer=>layer.destroy?.());
        optics.dock.invalidate?.();
      }
      if (segmented) {
        emphasized?.removeAttribute("data-gl-emphasis");
        group.style.removeProperty("--gl-count");
        group.style.removeProperty("--gl-index");
        group.style.removeProperty("--gl-lift");
        group.style.removeProperty("--gl-picker-stretch");
        if (layers) {
          layers[0].destroy?.();
          optics.invalidate?.();
        }
      }
    },
  };
}
