import {mountPresentation} from "./presentation.mjs";
import {disabledRegion,preventReturnRepeat} from "./contact.mjs";

const available = button => button.isConnected && !button.matches(":disabled") &&
  !disabledRegion(button) && button.getClientRects().length && getComputedStyle(button).visibility==="visible";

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
  function action(label) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    return button;
  }
  const cancel = action("Cancel");
  card.append(preview,controls);
  dialog.append(card);
  let current, previousBusy, busy = false, destroyed = false, reading = false;
  const modal = mountPresentation(dialog,{initial:card,closeButton:cancel,onDismiss() {
    // Focus restoration may already have opened a replacement preview.
    if (!dialog.open) current = null;
    if (!busy && !destroyed) onResult("Cancelled");
  }});
  function open(event) {
    if (event.defaultPrevented) return;
    // A launcher inside a form must not submit the draft, even while busy.
    event.preventDefault();
    if (busy || reading || dialog.open || destroyed) return;
    // A native close queues its event. Finish that session before reading
    // the next payload, since onResult can replace the item or unmount us.
    if (current) modal.dismiss();
    if (busy || dialog.open || destroyed || !dialog.isConnected || !available(opener)) return;
    let value;
    reading = true;
    try { value = item(); }
    finally { reading = false; }
    if (destroyed || dialog.open || !dialog.isConnected || !available(opener)) return;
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
    // A delayed activation from an earlier preview cannot approve a new item.
    const duplicate = action("Copy"), choose = action("Choose…"), data = current;
    duplicate.onclick = event => send(event,data,true);
    choose.onclick = event => send(event,data,false);
    controls.replaceChildren(cancel,duplicate,choose);
    modal.open(opener);
  }
  function clearBusy() {
    if (opener.getAttribute("aria-busy")!=="true") return;
    if (previousBusy===null) opener.removeAttribute("aria-busy");
    else opener.setAttribute("aria-busy",previousBusy);
  }
  async function send(event,data,toClipboard) {
    const button = event.currentTarget;
    if (event.defaultPrevented || busy || destroyed || current!==data || !dialog.matches(":modal") ||
        !controls.contains(button) || !available(button)) return;
    busy = true;
    previousBusy = opener.getAttribute("aria-busy");
    opener.setAttribute("aria-busy","true");
    let result;
    try {
      modal.dismiss();
      if (destroyed) return;
      if (toClipboard) await copy(data.text ?? data.url);
      else await share(data);
      result = toClipboard ? "Copied" : "HandedOff";
    } catch (error) {
      result = error?.name === "AbortError" ? "Cancelled" : "Failed";
    } finally {
      busy = false;
      if (!destroyed) clearBusy();
    }
    if (!destroyed) onResult(result);
  }
  opener.addEventListener("keydown",preventReturnRepeat);
  opener.addEventListener("click",open);
  return {get busy() { return busy; },destroy() {
    if (destroyed) return;
    destroyed = true;
    if (busy) clearBusy();
    opener.removeEventListener("keydown",preventReturnRepeat);
    opener.removeEventListener("click",open);
    modal.destroy();
    card.remove();
  }};
}
