import {bindContact} from "./contact.mjs";

// The native range retains labels, focus, keyboard, mouse and pen handling.
// Touch previews use its own range/step sanitization, including decimal steps.
export function mountTouchSlider(field, {inset = 8} = {}) {
  if (field.tagName !== "INPUT" || field.type !== "range") throw new TypeError("Expected a range input");
  if (!Number.isFinite(inset) || inset < 0) throw new RangeError("Invalid thumb inset");
  const events = new AbortController(), {signal} = events;
  const original = field.style.touchAction, win = field.ownerDocument.defaultView;
  field.style.touchAction = "pan-y pinch-zoom";
  let start, preview, low, high, left, span, rtl, offset;
  const notify = name => field.dispatchEvent(new win.Event(name, {bubbles:true}));
  function write(value) {
    const previous = field.value;
    field.value = String(value);
    preview = field.value;
    if (preview !== previous) notify("input");
  }
  function position(x) {
    const fraction = Math.max(0,Math.min(1,(x-left)/span));
    return low + (rtl ? 1-fraction : fraction)*(high-low);
  }
  function restore() {
    if (field.value === preview && preview !== start) write(start);
  }
  // Native range controls can also move their thumb in response to the
  // Touch Events following pointerdown, even when pointerdown was cancelled.
  // Keep page panning enabled. While a real touch owns the range, publish
  // only the preview/commit above and discard the native duplicate.
  let touching = false, release;
  function reset() {
    win.clearTimeout(release);
    touching = false;
  }
  field.addEventListener("touchstart", () => {
    win.clearTimeout(release);
    touching = true;
  },{signal,passive:true});
  for (const type of ["touchend","touchcancel"]) field.addEventListener(type,event => {
    if (!event.targetTouches.length) release = win.setTimeout(reset,0);
  },{signal,passive:true});
  for (const type of ["input","change"]) field.addEventListener(type,event => {
    if (!touching || !event.isTrusted || preview == null) return;
    event.stopImmediatePropagation();
    field.value = preview;
  },{signal,capture:true});
  field.addEventListener("pointerdown",event => {
    if (event.pointerType !== "touch") reset();
  },{signal});
  const cancel = bindContact(field, {
    signal, capture:false,
    begin(event) {
      if (event.pointerType !== "touch" || field.matches(":disabled")) return false;
      const box = field.getBoundingClientRect();
      low = field.min === "" ? 0 : Number(field.min);
      high = field.max === "" ? 100 : Number(field.max);
      if (!(high > low) || box.width <= 2*inset) return false;
      event.preventDefault();
      field.focus({preventScroll:true});
      left = box.left + inset;
      span = box.width - 2*inset;
      rtl = win.getComputedStyle(field).direction === "rtl";
      start = preview = field.value;
      // Grabbing the edge of the thumb should not jump the value.
      const delta = position(event.clientX)-field.valueAsNumber;
      offset = Math.abs(delta)*span/(high-low) <= inset ? delta : 0;
    },
    move({axis},event) {
      if (field.matches(":disabled") || field.value !== preview) return cancel();
      if (axis === "x") write(position(event.clientX)-offset);
    },
    end({axis},event) {
      if (field.matches(":disabled") || field.value !== preview || axis === "y") {
        restore();
        return false;
      }
      if (!axis) write(position(event.clientX));
      if (field.value !== start) notify("change");
      return false;
    },
    cancel:restore,
  });
  field.addEventListener("keydown",() => { cancel(); reset(); },{signal});
  field.addEventListener("blur",cancel,{signal});
  return {cancel,destroy() { reset(); events.abort(); field.style.touchAction = original; }};
}
