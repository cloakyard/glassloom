import {bindContact} from "./contact.mjs";

// The native range retains labels, focus, keyboard and ordinary mouse handling.
// Finger and pen previews use its own range/step sanitization, including decimal steps.
export function mountTouchSlider(field, {inset = 8} = {}) {
  if (field.tagName !== "INPUT" || field.type !== "range") throw new TypeError("Expected a range input");
  if (!Number.isFinite(inset) || inset < 0) throw new RangeError("Invalid thumb inset");
  const events = new AbortController(), {signal} = events;
  const original = field.style.touchAction, win = field.ownerDocument.defaultView;
  field.style.touchAction = "pan-y pinch-zoom";
  let start, preview, low, high, left, span, rtl, offset, finger;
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
    if (start == null) return;
    const original = start;
    start = undefined;
    if (field.value === preview && preview !== original) write(original);
  }
  // Native range controls can also move their thumb in response to the
  // Touch Events following pointerdown, even when pointerdown was cancelled.
  // Keep page panning enabled. While a real touch owns the range, publish
  // only the preview/commit above and discard the native duplicate.
  let touching = false, adjusting, release;
  function reset() {
    win.clearTimeout(release);
    win.clearTimeout(adjusting);
    touching = false;
    adjusting = undefined;
  }
  field.addEventListener("touchstart", () => {
    win.clearTimeout(release);
    touching = true;
  },{signal,passive:true});
  for (const type of ["touchend","touchcancel"]) field.addEventListener(type,event => {
    if (!event.targetTouches.length) release = win.setTimeout(reset,0);
  },{signal,passive:true});
  for (const type of ["input","change"]) field.addEventListener(type,event => {
    if (!event.isTrusted || preview == null) return;
    if (adjusting) {
      // Keep the native range's keyboard result when a browser later sends
      // a compatibility event from the finger that's still on the screen.
      preview = field.value;
      if (type === "change") {
        win.clearTimeout(adjusting);
        adjusting = undefined;
      }
      return;
    }
    if (!touching) return;
    event.stopImmediatePropagation();
    field.value = preview;
  },{signal,capture:true});
  // bindContact releases capture before delivering the final move. During
  // that input callback the preview can still be revoked without a pointer.
  function cancel() {
    cancelContact();
    restore();
  }
  const cancelContact = bindContact(field, {
    signal,
    begin(event) {
      // On hybrid devices native pen dragging can stop at the down point.
      // Keep filtering compatibility events from a displaced finger until
      // it actually lifts, even if the new pointer has already finished.
      finger = event.pointerType === "touch";
      if (!finger && event.pointerType !== "pen" && !(touching && event.pointerType === "mouse")) return false;
      if (field.matches(":disabled")) return false;
      const box = field.getBoundingClientRect();
      low = field.min === "" ? 0 : Number(field.min);
      high = field.max === "" ? 100 : Number(field.max);
      if (!(high > low) || box.width <= 2*inset) return false;
      event.preventDefault();
      field.focus({preventScroll:true});
      left = box.left + inset;
      span = box.width - 2*inset;
      rtl = win.getComputedStyle(field).direction === "rtl";
      win.clearTimeout(adjusting);
      adjusting = undefined;
      start = preview = field.value;
      // Grabbing the edge of the thumb should not jump the value.
      const delta = position(event.clientX)-field.valueAsNumber;
      offset = Math.abs(delta)*span/(high-low) <= inset ? delta : 0;
    },
    move({axis},event) {
      if (field.matches(":disabled") || field.value !== preview) return cancel();
      if (!finger || axis === "x") write(position(event.clientX)-offset);
    },
    end({axis},event) {
      // Releasing can itself deliver the last input. Its listener may have
      // already committed a replacement, disabled the control or torn it down.
      if (start == null || signal.aborted) return false;
      if (!field.isConnected || field.matches(":disabled") || field.value !== preview || (finger && axis === "y")) {
        restore();
        return false;
      }
      if (finger && !axis) write(position(event.clientX));
      if (start == null || signal.aborted || !field.isConnected || field.value !== preview || field.matches(":disabled")) {
        restore();
        return false;
      }
      const changed = field.value !== start;
      start = undefined;
      if (changed) notify("change");
      return false;
    },
    cancel:restore,
  });
  field.addEventListener("keydown",event => {
    if (start == null && !touching) return;
    if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) return;
    if (!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown","PageUp","PageDown","Home","End"].includes(event.key)) return;
    // Native range commands operate on the live preview. End ownership
    // without rolling back or synthesizing a second input/change pair.
    const confirm = start != null && preview !== start && field.value === preview;
    start = undefined;
    cancel();
    // A key at a limit may leave the thumb in place. If the browser
    // didn't emit change for this key, commit the touch preview once.
    win.clearTimeout(adjusting);
    adjusting = win.setTimeout(() => {
      adjusting = undefined;
      if (confirm && !signal.aborted && field.value === preview) notify("change");
    },0);
  },{signal});
  field.addEventListener("blur",cancel,{signal});
  function setValue(value) {
    if (signal.aborted) return;
    if (!Number.isFinite(value)) throw new TypeError("Expected a finite slider value");
    // An external commit revokes the gesture even if the displayed preview
    // already equals the new value. Never emit a rollback to the old owner.
    start = undefined;
    cancel();
    win.clearTimeout(adjusting);
    adjusting = undefined;
    field.valueAsNumber = value;
    preview = field.value;
  }
  return {cancel,setValue,destroy() { reset(); events.abort(); restore(); field.style.touchAction = original; }};
}
