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
  const panels = tabs.map(tab => root.getRootNode().getElementById(tab.getAttribute("aria-controls")));
  const marker = doc.createElement("i");
  marker.className = "gl-selection";
  marker.setAttribute("aria-hidden","true");
  marker.hidden = true;
  const original = root.hidden;
  const styled = root.classList.contains("gl-destinations");
  root.classList.add("gl-destinations");
  root.prepend(marker);
  let joined = false, drag, frame = 0;
  const selected = () => tabs.find(tab => availableTab(tab) && tab.getAttribute("aria-selected") === "true");
  function position(tab = selected()) {
    if (signal.aborted) return;
    const box = tab?.getBoundingClientRect();
    marker.hidden = !box?.width || !box.height;
    if (!marker.hidden) {
      const area = root.getBoundingClientRect();
      marker.style.width = box.width+"px";
      marker.style.height = box.height+"px";
      marker.style.transform = "translate("+(box.left-area.left-root.clientLeft)+"px,"+
        (box.top-area.top-root.clientTop)+"px)";
    }
    invalidate?.();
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
  function reset() {
    drag = null;
    root.removeAttribute("data-gl-tracking");
    position();
  }
  const cancel = bindContact(root,{signal,capture:false,
    begin(e) {
      const tab = e.target.closest('button[role="tab"]');
      if (!tabs.includes(tab) || !availableTab(tab) || joined) return false;
      drag = {box:root.getBoundingClientRect(), tab, rtl:root.matches(":dir(rtl)")};
    },
    move({axis},e) {
      if (!drag || !axis) return;
      const area = root.getBoundingClientRect(), {box} = drag;
      if (axis !== "x" || drag.rtl !== root.matches(":dir(rtl)") || ["width","height","left","top"].some(k => area[k] !== box[k])) {
        reset();
        cancel();
        return;
      }
      root.setAttribute("data-gl-tracking","");
      drag.tab = tabs.find(tab => {
        if (!availableTab(tab)) return false;
        const r = tab.getBoundingClientRect();
        return e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
      });
      position(drag.tab);
    },
    end({axis}) {
      const next = drag?.tab;
      reset();
      if (axis === "x" && next && availableTab(next)) next.click();
    },
    cancel:reset,
  });
  function sync() {
    cancel();
    if (showTogether) panels.forEach((panel,i) => {
      panel.hidden = joined ? !availableTab(tabs[i]) : tabs[i] !== selected();
    });
    position();
  }
  root.addEventListener("keydown",cancel,{signal});
  root.addEventListener("focusout",e => {
    if (!root.contains(e.relatedTarget)) cancel();
  },{signal});
  const sizes = new win.ResizeObserver(() => {
    if (drag) cancel();
    position();
  });
  sizes.observe(root);
  const changes = new win.MutationObserver(() => refresh());
  changes.observe(root,{attributes:true,attributeFilter:["dir"]});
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
    root.hidden = original || joined;
    refresh(current >= 0 ? {selection:tabs[current].id} : {});
    sync();
  });
  return {sync,marker,destroy() {
    events.abort();
    sizes.disconnect();
    changes.disconnect();
    win.cancelAnimationFrame(frame);
    marker.remove();
    root.hidden = original;
    if (!styled) root.classList.remove("gl-destinations");
    root.removeAttribute("data-gl-space");
    root.removeAttribute("data-gl-tracking");
    if (joined) panels.forEach((panel,i) => panel.hidden = tabs[i] !== selected());
  }};
}
