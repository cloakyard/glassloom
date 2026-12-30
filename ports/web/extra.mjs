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
    if (opener.getAttribute("aria-expanded") !== "true") return;
    // Native dialog.close() may synchronously focus the opener, even
    // across frame boundaries. Exclude it just for the close algorithm.
    const inert = opener.inert;
    opener.inert = true;
    try { panel.dismiss("deactivate"); }
    finally { opener.inert = inert; }
  }
  doc.defaultView.addEventListener("blur",() => {
    if (!panel) menu.close(false);
  },options);
  doc.defaultView.addEventListener("pagehide",deactivate,options);
  doc.addEventListener("visibilitychange",() => {
    if (doc.hidden) deactivate();
  },options);
  function setPanel(show) {
    if (events.signal.aborted || show === !!panel) return;
    menu.close();
    if (events.signal.aborted) return;
    if (show) {
      panel = mountPopover({opener,dialog,initial,onDeactivate:deactivate});
      // Command menus expand over the trigger. A panel anchors beside
      // it and owns its own touch reveal, including Reduce Motion.
      opener.removeAttribute("data-gl-menu-trigger");
    } else {
      panel.destroy();
      panel = null;
      if (!events.signal.aborted) opener.setAttribute("data-gl-menu-trigger","");
    }
  }
  return {opener,setPanel,get panel() { return !!panel; },
    get expanded() { return opener.getAttribute("aria-expanded") === "true"; },
    // A replacement can offer the same commands. Revoke a held row or
    // pending dispatch even during focus return, without closing a panel.
    invalidateCommands(restoreFocus = true) { menu.close(restoreFocus); },
    activate() {
      if (events.signal.aborted) return;
      if (panel && dialog.open) panel.dismiss("toggle");
      else opener.click();
    },
    destroy() { events.abort(); panel?.destroy(); menu.destroy(); }};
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
