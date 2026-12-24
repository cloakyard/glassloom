import {bindContact,sameBox} from "./contact.mjs";

// One number field owns the value, form reset, bounds and decimal lattice.
// A mouse advances on press and can repeat. Direct contact commits only
// on release in the original half, so a scroll never edits the field.
export function mountStepper(field,{decrement,increment,repeatDelay = 500,repeatInterval = 100}) {
  const group = decrement?.parentElement;
  const buttons = [decrement,increment];
  if (field.tagName!=="INPUT" || field.type!=="number" || field.step==="any" ||
      !group || group!==increment?.parentElement || group.childElementCount!==2 ||
      decrement===increment || group.ownerDocument!==field.ownerDocument ||
      buttons.some(button => button.tagName!=="BUTTON" || button.type!=="button") ||
      group.classList.contains("gl-stepper"))
    throw new TypeError("Expected a stepped number field and two sibling buttons of type button");
  if (![repeatDelay,repeatInterval].every(n=>Number.isFinite(n) && n>0))
    throw new RangeError("Expected positive repeat intervals");
  const win = field.ownerDocument.defaultView;
  const events = new AbortController(), {signal} = events;
  const previous = buttons.map(b => b.getAttribute("aria-disabled"));
  const probe = field.cloneNode();
  let hold, timer, notification;
  group.classList.add("gl-stepper");
  function canStep(i) {
    if (signal.aborted || field.type!=="number" || field.step==="any" ||
        field.matches(":disabled") || field.readOnly || buttons[i].matches(":disabled")) return false;
    probe.value = field.value;
    if (i) probe.stepUp(); else probe.stepDown();
    return probe.value!==field.value;
  }
  function refresh() {
    if (signal.aborted) return;
    if (hold && field.value!==hold.value) cancel();
    for (const key of ["min","max","step","defaultValue"]) {
      if (probe[key]!==field[key]) probe[key] = field[key];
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
    if (current!==hold || !canStep(i)) return false;
    const value = field.value = probe.value;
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
  function clear() {
    win.clearTimeout(timer);
    for (const b of buttons) b.removeAttribute("data-gl-stepping");
    hold = undefined;
  }
  function available() {
    return field.isConnected && group.isConnected && field.value===hold.value &&
      buttons.every((b,i)=>b.parentElement===group && sameBox(hold.boxes[i],b.getBoundingClientRect()));
  }
  function schedule() {
    timer = win.setTimeout(() => {
      if (!hold || !available()) return cancel();
      const current = hold;
      const more = step(current.over);
      if (current!==hold || !more) return;
      current.next += repeatInterval;
      const now = win.performance.now();
      if (current.next<=now) current.next = now+repeatInterval;
      schedule();
    },Math.max(0,hold.next-win.performance.now()));
  }
  const cancel = bindContact(group,{
    signal,
    begin(event,session) {
      const i = buttons.findIndex(b=>b.contains(event.target));
      if (i<0 || hold) return false;
      refresh();
      if (!canStep(i)) return false;
      const mouse = event.pointerType==="mouse";
      if (mouse) buttons[i].focus({preventScroll:true});
      if (session.aborted || signal.aborted || !canStep(i)) return false;
      hold = {boxes:buttons.map(b=>b.getBoundingClientRect()),over:i,mouse,value:field.value,
        next:win.performance.now()+repeatDelay};
      buttons[i].setAttribute("data-gl-stepping","");
      if (mouse && step(i) && !session.aborted && !signal.aborted) schedule();
      if (session.aborted || signal.aborted) clear();
    },
    move(_,event) {
      if (!available()) return cancel();
      const i = hold.boxes.findIndex(b=>event.clientX>=b.left && event.clientX<b.right &&
        event.clientY>=b.top && event.clientY<b.bottom);
      if (i===hold.over) return;
      if (!hold.mouse) return cancel();
      win.clearTimeout(timer);
      buttons[hold.over]?.removeAttribute("data-gl-stepping");
      hold.over = i;
      if (i<0 || !canStep(i)) return;
      buttons[i].setAttribute("data-gl-stepping","");
      const now = win.performance.now();
      if (hold.next<=now) hold.next = now+repeatInterval;
      schedule();
    },
    end() {
      const {over,mouse} = hold;
      clear();
      if (!mouse && over>=0) step(over);
      return false;
    },
    cancel:clear,
  });
  buttons.forEach((b,i) => {
    b.addEventListener("click",() => {
      cancel();
      step(i);
    },{signal});
  });
  field.addEventListener("input",edited,{signal});
  field.addEventListener("change",edited,{signal});
  field.form?.addEventListener("reset",() => {
    cancel();
    win.queueMicrotask(refresh);
  },{signal});
  const observer = new win.MutationObserver(() => { cancel(); refresh(); });
  observer.observe(field,{attributes:true,attributeFilter:["min","max","step","type","value","disabled","readonly"]});
  for (const b of buttons) observer.observe(b,{attributes:true,attributeFilter:["disabled"]});
  refresh();
  return {refresh,cancel,destroy() {
    if (signal.aborted) return;
    observer.disconnect();
    events.abort();
    clear();
    group.classList.remove("gl-stepper");
    buttons.forEach((b,i) => previous[i]==null ? b.removeAttribute("aria-disabled")
      : b.setAttribute("aria-disabled",previous[i]));
  }};
}
