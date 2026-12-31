// A press belongs to the original target, including its position across
// the drag axis. Opening a sidebar can move it without changing its size.
export function sameBox(a,b) {
  return a.left === b.left && a.top === b.top && a.width === b.width && a.height === b.height;
}

// A raised thumb keeps moving after its lift has settled. Rewriting the
// same attribute still queues mutations for every frame of that drag.
// Keep drawing through the last landing frame to clear both optical layers.
export function paintThumbLift(thumb,lift,scaleInCSS = false) {
  const previous = thumb.getAttribute("data-lift");
  if (lift) {
    const value = String(lift);
    if (value !== previous) {
      thumb.setAttribute("data-lift",value);
      if (scaleInCSS) thumb.style.setProperty("--gl-lift",value);
    }
  } else if (previous !== null) {
    thumb.removeAttribute("data-lift");
    if (scaleInCSS) thumb.style.removeProperty("--gl-lift");
  }
  return previous !== null || !!lift;
}

// Shortcuts on a container must leave the marked range to its editor.
// Some intermediate events omit isComposing. At a composition boundary
// the only signal can be the IME process key (229).
export function trackComposition(root, signal) {
  let owner;
  const options = {capture:true, signal};
  const end = event => { if (owner === event.target) owner = undefined; };
  root.addEventListener("compositionstart", event => { owner = event.target; }, options);
  root.addEventListener("compositionend", end, options);
  root.addEventListener("blur", end, options);
  return event => event.isComposing || event.keyCode === 229 || owner === event.target;
}

// macOS can reserve Tab for text fields and use Option+Tab to traverse
// every control. Keep both forms inside modal focus loops. Other modified
// shortcuts, including Alt+Tab on other hosts, stay with the platform.
export function dialogNavigation(event) {
  if (event.defaultPrevented || event.isComposing || event.ctrlKey || event.metaKey) return false;
  return !event.altKey || (event.key === "Tab" && /^Mac/.test(navigator.platform));
}

// A collapsed disclosure can leave its descendants with layout boxes even
// though the browser refuses focus. Only its summary stays in the Tab loop.
function modalStop(el) {
  // An editing host without an explicit tabindex reports -1. Nested
  // editable spans belong to that host unless given their own tab stop.
  if (el.tabIndex < 0 && (el.hasAttribute("tabindex") || !el.isContentEditable ||
      el.parentElement?.isContentEditable)) return false;
  if (el.matches(":disabled") || disabledRegion(el,true)) return false;
  return canShowFocus(el);
}

export function canShowFocus(el) {
  return el.checkVisibility ? el.checkVisibility({visibilityProperty:true}) :
    el.getClientRects().length && getComputedStyle(el).visibility === "visible";
}

// A breakpoint can hide a selected tab or radio without resizing it.
// Refresh the group's entry point before traversal, even from outside.
export function watchTabEntry(group,signal,sync) {
  group.ownerDocument.addEventListener("keydown",event=>{
    if (event.key==="Tab" && dialogNavigation(event) && group.isConnected) sync();
  },{signal,capture:true});
}

// Recompute on each Tab. If the host just disabled the focused control,
// continue from its position. Test visibility only until the next stop.
export function dialogTabTarget(dialog,backwards) {
  const items = [...dialog.querySelectorAll("button,input,select,textarea,[href],[tabindex],summary,[contenteditable]")];
  const start = items.indexOf(dialog.getRootNode().activeElement);
  let i = start<0 && backwards ? 0 : start;
  for (let left=items.length; left; left--) {
    i = (i + (backwards ? -1 : 1) + items.length) % items.length;
    if (modalStop(items[i])) return items[i];
  }
}

// Opening or dismissing a panel can transfer focus before Return lifts.
// Never activate the next command with the repeat of the previous one.
export function preventReturnRepeat(event) {
  if (event.key==="Enter" && event.repeat && !event.isComposing && event.keyCode!==229 &&
      !event.ctrlKey && !event.metaKey && !event.altKey && !event.shiftKey) event.preventDefault();
}

// Capture can consume Escape before it reaches the field. Reuse that
// field's own modality handler without installing document listeners
// for every control or overriding an unrelated host's focus treatment.
const focusKeys = new WeakMap();

