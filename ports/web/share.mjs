import {mountGlassButton} from "./button.mjs";
import {mountPresentation} from "./presentation.mjs";
import {disabledRegion,preventReturnRepeat} from "./contact.mjs";

const available = button => button.isConnected && !button.matches(":disabled") &&
  !disabledRegion(button) && button.getClientRects().length && getComputedStyle(button).visibility==="visible";

// Match GlassShareItem. Snapshot the serialized URL once so that the
// review, clipboard and system service all receive the same string.
const invalidMetadata = /[\p{Cc}\p{Cs}]/u;
function payload({text,url,title} = {}) {
  const caption = typeof title==="string" && title.trim() && !invalidMetadata.test(title) ? {title} : {};
  if (typeof text==="string" && text.trim() && url==null && !/[\0\p{Cs}]/u.test(text))
    return {text,...caption};
  if (typeof url!=="string" || text!=null || invalidMetadata.test(url)) return;
  let address;
  try { address = new URL(url); }
  catch { return; }
  if ((address.protocol==="https:" || address.protocol==="http:") && address.hostname &&
      !address.username && !address.password)
    return {url:address.href,...caption};
}

// Artwork is preview-only. Give the browser exactly the text or URL the
// user approved. Invoke the platform API during the button's user gesture.
export function mountShareLink(opener,{dialog,item,onResult = () => {},share,copy}) {
  const document = dialog.ownerDocument, browser = document.defaultView.navigator;
  if (dialog.childElementCount) throw new Error("Supply an empty share dialog");
  const card = document.createElement("div");
  card.className = "gl-share";
  card.tabIndex = 0;
  card.setAttribute("role","group");
  const preview = document.createElement("div");
  preview.className = "gl-share-preview";
  const controls = document.createElement("div");
  controls.className = "gl-share-actions";
  function action(label) {
    const button = document.createElement("button");
    button.type = "button";
    const face = document.createElement("span");
    face.textContent = label;
    button.append(face);
    return button;
  }
  const cancel = action("Cancel");
  card.append(preview,controls);
  dialog.append(card);
  let current, previousBusy, busy = false, destroyed = false, reading = false;
  const faces = [];
  function clearReview() {
    for (const face of faces) face.destroy();
    faces.length = 0;
    controls.replaceChildren();
    preview.replaceChildren();
    current = null;
  }
  const modal = mountPresentation(dialog,{initial:card,closeButton:cancel,onDismiss() {
    // Focus restoration may already have opened a replacement preview.
    if (!dialog.open) clearReview();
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
    const data = value && payload(value);
    if (!data) return onResult("Failed");
    if (current) clearReview();
    current = data;
    card.setAttribute("aria-label",opener.getAttribute("aria-label") || opener.textContent.trim());
    // The iPhone and iPad system previews prefer the icon. A late
    // decode error must never replace the next draft's marker.
    function artwork(badge,picture) {
      const src = badge || picture;
      const marker = document.createElement(src ? "img" : "span");
      marker.setAttribute("aria-hidden","true");
      if (src) {
        marker.dataset.kind = badge ? "icon" : "image";
        marker.alt = "";
        marker.onerror = () => {
          if (current===data && marker.parentNode===preview)
            marker.replaceWith(artwork(null,badge && picture));
        };
        marker.src = src;
      } else {
        marker.dataset.kind = data.url ? "url" : "text";
        const ns = "http://www.w3.org/2000/svg";
        const glyph = document.createElementNS(ns,"svg");
        glyph.setAttribute("viewBox","0 0 32 32");
        const path = document.createElementNS(ns,"path");
        path.setAttribute("d",data.url ?
          "M16 3a13 13 0 1 0 0 26a13 13 0 1 0 0-26 M10 22l4-8 8-4-4 8Z" :
          "M3 26l8-19 8 19M6 20h10M20 3h9M20 29h9M24.5 3v26");
        glyph.append(path);
        marker.append(glyph);
      }
      return marker;
    }
    const details = document.createElement("div");
    if (data.title || data.url) {
      const title = document.createElement("strong");
      title.dir = "auto";
      title.textContent = data.title || new URL(data.url).hostname;
      details.append(title);
    }
    const content = document.createElement("div");
    content.dir = "auto";
    content.textContent = data.text ?? data.url;
    details.append(content);
    preview.replaceChildren(artwork(value.icon,value.image),details);
    // A delayed activation from an earlier preview cannot approve a new item.
    const duplicate = action("Copy"), choose = action("Choose…");
    duplicate.disabled = !copy && typeof browser.clipboard?.writeText !== "function";
    if (!share) {
      choose.disabled = typeof browser.share !== "function" ||
        (typeof browser.canShare === "function" && !browser.canShare(data));
    }
    duplicate.onclick = event => send(event,data,true);
    choose.onclick = event => send(event,data,false);
    controls.replaceChildren(cancel,duplicate,choose);
    for (const button of controls.children) faces.push(mountGlassButton(button,{escapeOwner:dialog}));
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
      if (toClipboard) {
        const text = data.text ?? data.url;
        await (copy ? copy(text) : browser.clipboard.writeText(text));
      } else await (share ? share(data) : browser.share(data));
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
    clearReview();
    card.remove();
  }};
}
