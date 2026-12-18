import {mountPresentation} from "./presentation.mjs";

function payload({text,url,title}) {
  if (typeof text === "string" && text.trim() && url == null) return {text,...(title && {title})};
  if (typeof url === "string" && text == null && /^https?:$/.test(new URL(url).protocol)) {
    return {url,...(title && {title})};
  }
  throw new TypeError("Supply either nonempty text or an HTTP(S) URL");
}

// Artwork is preview-only. Give the browser exactly the text or URL the
// user approved. Invoke the platform API during the button's user gesture.
export function mountShareLink(opener,{dialog,item,onResult = () => {},
  share = data => navigator.share(data), copy = text => navigator.clipboard.writeText(text)}) {
  if (dialog.childElementCount) throw new Error("Supply an empty share dialog");
  const card = document.createElement("div");
  card.className = "gl-share";
  card.tabIndex = 0;
  card.setAttribute("role","group");
  card.setAttribute("aria-label",opener.getAttribute("aria-label") || opener.textContent.trim());
  const preview = document.createElement("div");
  preview.className = "gl-share-preview";
  const controls = document.createElement("div");
  controls.className = "gl-share-actions";
  const [cancel,duplicate,choose] = ["Cancel","Copy","Choose…"].map(label => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    controls.append(button);
    return button;
  });
  card.append(preview,controls);
  dialog.append(card);
  let current, busy = false, destroyed = false;
  const modal = mountPresentation(dialog,{initial:card,closeButton:cancel,onDismiss() {
    current = null;
    if (!busy && !destroyed) onResult("Cancelled");
  }});
  function open() {
    if (busy || dialog.open || destroyed) return;
    const value = item();
    current = payload(value);
    const kind = value.image ? "image" : value.icon ? "icon" : current.url ? "url" : "text";
    const art = value.image ?? value.icon;
    const marker = document.createElement(art ? "img" : "span");
    marker.dataset.kind = kind;
    if (art) {
      marker.src = art;
      marker.alt = "";
    } else marker.textContent = kind === "url" ? "↗" : "Aa";
    const details = document.createElement("div");
    if (current.title) {
      const title = document.createElement("strong");
      title.textContent = current.title;
      details.append(title);
    }
    const content = document.createElement("div");
    content.textContent = current.text ?? current.url;
    details.append(content);
    preview.replaceChildren(marker,details);
    modal.open(opener);
  }
  async function send(toClipboard) {
    if (busy || !current) return;
    const data = current;
    busy = true;
    opener.setAttribute("aria-busy","true");
    modal.dismiss();
    let result;
    try {
      if (toClipboard) await copy(data.text ?? data.url);
      else await share(data);
      result = toClipboard ? "Copied" : "HandedOff";
    } catch (error) {
      result = error.name === "AbortError" ? "Cancelled" : "Failed";
    } finally {
      busy = false;
      opener.removeAttribute("aria-busy");
    }
    if (!destroyed) onResult(result);
  }
  duplicate.onclick = () => send(true);
  choose.onclick = () => send(false);
  opener.addEventListener("click",open);
  return {get busy() { return busy; },destroy() {
    destroyed = true;
    opener.removeEventListener("click",open);
    modal.destroy();
    card.remove();
  }};
}
