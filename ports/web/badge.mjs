// A numeric zero clears a badge. "0" is literal text. Keep the same rule
// for a supplied row snapshot and for an in-place change on a row or tab.
export function badgeText(value) {
  return value == null || value === 0 ? "" : String(value);
}

// Announcements belong to the app's already mounted, localized live region.
// Never make a tab list itself live or announce a full refresh of the tree.
export function badgeNotice(notice) {
  if (notice == null) return;
  const {status, message} = notice;
  if (!status?.matches?.('[role=status],[aria-live=polite]') || typeof message !== "string")
    throw new TypeError("Expected a status element and a localized badge message");
  return () => { status.textContent = message; };
}

const badges = new WeakMap();
let serial = 0;

// The badge and SVG icon have their own paint paths. Neither a badge
// count nor an icon's title or description belongs in the label texture.
export function tabTitle(tab) {
  if (!tab.firstElementChild) return tab.textContent;
  const badge = badges.get(tab);
  let text = "";
  for (let child = tab.firstChild; child; child = child.nextSibling) {
    if (child.nodeType===3) text += child.data;
    else if (child.nodeType===1 && child!==badge && child.localName!=="svg") text += tabTitle(child);
  }
  return text;
}

export function setTabBadge(tab, badge, notice) {
  const value = badgeText(badge);
  let node = badges.get(tab);
  if ((!node && !value) || (node?.parentElement === tab && node.textContent === value)) return false;
  const announce = badgeNotice(notice);
  if (node && (!value || node.parentElement !== tab)) {
    // Retain host descriptions, including ones added since the last update.
    const ids = (tab.getAttribute("aria-describedby") ?? "").split(/\s+/).filter(id => id && id !== node.id);
    if (ids.length) tab.setAttribute("aria-describedby", ids.join(" "));
    else tab.removeAttribute("aria-describedby");
    if (node.parentElement === tab) node.remove();
    badges.delete(tab);
    node = null;
  }
  if (value && !node) {
    const scope = tab.getRootNode();
    node = tab.ownerDocument.createElement("small");
    node.className = "gl-badge";
    do { node.id = "gl-badge-" + ++serial; } while (scope.getElementById?.(node.id));
    // Reference the text as a description even on a host-labelled tab.
    // Exclude it from the name derived from the button's child content.
    node.setAttribute("aria-hidden","true");
    tab.append(node);
    tab.setAttribute("aria-describedby", ((tab.getAttribute("aria-describedby") ?? "") + " " + node.id).trim());
    badges.set(tab, node);
  }
  if (node) {
    node.toggleAttribute("data-gl-text", typeof badge === "string");
    node.textContent = value;
  }
  announce?.();
  return true;
}
