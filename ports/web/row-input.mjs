import {anyContactPoint,disabledRegion,sameBox,watchGesture} from "./contact.mjs";
import {menuMotion} from "./menu-motion.mjs";

const clamp = (min, value, max) => Math.max(min, Math.min(max, value));

// Defer touch selection until release. Leave native scrolling and pinch zoom
// alone, even in manual order. A press belongs to one mounted row and key.
export function rowTouch(body, get, select, open, signal, keyOf = row => row.dataset.key) {
  const doc = body.ownerDocument, win = doc.defaultView;
  let press, suppress = false;
  function finish(commit = false) {
    if (!press) return;
    const {slide} = press;
    win.clearTimeout(press.timer);
    press.events.abort();
    press = undefined;
    if (commit) slide?.end();
    else slide?.cancel();
  }
  const cancel = () => finish();
  function mounted() {
    // A recycled row can have the same node and key by the time of release.
    press.checkRemoval();
    if (!press) return false;
    const {key,row} = press;
    return row.isConnected && get(key) === row && keyOf(row) === key;
  }
  function valid(event) {
    if (!mounted()) return false;
    const {x,y,row} = press;
    const root = row.getRootNode();
    return !anyContactPoint(event,point => Math.hypot(point.clientX-x,point.clientY-y)>10 ||
      !row.contains(root.elementFromPoint(point.clientX,point.clientY)));
  }
  function start(event, row) {
    const {pointerId,clientX:x,clientY:y} = event;
    const key = keyOf(row);
    const events = new AbortController();
    const options = {capture:true,passive:true,signal:events.signal};
    press = {key,row,x,y,events,checkRemoval:watchGesture(row,events.signal,cancel)};
    function track(e) {
      if (!mounted()) return cancel();
      if (!press.moved && !anyContactPoint(e,p=>Math.hypot(p.clientX-x,p.clientY-y)>10)) return;
      press.moved = true;
      press.slide.move(e);
    }
    win.addEventListener("pointermove", e => {
      if (e.pointerId !== pointerId) return;
      if (press.slide) track(e);
      else if (!valid(e)) cancel();
    }, options);
    win.addEventListener("pointerup", e => {
      if (e.pointerId !== pointerId) return;
      if (press.slide) {
        track(e);
        return finish(true);
      }
      const tap = valid(e);
      cancel();
      if (tap) select?.(key,e);
    }, options);
    for (const name of ["pointercancel","lostpointercapture"]) win.addEventListener(name, e => {
      if (e.pointerId === pointerId) cancel();
    }, options);
    for (const name of ["pointerdown","scroll","keydown"]) {
      win.addEventListener(name,cancel,options);
    }
    function hold() {
      win.clearTimeout(press.timer);
      if (!valid(event)) return cancel();
      const held = press;
      const opened = open(row,x,y,true);
      if (!opened || press!==held) return;
      suppress = true;
      if (opened===true) return cancel();
      press.slide = opened;
      row.addEventListener("touchmove", e => {
        if (opened.active() && e.touches.length===1 && e.cancelable) e.preventDefault();
      },{passive:false,signal:events.signal});
    }
    // The browser can deliver its own context menu before our timer.
    win.addEventListener("contextmenu",e => {
      if (!open || !row.contains(e.target) ||
          !(e.pointerType==="touch" || e.sourceCapabilities?.firesTouchEvents)) return cancel();
      if (!press.slide) hold();
    },options);
    if (open) press.timer = win.setTimeout(hold,500);
  }
  if (open) {
    body.addEventListener("pointerdown",()=>{ suppress = false; },{capture:true,signal});
    body.addEventListener("click",e => {
      if (!suppress || !e.detail) return;
      suppress = false;
      e.preventDefault();
      e.stopImmediatePropagation();
    },{capture:true,signal});
  }
  signal.addEventListener("abort",cancel,{once:true});
  return {start,cancel};
}

