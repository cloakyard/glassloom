import {modalFocusReturn,presentationMotion} from "./presentation.mjs";
import {dialogNavigation,disabledRegion,preventReturnRepeat,trackComposition} from "./contact.mjs";

// Two-action confirmation sheet. The dialog owns the modal boundary and
// inert background. Space activates focus. Return defaults to focus too,
// unless the host explicitly assigns it to a safe, documented action.
export function mountConfirmation({opener, dialog, confirm, cancel, fallbackFocus, defaultReturn = false, onClose, spring, entryScale = 1.12}) {
  if (!Number.isFinite(entryScale) || entryScale <= 0) throw new RangeError("Invalid confirmation scale");
  const events = new AbortController();
  const options = {signal: events.signal};
  const motion = presentationMotion(dialog,events.signal,spring);
  const composing = trackComposition(dialog, events.signal);
  const available = button => button.isConnected && !button.matches(":disabled") &&
    !button.closest("[hidden]") && !disabledRegion(button) && button.getClientRects().length &&
    getComputedStyle(button).visibility === "visible";
  let restore;
  function open(event) {
    if (event?.defaultPrevented || events.signal.aborted) return;
    // An untyped button inside a form submits by default. Opening the
    // confirmation must not submit the edit it is asking about.
    if (event?.currentTarget === opener && opener.type === "submit") event.preventDefault();
    if (dialog.open || !available(opener)) return;
    opener.focus({preventScroll: true});
    if (events.signal.aborted || dialog.open || !available(opener)) return;
    const session = modalFocusReturn(dialog);
    restore = session;
    // Keep native autofocus off Confirm even for the first focus event.
    // Leave an existing lock in place, including one set by a focus handler.
    const guard = !confirm.inert;
    if (guard) confirm.setAttribute("inert","inert");
    try { dialog.showModal(); }
    finally {
      if (guard && confirm.getAttribute("inert") === "inert") confirm.removeAttribute("inert");
    }
    if (!dialog.open || restore !== session) return;
    // When Cancel is unavailable, require explicit navigation to Confirm.
    (available(cancel) ? cancel : dialog).focus();
    if (restore === session) motion.enter(false,entryScale);
  }
  function finish(accepted) {
    if (!dialog.open) return;
    motion.stop();
    const returnFocus = restore;
    restore = undefined;
    dialog.close(accepted ? "confirm" : "cancel");
    returnFocus?.(available(opener) ? opener : fallbackFocus);
    onClose?.(accepted);
  }
  opener.addEventListener("keydown", preventReturnRepeat, options);
  opener.addEventListener("click", open, options);
  dialog.addEventListener("close",() => {
    if (dialog.open) return;
    restore = undefined;
    motion.stop();
  },options);
  function activate(event) {
    if (event.defaultPrevented) return;
    // The original submit must never close a replacement dialog opened by
    // the focus or result callback, or submit a disabled action.
    event.preventDefault();
    if (!available(event.currentTarget)) return;
    finish(event.currentTarget === confirm);
  }
  confirm.addEventListener("click", activate, options);
  cancel.addEventListener("click", activate, options);
  dialog.addEventListener("cancel", event => {
    event.preventDefault();
    finish(false);
  }, options);
  dialog.addEventListener("pointerdown", event => {
    if (event.target === dialog) event.preventDefault();
  }, options);
  dialog.addEventListener("keydown", event => {
    if (composing(event) || !dialogNavigation(event)) return;
    preventReturnRepeat(event);
    if (event.key === "Tab") {
      event.preventDefault();
      const first = event.target === cancel || (event.target === dialog && event.shiftKey) ? confirm : cancel;
      const other = first === cancel ? confirm : cancel;
      (available(first) ? first : available(other) ? other : dialog).focus();
    } else if (event.key === "Enter" && defaultReturn) {
      event.preventDefault();
      if (!event.repeat && available(confirm)) finish(true);
    }
  }, options);
  return {open, destroy() {
    events.abort();
    if (dialog.open) dialog.close();
  }};
}

// Preserve the browser's native password editor, undo, IME and selection.
// The helper never reads the value or sends it to an application callback.
export function mountSecureField(input) {
  if (input.type !== "password") throw new TypeError("Expected a password input");
  const events = new AbortController();
  const options = {signal: events.signal};
  for (const type of ["copy", "cut", "dragstart"]) {
    input.addEventListener(type, event => event.preventDefault(), options);
  }
  input.addEventListener("beforeinput", event => {
    if (event.inputType === "deleteByCut" || event.inputType === "deleteByDrag") event.preventDefault();
  }, options);
  return {destroy: () => events.abort()};
}

// Native <progress> and <meter> keep the value and accessible range. The
// optional ring uses the normalized value after browser range clamping.
export function setIndicator(control, value) {
  if (!Number.isFinite(value)) throw new TypeError("Expected a finite indicator value");
  control.value = value;
  const min = control.min ?? 0;
  const ratio = control.max > min ? (control.value - min) / (control.max - min) : 0;
  const ring = control.closest(".gl-ring");
  if (ring) ring.style.setProperty("--gl-progress", ratio * 100 + "%");
}