// A direct press can retain the previous ring. Firefox can also keep
// :focus-visible off after returning from a touch menu. Only override
// the input modality while this field has native focus.
export function controlFocus(field,signal) {
  const clear = ()=>field.removeAttribute("data-gl-focus");
  const keyboard = event=>{
    if (event.isComposing || event.altKey || event.ctrlKey || event.metaKey || event.key==="Shift") return;
    if (field.dataset.glFocus!=="keyboard") field.dataset.glFocus = "keyboard";
  };
  focusKeys.set(field,keyboard);
  field.addEventListener("keydown",keyboard,{signal,capture:true});
  field.addEventListener("blur",clear,{signal});
  signal.addEventListener("abort",()=>{ focusKeys.delete(field); clear(); },{once:true});
  return type=>{
    if ((type==="touch" || type==="pen" || type==="mouse") && field.getRootNode().activeElement===field)
      field.dataset.glFocus = "direct";
    else clear();
  };
}

// Firefox gives Enter on a link detail 1 with an empty pointerType.
// Older MouseEvents have no pointerType at all and still carry a count.
export const indirectLinkClick = event => !event.detail || event.pointerType==="";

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

// Cancelling pointerdown prevents compatibility mouse events, but browsers
// can still dispatch click on a nested button. A touch can outlive the pen.
// Listen only on this control, only for the overlapping contact, and keep
// scrolling, zoom and keyboard activation available.
function ignorePalm(element, down) {
  down.preventDefault();
  const events = new AbortController();
  const opts = {capture:true,signal:events.signal};
  const id = down.pointerId, win = element.ownerDocument.defaultView;
  const clear = () => events.abort();
  const suppress = e => {
    if (e.pointerId != null ? e.pointerId !== id : !e.sourceCapabilities?.firesTouchEvents) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    if (e.type === "click") clear();
  };
  element.addEventListener("click",suppress,opts);
  element.addEventListener("contextmenu",suppress,opts);
  // A moving row can disappear before release. End the guard even if
  // the browser retargets the contact outside the original element.
  win.addEventListener("blur",clear,{signal:events.signal});
  for (const type of ["pointerdown","pointercancel"]) win.addEventListener(type,e => {
    if (e.pointerId === id) clear();
  },opts);
  win.addEventListener("pointerup",e => {
    // A drag or a suppressed native click may leave no activation to consume.
    if (e.pointerId === id) setTimeout(clear,500);
  },opts);
}

// Modal backdrops target the dialog itself. A tap immediately after a
// slide can deliver touchend without a compatibility click. Consume the
// native tap before closing so it cannot click through to the page.
export function bindBackdropTap(dialog,signal,dismiss) {
  let press;
  const reset = () => {
    press?.events.abort();
    press = undefined;
  };
  signal.addEventListener("abort",reset,{once:true});
  function outside({clientX:x,clientY:y}) {
    const box = dialog.getBoundingClientRect();
    return x<box.left || x>=box.right || y<box.top || y>=box.bottom;
  }
  dialog.addEventListener("pointerdown",event => {
    reset();
    if (!event.isPrimary || event.button!==0 || event.target!==dialog || !outside(event)) return;
    const events = new AbortController();
    press = {touch:event.pointerType==="touch",id:event.pointerId,x:event.clientX,y:event.clientY,
      events,check:watchGesture(dialog,events.signal,reset)};
  },{signal,capture:true});
  const moved = point => Math.max(Math.abs(point.clientX-press.x),Math.abs(point.clientY-press.y))>=6;
  dialog.addEventListener("pointermove",event => {
    if (press?.touch && event.pointerId===press.id && anyContactPoint(event,moved)) reset();
  },{signal});
  dialog.addEventListener("pointercancel",reset,{signal});
  dialog.addEventListener("touchend",event => {
    press?.check();
    if (!press?.touch || !event.cancelable) return;
    const point = event.changedTouches[0];
    const tap = !event.touches.length && point && !moved(point) && outside(point);
    reset();
    if (!tap) return;
    event.preventDefault();
    dismiss();
  },{signal,passive:false});
  dialog.addEventListener("click",event => {
    press?.check();
    const tap = press && event.target===dialog && outside(event);
    reset();
    if (!tap) return;
    event.preventDefault();
    dismiss();
  },{signal});
  return reset;
}

// A field can be mounted before insertion, or reassigned with form=.
// Capture reset on its tree and check the current owner at dispatch.
export function watchFormReset(field,signal,reset) {
  const doc = field.ownerDocument, root = field.getRootNode();
  const receive = event => {
    if (event.target===field.form && event.currentTarget===field.getRootNode()) reset(event);
  };
  doc.addEventListener("reset",receive,{signal,capture:true});
  if (root!==doc) root.addEventListener("reset",receive,{signal,capture:true});
}

// form.reset() returns with fresh values. A browser reset button can
// instead run microtasks between listeners, before the default action.
// Interrupt the grip immediately but read the binding only after dispatch.
export function afterFormReset(field,signal,event,refresh) {
  const win = field.ownerDocument.defaultView, form = field.form;
  function read() {
    if (!signal.aborted && !event.defaultPrevented && field.form===form) refresh();
  }
  win.queueMicrotask(()=>{
    if (event.eventPhase) win.requestAnimationFrame(read);
    else read();
  });
}

