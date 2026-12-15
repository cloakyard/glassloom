// Use native navigation, including modified clicks and the browser's context
// menu. aria-disabled alone leaves a URL actionable. Pass null to disable.
export function setLinkDestination(anchor, href) {
  if (href === null) {
    anchor.setAttribute("role", "link");
    anchor.setAttribute("aria-disabled", "true");
    anchor.removeAttribute("href");
  } else {
    anchor.href = href;
    anchor.removeAttribute("role");
    anchor.removeAttribute("aria-disabled");
  }
}
