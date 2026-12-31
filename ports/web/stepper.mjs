import {bindActivation,bindContact,changedAttribute,choiceAt,claimTouch,controlFocus,disabledRegion,sameBox,scrollHoldMs,watchGesture,watchFormReset,afterFormReset} from "./contact.mjs";
import {motionClock} from "./spring.mjs";

// HTML accepts any casing of "any". Numeric steps need no case conversion.
const anyStep = step => (step[0]==="a" || step[0]==="A") && step.toLowerCase()==="any";

// One number field owns the value, form reset, bounds and decimal lattice.
// A mouse advances on press. A direct tap defaults to release in the
// original half. Opting into touch repeat also enables sliding between halves.
export function mountStepper(field,{decrement,increment,repeatDelay = 500,repeatInterval = 100,
  touchRepeat = false}) {
  const group = decrement?.parentElement;
  const buttons = [decrement,increment];
  if (field.tagName!=="INPUT" || field.type!=="number" || anyStep(field.step) ||
      !group || group!==increment?.parentElement || group.childElementCount!==2 ||
      decrement===increment || group.ownerDocument!==field.ownerDocument ||
      buttons.some(button => button.tagName!=="BUTTON" || button.type!=="button") ||
      group.classList.contains("gl-stepper"))
    throw new TypeError("Expected a stepped number field and two sibling buttons of type button");
  if (![repeatDelay,repeatInterval].every(n=>Number.isFinite(n) && n>0))
    throw new RangeError("Expected positive repeat intervals");
  if (typeof touchRepeat!=="boolean") throw new TypeError("Expected a boolean touchRepeat");
  const win = field.ownerDocument.defaultView;
  const events = new AbortController(), {signal} = events;
  const focusSource = buttons.map(b => controlFocus(b,signal));
  const previous = buttons.map(b => b.getAttribute("aria-disabled"));
  const probe = field.cloneNode();
  let hold, timer, notification;
  group.classList.add("gl-stepper");
  // Keep the original DOM text and accessible names. Only the standard
  // single-character symbols use strokes independent of the host font.
  function symbols() {
    buttons.forEach((button,i) => {
      const text = button.childElementCount ? "" : button.textContent.trim();
      if (i ? text==="+" : text==="−" || text==="-")
        button.dataset.glStepSymbol = i ? "plus" : "minus";
      else button.removeAttribute("data-gl-step-symbol");
    });
  }
  symbols();
  // Input, change and repeat scheduling all query the same two neighbours.
  // Reuse only the native arithmetic. Availability still belongs to the
  // live field and buttons, including changes made by an event listener.
  let sampled;
  const neighbours = [];
  function canStep(i) {
    if (signal.aborted || field.type!=="number" || anyStep(field.step) ||
        field.matches(":disabled") || field.readOnly || buttons[i].matches(":disabled,[hidden],[inert]")) return false;
    const value = field.value;
    if (sampled!==value) {
      sampled = value;
      neighbours.length = 0;
    }
    if (neighbours[i]===undefined) {
      probe.value = value;
      if (i) probe.stepUp(); else probe.stepDown();
      // At a limit native stepping can rewrite "2.0" as "2" without
      // advancing. Preserve the user's spelling and don't emit an edit.
      const next = probe.value;
      neighbours[i] = value && next && +next===+value ? value : next;
    }
    return neighbours[i]!==value;
  }
  function refresh() {
    if (signal.aborted) return;
    if (hold && field.value!==hold.value) cancel();
    for (const key of ["min","max","step","defaultValue"]) {
      if (probe[key]!==field[key]) {
        probe[key] = field[key];
        sampled = undefined;
      }
    }
    buttons.forEach((b,i) => {
      const disabled = String(!canStep(i));
      if (b.getAttribute("aria-disabled")!==disabled) b.setAttribute("aria-disabled",disabled);
      // Hitting a limit ends this half's pressure. Keep the contact so a
      // mouse can still cross to the opposite half without another click.
      if (disabled==="true") b.removeAttribute("data-gl-stepping");
    });
  }
  function publish(type) {
    const previous = notification;
    notification = new win.Event(type,{bubbles:true});
    try { field.dispatchEvent(notification); }
    finally { notification = previous; }
  }
  function edited(event) {
    // A nested edit or an explicit confirmation of the same number
    // takes ownership. Our own repeat notifications do not.
    if (event!==notification) cancel();
    refresh();
  }
  function step(i) {
    const current = hold;
    refresh();
    if (current!==hold || !canStep(i) || (!current && (!field.isConnected || disabledRegion(field)))) return false;
    const value = field.value = neighbours[i];
    if (current) current.value = value;
    publish("input");
    if (signal.aborted || current!==hold || value!==field.value) {
      refresh();
      return false;
    }
    publish("change");
    if (value!==field.value) refresh();
    return current===hold && canStep(i);
  }
  function pause() {
    win.clearTimeout(timer);
    timer = undefined;
  }
  function clear() {
    pause();
    for (const b of buttons) b.removeAttribute("data-gl-stepping");
    hold = undefined;
  }
  function available() {
    // A framework can remove and reattach the number field in the
    // same task without moving either of the captured buttons.
    hold.checkField();
    if (!hold) return false;
    // The value field is separate from the captured button group. A
    // same-task limit change can precede the observer callback at lift.
    if (reconcile(observer.takeRecords())) { refresh(); return false; }
    return field.isConnected && group.isConnected && field.value===hold.value &&
      buttons.every((b,i)=>b.parentElement===group && sameBox(hold.boxes[i],b.getBoundingClientRect()));
  }
  // Median intervals across eight native 5.25 s holds on 27.3. The clock
  // follows the contact across the seam, independent of mouse settings.
  function interval(current) {
    if (!current.repeatingTouch) return repeatInterval;
    return current.ticks<5 ? 502 : current.ticks<20 ? 102 : 52;
  }
  function schedule() {
    // Keep the input deadline for a queued crossing, but don't let an
    // overdue first wake-up consume the following interval too.
    const scheduled = win.performance.now();
    const armed = hold.repeatingTouch ? Math.max(hold.next,scheduled) : hold.next;
    timer = win.setTimeout(() => {
      timer = undefined;
      if (!hold || !available()) return cancel();
      const current = hold, side = current.over;
      // Pointer capture survives a covering sheet. Check the latest
      // position at each edit deadline, without hit-testing every move.
      if (choiceAt(group,current.x,current.y)!==buttons[side]) return cancel();
      current.clock?.frame(win.performance.now());
      current.ticks++;
      const more = step(side);
      if (current!==hold || !more || current.over!==side || timer!==undefined) return;
      const delay = interval(current);
      current.next = armed+delay;
      const now = win.performance.now();
      // A blocked page must never replay a burst of missed edits.
      if (current.next<=now) current.next = now+delay;
      schedule();
    },Math.max(0,Math.ceil(armed-scheduled)));
  }
  const half = point => hold.boxes.findIndex(b=>point.clientX>=b.left && point.clientX<b.right &&
    point.clientY>=b.top && point.clientY<b.bottom);
  const releaseContact = bindContact(group,{
    coalesced:"all",
    retainPan:touchRepeat && (()=>hold?.tracking),
    signal,
    begin(event,session,axes) {
      const i = buttons.findIndex(b=>b.contains(event.target));
      if (i<0 || hold) return false;
      reconcile(observer.takeRecords());
      refresh();
      if (!field.isConnected || !canStep(i) || disabledRegion(field)) return cancel();
      const checkField = watchGesture(field,session,cancel);
      const mouse = event.pointerType==="mouse";
      if (mouse) {
        // Focus belongs to the pressed half unless the host redirects
        // it. Do not let a later default mousedown undo that handoff.
        event.preventDefault();
        buttons[i].focus({preventScroll:true,focusVisible:false});
      }
      if (!signal.aborted) focusSource[i](event.pointerType);
      checkField();
      if (session.aborted || signal.aborted || !canStep(i) ||
          (mouse && group.getRootNode().activeElement!==buttons[i])) return cancel();
      // A step is already owned by the pointer. Chromium's compatibility
      // tap can clear :active during the next Space hold, even after Escape.
      // Consume just this finger's release and leave scroll arbitration alone.
      claimTouch(event,session);
      const repeatingTouch = event.pointerType==="touch" && touchRepeat;
      const clock = repeatingTouch ? motionClock(win) : null;
      const down = clock ? clock.input(event.timeStamp) : win.performance.now();
      // Only the first deadline shifts in a scroll view. Subsequent ticks
      // and crossings retain the same contact clock as a standalone hold.
      hold = {boxes:buttons.map(b=>b.getBoundingClientRect()),over:i,mouse,value:field.value,
        x:event.clientX,y:event.clientY,checkField,repeatingTouch,clock,ticks:0};
      // A queued down can already be overdue. Arm a single timeout so a
      // queued lift or cancellation can still retire it before any edit.
      hold.next = down+(axes ? scrollHoldMs : 0)+(repeatingTouch ? interval(hold) : repeatDelay);
      buttons[i].setAttribute("data-gl-stepping","");
      if ((repeatingTouch || (mouse && step(i))) && !session.aborted && !signal.aborted) schedule();
      if (session.aborted || signal.aborted) clear();
    },
    move({axis,afterHold,scroll},event,history) {
      if (!available()) return cancel();
      if (hold.exited) return;
      hold.x = event.clientX;
      hold.y = event.clientY;
      // A pen or ordinary tap must stay on the original button. A
      // crossing and return in one pointermove cancels just like two.
      if (!hold.mouse && !hold.repeatingTouch && history?.some(point=>half(point)!==hold.over)) return cancel();
      if (hold.repeatingTouch && axis) {
        const pan = scroll?.[axis];
        if (pan && afterHold===undefined && event.type!=="pointerup") {
          // The scroll view has not yielded the gesture. A short exit
          // near an edge must still disarm the pending repeat.
          if (half(event)<0 || history?.some(point=>half(point)<0)) return cancel();
          return;
        }
        if (pan && !afterHold) return cancel();
        hold.tracking = axis==="x" || pan;
      }
      let i = half(event), paused = false;
      // An excursion can end inside a single packet. Check the frozen
      // halves without publishing edits at historical positions.
      if (hold.repeatingTouch && history) for (const point of history) {
        const side = half(point);
        if (side<0) { i = -1; break; }
        if (buttons[side].getAttribute("aria-disabled")==="true") paused = true;
      }
      if (i===hold.over && !paused) return;
      if (!hold.mouse && (!hold.repeatingTouch || (i<0 && !hold.tracking))) return cancel();
      const active = i>=0 && canStep(i);
      if (!hold.repeatingTouch || !active || paused) pause();
      buttons[hold.over]?.removeAttribute("data-gl-stepping");
      hold.over = i;
      // Retain an owned touch until lift, but never restart its timer or
      // activate the other arrow after leaving the face.
      if (i<0 && hold.repeatingTouch) hold.exited = true;
      if (!active) return;
      buttons[i].setAttribute("data-gl-stepping","");
      // An enabled seam crossing redirects the pending tick, even if it
      // is already due. Only a paused timer needs a new wake-up.
      if (timer!==undefined) return;
      const now = hold.clock ? hold.clock.input(event.timeStamp) : win.performance.now();
      if (hold.next<=now) hold.next = now+interval(hold);
      schedule();
    },
    end(_,event) {
      const {over,mouse,ticks} = hold;
      clear();
      if (!mouse && !ticks && over>=0 && choiceAt(group,event.clientX,event.clientY)===buttons[over]) step(over);
      return false;
    },
    cancel:clear,
  });
  const cancel = bindActivation(group,signal,releaseContact,field);
  group.addEventListener("focusout",event=>{
    if (hold || !group.contains(event.relatedTarget)) cancel();
  },{signal});
  buttons.forEach((b,i) => {
    b.addEventListener("click",() => {
      cancel();
      step(i);
    },{signal});
  });
  field.addEventListener("input",edited,{signal});
  field.addEventListener("change",edited,{signal});
  watchFormReset(field,signal,event=>{
    cancel();
    afterFormReset(field,signal,event,refresh);
  });
  function reconcile(records) {
    // Refresh labels on synchronous drains too. A label update alone
    // should not interrupt a running hold.
    if (records.some(r => r.type!=="attributes" && r.target!==group)) symbols();
    return records.some(r => r.type==="attributes" ? changedAttribute(r) : r.target===group);
  }
  const observer = new win.MutationObserver(records => {
    if (reconcile(records)) {
      cancel();
      refresh();
    }
  });
  observer.observe(field,{attributeOldValue:true,attributeFilter:["min","max","step","type","value","disabled","readonly"]});
  observer.observe(group,{childList:true});
  // Inherited :disabled changes without an attribute on the controls.
  // Keep keyboard availability current even when the field lives elsewhere.
  for (const node of [field,group]) {
    for (let set=node.closest("fieldset"); set; set=set.parentElement?.closest("fieldset"))
      observer.observe(set,{childList:set===group,attributeOldValue:true,attributeFilter:["disabled"]});
  }
  for (const b of buttons) observer.observe(b,{
    attributeOldValue:true,attributeFilter:["disabled","hidden","inert"],
    childList:true,characterData:true,subtree:true,
  });
  refresh();
  return {refresh,cancel,destroy() {
    if (signal.aborted) return;
    observer.disconnect();
    for (const button of buttons) button.removeAttribute("data-gl-step-symbol");
    events.abort();
    clear();
    group.classList.remove("gl-stepper");
    buttons.forEach((b,i) => previous[i]==null ? b.removeAttribute("aria-disabled")
      : b.setAttribute("aria-disabled",previous[i]));
  }};
}