const panelAttributes = ["hidden","inert","aria-disabled"];
const controlAttributes = [...panelAttributes,"disabled"];
const inputAttributes = [...controlAttributes,"form","type"];
const numericAttributes = [...inputAttributes,"min","max","step","readonly"];
const layoutAttributes = ["dir","class","style"];

// Compare every old value with the final one. An exact rewrite can be
// ignored, but changing a limit and then restoring it leaves a record
// whose old value differs, even before the observer's first microtask.
export function changedAttribute(record) {
  return record.target.getAttribute(record.attributeName)!==record.oldValue;
}

// A distributed control belongs to the panel around its slot too. Walk
// through that panel before continuing at the shadow host.
export const contactParent = node => node.assignedSlot ?? node.parentNode ?? (node.nodeType===11 && node.host);

// Scroll does not bubble across a shadow boundary. A light DOM control
// can move inside the shadow scroller that hosts its slot.
export function watchAncestorScroll(element,signal,follow) {
  const options = {capture:true,signal};
  element.ownerDocument.defaultView.addEventListener("scroll",follow,options);
  for (let node=element;node;node=contactParent(node))
    if (node.nodeType===11 && node.host) node.addEventListener("scroll",follow,options);
}

// ARIA leaves activation to the application. Check the same ancestors
// as the active contact observer, including hosts of nested shadow roots.
// Hidden ancestors disqualify direct menu and focus targets. A visible
// proxy may still operate a collapsed toolbar command or hidden form input.
export function disabledRegion(element, checkHidden = false) {
  const selector = checkHidden ? '[aria-disabled="true" i], [inert], [hidden]' : '[aria-disabled="true" i], [inert]';
  for (let node=element; node; node=contactParent(node)) {
    if (node.nodeType===1 && node.matches(selector)) return true;
  }
  return false;
}

// A shadow root can return its own controls even if an outer sheet
// covers the host. Confirm each boundary, including closed roots.
function exposedRoot(tree,x,y) {
  while (tree.host) {
    const host = tree.host;
    tree = host.getRootNode();
    if (tree.elementFromPoint(x,y)!==host) return false;
  }
  return true;
}

export function exposedAt(element,x,y) {
  if (!element.isConnected) return false;
  const tree = element.getRootNode();
  return element.contains(tree.elementFromPoint(x,y)) && exposedRoot(tree,x,y);
}

// Direct manipulation can continue beyond the track. Only reject a
// captured lift inside its original bounds that another surface now owns.
export function coveredRelease(element,{clientX:x,clientY:y},box) {
  return x>=box.left && x<box.right && y>=box.top && y<box.bottom && !exposedAt(element,x,y);
}

export function choiceAt(group,x,y,release=true) {
  const tree = group.getRootNode();
  const button = tree.elementFromPoint(x,y)?.closest("button");
  if (button && (!release || exposedRoot(tree,x,y))) return button;
}

