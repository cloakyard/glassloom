import {disabledRegion,preventReturnRepeat} from "./contact.mjs";

const available = button => button.isConnected && !button.matches(":disabled") &&
  !disabledRegion(button) && button.getClientRects().length && getComputedStyle(button).visibility==="visible";

// A key identifies one live scene, independent of the browser's window names.
// Desktop windows and embedded scenes share exactly the same mount lifetime.
export function createWindowGroup(host, {
  detached = () => true, styles = "", onChange = () => {}, returnFocus,
} = {}) {
  const owner = host.ownerDocument.defaultView;
  const scenes = new Map(), bindings = new Set();
  let timer, destroyed = false, activation = 0;
  const focused = () => host.getRootNode().activeElement || host.ownerDocument.activeElement;
  function changed() {
    for (const sync of bindings) sync();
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
      changed();
      // Abort, cleanup and onChange can all raise another scene or hand
      // focus to an editor. Respect that handoff, including in shadow DOM.
      const current = focused();
      const restore = current === before || current === host.ownerDocument.body;
      if (reason === "close" && returnFocus && !destroyed && activation===visit &&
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
  function show(key, {title, width = 480, height = 320, role = "dialog", mount, onClose}) {
    if (destroyed) throw new Error("Window group has been destroyed");
    sweep();
    const current = scenes.get(key);
    if (current) return current.handle.focus();
    let popup = null;
    if (detached()) {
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
    (popup ? doc.body : host).append(element);
    const events = new AbortController();
    const scene = {key, popup, element, events, onClose};
    function focusContent() {
      if (scene.content?.focus) scene.content.focus();
      else element.focus();
    }
    const handle = {
      element, detached: !!popup, signal: events.signal,
      close: () => retire(scene, "close"),
      focus() {
        if (events.signal.aborted) return;
        activation++;
        popup?.focus();
        focusContent();
        return handle;
      },
    };
    scene.handle = handle;
    scenes.set(key, scene);
    if (popup) timer ??= owner.setInterval(sweep, 500);
    popup?.addEventListener("pagehide", () => retire(scene, "external"), {signal: events.signal});
    try {
      const content = mount(handle);
      // A synchronous close retires the scene before mount can hand back
      // its resources. Its key may already belong to another window.
      if (events.signal.aborted) {
        content?.destroy?.();
        return;
      }
      scene.content = content;
    } catch (error) {
      retire(scene, "failed");
      throw error;
    }
    changed();
    // Firefox may reset non-text focus while laying out a new blank popup.
    // Retry once, only when the user hasn't already focused another control.
    popup?.requestAnimationFrame(() => {
      if (!events.signal.aborted && doc.activeElement === doc.body) focusContent();
    });
    return handle.focus();
  }
  function hide(key) { scenes.get(key)?.handle.close(); }
  function toggle(key, spec) {
    sweep();
    if (scenes.has(key)) hide(key);
    else show(key, spec);
  }
  function bindVisibility(button, key, spec, {open = "Show " + spec.title, close = "Hide " + spec.title} = {}) {
    function sync() {
      button.textContent = scenes.has(key) ? close : open;
      button.setAttribute("aria-expanded", String(scenes.has(key)));
    }
    function click(event) {
      if (event.defaultPrevented) return;
      event.preventDefault();
      if (!destroyed && available(button)) toggle(key, spec);
    }
    function unbind() {
      button.removeEventListener("click", click);
      button.removeEventListener("keydown",preventReturnRepeat);
      bindings.delete(sync);
    }
    sync.unbind = unbind;
    bindings.add(sync);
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
    for (const sync of bindings) sync.unbind();
  }
  function leave(event) { if (!event.persisted) destroy(); }
  owner.addEventListener("pagehide", leave);
  return {show, hide, toggle, bindVisibility, isOpen: key => scenes.has(key), destroy};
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
      element.addEventListener("keydown", event => {
        preventReturnRepeat(event);
        if (signal.aborted || event.isComposing || event.keyCode===229 || event.defaultPrevented ||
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
