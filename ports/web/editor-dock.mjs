import {bindContact} from "./contact.mjs";
import {editorBreakpoints, editorDefaults, watchEditorSpace} from "./editor-space.mjs";

const translate = (x,y) => "translate("+x+"px,"+y+"px)";
const contains = (box,x,y) => x >= box.left && x < box.right && y >= box.top && y < box.bottom;

// Validate before bindTabs installs listeners or changes panel visibility.
export function dockOptions(options) {
  const spring = {...editorDefaults.spring,...options.spring};
  const {duration,reversalImpulse} = spring;
  if (!Number.isFinite(duration) || duration < 0 || !Number.isFinite(reversalImpulse) ||
      reversalImpulse < 0 || reversalImpulse > 1)
    throw new RangeError("Expected nonnegative milliseconds and a reversal impulse from 0 to 1");
  return {...options,spring,breakpoints:editorBreakpoints(options.breakpoints)};
}

// GlassPairMotion's critically damped response. Speed is
// signed travel per unit of normalized time t, not pixels per display frame.
function glide(marker,from,to,y,speed,{duration,reversalImpulse}) {
  const distance = to-from;
  if (Math.abs(distance) < .02) return;
  const omega = 2*Math.PI/duration;
  const slope = speed*distance < 0 ? 1-reversalImpulse : 1-Math.min(1,speed/distance);
  // Sample densely near takeoff and sparsely in the tail. Let the compositor
  // interpolate at the display rate, including on the solid fallback.
  const keys = [];
  let t = 0;
  for (let i=0;i<=64;i++) {
    t = (i/16)**2;
    const remaining = distance*(1+slope*t)*Math.exp(-t);
    if (Math.abs(remaining) < .02 || i === 64) break;
    keys.push({offset:t,transform:translate(to-remaining,y)});
  }
  for (const key of keys) key.offset /= t;
  keys.push({offset:1,transform:translate(to,y)});
  const animation = marker.animate(keys,t/omega);
  return {animation, speed() {
    const elapsed = omega*animation.currentTime;
    return distance*(1-slope+slope*elapsed)*Math.exp(-elapsed);
  }};
}

export function availableTab(tab) {
  return !tab.hidden && !tab.matches(':disabled, [aria-disabled="true" i]') &&
    !tab.closest("[data-gl-section][hidden]");
}