// A frozen document may resume with the same focus, geometry and pointer
// ID. End the gesture before timers or a late release can continue it.
export function watchGesture(element,signal,interrupt,onLayout) {
  const doc = element.ownerDocument, win = doc.defaultView;
  for (const name of ["blur","pagehide","resize"]) win.addEventListener(name,interrupt,{signal});
  for (const name of ["visibilitychange","freeze"]) doc.addEventListener(name,interrupt,{capture:true,signal});
  // A renderer can detach and reinsert an entire panel between samples.
  // isConnected and the final bounding box then look unchanged. Watch
  // only the active capture's parent chain, never a whole table subtree.
  const path = new Set();
  const slots = [];
  const input = element.localName==="input";
  const form = input && element.form;
  // A modal makes the underlying page inert without setting [inert].
  // Touch need not focus a switch, so there may be no blur to end it.
  doc.addEventListener("focusin",event=>{
    for (const node of event.composedPath()) {
      if (node.localName==="dialog" && node.matches(":modal")) {
        // A held trigger hands its own contact into the menu it opened.
        const controls = node.id && node.getRootNode()===element.getRootNode() &&
          element.getAttribute("aria-controls")?.split(/\s+/).includes(node.id);
        if (!path.has(node) && !controls) interrupt();
        break;
      }
    }
  },{capture:true,signal});
  function interrupted(records) {
    // Changing a form's ID can transfer a field without mutating it.
    if (input && element.form!==form) return interrupt();
    // An earlier slot with the same name can take over without touching
    // this path. Drain that change on release, before slotchange runs.
    for (const [node,slot] of slots) if (node.assignedSlot !== slot) return interrupt();
    let layout = false;
    for (const record of records) {
      if (record.type === "attributes") {
        // Restoring a control before the next frame must not revive a
        // stale press. The final attribute alone misses that round trip.
        const {target,attributeName,oldValue} = record;
        // Rewriting an already-present boolean attribute keeps the panel
        // open. A close followed by a reopen also leaves a null oldValue.
        if (attributeName==="open" && oldValue!==null && target.hasAttribute("open")) continue;
        if (!changedAttribute(record)) continue;
        if (onLayout && layoutAttributes.includes(attributeName)) {
          layout = true;
          continue;
        }
        if ((attributeName==="slot" || attributeName==="name") &&
            (target.getAttribute(attributeName) ?? "") === (oldValue ?? "")) continue;
        if (attributeName !== "aria-disabled" || oldValue?.toLowerCase() === "true" ||
            target.matches('[aria-disabled="true" i]')) return interrupt();
        continue;
      }
      for (const node of record.removedNodes) {
        if (path.has(node)) return interrupt();
      }
    }
    // Inherited direction and transforms can change a stationary grip
    // without a resize. Check geometry once per batch on the active path.
    if (layout) onLayout(records);
  }
  const observer = new win.MutationObserver(interrupted);
  for (let node = element; node; node = contactParent(node)) {
    path.add(node);
    // A tab switch or a protected tool can take the whole panel out
    // of interaction and restore it in the same task. Restrict observation
    // to the active path so animating siblings never wake this observer.
    if (node.nodeType !== 1) {
      observer.observe(node,{childList:true});
      continue;
    }
    // A disabled fieldset exempts the controls in its first legend.
    const own = node === element;
    const disabled = own || (node.tagName === "FIELDSET" &&
      !node.querySelector(":scope > legend")?.contains(element));
    let attributeFilter = disabled ? controlAttributes : panelAttributes;
    if (own && input) attributeFilter = element.type==="range" || element.type==="number"
      ? numericAttributes : inputAttributes;
    // A panel can disappear and reopen with the same bounds before
    // pointerup. The first summary stays interactive through a collapse.
    if (node.localName==="dialog" || (node.localName==="details" &&
        !path.has(node.querySelector(":scope > summary")))) attributeFilter = [...attributeFilter,"open"];
    if (node.hasAttribute("popover")) node.addEventListener("beforetoggle",event=>{
      if (event.newState==="closed") interrupt();
    },{signal});
    const slot = node.assignedSlot;
    if (slot) {
      slots.push([node,slot]);
      attributeFilter = [...attributeFilter,"slot"];
      slot.addEventListener("slotchange",()=>interrupted([]),{signal});
    }
    if (node.localName==="slot") attributeFilter = [...attributeFilter,"name"];
    if (onLayout) attributeFilter = [...attributeFilter,...layoutAttributes];
    observer.observe(node,{childList:!own,attributeOldValue:true,attributeFilter});
  }
  signal.addEventListener("abort", () => observer.disconnect(), {once:true});
  return () => interrupted(observer.takeRecords());
}

// A menu or picker can replace the command beneath a finger without
// changing the outer bounds. Watch just that list during a press. Drain
// pending changes at lift as well, before the observer microtask runs.
export function watchChoices(group,interrupt) {
  const changed = records => records.some(r => r.type==="childList" || changedAttribute(r));
  const observer = new group.ownerDocument.defaultView.MutationObserver(records => {
    if (changed(records)) interrupt();
  });
  observer.observe(group,{subtree:true,childList:true,attributeOldValue:true,
    attributeFilter:["disabled","aria-disabled","hidden","inert"]});
  return {
    changed:() => changed(observer.takeRecords()),
    disconnect:() => observer.disconnect(),
  };
}

