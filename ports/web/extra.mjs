import {dialogNavigation,trackComposition} from "./contact.mjs";
import {mountCommands} from "./commands.mjs";
import {mountPopover} from "./popover.mjs";

// A browser menu-bar extra lives in the application, with one trigger and
// one focus destination regardless of whether it shows commands or a panel.
export function mountMenuExtra(root,{bar,label,groups,dialog,initial}) {
  let panel;
  const menu = mountCommands(root,{bar,menus:[{label,groups,active:() => !panel}],
    context:() => ({element:opener})});
  const [opener] = menu.triggers;
  const doc = opener.ownerDocument;
  const events = new AbortController();
  const options = {signal:events.signal};
  // Give the next window focus and discard any highlighted command.
  function deactivate() {
    if (!panel) return menu.close(false);
    unwatch();
    if (opener.getAttribute("aria-expanded") !== "true") return;
    // Native dialog.close() may synchronously focus the opener, even
    // across frame boundaries. Exclude it just for the close algorithm.
    const inert = opener.inert;
    opener.inert = true;
    try { panel.dismiss("deactivate"); }
    finally { opener.inert = inert; }
  }
  // A panel's frame can take focus without leaving the app. Firefox
  // sets activeElement only after blur, so inspect after the transition.
  let check, child;
  function unwatch() {
    if (check !== undefined) doc.defaultView.clearTimeout(check);
    check = undefined;
    child?.abort();
    child = null;
  }
  // Only the window with actual keyboard focus emits the final blur.
  // A navigation replaces all descendant windows. Rebind on load without
  // treating a transient lack of focus during navigation as an app switch.
  function watchFrames() {
    child?.abort();
    child = null;
    if (!dialog.open || events.signal.aborted) return;
    function visit(parent) {
      for (const element of parent.querySelectorAll("iframe")) {
        const {signal} = child ??= new AbortController();
        element.addEventListener("load",watchFrames,{signal});
        const frame = element.contentDocument;
        const nested = frame?.defaultView;
        if (!nested) continue;
        nested.addEventListener("blur",blur,{signal});
        const composing = trackComposition(frame,signal);
        nested.addEventListener("keydown",event => {
          if (event.key !== "Escape" || event.repeat || event.shiftKey ||
              !dialogNavigation(event) || composing(event) || !frame.hasFocus()) return;
          // The child gets first refusal, including native light dismissal.
          if (frame.querySelector(":modal,:popover-open") ||
              (event.target.type === "search" && event.target.value)) return;
          event.preventDefault();
          panel?.dismiss("escape");
        },{signal});
        visit(frame);
      }
    }
    visit(dialog);
  }
  function blur() {
    if (!panel || !dialog.open || !dialog.querySelector("iframe")) return deactivate();
    if (check !== undefined) return;
    check = doc.defaultView.setTimeout(() => {
      check = undefined;
      if (!dialog.open || events.signal.aborted) return;
      if (!doc.hasFocus()) return deactivate();
      // A panel may create its first frame lazily after opening.
      const active = dialog.getRootNode().activeElement;
      if (active?.localName === "iframe" && dialog.contains(active)) watchFrames();
    },0);
  }
  doc.defaultView.addEventListener("blur",blur,options);
  doc.defaultView.addEventListener("pagehide",deactivate,options);
  doc.addEventListener("visibilitychange",() => {
    if (doc.hidden) deactivate();
  },options);
  function setPanel(show) {
    if (events.signal.aborted || show === !!panel) return;
    menu.close();
    if (events.signal.aborted) return;
    if (show) {
      panel = mountPopover({opener,dialog,initial,onShow:watchFrames,onClose:unwatch});
      // Command menus expand over the trigger. A panel anchors beside
      // it and owns its own touch reveal, including Reduce Motion.
      opener.removeAttribute("data-gl-menu-trigger");
    } else {
      unwatch();
      panel.destroy();
      panel = null;
      if (!events.signal.aborted) opener.setAttribute("data-gl-menu-trigger","");
    }
  }
  return {opener,setPanel,get panel() { return !!panel; },
    get expanded() { return opener.getAttribute("aria-expanded") === "true"; },
    activate() {
      if (events.signal.aborted) return;
      if (panel && dialog.open) panel.dismiss("toggle");
      else opener.click();
    },
    destroy() { events.abort(); unwatch(); panel?.destroy(); menu.destroy(); }};
}

// Move the actual node so its event handlers and state survive changes.
// Slots mark positions in the toolbar without duplicating accessible actions.
export function toolbarDefault(item,{leading,trailing}) {
  const home = item.parentElement, next = item.nextSibling;
  let replacement;
  function place(position, substitute) {
    if (!["leading","trailing","hidden","replace"].includes(position) ||
        (position === "replace" && (!substitute || substitute === item))) throw new RangeError("Invalid toolbar placement");
    replacement?.remove();
    replacement = null;
    item.hidden = position === "hidden" || position === "replace";
    (position === "trailing" ? trailing : leading).append(item);
    if (position === "replace") {
      replacement = substitute;
      leading.append(replacement);
    }
  }
  return {place,destroy() {
    replacement?.remove();
    item.hidden = false;
    home.insertBefore(item,next);
  }};
}
