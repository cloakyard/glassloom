// A click can be a MouseEvent even when it follows a touch. Keep the last
// pointer source on this opener only. Keyboard and programmatic opens reset it.
export function touchActivation(opener, signal) {
  let touch = false;
  opener.addEventListener("pointerdown", event => {
    if (event.isPrimary) touch = event.pointerType === "touch";
  }, {signal});
  opener.addEventListener("pointercancel", () => { touch = false; }, {signal});
  return event => {
    // WebKit sends a mouse-typed compatibility click after touchend.
    const source = event?.detail && (touch || event.pointerType === "touch");
    touch = false;
    return !!source;
  };
}

// A barrel-button chord changes buttons without another pointerdown. Only
// the pen tip owns a direct edit. Preserve native barrel and eraser actions.
export const auxiliaryPen = event => event.pointerType === "pen" && (event.buttons & (2 | 32));

// Custom captures (such as a virtualized table viewport) share the same
// interruption policy. The caller aborts options.signal on release.
export function watchContact(element,event,options,interrupt) {
  const doc = element.ownerDocument, win = doc.defaultView;
  const pen = event.pointerType === "pen", id = event.pointerId;
  win.addEventListener("pointerdown",e => {
    if (e.pointerId === id) return;
    // A resting finger over this pen stroke must not steal the preview.
    // Leave unrelated controls, page scrolling and pinch zoom alone.
    if (pen && e.pointerType === "touch" && e.composedPath().includes(element)) {
      e.preventDefault();
      return;
    }
    interrupt();
  },options);
  for (const name of ["blur","pagehide","resize"]) win.addEventListener(name,interrupt,{signal:options.signal});
  doc.addEventListener("visibilitychange",interrupt,options);
}

// A second finger revokes ownership until both contacts lift. Native button
// activation owns taps. Grids can use implicit capture on the original cell.
export function bindContact(element, {signal, begin, move, end, cancel, capture = true}) {
  const doc = element.ownerDocument;
  let contact, suppress = false;
  function finish(event) {
    if (!contact) return;
    const start = contact;
    contact = null;
    start.listeners.abort();
    if (capture && element.hasPointerCapture(start.id)) element.releasePointerCapture(start.id);
    if (!event || !element.isConnected) {
      suppress = true;
      cancel();
      return;
    }
    update(start,event);
    suppress = end(start,event) === false || !!start.axis;
  }
  function update(start,event) {
    start.dx = event.clientX-start.x;
    start.dy = event.clientY-start.y;
    if (!start.axis && Math.max(Math.abs(start.dx),Math.abs(start.dy)) >= 6) {
      start.axis = Math.abs(start.dx) > Math.abs(start.dy) ? "x" : "y";
    }
    move(start,event);
  }
  element.addEventListener("pointerdown",event => {
    if (!event.isPrimary || event.button !== 0 || contact || auxiliaryPen(event)) return;
    suppress = false;
    if (begin(event) === false || signal.aborted) return;
    const listeners = new AbortController();
    contact = {id:event.pointerId, x:event.clientX, y:event.clientY, dx:0, dy:0, axis:null, listeners};
    // Only real pointer streams have a browser capture target.
    if (capture && event.isTrusted) element.setPointerCapture(contact.id);
    // Only the active control needs global listeners, even in a long list.
    const options = {signal:listeners.signal, capture:true};
    const interrupt = () => finish();
    watchContact(element,event,options,interrupt);
    doc.addEventListener("pointermove",e => {
      if (contact.id !== e.pointerId) return;
      if (auxiliaryPen(e)) interrupt();
      else update(contact,e);
    },options);
    doc.addEventListener("pointerup",e => {
      if (contact.id === e.pointerId) finish(auxiliaryPen(e) ? undefined : e);
    },options);
    for (const name of ["pointercancel","lostpointercapture"]) doc.addEventListener(name,e => {
      if (contact.id === e.pointerId) interrupt();
    },options);
    doc.addEventListener("keydown",e => {
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        interrupt();
      }
    },options);
  },{signal});
  element.addEventListener("click",event => {
    if (!suppress || event.detail === 0) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    suppress = false;
  },{signal,capture:true});
  signal.addEventListener("abort",() => finish(),{once:true});
  return () => finish();
}