// Custom captures (such as a virtualized table viewport) share the same
// interruption policy. The caller aborts options.signal on release.
export function watchContact(element,event,options,interrupt,onLayout) {
  const doc = element.ownerDocument, win = doc.defaultView;
  const pen = event.pointerType === "pen", id = event.pointerId;
  // Match the clock of a normal lift, even when a whole gesture queues
  // behind a busy frame. Lifecycle and DOM interruptions have no input time.
  const stop = e => interrupt(e.timeStamp,e);
  const checkRemoval = watchGesture(element,options.signal,() => interrupt(),onLayout);
  // With multiple mouse buttons down, releasing the primary button
  // sends pointermove. The final pointerup may belong to another button.
  const mouse = event.pointerType === "mouse";
  if (mouse) win.addEventListener("pointermove", e => {
    if (e.pointerId === id && !(e.buttons & 1)) stop(e);
  }, options);
  win.addEventListener("pointerup", e => {
    if (e.pointerId !== id) return;
    if (mouse && e.button !== 0) stop(e);
    // Programmatic dispatch can beat the observer's microtask.
    else checkRemoval();
  }, options);
  // Capture loss can target an ancestor after a remount or occur inside
  // the focus handler that starts an edit. Observe it before either case.
  for (const type of ["pointercancel","lostpointercapture"]) win.addEventListener(type,e => {
    if (e.pointerId === id) stop(e);
  },options);
  win.addEventListener("pointerdown",e => {
    // Pointer IDs can be reused after an up that never reached this
    // document. The new down must start from the committed value.
    if (e.pointerId === id) return stop(e);
    // A resting finger over this pen stroke must not steal the preview.
    // Leave unrelated controls, page scrolling and pinch zoom alone.
    if (pen && e.pointerType === "touch" && e.composedPath().includes(element)) {
      ignorePalm(element,e);
      return;
    }
    stop(e);
  },options);
  return checkRemoval;
}

// Snapshot the scrollable axes at contact down. Include distributed
// controls and shadow hosts, but stop at a fixed panel over a long page.
function scrollAxes(group) {
  const doc = group.ownerDocument, win = doc.defaultView;
  let x = false, y = false;
  for (let el=group;el;el=el.assignedSlot ?? el.parentElement ?? el.getRootNode().host) {
    const css = win.getComputedStyle(el), root = el===doc.scrollingElement;
    // A visible root propagates the body's overflow to the viewport.
    const overflow = root && css.overflowY==="visible" && doc.body ? win.getComputedStyle(doc.body) : css;
    const canPan = mode=>mode==="auto" || mode==="scroll" || (root && mode==="visible");
    x ||= canPan(overflow.overflowX) && el.clientWidth>0 && el.scrollWidth>el.clientWidth;
    y ||= canPan(overflow.overflowY) && el.clientHeight>0 && el.scrollHeight>el.clientHeight;
    if (root || css.position==="fixed" || (x && y)) break;
  }
  return x || y ? {x,y} : null;
}

// A slow start and a fast swipe can have the same dwell. The native
// speed sweep separates them around 10 pt of travel and 150 ms of age.
// Keep this decision separate from the 6 px axis lock used for edits.
export const scrollHoldMs = 150;
function measurePan(start,point) {
  if (Math.max(Math.abs(point.clientX-start.x),Math.abs(point.clientY-start.y)) >= 10)
    start.afterHold = point.timeStamp-start.downAt >= scrollHoldMs;
}

// Inside a vertical scroll view the whole switch and segmented strip
// share the delay, including the exposed rail and unselected options.
// The starting position still decides what a horizontal drag can edit.
export function heldVertical({axis,afterHold,scroll}) {
  return axis==="y" && afterHold && scroll?.y;
}

// Use the dispatched move alone when a browser can't supply the packet.
// A partial sample or another pointer must not choose the gesture axis
// or inject non-finite coordinates into the control's motion.
function contactSamples(event) {
  let points;
  try { points = event.getCoalescedEvents?.(); }
  catch { return; }
  if (!Array.isArray(points) || !points.length) return;
  const valid = p => Number.isFinite(p?.clientX) && Number.isFinite(p.clientY) &&
    Number.isFinite(p.timeStamp) && (p.pointerId==null || p.pointerId===event.pointerId) &&
    (p.pointerType==null || p.pointerType===event.pointerType);
  for (const point of points) if (!valid(point)) return points.filter(valid);
  return points;
}

// Inspect history in delivery order. The first excursion can both
// disqualify a tap and decide which direction owns the rest of a drag.
export function anyContactPoint(event,test) {
  if (event.type==="pointermove" && contactSamples(event)?.some(test)) return true;
  return test(event);
}

// A composite control may own Escape for both its active button and its
// surrounding presentation. Always revoke the press first. Leave the key
// on its normal path only when the event actually reaches that owner.
function cancelWithEscape(event,interrupt,owner) {
  interrupt(event.timeStamp);
  if (owner && event.composedPath().includes(owner)) return;
  event.preventDefault();
  event.stopPropagation();
}

