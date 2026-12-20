import {bindContact} from "./contact.mjs";
import {watchEditorSpace} from "./editor-space.mjs";

export function availableTab(tab) {
  return !tab.hidden && !tab.matches(':disabled, [aria-disabled="true" i]') &&
    !tab.closest("[data-gl-section][hidden]");
}

// The indicator has no semantics or hit target. A host can optionally include
// it after the dock in its surface stack for a second, refracting lens.
export function bindEditorDock(root, tabs, refresh, {container = root.ownerDocument.documentElement,
  showTogether = false, invalidate, fallbackFocus} = {}) {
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
  let joined = false, drag, last, frame = 0;
  const usable = tab => root.contains(tab) && availableTab(tab);
  const selected = () => tabs.find(tab => usable(tab) && tab.getAttribute("aria-selected") === "true");
  const matches = (node,box) => {
    const now = node.getBoundingClientRect();
    return now.left === box.left && now.top === box.top && now.width === box.width && now.height === box.height;
  };
  function place(box,area,left = box.left) {
    const x = left-area.left-root.clientLeft, y = box.top-area.top-root.clientTop;
    if (!marker.hidden && last?.x === x && last.y === y && last.width === box.width &&
        last.height === box.height && last.left === area.left && last.top === area.top) return;
    marker.hidden = false;
    if (last?.width !== box.width) marker.style.width = box.width+"px";
    if (last?.height !== box.height) marker.style.height = box.height+"px";
    last = {x,y,width:box.width,height:box.height,left:area.left,top:area.top};
    marker.style.transform = "translate("+x+"px,"+y+"px)";
    invalidate?.();
  }
  function position() {
    if (signal.aborted) return;
    const box = root.hidden ? null : selected()?.getBoundingClientRect();
    if (box?.width && box.height) place(box,root.getBoundingClientRect());
    else if (!marker.hidden) {
      marker.hidden = true;
      invalidate?.();
    }
  }
  // No idle animation loop. Track the CSS transition only for hosts that
  // need the moving shape in their glass renderer.
  function follow() {
    frame = 0;
    invalidate?.();
    if (!signal.aborted && marker.getAnimations().some(a => a.playState === "running")) {
      frame = win.requestAnimationFrame(follow);
    }
  }
  if (invalidate) marker.addEventListener("transitionrun",() => {
    if (!frame) frame = win.requestAnimationFrame(follow);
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
      drag = {area:root.getBoundingClientRect(), items, start, rtl:root.matches(":dir(rtl)"),
        left:Math.min(...items.map(item => item.box.left)), right:Math.max(...items.map(item => item.box.right))};
      if (tab === selected()) root.toggleAttribute("data-gl-pressed",true);
    },
    move({axis,dx},e) {
      if (!drag || !axis) return;
      const {items,start,left,right,area} = drag;
      if (axis !== "x" || !usable(start.node) || drag.rtl !== root.matches(":dir(rtl)") || !matches(root,area)) {
        cancel();
        return;
      }
      // Follow the contact continuously. A gap, a disabled destination or
      // a release outside the tabs never changes the selected panel.
      drag.target = items.find(({node,box}) => usable(node) && e.clientX >= box.left &&
        e.clientX < box.right && e.clientY >= box.top && e.clientY < box.bottom);
      // A second drag can start while the previous return is composited.
      // Hand the transform back to the pointer before the first move.
      if (!root.hasAttribute("data-gl-tracking")) {
        settle();
        root.toggleAttribute("data-gl-tracking",true);
        root.toggleAttribute("data-gl-pressed",true);
      }
      if (reduced.matches) {
        if (drag.target) place(drag.target.box,area);
        else position();
      } else {
        place(start.box,area,Math.max(left,Math.min(right-start.box.width,start.box.left+dx)));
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
  root.addEventListener("focusout",e => {
    if (!root.contains(e.relatedTarget)) cancel();
  },{signal});
  // Resize, mirroring and availability changes are layout corrections.
  // Only moving between destinations should animate across the dock.
  function settle() {
    for (const animation of marker.getAnimations()) {
      if (animation.transitionProperty === "transform") animation.finish();
    }
  }
  const sizes = new win.ResizeObserver(() => {
    if (drag && matches(root,drag.area) && drag.items.every(({node,box}) => matches(node,box))) return;
    sync();
    settle();
  });
  sizes.observe(root);
  const changes = new win.MutationObserver(() => { refresh({},joined); settle(); });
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
  watchEditorSpace(container,signal,space => {
    const focus = root.getRootNode().activeElement;
    // If both panels were visible, keep the one being edited when splitting.
    const current = joined ? panels.findIndex(panel => panel.contains(focus)) : -1;
    joined = showTogether && space === "wide";
    root.dataset.glSpace = space;
    if (joined && root.contains(focus)) {
      const panel = panels[tabs.indexOf(selected())];
      (fallbackFocus ?? panel?.querySelector("input,textarea,button,a[href],[tabindex]"))?.focus({preventScroll:true});
    }
    if (root.hidden !== (original || joined)) root.hidden = original || joined;
    refresh(current >= 0 ? {selection:tabs[current].id} : {},joined);
  });
  // The initial layout callback runs before the dock is returned to its host.
  position();
  return {sync,marker,destroy() {
    events.abort();
    sizes.disconnect();
    changes.disconnect();
    win.cancelAnimationFrame(frame);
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