// Use the top layer so a narrow or horizontally scrolled host cannot clip a
// row command. The context target is independent of the selected rows.
export function rowMenu(host, {body, selector, itemFor, actions, signal, exclude}) {
  const doc = host.ownerDocument;
  const menu = doc.createElement("div");
  menu.className = "gl-row-menu";
  menu.setAttribute("role", "menu");
  menu.popover = "manual";
  menu.tabIndex = -1;
  host.after(menu);
  const motion = menuMotion(menu,signal);
  let anchor, revision = 0;
  function close(restore = true) {
    const closing = ++revision;
    if (!anchor) return;
    const {node, box, guard, check} = anchor;
    const anchored = node.isConnected && sameBox(box,node.getBoundingClientRect());
    anchor = undefined;
    try {
      motion.stop(anchored ? undefined : "anchorHidden");
      if (menu.matches(":popover-open")) menu.hidePopover();
      menu.replaceChildren();
      delete host.dataset.popup;
      if (restore) host.focus({preventScroll: true});
      // Focus handlers can replace the data, reopen a menu or briefly
      // lock the panel. Keep watching the original row until they return.
      check();
      return closing === revision && !guard.signal.aborted;
    } finally {
      guard.abort();
    }
  }
  function open(node, x, y, touch = false) {
    if (!node.isConnected || disabledRegion(node)) return false;
    const key = node.dataset.key;
    const item = itemFor(key);
    if (!item) return false;
    const commands = actions(item, {touch});
    if (!commands?.length) return false;
    close(false);
    for (const {label, disabled, run} of commands) {
      const button = doc.createElement("button");
      button.type = "button";
      button.tabIndex = -1;
      button.setAttribute("role", "menuitem");
      button.textContent = label;
      button.disabled = !!disabled;
      button.onclick = () => {
        // A host may lock and immediately reopen the panel in capture.
        // Retiring a menu also retires its commands, even on the same row.
        anchor?.check();
        if (!menu.contains(button) || !active()) return;
        if (close() && !signal.aborted && node.isConnected && itemFor(key) === item && !disabledRegion(node)) run();
      };
      menu.append(button);
    }
    // Leave room on small touchscreens for the focus ring and shadow.
    const inset = touch ? 12 : 4;
    menu.style.setProperty("--gl-menu-inset", inset + "px");
    menu.toggleAttribute("data-touch",touch);
    menu.setAttribute("aria-label", item.label ?? item.name ?? key);
    host.dataset.popup = "";
    const guard = new AbortController();
    const check = watchGesture(node,guard.signal,()=>{
      guard.abort();
      if (anchor?.guard === guard) close();
    });
    anchor = {node, box: node.getBoundingClientRect(), guard, check};
    menu.showPopover();
    menu.style.left = clamp(inset, x, doc.documentElement.clientWidth - menu.offsetWidth - inset) + "px";
    menu.style.top = clamp(inset, y, doc.documentElement.clientHeight - menu.offsetHeight - inset) + "px";
    motion.open({left:x,top:y});
    menu.focus({preventScroll: true});
    return true;
  }
  // A scrollable menu and a platform context menu have no slide session.
  function hold(node,x,y) {
    if (!open(node,x,y,true)) return false;
    return active() ? motion.hold() ?? true : true;
  }
  function at(node) {
    if (!node) return false;
    const box = node.getBoundingClientRect();
    return open(node, box.left + box.width / 2, box.top + box.height / 2);
  }
  // A platform context menu can beat the timer. Suppress duplicate context
  // events and the compatibility click that may follow a successful hold.
  const active = () => menu.matches(":popover-open");
  body.addEventListener("mousedown", event => {
    if (active()) event.preventDefault();
  }, {signal});
  body.addEventListener("contextmenu", event => {
    const node = event.target.closest(selector);
    if (!node || (exclude && event.target.closest(exclude))) return;
    const touch = event.pointerType === "touch" || !!event.sourceCapabilities?.firesTouchEvents;
    if (active() || open(node, event.clientX, event.clientY, touch)) event.preventDefault();
  }, {signal});
  menu.addEventListener("contextmenu", event => event.preventDefault(), {signal});
  menu.addEventListener("keydown", event => {
    const buttons = [...menu.querySelectorAll("button:enabled")];
    const i = buttons.indexOf(menu.getRootNode().activeElement);
    switch (event.key) {
      case "ArrowDown": buttons[(i + 1) % buttons.length]?.focus(); break;
      case "ArrowUp": buttons[i <= 0 ? buttons.length - 1 : i - 1]?.focus(); break;
      case "Home": buttons[0]?.focus(); break;
      case "End": buttons.at(-1)?.focus(); break;
      case "Escape": close(); break;
      case "Tab": close(); return;
      default: return;
    }
    event.preventDefault();
  }, {signal});
  for (const type of ["pointerdown", "focusin", "scroll", "resize", "blur"]) {
    doc.defaultView.addEventListener(type, event => {
      if (type === "blur" && event.target !== doc.defaultView) return;
      if (!anchor || event.composedPath().includes(menu)) return;
      // Revealing the row before opening can deliver a queued scroll event
      // afterwards. Only dismiss when the anchor actually moved or left.
      if (type === "scroll" && anchor.node.isConnected) {
        const {left, top} = anchor.node.getBoundingClientRect();
        if (left === anchor.box.left && top === anchor.box.top) return;
      }
      close(type === "scroll" || type === "resize");
    }, {capture: true, signal});
  }
  return {hold, at, active, close, destroy() { close(false); menu.remove(); }};
}