// A checkbox or button activates on Space *release*. A panel can become
// unavailable and return between the two keys, just as during a drag.
export function bindActivation(element,signal,release,field=element,onSpace,escapeOwner) {
  // undefined is idle. false waits for a revoked Space to lift, without
  // retaining a detached button, observer or path if that lift is lost.
  let space;
  function endSpace(cancelled,stamp) {
    if (!space) return;
    space.events.abort();
    space = false;
    onSpace?.(false,cancelled,stamp);
  }
  const interrupt = () => endSpace(true);
  const cancel = stamp => { interrupt(); release?.(stamp); };
  signal.addEventListener("abort",interrupt,{once:true});
  element.addEventListener("keydown",event=>{
    if (event.defaultPrevented || event.isComposing || event.keyCode===229) return;
    if (event.key==="Escape" && space) return cancelWithEscape(event,interrupt,escapeOwner);
    const key = event.key===" ";
    if (!key && !(event.key==="Enter" && event.target.localName==="button")) return;
    if (key && event.repeat) {
      if (!space) event.preventDefault();
      return;
    }
    cancel();
    const button = event.target;
    if (signal.aborted || !field.isConnected || disabledRegion(button) || (element!==field && disabledRegion(field))) {
      if (key) space = false;
      event.preventDefault();
      return;
    }
    if (!key) return;
    const events = new AbortController();
    const options = {signal:events.signal,capture:true};
    const check = watchGesture(button,events.signal,interrupt);
    const checkField = element===field ? null : watchGesture(field,events.signal,interrupt);
    space = {events,button,check,checkField};
    button.addEventListener("blur",interrupt,options);
    button.ownerDocument.defaultView.addEventListener("pointerdown",interrupt,options);
    // Keep the tint and Space activation on the same observer and lifetime.
    onSpace?.(true,false,event.timeStamp);
  },{signal});
  element.addEventListener("keyup",event=>{
    if (event.key!==" " || space===undefined) return;
    if (space) space.check();
    if (space) space.checkField?.();
    const button = event.target;
    const stale = !space || button!==space.button;
    endSpace(stale || event.defaultPrevented,event.timeStamp);
    space = undefined;
    if (!stale || event.defaultPrevented) return;
    // Preventing keyup leaves the browser armed for a later key, even
    // when that keydown is cancelled. Let it finish and consume only
    // its own native click. A host's explicit .click() can still run.
    const guard = new AbortController();
    const options = {signal:guard.signal,capture:true};
    const clear = () => guard.abort();
    element.addEventListener("keydown",clear,options);
    element.addEventListener("pointerdown",clear,options);
    element.addEventListener("click",click=>{
      if (click.detail || !click.isTrusted || event.defaultPrevented || click.target!==button) return;
      click.preventDefault();
      click.stopImmediatePropagation();
      clear();
    },options);
    element.ownerDocument.defaultView.setTimeout(clear,0);
  },{signal});
  return cancel;
}

// A compatibility click can target a newly exposed control after the
// original target disappears. Block only the owning finger's release,
// leaving scroll and pinch moves alone. Omit signal when selection can
// unmount the control before touchend. The touch target then retains
// the guard until that same finger lifts or the browser cancels.
export function claimTouch(event,lifetime,signal) {
  if (event.pointerType!=="touch") return;
  const target = event.target, guard = new AbortController();
  target.addEventListener("touchstart",down=>{
    if (down.changedTouches.length!==1) return;
    const id = down.changedTouches[0].identifier;
    function end(up) {
      // WKWebView can still deliver a release through the combined
      // listener after a tap disarmed its guard. Check the owners here.
      // The pointer lifetime itself ends before a valid drag release.
      if (guard.signal.aborted || signal?.aborted) return;
      if (![...up.changedTouches].some(point=>point.identifier===id)) return;
      guard.abort();
      if (up.type==="touchend" && up.cancelable) up.preventDefault();
    }
    const until = signal ? AbortSignal.any([signal,guard.signal]) : guard.signal;
    const options = {signal:until,capture:true,passive:false};
    target.addEventListener("touchend",end,options);
    target.addEventListener("touchcancel",end,options);
  },{signal:lifetime,once:true,passive:true});
  return guard;
}

function gestureAxis(dx,dy) {
  return Math.max(dx,dy)>=6 ? (dx>dy ? "x" : "y") : null;
}

