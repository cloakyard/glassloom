import {mountCommands} from "./commands.mjs";
import {mountPopover} from "./popover.mjs";

// Only handlers supplied by the current source are available. Resolve
// again at activation, since a device can disappear with the menu open.
export function importFromDevices(provider) {
  return {id:"devices",items:[["photo","Take Photo"],["scan","Scan Document"],["sketch","Add Sketch"]]
    .map(([id,label]) => ({id,label,enabled:() => typeof provider()?.[id] === "function",
      run:() => provider()[id]()}))};
}

// A browser menu-bar extra lives in the application, with one trigger and
// one focus destination regardless of whether it shows commands or a panel.
export function mountMenuExtra(root,{bar,label,groups,dialog,initial}) {
  let panel;
  const menu = mountCommands(root,{bar,menus:[{label,groups,active:() => !panel}],
    context:() => ({element:opener})});
  const [opener] = menu.triggers;
  function setPanel(show) {
    if (show === !!panel) return;
    menu.close();
    if (show) panel = mountPopover({opener,dialog,initial});
    else {
      panel.destroy();
      panel = null;
    }
  }
  return {opener,setPanel,get panel() { return !!panel; },
    get expanded() { return opener.getAttribute("aria-expanded") === "true"; },
    activate() { opener.click(); },
    destroy() { panel?.destroy(); menu.destroy(); }};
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
