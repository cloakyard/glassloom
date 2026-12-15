// Own one contact for the duration of a gesture. A second finger revokes
// ownership until both contacts lift. Leave taps to native button activation.
export function bindContact(element, {signal, begin, move, end, cancel}) {
  let contact, suppress = false;
  const listen = (node,name,fn,capture = false) => node.addEventListener(name,fn,{signal,capture});
  function finish(event) {
    if (!contact) return;
    const start = contact;
    contact = null;
    start.listeners.abort();
    if (element.hasPointerCapture(start.id)) element.releasePointerCapture(start.id);
    if (!event) {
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
  listen(element,"pointerdown",event => {
    if (!event.isPrimary || event.button !== 0 || contact || begin(event) === false) return;
    suppress = false;
    const listeners = new AbortController();
    contact = {id:event.pointerId, x:event.clientX, y:event.clientY, dx:0, dy:0, axis:null, listeners};
    element.setPointerCapture(contact.id);
    // Only the active control needs global listeners, even in a long list.
    const capture = {signal:listeners.signal, capture:true};
    document.addEventListener("pointerdown",e => {
      if (e.pointerId !== contact.id) finish();
    },capture);
    window.addEventListener("blur",() => finish(),{signal:listeners.signal});
    document.addEventListener("keydown",e => {
      if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        finish();
      }
    },capture);
  });
  listen(element,"pointermove",event => {
    if (contact?.id === event.pointerId) update(contact,event);
  });
  listen(element,"pointerup",event => {
    if (contact?.id === event.pointerId) finish(event);
  });
  for (const name of ["pointercancel","lostpointercapture"]) listen(element,name,event => {
    if (contact?.id === event.pointerId) finish();
  });
  listen(element,"click",event => {
    if (!suppress || event.detail === 0) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    suppress = false;
  },true);
  signal.addEventListener("abort",() => finish(),{once:true});
  return () => finish();
}
