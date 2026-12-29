import {disabledRegion,preventReturnRepeat,trackComposition} from "./contact.mjs";

const available = button => button.isConnected && !button.matches(":disabled") &&
  !disabledRegion(button) && button.getClientRects().length && getComputedStyle(button).visibility==="visible";

// A key identifies one live scene, independent of the browser's window names.
// Desktop windows and embedded scenes share exactly the same mount lifetime.
export function createWindowGroup(host, {
  detached = () => true, styles = "", onChange = () => {}, returnFocus,
} = {}) {
  const owner = host.ownerDocument.defaultView;
  const scenes = new Map(), bindings = new Map();
  let timer, destroyed = false, activation = 0;
  const focused = () => host.getRootNode().activeElement || host.ownerDocument.activeElement;
  // Minimized scenes retain their identity and edits. Their Show command
  // restores the same instance. Changes to unrelated scenes do no DOM work.
  function visible(key) {
    const scene = scenes.get(key);
    return !!scene && !scene.minimized;
  }
  function changed(key) {
    bindings.get(key)?.forEach(sync => sync());
    onChange([...scenes.keys()]);
  }
  function retire(scene, reason) {
    // A delayed pagehide or callback from an old instance cannot close its successor.
    if (scenes.get(scene.key) !== scene) return;
    const before = focused(), visit = activation;
    scenes.delete(scene.key);
    if (scene.popup && ![...scenes.values()].some(item => item.popup)) {
      owner.clearInterval(timer);
      timer = undefined;
    }
    scene.events.abort();
    try {
      scene.content?.destroy?.();
    } finally {
      scene.content = undefined;
      if (scene.popup) {
        if (reason !== "external" && !scene.popup.closed) scene.popup.close();
      } else scene.element.remove();
      changed(scene.key);
      // Abort, cleanup and onChange can all raise another scene or hand
      // focus to an editor. Respect that handoff, including in shadow DOM.
      const current = focused();
      const restore = current === before || current === host.ownerDocument.body;
      // A utility opens above the editor without taking its key focus.
      // Dismissing an inactive panel must leave the editor alone.
      const returnFocus = scene.returnFocus;
      if (reason === "close" && (!scene.utility || scene.element.contains(before)) &&
          returnFocus && !destroyed && activation===visit &&
          restore && available(returnFocus)) {
        if (scene.popup) owner.focus();
        if (!destroyed && activation===visit && focused()===current) returnFocus.focus();
        // Firefox can consume the first focus request to activate the opener.
        // Only retry while the prior trigger still owns focus.
        if (scene.popup && focused()===current && current!==returnFocus) owner.requestAnimationFrame(() => {
          if (!destroyed && activation===visit && focused()===current && available(returnFocus)) returnFocus.focus();
        });
      }
      scene.onClose?.(reason);
    }
  }
  function sweep() {
    for (const scene of scenes.values()) {
      if (scene.popup?.closed) retire(scene, "external");
    }
  }
  function show(key, {title, width = 480, height = 320, role = "dialog", utility = false, mount, onClose}) {
    if (destroyed) throw new Error("Window group has been destroyed");
    sweep();
    const current = scenes.get(key);
    if (current) return current.raise();
    let popup = null;
    if (!utility && detached()) {
      // Only open a fresh, same-origin blank document in the initiating event.
      try {
        popup = owner.open("", "_blank", `popup,width=${width},height=${height}`);
        if (popup?.closed) popup = null;
        if (popup) {
          popup.opener = null;
          const doc = popup.document;
          doc.title = title;
          doc.documentElement.lang = host.ownerDocument.documentElement.lang;
          const style = doc.createElement("style");
          style.textContent = styles;
          doc.head.append(style);
        }
      } catch {
        popup?.close();
        popup = null;
      }
    }
    const doc = popup?.document ?? host.ownerDocument;
    const element = doc.createElement("section");
    element.className = "gl-window";
    element.setAttribute("role", role);
    element.setAttribute("aria-label", title);
    element.tabIndex = -1;
    // Utility panels belong to the tab. A manual popover stays above its
    // desk without making the desk inert or dismissing on an outside tap.
    const floating = utility && typeof element.showPopover==="function";
    if (utility) {
      element.dataset.glUtility = "";
      if (floating) element.popover = "manual";
    }
    (popup ? doc.body : host).append(element);
    const events = new AbortController();
    const source = focused();
    const scene = {key, popup, element, events, onClose, utility, minimized:false,
      returnFocus:utility && source && source!==doc.body ? source : returnFocus};
    function panel(active) {
      if (events.signal.aborted) return;
      const show = active && !scene.minimized && element.isConnected;
      if (floating) {
        if (show && !element.matches(":popover-open")) element.showPopover();
        else if (!show && element.matches(":popover-open")) element.hidePopover();
      } else element.hidden = !show;
    }
    if (utility) {
      const options = {signal:events.signal};
      owner.addEventListener("blur",()=>panel(false),options);
      owner.addEventListener("focus",()=>panel(true),options);
      doc.addEventListener("visibilitychange",()=>panel(!doc.hidden && doc.hasFocus()),options);
    }
    function raise(explicit) {
      if (events.signal.aborted) return;
      const visit = ++activation;
      const target = scene.last;
      if (scene.minimized) {
        scene.minimized = false;
        scene.last = undefined;
        panel(true);
        changed(key);
        if (events.signal.aborted) return;
        if (scene.minimized || activation!==visit) return handle;
      }
      if (!utility || explicit) {
        popup?.focus();
        if (target && element.contains(target) && available(target)) target.focus();
        else focusContent();
      }
      return handle;
    }
    scene.raise = raise;
    function focusContent() {
      if (scene.content?.focus) scene.content.focus();
      else element.focus();
    }
    const handle = {
      element, detached: !!popup, signal: events.signal,
      close: () => retire(scene, "close"),
      focus: () => raise(true),
      minimize() {
        // Browsers reserve minimization of detached windows for the user.
        if (popup || events.signal.aborted || scene.minimized) return false;
        const active = focused();
        if (element.contains(active)) scene.last = active;
        scene.minimized = true;
        panel(false);
        const target = scene.returnFocus;
        if (scene.last && target && available(target) && (focused()===doc.body || focused()===active || !focused()))
          target.focus();
        if (!events.signal.aborted && scene.minimized) changed(key);
        return true;
      },
    };
    scene.handle = handle;
    scenes.set(key, scene);
    if (popup) timer ??= owner.setInterval(sweep, 500);
    popup?.addEventListener("pagehide", () => retire(scene, "external"), {signal: events.signal});
    const visit = activation;
    try {
      const content = mount(handle);
      // A synchronous close retires the scene before mount can hand back
      // its resources. Its key may already belong to another window.
      if (events.signal.aborted) {
        content?.destroy?.();
        return;
      }
      scene.content = content;
      if (utility) panel(true);
    } catch (error) {
      retire(scene, "failed");
      throw error;
    }
    if (events.signal.aborted) return;
    changed(key);
    if (events.signal.aborted) return;
    if (scene.minimized || activation!==visit) return handle;
    // Firefox may reset non-text focus while laying out a new blank popup.
    // Retry once, only when the user hasn't already focused another control.
    popup?.requestAnimationFrame(() => {
      if (!events.signal.aborted && activation===visit+1 && doc.activeElement === doc.body) focusContent();
    });
    return raise();
  }
  function hide(key) { scenes.get(key)?.handle.close(); }
  function toggle(key, spec) {
    sweep();
    if (visible(key)) hide(key);
    else show(key, spec);
  }
  function bindVisibility(button, key, spec, {open = "Show " + spec.title, close = "Hide " + spec.title} = {}) {
    function sync() {
      const expanded = visible(key);
      const label = button.querySelector("[data-gl-visibility-label]") ??
        (button.classList.contains("gl-button") ? button.firstElementChild : null) ?? button;
      const text = expanded ? close : open;
      if (label.textContent !== text) label.textContent = text;
      if (button.getAttribute("aria-expanded") !== String(expanded))
        button.setAttribute("aria-expanded", String(expanded));
    }
    function click(event) {
      if (event.defaultPrevented) return;
      event.preventDefault();
      if (!destroyed && available(button)) toggle(key, spec);
    }
    function unbind() {
      button.removeEventListener("click", click);
      button.removeEventListener("keydown",preventReturnRepeat);
      listeners.delete(sync);
      if (!listeners.size && bindings.get(key)===listeners) bindings.delete(key);
    }
    sync.unbind = unbind;
    const listeners = bindings.get(key) ?? new Set();
    bindings.set(key,listeners);
    listeners.add(sync);
    button.addEventListener("click", click);
    button.addEventListener("keydown",preventReturnRepeat);
    sync();
    return unbind;
  }
  function destroy() {
    if (destroyed) return;
    destroyed = true;
    owner.removeEventListener("pagehide", leave);
    for (const scene of scenes.values()) retire(scene, "destroy");
    for (const listeners of bindings.values()) for (const sync of listeners) sync.unbind();
  }
  function leave(event) { if (!event.persisted) destroy(); }
  owner.addEventListener("pagehide", leave);
  return {show, hide, toggle, bindVisibility, isOpen: key => scenes.has(key), isVisible: visible, destroy};
}