// A second finger revokes ownership until both contacts lift. Native button
// activation owns taps. Grids can use implicit capture on the original cell.
export function bindContact(element, {signal, unavailable, begin, move, end, cancel, onLayout, capture = true,
  coalesced = false, retainPan, nativeClick = false, escapeOwner, onEscape, axisFor = gestureAxis}) {
  const doc = element.ownerDocument;
  let contact, starting, interrupted, labelGuard, suppress = false;
  // A cancelled release can land on the wrapping label. WebKit then
  // forwards a detail-zero click indistinguishable from keyboard input.
  // Guard the original label click, and let a fresh label press disarm
  // the old guard even when the previous release landed off the field.
  function guardLabels() {
    if (labelGuard || signal.aborted || !element.labels?.length) return;
    labelGuard = new AbortController();
    const options = {capture:true,signal:labelGuard.signal};
    function label(event) {
      if (element.contains(event.target) || event.currentTarget.control!==element) return;
      if (event.type==="click") return guardClick(event);
      if (event.isPrimary && event.button===0 && !auxiliaryPen(event)) fresh(event);
    }
    for (const el of element.labels) {
      el.addEventListener("pointerdown",label,options);
      el.addEventListener("click",label,options);
    }
  }
  function clearLabels() {
    if (suppress || interrupted?.size) return;
    labelGuard?.abort();
    labelGuard = undefined;
  }
  function fresh(event) {
    const {pointerType:type,pointerId:id} = event;
    if (interrupted?.get(type)?.id===id) interrupted.delete(type);
    suppress = false;
    clearLabels();
  }
  // A mouse can take over while the revoked touch is still down, or
  // vice versa. Keep only one primary ID per type, even if a browser
  // loses the release or reuses the ID on its next press.
  function revoke(type,id) {
    suppress = {type,id};
    (interrupted ??= new Map()).set(type,suppress);
    guardLabels();
  }
  element.addEventListener("pointerup",event => {
    // WebKit reports a touch click as a mouse click. Resolve ownership
    // on the preceding pointerup while the original ID is still known.
    const old = interrupted?.get(event.pointerType);
    if (event.isPrimary && old && old.id===event.pointerId) suppress = old;
  },{signal,capture:true});
  function finish(event,stamp,interruption) {
    if (!contact) return starting?.abort();
    const start = contact;
    if (event && element.isConnected) {
      // The last move can synchronously blur, suspend or reparent the
      // control. Keep the interruption listeners until that preview settles.
      if (start.ending) return;
      start.ending = true;
      try {
        update(start,event);
        if (contact === start) start.checkRemoval();
      } catch (error) {
        if (contact === start) finish();
        throw error;
      }
      if (contact !== start) return;
    }
    contact = null;
    start.listeners.abort();
    if (capture && element.hasPointerCapture(start.id)) element.releasePointerCapture(start.id);
    if (!event || !element.isConnected) {
      revoke(start.pointerType,start.id);
      cancel(stamp,interruption);
      return;
    }
    // A button can exit and re-enter its face. Let the browser decide
    // whether that release clicks. Revoked presses still use revoke().
    suppress = end(start,event) === false || (!start.nativeClick && !!start.axis);
    if (suppress) guardLabels();
  }
  function measure(start,point) {
    start.dx = point.clientX-start.x;
    start.dy = point.clientY-start.y;
    // Use the same decision for a coalesced sample, a move and a lift.
    if (!start.axis) start.axis = axisFor(Math.abs(start.dx),Math.abs(start.dy));
  }
  function update(start,event) {
    // A host can hide and restore the same control before another move
    // in this task. Revoke the preview before it can publish stale input.
    start.checkRemoval();
    if (contact !== start) return;
    // A barrel button or eraser can interrupt even a native click between
    // dispatched moves. Only pens need packet history on a plain button.
    const pen = event.pointerType==="pen";
    const pendingPan = retainPan && start.touch && start.afterHold===undefined;
    const sample = pen || (!start.nativeClick && (!start.axis || coalesced || pendingPan));
    const points = sample && event.type==="pointermove" ? contactSamples(event) : undefined;
    const auxiliary = pen && points?.find(auxiliaryPen);
    if (auxiliary) return finish(undefined,auxiliary.timeStamp,auxiliary);
    if (start.nativeClick) return move(start,event);
    // Lock the axis on the same excursion whether moves arrive separately
    // or in one packet. A vertical start must not become a full row swipe.
    // Only controls using the path need history after the axis is known.
    let history;
    if (points?.length) {
      let first = 0;
      while (!start.axis && first<points.length) {
        measure(start,points[first]);
        if (!start.axis) first++;
      }
      if (coalesced || pendingPan) {
        // A press can cross a button boundary before moving far enough
        // to choose an axis. Keep those samples for hit tests only.
        // Motion followers still start at the decisive displacement.
        if (coalesced==="all") first = 0;
        const last = points.at(-1);
        const end = points.length - Number(last.clientX===event.clientX && last.clientY===event.clientY &&
          last.timeStamp===event.timeStamp);
        if (first<end) history = first===0 && end===points.length ? points : points.slice(first,end);
      }
    }
    if (pendingPan) {
      if (history) for (const point of history) {
        measurePan(start,point);
        if (start.afterHold!==undefined) break;
      }
      if (start.afterHold===undefined) measurePan(start,event);
    }
    measure(start,event);
    move(start,event,history);
  }
  element.addEventListener("pointerdown",event => {
    if (!event.isPrimary || event.button !== 0 || contact || starting || auxiliaryPen(event)) return;
    const {pointerType:type,pointerId:id} = event;
    fresh(event);
    if (element.matches(":disabled") || disabledRegion(element) || unavailable?.(event)) {
      // A control, fieldset or panel can reopen before the compatibility click.
      revoke(type,id);
      event.preventDefault();
      return;
    }
    // Native click groups only need the release guard. Leave their
    // enabled presses to the browser without installing gesture observers.
    if (!begin) return;
    // Focusing a control or starting a preview can synchronously suspend
    // the page, remount the view or hand the edit to another control.
    const listeners = starting = new AbortController();
    const options = {signal:listeners.signal, capture:true};
    const interrupt = (stamp,interruption) => finish(undefined,stamp,interruption);
    try {
      const checkRemoval = watchContact(element,event,options,interrupt,onLayout);
      doc.addEventListener("pointerup",e => {
        if (id !== e.pointerId) return;
        if (auxiliaryPen(e)) interrupt(e.timeStamp,e);
        else finish(e);
      },options);
      doc.addEventListener("keydown",e => {
        if (e.key !== "Escape" || e.isComposing) {
          // A keyboard adjustment can take over the current preview before
          // the observer runs, just like the last pointer sample.
          contact?.checkRemoval();
          return;
        }
        // Resolve the focused input or stepper half in its own tree
        // before cancellation can transfer focus to a different field.
        const field = element.getRootNode().activeElement;
        if (field && element.contains(field)) focusKeys.get(field)?.(e);
        cancelWithEscape(e,interrupt,escapeOwner);
        onEscape?.(e);
      },options);
      const touch = event.pointerType==="touch";
      const scroll = retainPan && touch ? scrollAxes(element) : null;
      const response = begin(event,listeners.signal,scroll);
      if (response === false || signal.aborted) return;
      // A disabled child can become available before lift. Keep its
      // compatibility click revoked while unrelated targets stay native.
      if (response === "disabled") {
        revoke(type,id);
        event.preventDefault();
        return;
      }
      checkRemoval();
      if (listeners.signal.aborted || !element.isConnected) {
        revoke(type,id);
        cancel();
        return;
      }
      // Only real pointer streams have a browser capture target.
      if (capture && event.isTrusted) {
        try { element.setPointerCapture(id); }
        catch (error) {
          revoke(type,id);
          cancel();
          if (error.name !== "NotFoundError") throw error;
          return;
        }
      }
      // A mixed control can page by finger and retain native clicks for
      // the mouse and pen, including a pointer that exits and re-enters.
      contact = {id, nativeClick:nativeClick || response==="native", pointerType:type, x:event.clientX, y:event.clientY, dx:0, dy:0, axis:null, listeners, checkRemoval,
        touch,scroll,downAt:event.timeStamp};
    } finally {
      starting = undefined;
      if (!contact) listeners.abort();
    }
    doc.addEventListener("pointermove",e => {
      if (contact.id !== e.pointerId) return;
      if (auxiliaryPen(e)) interrupt(e.timeStamp,e);
      else update(contact,e);
    },options);
  },{signal});
  // Capture keeps events on the control but does not stop a browser
  // pan. Cancel only single-finger moves belonging to a retained grip.
  // Leave early pans, a second contact and noncancelable moves alone.
  if (retainPan) element.addEventListener("touchmove",event=>{
    if (!contact?.touch || !contact.axis || !event.cancelable || event.touches.length!==1) return;
    contact.checkRemoval();
    if (contact && retainPan(contact)) event.preventDefault();
  },{signal,passive:false});
  function guardClick(event) {
    // A delayed click can arrive after the replacement has already
    // lifted. Consume its own ID without clearing the other handoff.
    const old = interrupted?.get(event.pointerType);
    const blocked = old && old.id===event.pointerId ? old : suppress;
    const indirect = element.localName==="a" ? indirectLinkClick(event) : event.detail===0;
    if ((!blocked || indirect) && !disabledRegion(element)) return;
    event.preventDefault();
    if (event.currentTarget===element) event.stopImmediatePropagation();
    if (event.detail && blocked) {
      if (blocked.type) interrupted.delete(blocked.type);
      if (blocked===suppress) suppress = false;
      clearLabels();
    }
  }
  element.addEventListener("click",guardClick,{signal,capture:true});
  signal.addEventListener("abort",() => { labelGuard?.abort(); finish(); },{once:true});
  return stamp => finish(undefined,Number.isFinite(stamp) ? stamp : undefined);
}
