// Use native navigation, including modified clicks and the browser's context
// menu. aria-disabled alone leaves a URL actionable. Pass null to disable.
const tabStops = new WeakMap();

export function setLinkDestination(anchor, href) {
  if (href === null) {
    // Removing href alone can leave focus on the old destination for the
    // rest of this task. A host tabindex can even put it back in Tab order.
    if (anchor.hasAttribute("tabindex")) {
      tabStops.set(anchor, anchor.getAttribute("tabindex"));
      anchor.removeAttribute("tabindex");
    }
    anchor.setAttribute("role", "link");
    anchor.setAttribute("aria-disabled", "true");
    anchor.removeAttribute("href");
    // An app's blur handler may redirect focus or install a new destination.
    // Finish all writes before handing control back.
    anchor.blur();
  } else {
    anchor.href = href;
    anchor.removeAttribute("role");
    anchor.removeAttribute("aria-disabled");
    if (tabStops.has(anchor)) {
      if (!anchor.hasAttribute("tabindex")) anchor.setAttribute("tabindex", tabStops.get(anchor));
      tabStops.delete(anchor);
    }
  }
}