// Alerts are modeless. Return on the prompt can accept a safe default only.
// An explicit activation of a focused button follows normal browser semantics.
export function showAlert(group, key, {
  title, message, accept, cancel = "Cancel", destructive = false, onResult,
}) {
  let accepted = false;
  return group.show(key, {title, role: "alertdialog", width: 390, height: 240,
    onClose(reason) {
      if (reason === "close" || reason === "external") onResult(accepted);
    },
    mount({element, close, signal}) {
      const doc = element.ownerDocument;
      const heading = doc.createElement("h2"), prompt = doc.createElement("p");
      const yes = doc.createElement("button"), no = doc.createElement("button");
      yes.type = no.type = "button";
      heading.textContent = title;
      prompt.textContent = message;
      prompt.id = "gl-alert-" + (++alertId);
      element.setAttribute("aria-describedby", prompt.id);
      yes.textContent = accept;
      yes.toggleAttribute("data-destructive", destructive);
      no.textContent = cancel;
      // A late activation can arrive while close is still running. The
      // signal is revoked before callbacks can reuse this key or button.
      yes.onclick = no.onclick = event => {
        const button = event.currentTarget;
        if (signal.aborted || event.defaultPrevented || button.parentElement!==element || !available(button)) return;
        accepted = button===yes;
        close();
      };
      const composing = trackComposition(element,signal);
      element.addEventListener("keydown", event => {
        preventReturnRepeat(event);
        if (signal.aborted || composing(event) || event.defaultPrevented ||
            event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
        if (event.key === "Escape") no.click();
        else if (event.key === "Enter" && event.target === element) {
          if (!destructive) yes.click();
        } else return;
        event.preventDefault();
      });
      element.append(heading, prompt, no, yes);
    },
  });
}
let alertId = 0;