// The indicator has no semantics or hit target. A host can optionally include
// it after the dock in its surface stack for a second, refracting lens.
export function bindEditorDock(root, tabs, refresh, {container = root.ownerDocument.documentElement,
  showTogether = false, invalidate, fallbackFocus, breakpoints, spring}) {
  const events = new AbortController(), {signal} = events;
  const doc = root.ownerDocument, win = doc.defaultView;
  const reduced = win.matchMedia("(prefers-reduced-motion: reduce)");
  const panels = tabs.map(tab => root.getRootNode().getElementById(tab.getAttribute("aria-controls")));
  const marker = doc.createElement("i");
  marker.className = "gl-selection";
  marker.setAttribute("aria-hidden","true");
  marker.hidden = true;
  const original = root.hidden;
  const styled = root.classList.contains("gl-destinations");
  root.classList.add("gl-destinations");
  root.prepend(marker);
  let joined = false, drag, last, motion, frame = 0;
  const usable = tab => root.contains(tab) && availableTab(tab);
  const selected = () => tabs.find(tab => usable(tab) && tab.getAttribute("aria-selected") === "true");
  const matches = (node,box) => {
    const now = node.getBoundingClientRect();
    return now.left === box.left && now.top === box.top && now.width === box.width && now.height === box.height;
  };
  function measureDock() {
    const {left,top,width,height} = root.getBoundingClientRect();
    return {left,top,width,height,originX:left+root.clientLeft,originY:top+root.clientTop};
  }
  function place(box,area,left = box.left) {
    const x = left-area.originX, y = box.top-area.originY;
    const tracking = root.hasAttribute("data-gl-tracking");
    if (!marker.hidden && !(tracking && motion) && last?.x === x && last.y === y && last.width === box.width &&
        last.height === box.height && last.left === area.left && last.top === area.top) return;
    const animate = !marker.hidden && spring.duration > 0 && !reduced.matches && !tracking &&
      last.y === y && last.x !== x && last.left === area.left && last.top === area.top;
    // Read the actual composited position only when interrupting a spring.
    const from = animate && motion ? marker.getBoundingClientRect().left-area.originX : last?.x;
    const speed = animate && motion ? motion.speed() : 0;
    stop();
    if (marker.hidden) marker.hidden = false;
    if (last?.width !== box.width) marker.style.width = box.width+"px";
    if (last?.height !== box.height) marker.style.height = box.height+"px";
    last = {x,y,width:box.width,height:box.height,left:area.left,top:area.top};
    marker.style.transform = translate(x,y);
    if (animate) motion = glide(marker,from,x,y,speed,spring);
    if (motion) {
      motion.animation.onfinish = motion.animation.oncancel = settle;
      if (invalidate) frame = win.requestAnimationFrame(follow);
    }
    invalidate?.();
  }
  function position() {
    if (signal.aborted) return;
    const box = root.hidden ? null : selected()?.getBoundingClientRect();
    if (box?.width && box.height) place(box,measureDock());
    else if (!marker.hidden) {
      stop();
      marker.hidden = true;
      invalidate?.();
    }
  }
  // Only a refracting host needs redraws during compositor travel.
  function follow() {
    frame = 0;
    invalidate?.();
    if (motion && !frame && motion.animation.playState === "running") {
      frame = win.requestAnimationFrame(follow);
    }
  }
  function stop() {
    if (!motion) return;
    win.cancelAnimationFrame(frame);
    frame = 0;
    motion.animation.onfinish = motion.animation.oncancel = null;
    motion.animation.cancel();
    motion = null;
  }
  function settle() {
    if (!motion) return;
    stop();
    invalidate?.();
  }
  reduced.addEventListener("change",() => {
    if (!reduced.matches) return;
    settle();
    if (drag?.target) place(drag.target.box,drag.area);
    else if (drag) position();
  },{signal});
  function release() {
    drag = null;
    root.removeAttribute("data-gl-tracking");
    root.removeAttribute("data-gl-pressed");
  }
  function reset() {
    release();
    position();
  }
  const cancel = bindContact(root,{signal,capture:false,
    begin(e) {
      const tab = e.target.closest('button[role="tab"]');
      if (!tabs.includes(tab) || !usable(tab) || joined) return false;
      const items = tabs.filter(usable).map(node => ({node,box:node.getBoundingClientRect()}));
      const start = items.find(item => item.node === tab);
      drag = {area:measureDock(), items, start, rtl:root.matches(":dir(rtl)"),
        left:Math.min(...items.map(item => item.box.left)), right:Math.max(...items.map(item => item.box.right))};
      if (tab === selected()) root.toggleAttribute("data-gl-pressed",true);
    },
    move({axis,dx,x,y},e) {
      if (!drag || !axis) return;
      const {items,start,left,right,area} = drag;
      // Several contact samples can arrive between paints. Reuse the same
      // geometry for that frame, but always recheck the release synchronously.
      const time = doc.timeline.currentTime;
      const check = time == null || time !== drag.checked || e.type === "pointerup";
      if (axis !== "x" || !usable(start.node) ||
          (check && (drag.rtl !== root.matches(":dir(rtl)") || !matches(root,area)))) {
        cancel();
        return;
      }
      drag.checked = time;
      // Follow the contact continuously. A gap, a disabled destination or
      // a release outside the tabs never changes the selected panel.
      drag.target = items.find(({node,box}) => contains(box,e.clientX,e.clientY) && usable(node));
      if (!drag.grip) {
        // Catch a returning lens where the finger met it. A press outside
        // the moving lens still follows the tab under the pointer.
        const visible = motion && marker.getBoundingClientRect();
        drag.grip = visible && contains(visible,x,y) ? visible : start.box;
        root.toggleAttribute("data-gl-tracking",true);
        root.toggleAttribute("data-gl-pressed",true);
      }
      if (reduced.matches) {
        if (drag.target) place(drag.target.box,area);
        else position();
      } else {
        const grip = drag.grip;
        place(grip,area,Math.max(left,Math.min(right-grip.width,grip.left+dx)));
      }
    },
    end({axis}) {
      // A synchronous relayout can beat both observers on the last sample.
      const target = drag?.target;
      const next = target && matches(target.node,target.box) && matches(drag.start.node,drag.start.box)
        ? target.node : null;
      release();
      if (axis === "x" && next && usable(next)) next.click();
      position();
    },
    cancel:reset,
  });
  function sync() {
    // Cancelling a contact already restores the indicator in reset().
    if (drag) cancel();
    else position();
  }
  root.addEventListener("keydown",cancel,{signal});
  // Firefox and WebKit can detach a focused tab without sending focusout.
  // Keep ownership through unrelated mutations, including changes in direction.
  const initialFocus = root.getRootNode().activeElement;
  let focusedTab = tabs.includes(initialFocus) ? initialFocus : null;
  root.addEventListener("focusin",e => {
    focusedTab = tabs.includes(e.target) ? e.target : null;
  },{signal});
  root.addEventListener("focusout",e => {
    if (e.relatedTarget) focusedTab = null;
    else if (focusedTab === e.target) {
      // Chromium blurs *before* detaching. Wait until remove() has
      // returned to distinguish that from a blur on a surviving tab.
      const tab = focusedTab;
      win.queueMicrotask(() => {
        if (focusedTab === tab && usable(tab) && root.getRootNode().activeElement !== tab) focusedTab = null;
      });
    }
    if (!root.contains(e.relatedTarget)) cancel();
  },{signal});
  // Resize, mirroring and availability changes are layout corrections.
  // Only moving between destinations should animate across the dock.
  const sizes = new win.ResizeObserver(() => {
    if (drag && matches(root,drag.area) && drag.items.every(({node,box}) => matches(node,box))) return;
    sync();
    settle();
  });
  sizes.observe(root);
  const changes = new win.MutationObserver(() => {
    const lostFocus = focusedTab && !usable(focusedTab);
    if (lostFocus) focusedTab = null;
    refresh({},joined);
    settle();
    // A host may already have moved focus outside the dock or its shadow root.
    if (lostFocus && !root.hidden && (!doc.activeElement || doc.activeElement === doc.body)) {
      selected()?.focus({preventScroll:true});
    }
  });
  // Direction can change on the editor or document without resizing any
  // tab. Also reconcile removed and reinserted destinations at the source.
  for (let el = root; el; el = el.parentElement ?? el.getRootNode().host) {
    changes.observe(el,{attributes:true,attributeFilter:["dir"]});
  }
  for (const section of root.querySelectorAll(":scope > [data-gl-section]")) {
    changes.observe(section,{childList:true,attributes:true,attributeFilter:["dir"]});
  }
  for (const tab of tabs) {
    sizes.observe(tab);
    changes.observe(tab,{attributes:true, attributeFilter:["hidden","disabled","aria-disabled","dir"]});
  }
  function focusPane() {
    const move = node => {
      if (!node?.isConnected || root.contains(node)) return false;
      node.focus({preventScroll:true});
      return node.getRootNode().activeElement === node;
    };
    if (move(fallbackFocus)) return;
    const current = panels[tabs.indexOf(selected())];
    for (const panel of [current,...panels]) {
      if (!panel || panel.hidden) continue;
      if (move(panel)) return;
      for (const field of panel.querySelectorAll("input,textarea,select,button,a[href],[tabindex],[contenteditable]")) {
        if (move(field)) return;
      }
    }
  }
  watchEditorSpace(container,signal,breakpoints,space => {
    const focus = root.getRootNode().activeElement;
    // If both panels were visible, keep the one being edited when splitting.
    const current = joined ? panels.findIndex(panel => panel.contains(focus)) : -1;
    joined = showTogether && space === "wide";
    root.dataset.glSpace = space;
    if (!joined && !original && root.hidden) root.hidden = false;
    // Reveal both panels before transferring focus. The configured field
    // can belong to the pane that was hidden a moment ago.
    refresh(current >= 0 ? {selection:tabs[current].id} : {},joined);
    if (joined && root.contains(focus)) focusPane();
    if (root.hidden !== (original || joined)) root.hidden = original || joined;
    if (joined) position();
  });
  // The initial layout callback runs before the dock is returned to its host.
  position();
  return {sync,marker,destroy() {
    events.abort();
    sizes.disconnect();
    changes.disconnect();
    stop();
    marker.remove();
    root.hidden = original;
    if (!styled) root.classList.remove("gl-destinations");
    root.removeAttribute("data-gl-space");
    release();
    if (joined) {
      const current = selected();
      panels.forEach((panel,i) => panel.hidden = tabs[i] !== current);
    }
  }};
}
